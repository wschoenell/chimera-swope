"""Parity check between our HSAT offset math and Nick Konidaris's
``Henrietta_Manual_Alignment_Tool`` (HMAT, single-page HTML).

HMAT is the small, manual, Day-1 alignment tool we'll be running side-by-side
with this orchestrator while signs are getting locked down on-sky. This test
isn't trying to reproduce HMAT to floating-point precision — it asserts that
for the same physical scenario both tools produce telescope-slew offsets with
**the same sign** and **the same arcsec magnitude** to ~1% (the math is
literally the same rotation; the only differences are the input-direction
convention and the pivot definition of PA).

Reference (HMAT SPEC.md / Henrietta_Manual_Align.html):

    PIX_SCALE   = 0.776  arcsec/pix
    PA = 0      => sky N along detector +X     (top-left origin, +Y down)
    PA = 90     => sky N along -Y
    dx_as = (Xs - cx) * PIX_SCALE
    dy_as = (Ys - cy) * PIX_SCALE
    ΔE   = -sin(PA)*dx_as - cos(PA)*dy_as     # >0 means slew east
    ΔN   =  cos(PA)*dx_as - sin(PA)*dy_as     # >0 means slew north

Our HSAT (detector_to_telescope_offset):

    phi = on-sky PA of detector +y axis
    dE  = p · (σ_E·dx·cos(phi) − σ_N·dy·sin(phi))
    dN  = p · (σ_E·dx·sin(phi) + σ_N·dy·cos(phi))

The orchestrator passes dx, dy = (target - star) — opposite sign of HMAT's
(Xs - cx). At HMAT PA = 0 the detector +y axis points sky-West (PA 270°),
so HSAT's phi = HMAT_PA + 270° (= HMAT_PA − 90°).

This test wires that convention map and asserts parity.
"""

import math

import pytest

from chimera_swope.util.slit_alignment.calibration import SignConventions
from chimera_swope.util.slit_alignment.offsets import detector_to_telescope_offset

HMAT_PIX_SCALE = 0.776
HMAT_TARGET_SLIT = (995, 1005)
HMAT_TARGET_CC = (995, 941)
DEC_FOR_TEST = 0.0  # equator: cos(δ)=1 so dE_arcsec ≡ dRA_arcsec.


def hmat_offsets_arcsec(
    star_x: float,
    star_y: float,
    target_x: float,
    target_y: float,
    pa_deg: float,
    scale: float = HMAT_PIX_SCALE,
) -> tuple[float, float]:
    """HMAT reference: returns the (ΔE, ΔN) arcsec the telescope must slew."""
    dx_as = (star_x - target_x) * scale
    dy_as = (star_y - target_y) * scale
    pa = math.radians(pa_deg)
    de = -math.sin(pa) * dx_as - math.cos(pa) * dy_as
    dn = math.cos(pa) * dx_as - math.sin(pa) * dy_as
    return de, dn


def _hsat_de_dn_arcsec(
    star_x: float,
    star_y: float,
    target_x: float,
    target_y: float,
    pa_hmat_deg: float,
    signs: SignConventions,
) -> tuple[float, float]:
    """Drive our ``detector_to_telescope_offset`` with HMAT-style inputs and
    return (ΔE, ΔN) in arcsec for direct comparison with HMAT.

    The orchestrator's input convention is dx, dy = (target - star); HMAT
    wants the slew vector that puts the star on the target, so we feed
    (target - star) through and the sign convention should pop out the same
    sky offset HMAT computes from (star - target).
    """
    dx_pix = target_x - star_x
    dy_pix = target_y - star_y
    phi_deg = pa_hmat_deg + 270.0  # HMAT PA -> HSAT phi (PA of detector +y)
    out = detector_to_telescope_offset(
        dx_pix=dx_pix,
        dy_pix=dy_pix,
        phi_deg=phi_deg,
        dec_deg=DEC_FOR_TEST,
        signs=signs,
        plate_scale_arcsec_per_pix=HMAT_PIX_SCALE,
    )
    # detector_to_telescope_offset returns (dHA, dDec) where
    # dHA = σ_HA · dRA and dRA = dE / cos(dec). At dec=0, cos=1, so
    # dE = dHA / σ_HA, and dN = dDec.
    de = out.dha_arcsec / signs.ra_to_ha_sign
    dn = out.ddec_arcsec
    return de, dn


# Sign basis that makes our HSAT parity-compatible with HMAT given:
#   - phi_HSAT = HMAT_PA + 270°
#   - dx, dy = (target - star)
#   - σ_HA = -1 (our default, HA = LST - RA)
HMAT_PARITY_SIGNS = SignConventions(
    rotator_sign=1,
    ra_to_ha_sign=-1,
    dx_east_sign=1,
    dy_north_sign=1,
)


