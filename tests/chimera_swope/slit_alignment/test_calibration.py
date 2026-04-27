import textwrap
from pathlib import Path

import pytest

from chimera_swope.util.slit_alignment import (
    Calibration,
    SlitGeom,
    load_calibration,
)

EXAMPLE_TOML = (
    Path(__file__).resolve().parents[3]
    / "etc"
    / "slit_alignment_calibration.example.toml"
)


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "calib.toml"
    p.write_text(textwrap.dedent(body))
    return p


def test_load_example_toml_round_trip():
    calib = load_calibration(EXAMPLE_TOML)
    assert isinstance(calib, Calibration)
    assert calib.detector.plate_scale_arcsec_per_pix == pytest.approx(0.776)
    assert calib.detector.saturate_default == pytest.approx(60000.0)
    assert calib.center_of_rotation.x_c == pytest.approx(1024.0)
    assert calib.center_of_rotation.y_c == pytest.approx(1024.0)
    assert calib.sign_conventions.ra_to_ha_sign == -1
    assert calib.step6.use_slit_out_confirmation is True
    assert {'2"', '10"', '15"+wings', '20"'} <= set(calib.slits)


def test_slit_lookup_returns_slitgeom_and_evaluates_trace():
    calib = load_calibration(EXAMPLE_TOML)
    slit = calib.slit('10"')
    assert isinstance(slit, SlitGeom)
    # y_slit(x_ref) == y0
    assert slit.y_slit(slit.x_ref_pix) == pytest.approx(slit.y0_pix)
    # y_slit moves linearly with slope m
    dx = 100.0
    assert slit.y_slit(slit.x_ref_pix + dx) == pytest.approx(
        slit.y0_pix + slit.m_slope * dx
    )


def test_missing_slit_raises_value_error():
    calib = load_calibration(EXAMPLE_TOML)
    with pytest.raises(ValueError, match="not in calibration"):
        calib.slit("nonexistent")


def test_invalid_sign_constant_raises(tmp_path):
    p = _write(
        tmp_path,
        """
        [detector]
        plate_scale_arcsec_per_pix = 0.435
        saturate_default = 60000.0
        [center_of_rotation]
        x_c = 1024.0
        y_c = 1024.0
        [sign_conventions]
        rotator_sign  = 2
        ra_to_ha_sign = -1
        dx_east_sign  = 1
        dy_north_sign = 1
        [step6]
        use_slit_out_confirmation = true
        [slits."A"]
        theta_slit_deg = 0
        y0_pix = 1024
        m_slope = 0
        x_ref_pix = 1024
        half_width_pix = 1
        """,
    )
    with pytest.raises(ValueError, match="must be \\+1 or -1"):
        load_calibration(p)


def test_step6_default_strategy_round_trip(tmp_path):
    p = _write(
        tmp_path,
        """
        [detector]
        plate_scale_arcsec_per_pix = 0.435
        saturate_default = 60000.0
        [center_of_rotation]
        x_c = 1024.0
        y_c = 1024.0
        [sign_conventions]
        rotator_sign = 1
        ra_to_ha_sign = -1
        dx_east_sign = 1
        dy_north_sign = 1
        [step6]
        use_slit_out_confirmation = false
        [slits."A"]
        theta_slit_deg = 0
        y0_pix = 1024
        m_slope = 0
        x_ref_pix = 1024
        half_width_pix = 1
        """,
    )
    calib = load_calibration(p)
    assert calib.step6.use_slit_out_confirmation is False


def test_no_slits_defined_raises(tmp_path):
    p = _write(
        tmp_path,
        """
        [detector]
        plate_scale_arcsec_per_pix = 0.435
        saturate_default = 60000.0
        [center_of_rotation]
        x_c = 1024.0
        y_c = 1024.0
        [sign_conventions]
        rotator_sign = 1
        ra_to_ha_sign = -1
        dx_east_sign = 1
        dy_north_sign = 1
        [step6]
        use_slit_out_confirmation = true
        """,
    )
    with pytest.raises(ValueError, match="at least one slit"):
        load_calibration(p)


def test_slits_mapping_is_immutable():
    calib = load_calibration(EXAMPLE_TOML)
    with pytest.raises(TypeError):
        calib.slits["new"] = None  # type: ignore[index]
