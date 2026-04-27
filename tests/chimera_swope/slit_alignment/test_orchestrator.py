"""Integration test for the HSAT alignment orchestrator using in-memory fakes.

The fakes track star pixel positions in the detector frame directly and apply
the inverse of ``detector_to_telescope_offset`` to simulate telescope-induced
field shifts. This keeps the test deterministic without solving the full
sky→pixel projection (the convention bring-up is its own procedure, exercised
on real frames in the calibration script).
"""

import asyncio
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

from chimera_swope.util.slit_alignment.calibration import (
    Calibration,
    CenterOfRotation,
    Detector,
    SignConventions,
    SlitGeom,
    Step6Config,
)
from chimera_swope.util.slit_alignment.orchestrator import (
    AlignmentEngine,
    AlignmentError,
    AlignmentTarget,
    Step,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import (  # noqa: E402
    FakeCamera,
    FakeDs9,
    FakeRotator,
    FakeSlitWheel,
    FakeTelescope,
    FakeWorld,
)


@pytest.fixture
def calibration():
    """Test calibration sized for a 256x256 image (CoR at 128, 128)."""
    return Calibration(
        detector=Detector(plate_scale_arcsec_per_pix=0.435, saturate_default=60000.0),
        center_of_rotation=CenterOfRotation(x_c=128.0, y_c=128.0),
        sign_conventions=SignConventions(
            rotator_sign=1, ra_to_ha_sign=-1, dx_east_sign=1, dy_north_sign=1
        ),
        step6=Step6Config(use_slit_out_confirmation=True),
        slits=MappingProxyType(
            {
                '10"': SlitGeom(
                    name='10"',
                    theta_slit_deg=0.0,
                    y0_pix=128.0,
                    m_slope=0.0,
                    x_ref_pix=128.0,
                    half_width_pix=11.5,
                ),
            }
        ),
    )


@pytest.fixture
def target():
    """B is exactly north of A on sky -> PA(A→B) = 0, so the orchestrator
    commands rotator angle 0 and the FakeWorld field rotation is a no-op.
    The FakeWorld separately seeds B in detector +x along the slit so step 6
    sees an already-aligned pair."""
    return AlignmentTarget(
        name_a="A",
        ra_a_deg=10.0,
        dec_a_deg=0.0,
        name_b="B",
        ra_b_deg=10.0,
        dec_b_deg=0.001,
        slit_name='10"',
        target_column_x=None,
    )


def _build(world: FakeWorld, calibration, **engine_kw):
    # The orchestrator's _pa_after_rotate is set in step 2 from PA(A→B); the
    # FakeTelescope needs that same value when inverting offsets. Read it via
    # closure on the engine instance after construction.
    holder = {"engine": None}
    tel = FakeTelescope(
        world,
        get_phi_deg=lambda: (
            holder["engine"]._pa_after_rotate
            if holder["engine"] and holder["engine"]._pa_after_rotate is not None
            else 0.0
        ),
    )
    engine = AlignmentEngine(
        telescope=tel,
        rotator=FakeRotator(world),
        slit_wheel=FakeSlitWheel(world),
        camera=FakeCamera(world),
        ds9=FakeDs9(world),
        calibration=calibration,
        **engine_kw,
    )
    holder["engine"] = engine
    return engine


def test_engine_drives_through_all_seven_steps(calibration, target):
    cor = calibration.center_of_rotation
    world = FakeWorld(
        cal=calibration,
        pointing_dec_deg=target.dec_a_deg,
        image_shape=(256, 256),
        star_a_pix=(cor.x_c + 4.0, cor.y_c + 2.0),  # A slightly off CoR
        star_b_pix=(cor.x_c + 16.0, cor.y_c + 2.0),  # B east of A
    )
    engine = _build(world, calibration)
    try:
        report = asyncio.run(engine.run(target))
        # All 7 steps recorded in order, each ok.
        assert [s.step for s in report.steps] == [
            Step.ACQUIRE_AND_PLACE_A_AT_COR,
            Step.ROTATE_TO_PA_AB,
            Step.TRANSLATE_A_TO_X_T,
            Step.INSERT_SLIT,
            Step.SLIT_IN_CONFIRMATION,
            Step.SOLVE_AND_OFFSET,
            Step.VERIFY,
        ]
        # Some hardware actions were issued.
        assert len(world.set_offset_log) >= 1
        assert len(world.move_to_log) >= 1
        assert target.slit_name in world.set_filter_log
        # Final residual is reported.
        assert report.final_residual_arcsec is not None
    finally:
        world.cleanup()


def test_aborts_when_centroid_unreliable(calibration, target):
    cor = calibration.center_of_rotation
    world = FakeWorld(
        cal=calibration,
        pointing_dec_deg=target.dec_a_deg,
        image_shape=(256, 256),
        star_a_pix=(cor.x_c, cor.y_c),
        star_b_pix=(cor.x_c + 12.0, cor.y_c),
        saturate_a=True,  # heavy saturation block at A
    )
    engine = _build(world, calibration)
    try:
        with pytest.raises(AlignmentError, match="UNRELIABLE"):
            asyncio.run(engine.run(target))
        # Ensure we aborted at step 1, not later.
        assert engine.report.steps == []
    finally:
        world.cleanup()


def test_dry_run_does_not_command_hardware(calibration, target):
    cor = calibration.center_of_rotation
    world = FakeWorld(
        cal=calibration,
        pointing_dec_deg=target.dec_a_deg,
        image_shape=(256, 256),
        star_a_pix=(cor.x_c + 1.0, cor.y_c),
        star_b_pix=(cor.x_c + 13.0, cor.y_c),
    )
    engine = _build(world, calibration, dry_run=True)
    try:
        report = asyncio.run(engine.run(target))
        # Camera still exposes (we need real images), but no offsets/rotator/slit
        # hardware was commanded.
        assert world.set_offset_log == []
        assert world.move_to_log == []
        assert world.set_filter_log == []
        assert len(report.steps) == 7
    finally:
        world.cleanup()


def test_step_results_carry_data(calibration, target):
    cor = calibration.center_of_rotation
    world = FakeWorld(
        cal=calibration,
        pointing_dec_deg=target.dec_a_deg,
        image_shape=(256, 256),
        star_a_pix=(cor.x_c + 2.0, cor.y_c),
        star_b_pix=(cor.x_c + 14.0, cor.y_c),
    )
    engine = _build(world, calibration)
    try:
        report = asyncio.run(engine.run(target))
        step1 = next(
            s for s in report.steps if s.step == Step.ACQUIRE_AND_PLACE_A_AT_COR
        )
        assert "a_x" in step1.data and "a_y" in step1.data
        step2 = next(s for s in report.steps if s.step == Step.ROTATE_TO_PA_AB)
        # B is north of A on sky, so PA(A→B) = 0 (matches the test fixture).
        assert step2.data["pa_ab"] == pytest.approx(0.0, abs=1.0)
    finally:
        world.cleanup()