# ---------------------------------------------------------------------------
# scenarios — (label, star_xy, target_xy, pa_deg)
# ---------------------------------------------------------------------------

SCENARIOS = [
    ("star_NE_of_slit_at_PA0", (1100.0, 905.0), HMAT_TARGET_SLIT, 0.0),
    ("star_SW_of_slit_at_PA0", (890.0, 1105.0), HMAT_TARGET_SLIT, 0.0),
    ("star_S_of_slit_at_PA0", (995.0, 1100.0), HMAT_TARGET_SLIT, 0.0),
    ("star_W_of_slit_at_PA0", (900.0, 1005.0), HMAT_TARGET_SLIT, 0.0),
    ("same_offset_PA90", (1100.0, 905.0), HMAT_TARGET_SLIT, 90.0),
    ("same_offset_PA180", (1100.0, 905.0), HMAT_TARGET_SLIT, 180.0),
    ("center_of_curvature_target", (995.0, 1041.0), HMAT_TARGET_CC, 0.0),
    ("PA_45_diagonal", (1050.0, 950.0), HMAT_TARGET_SLIT, 45.0),
]


@pytest.mark.parametrize(
    "label,star_xy,target_xy,pa_deg",
    [(s[0], s[1], s[2], s[3]) for s in SCENARIOS],
    ids=[s[0] for s in SCENARIOS],
)
def test_hmat_parity_signs_and_magnitudes(label, star_xy, target_xy, pa_deg):
    """For each canonical scenario, HSAT (with the HMAT-parity sign basis)
    produces the same (ΔE, ΔN) arcsec as HMAT to within 1 % — i.e. the
    rotation is identical and only the input-convention map differs."""
    de_h, dn_h = hmat_offsets_arcsec(*star_xy, *target_xy, pa_deg)
    de_o, dn_o = _hsat_de_dn_arcsec(*star_xy, *target_xy, pa_deg, HMAT_PARITY_SIGNS)

    if abs(de_h) > 1e-6:
        assert math.copysign(1.0, de_h) == math.copysign(
            1.0, de_o
        ), f"{label}: ΔE sign mismatch (hmat={de_h:.3f}, hsat={de_o:.3f})"
    if abs(dn_h) > 1e-6:
        assert math.copysign(1.0, dn_h) == math.copysign(
            1.0, dn_o
        ), f"{label}: ΔN sign mismatch (hmat={dn_h:.3f}, hsat={dn_o:.3f})"

    assert de_o == pytest.approx(
        de_h, abs=0.01, rel=1e-9
    ), f"{label}: ΔE magnitude mismatch hmat={de_h:.3f}, hsat={de_o:.3f}"
    assert dn_o == pytest.approx(
        dn_h, abs=0.01, rel=1e-9
    ), f"{label}: ΔN magnitude mismatch hmat={dn_h:.3f}, hsat={dn_o:.3f}"


def test_hmat_known_value_pa0_se_corner():
    """A spot-check against a hand-computed HMAT value:
    Star at (1100, 1100), target at slit (995, 1005), PA = 0, scale = 0.776:
        dx_as = (1100-995)*0.776  = 81.480
        dy_as = (1100-1005)*0.776 = 73.720
        ΔE    = -0*81.48 - 1*73.72 = -73.720  (so 73.72 W)
        ΔN    =  1*81.48 - 0*73.72 = +81.480  (so 81.48 N)
    """
    de_h, dn_h = hmat_offsets_arcsec(1100.0, 1100.0, 995.0, 1005.0, 0.0)
    assert de_h == pytest.approx(-73.720, abs=1e-3)
    assert dn_h == pytest.approx(+81.480, abs=1e-3)

    de_o, dn_o = _hsat_de_dn_arcsec(
        1100.0, 1100.0, 995.0, 1005.0, 0.0, HMAT_PARITY_SIGNS
    )
    assert de_o == pytest.approx(de_h, abs=0.01)
    assert dn_o == pytest.approx(dn_h, abs=0.01)


