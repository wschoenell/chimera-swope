import math

import pytest

from chimera_swope.util.slit_alignment.calibration import SignConventions
from chimera_swope.util.slit_alignment.offsets import (
    TelescopeOffset,
    detector_to_telescope_offset,
)

PLATE_SCALE = 0.435  # arcsec/pix
DEFAULT_SIGNS = SignConventions(
    rotator_sign=1,
    ra_to_ha_sign=-1,
    dx_east_sign=+1,
    dy_north_sign=+1,
)


def test_pa_zero_dx_pos_is_east():
    out = detector_to_telescope_offset(
        dx_pix=10.0,
        dy_pix=0.0,
        phi_deg=0.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    # +Δx with PA=0 -> +Δα·cosδ; cos(0)=1 so dRA = 10·p arcsec.
    # σ_HA = -1 -> dHA = -10·p arcsec. dDec = 0.
    assert isinstance(out, TelescopeOffset)
    assert out.dha_arcsec == pytest.approx(-10.0 * PLATE_SCALE)
    assert out.ddec_arcsec == pytest.approx(0.0, abs=1e-12)


def test_pa_zero_dy_pos_is_north():
    out = detector_to_telescope_offset(
        dx_pix=0.0,
        dy_pix=5.0,
        phi_deg=0.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    assert out.dha_arcsec == pytest.approx(0.0, abs=1e-12)
    assert out.ddec_arcsec == pytest.approx(5.0 * PLATE_SCALE)


def test_pa_90_swaps_axes():
    # At PA=90°, +Δx maps to +Δδ (north) and +Δy maps to -east.
    out = detector_to_telescope_offset(
        dx_pix=10.0,
        dy_pix=0.0,
        phi_deg=90.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    assert out.dha_arcsec == pytest.approx(0.0, abs=1e-12)
    assert out.ddec_arcsec == pytest.approx(10.0 * PLATE_SCALE)


def test_pa_180_flips_signs():
    out = detector_to_telescope_offset(
        dx_pix=10.0,
        dy_pix=0.0,
        phi_deg=180.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    # +Δx with PA=180 -> -Δα·cosδ. dHA = -(-10·p) = +10·p arcsec.
    assert out.dha_arcsec == pytest.approx(+10.0 * PLATE_SCALE)
    assert out.ddec_arcsec == pytest.approx(0.0, abs=1e-12)


def test_dec_cosine_factor_doubles_dra_at_60_degrees():
    out_eq = detector_to_telescope_offset(
        dx_pix=10.0,
        dy_pix=0.0,
        phi_deg=0.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    out_60 = detector_to_telescope_offset(
        dx_pix=10.0,
        dy_pix=0.0,
        phi_deg=0.0,
        dec_deg=60.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    # cos(60°) = 0.5 -> ΔRA at dec=60° is 2× the equator value.
    assert out_60.dha_arcsec == pytest.approx(2.0 * out_eq.dha_arcsec)


def test_ra_to_ha_sign_flip_changes_sign_only():
    flipped = SignConventions(
        rotator_sign=DEFAULT_SIGNS.rotator_sign,
        ra_to_ha_sign=-DEFAULT_SIGNS.ra_to_ha_sign,
        dx_east_sign=DEFAULT_SIGNS.dx_east_sign,
        dy_north_sign=DEFAULT_SIGNS.dy_north_sign,
    )
    base = detector_to_telescope_offset(
        dx_pix=7.0,
        dy_pix=-3.0,
        phi_deg=42.0,
        dec_deg=-25.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    other = detector_to_telescope_offset(
        dx_pix=7.0,
        dy_pix=-3.0,
        phi_deg=42.0,
        dec_deg=-25.0,
        signs=flipped,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    assert other.dha_arcsec == pytest.approx(-base.dha_arcsec)
    assert other.ddec_arcsec == pytest.approx(base.ddec_arcsec)


def test_dx_east_sign_flip_inverts_dha_only_at_pa_zero():
    flipped = SignConventions(
        rotator_sign=DEFAULT_SIGNS.rotator_sign,
        ra_to_ha_sign=DEFAULT_SIGNS.ra_to_ha_sign,
        dx_east_sign=-DEFAULT_SIGNS.dx_east_sign,
        dy_north_sign=DEFAULT_SIGNS.dy_north_sign,
    )
    base = detector_to_telescope_offset(
        dx_pix=4.0,
        dy_pix=0.0,
        phi_deg=0.0,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    other = detector_to_telescope_offset(
        dx_pix=4.0,
        dy_pix=0.0,
        phi_deg=0.0,
        dec_deg=0.0,
        signs=flipped,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    assert other.dha_arcsec == pytest.approx(-base.dha_arcsec)
    assert other.ddec_arcsec == pytest.approx(base.ddec_arcsec, abs=1e-12)


def test_zero_pixel_offset_yields_zero_telescope_offset():
    out = detector_to_telescope_offset(
        dx_pix=0.0,
        dy_pix=0.0,
        phi_deg=37.0,
        dec_deg=12.5,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=PLATE_SCALE,
    )
    assert out.dha_arcsec == pytest.approx(0.0, abs=1e-12)
    assert out.ddec_arcsec == pytest.approx(0.0, abs=1e-12)


def test_arbitrary_pa_round_trip_via_rotation_matrix():
    # Verify the (dE, dN) intermediate matches a direct rotation of (σ_E·dx,
    # σ_N·dy) by phi.
    dx, dy, phi_deg = 5.0, -2.5, 33.0
    out = detector_to_telescope_offset(
        dx_pix=dx,
        dy_pix=dy,
        phi_deg=phi_deg,
        dec_deg=0.0,
        signs=DEFAULT_SIGNS,
        plate_scale_arcsec_per_pix=1.0,
    )
    phi = math.radians(phi_deg)
    expected_de = math.cos(phi) * dx - math.sin(phi) * dy
    expected_dn = math.sin(phi) * dx + math.cos(phi) * dy
    # σ_HA = -1 → dHA = -dRA = -dE/cos(0) = -dE
    assert out.dha_arcsec == pytest.approx(-expected_de)
    assert out.ddec_arcsec == pytest.approx(expected_dn)
