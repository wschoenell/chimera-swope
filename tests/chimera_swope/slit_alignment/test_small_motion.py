import math

import pytest

from chimera_swope.util.slit_alignment.geometry import rotate_about
from chimera_swope.util.slit_alignment.small_motion import (
    Correction,
    solve_correction,
)

PLATE_SCALE = 0.435  # arcsec/pix


def _apply(
    p: tuple[float, float],
    cor: tuple[float, float],
    dx: float,
    dy: float,
    dtheta_deg: float,
) -> tuple[float, float]:
    rx, ry = rotate_about(p, cor, dtheta_deg)
    return rx + dx, ry + dy


def test_pure_translation_recovers_dxdy():
    cor = (1024.0, 1024.0)
    pa = (500.0, 700.0)
    pb = (1500.0, 700.0)
    truth_dx, truth_dy = 12.5, -3.25
    ta = (pa[0] + truth_dx, pa[1] + truth_dy)
    tb = (pb[0] + truth_dx, pb[1] + truth_dy)

    corr = solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE)
    assert isinstance(corr, Correction)
    assert corr.dx_pix == pytest.approx(truth_dx, abs=1e-9)
    assert corr.dy_pix == pytest.approx(truth_dy, abs=1e-9)
    assert corr.dtheta_deg == pytest.approx(0.0, abs=1e-9)
    assert corr.residual_arcsec == pytest.approx(0.0, abs=1e-9)


def test_pure_rotation_recovers_dtheta():
    cor = (1024.0, 1024.0)
    pa = (1024.0, 1124.0)
    pb = (1124.0, 1024.0)
    truth_dtheta = 0.5  # deg
    ta = rotate_about(pa, cor, truth_dtheta)
    tb = rotate_about(pb, cor, truth_dtheta)

    corr = solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE)
    # The closed form recovers sin(Δθ) which differs from Δθ at 3rd order.
    # At 0.5° the error is ~6e-6 deg.
    assert corr.dtheta_deg == pytest.approx(truth_dtheta, abs=1e-4)
    assert corr.residual_arcsec < 0.01


def test_combined_small_motion_residual_below_tol():
    cor = (1024.0, 1018.0)
    pa = (800.0, 1100.0)
    pb = (1300.0, 940.0)
    truth_dx, truth_dy, truth_dtheta = 4.0, -2.5, 0.25  # px, px, deg
    ta = _apply(pa, cor, truth_dx, truth_dy, truth_dtheta)
    tb = _apply(pb, cor, truth_dx, truth_dy, truth_dtheta)

    corr = solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE, tol_arcsec=0.10)
    # The functional requirement is residual ≤ tol; parameter recovery is
    # only first-order so don't pin (dx, dy, dtheta) tightly.
    assert corr.residual_arcsec < 0.05  # arcsec
    assert corr.dtheta_deg == pytest.approx(truth_dtheta, abs=1e-3)


def test_solver_succeeds_for_two_degree_rotation():
    # The plan flagged 2° as "linearization violated" but in practice the
    # closed form recovers it well below the default 0.10" tolerance for
    # CoR-relative distances ≲ 200 px.  Pin that behaviour.
    cor = (1024.0, 1024.0)
    pa = (924.0, 1124.0)
    pb = (1224.0, 924.0)
    truth_dtheta = 2.0
    ta = rotate_about(pa, cor, truth_dtheta)
    tb = rotate_about(pb, cor, truth_dtheta)

    corr = solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE)
    assert corr.dtheta_deg == pytest.approx(truth_dtheta, abs=1e-2)
    assert corr.residual_arcsec < 0.10


def test_raises_when_residual_exceeds_tolerance():
    # Far from CoR (~1500 px) and a 15° truth rotation: the linearized
    # closed form's third-order error blows past any reasonable tolerance.
    cor = (1024.0, 1024.0)
    pa = (1024.0, 2524.0)
    pb = (2524.0, 1024.0)
    truth_dtheta = 15.0
    ta = rotate_about(pa, cor, truth_dtheta)
    tb = rotate_about(pb, cor, truth_dtheta)

    with pytest.raises(ValueError, match="exceeds tolerance"):
        solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE, tol_arcsec=0.10)


def test_raises_when_a_and_b_coincident():
    cor = (0.0, 0.0)
    p = (100.0, 100.0)
    t = (110.0, 100.0)
    with pytest.raises(ValueError, match="non-coincident"):
        solve_correction(p, p, t, t, cor, PLATE_SCALE)


def test_residual_uses_plate_scale():
    # Independent of truth-recovery: the reported residual_arcsec should
    # equal residual_pix × plate_scale.
    cor = (0.0, 0.0)
    pa = (0.0, 100.0)
    pb = (100.0, 0.0)
    truth_dtheta = 1.0  # deg, small enough to converge
    ta = rotate_about(pa, cor, truth_dtheta)
    tb = rotate_about(pb, cor, truth_dtheta)

    corr_a = solve_correction(pa, pb, ta, tb, cor, plate_scale_arcsec_per_pix=0.5)
    corr_b = solve_correction(pa, pb, ta, tb, cor, plate_scale_arcsec_per_pix=1.0)
    # Residual scales linearly with plate scale (same residual in pixels).
    assert corr_b.residual_arcsec == pytest.approx(
        2.0 * corr_a.residual_arcsec, rel=1e-9
    )


def test_dtheta_sign_matches_geometry_rotation():
    cor = (0.0, 0.0)
    pa = (10.0, 0.0)
    pb = (0.0, 10.0)
    for truth in (-0.3, +0.3):
        ta = rotate_about(pa, cor, truth)
        tb = rotate_about(pb, cor, truth)
        corr = solve_correction(pa, pb, ta, tb, cor, PLATE_SCALE)
        assert math.copysign(1.0, corr.dtheta_deg) == math.copysign(1.0, truth)
        # 3rd-order error in Δθ recovery; at 0.3° it is ~5e-6 deg.
        assert corr.dtheta_deg == pytest.approx(truth, abs=1e-4)