def test_hmat_pa_rotation_swaps_e_and_n_at_pa90():
    """At PA=90 in HMAT, sky N is along -Y, so a star displaced in the +X
    direction now reads out as a Dec offset rather than RA. Verify both
    HMAT and HSAT track the rotation the same way."""
    star = (1100.0, 1005.0)
    target = HMAT_TARGET_SLIT
    de0, dn0 = hmat_offsets_arcsec(*star, *target, 0.0)
    de90, dn90 = hmat_offsets_arcsec(*star, *target, 90.0)
    # At PA=0 the +X displacement is purely N; at PA=90 it should rotate
    # to E (west of the target after slewing the telescope west).
    assert abs(dn0) > abs(de0)
    assert abs(de90) > abs(dn90)
    # HSAT should track the same axis swap.
    de_o0, dn_o0 = _hsat_de_dn_arcsec(*star, *target, 0.0, HMAT_PARITY_SIGNS)
    de_o90, dn_o90 = _hsat_de_dn_arcsec(*star, *target, 90.0, HMAT_PARITY_SIGNS)
    assert abs(dn_o0) > abs(de_o0)
    assert abs(de_o90) > abs(dn_o90)


def test_hmat_total_magnitude_is_pa_invariant():
    """|Δ| = √(ΔE² + ΔN²) shouldn't depend on PA — the slew distance is
    set by the pixel offset, only the direction rotates."""
    star = (1080.0, 950.0)
    target = HMAT_TARGET_SLIT
    mags = []
    for pa in (0.0, 30.0, 90.0, 180.0, 270.0):
        de, dn = hmat_offsets_arcsec(*star, *target, pa)
        mags.append(math.hypot(de, dn))
    assert max(mags) - min(mags) < 1e-9

    o_mags = []
    for pa in (0.0, 30.0, 90.0, 180.0, 270.0):
        de_o, dn_o = _hsat_de_dn_arcsec(*star, *target, pa, HMAT_PARITY_SIGNS)
        o_mags.append(math.hypot(de_o, dn_o))
    assert max(o_mags) - min(o_mags) < 1e-9
    # Total slew magnitudes should also agree between tools.
    assert o_mags[0] == pytest.approx(mags[0], rel=1e-9)


def test_flipping_a_sign_breaks_parity():
    """Canary: if any of the four ±1 conventions drifts away from the
    HMAT-parity basis, this should fall over. We pick scenarios where the
    flipped sign actually couples into ΔE/ΔN — at HMAT PA=0 with HSAT
    phi=270°, dx_east_sign multiplies by cos(270°)=0 and would be a no-op,
    so we flip dy_north_sign instead (its coefficient at PA=0 is sin(270°)=-1).
    This is exactly the sort of regression the HSAT bring-up checklist
    (CALIBRATION.md §4) is set up to flush out."""
    flipped = SignConventions(
        rotator_sign=HMAT_PARITY_SIGNS.rotator_sign,
        ra_to_ha_sign=HMAT_PARITY_SIGNS.ra_to_ha_sign,
        dx_east_sign=HMAT_PARITY_SIGNS.dx_east_sign,
        dy_north_sign=-HMAT_PARITY_SIGNS.dy_north_sign,
    )
    star, target = (1100.0, 905.0), HMAT_TARGET_SLIT
    pa = 0.0  # HSAT phi = 270°, coupling is purely via dy
    de_h, dn_h = hmat_offsets_arcsec(*star, *target, pa)
    de_o, dn_o = _hsat_de_dn_arcsec(*star, *target, pa, flipped)
    # ΔE: ΔE ∝ −σ_N·dy, so flipping σ_N flips the sign.
    assert math.copysign(1.0, de_h) != math.copysign(1.0, de_o)
    assert abs(de_o) == pytest.approx(abs(de_h), rel=1e-9)


def test_flipping_dx_east_sign_breaks_parity_at_pa90():
    """Same canary but for σ_E. At HMAT PA=90, HSAT phi=0° so dx couples
    into ΔE via cos(0)=1 (the dy term carries the sin(0)=0 factor and is
    inert). Flipping σ_E therefore flips ΔE."""
    flipped = SignConventions(
        rotator_sign=HMAT_PARITY_SIGNS.rotator_sign,
        ra_to_ha_sign=HMAT_PARITY_SIGNS.ra_to_ha_sign,
        dx_east_sign=-HMAT_PARITY_SIGNS.dx_east_sign,
        dy_north_sign=HMAT_PARITY_SIGNS.dy_north_sign,
    )
    star, target = (1100.0, 905.0), HMAT_TARGET_SLIT
    pa = 90.0
    de_h, _dn_h = hmat_offsets_arcsec(*star, *target, pa)
    de_o, _dn_o = _hsat_de_dn_arcsec(*star, *target, pa, flipped)
    assert math.copysign(1.0, de_h) != math.copysign(1.0, de_o)
    assert abs(de_o) == pytest.approx(abs(de_h), rel=1e-9)
