import math

import pytest
from chimera.util.coord import CoordUtil

from chimera_swope.util.slit_alignment.geometry import (
    angular_separation_arcsec,
    position_angle_deg,
    rotate_about,
)


def test_pa_axis_aligned_north():
    # B is exactly 1 deg north of A on the same meridian -> PA = 0.
    pa = position_angle_deg(ra_a_deg=10.0, dec_a_deg=0.0, ra_b_deg=10.0, dec_b_deg=1.0)
    assert pa == pytest.approx(0.0, abs=1e-9)


def test_pa_axis_aligned_south():
    pa = position_angle_deg(ra_a_deg=10.0, dec_a_deg=0.0, ra_b_deg=10.0, dec_b_deg=-1.0)
    assert pa == pytest.approx(180.0, abs=1e-9) or pa == pytest.approx(-180.0, abs=1e-9)


def test_pa_due_east_at_dec_30():
    # B due east of A by a small amount at dec=30 -> PA = 90 (east of north).
    pa = position_angle_deg(
        ra_a_deg=10.0, dec_a_deg=30.0, ra_b_deg=10.001, dec_b_deg=30.0
    )
    assert pa == pytest.approx(90.0, abs=1e-3)


def test_pa_due_west_at_dec_minus_45():
    pa = position_angle_deg(
        ra_a_deg=200.0, dec_a_deg=-45.0, ra_b_deg=199.999, dec_b_deg=-45.0
    )
    assert pa == pytest.approx(-90.0, abs=1e-3)


def test_pa_45_degrees_at_equator():
    # At the equator with tiny offset, PA should approach 45 deg
    # when ΔRA = ΔDec (in degrees).
    eps = 1e-3
    pa = position_angle_deg(ra_a_deg=0.0, dec_a_deg=0.0, ra_b_deg=eps, dec_b_deg=eps)
    assert pa == pytest.approx(45.0, abs=1e-3)


def test_separation_haversine_matches_chimera_gcdist():
    # Compare angular_separation_arcsec to a direct gcdist call on the same coords.
    ra_a, dec_a = 12.345, -27.0
    ra_b, dec_b = 12.350, -26.995
    ours_arcsec = angular_separation_arcsec(ra_a, dec_a, ra_b, dec_b)
    direct_rad = CoordUtil.gcdist(
        (math.radians(ra_a), math.radians(dec_a)),
        (math.radians(ra_b), math.radians(dec_b)),
    )
    direct_arcsec = math.degrees(direct_rad) * 3600.0
    assert ours_arcsec == pytest.approx(direct_arcsec, rel=1e-12)


def test_separation_arcsec_one_arcsec_offset():
    # Pure dec offset of 1 arcsec at the equator -> separation = 1 arcsec.
    one_arcsec_deg = 1.0 / 3600.0
    sep = angular_separation_arcsec(0.0, 0.0, 0.0, one_arcsec_deg)
    assert sep == pytest.approx(1.0, rel=1e-9)


def test_separation_is_symmetric_and_zero_for_same_point():
    assert angular_separation_arcsec(15.0, 30.0, 15.0, 30.0) == pytest.approx(
        0.0, abs=1e-12
    )
    a = angular_separation_arcsec(15.0, 30.0, 16.0, 31.0)
    b = angular_separation_arcsec(16.0, 31.0, 15.0, 30.0)
    assert a == pytest.approx(b, rel=1e-12)


def test_rotate_about_zero_angle_is_identity():
    out = rotate_about((100.0, 200.0), cor=(50.0, 50.0), dtheta_deg=0.0)
    assert out == pytest.approx((100.0, 200.0))


def test_rotate_about_preserves_distance():
    p = (1024.0, 1500.0)
    cor = (1024.7, 1018.3)
    r0 = math.hypot(p[0] - cor[0], p[1] - cor[1])
    for theta in (-30.0, -1.0, 0.5, 5.0, 90.0, 179.0):
        rp = rotate_about(p, cor, theta)
        r1 = math.hypot(rp[0] - cor[0], rp[1] - cor[1])
        assert r1 == pytest.approx(r0, rel=1e-12)


def test_rotate_about_90_swaps_axes():
    # +x relative to CoR rotates to +y at theta=+90 deg.
    p = (10.0, 0.0)
    cor = (0.0, 0.0)
    out = rotate_about(p, cor, dtheta_deg=90.0)
    assert out == pytest.approx((0.0, 10.0), abs=1e-12)


def test_rotate_about_cor_fixes_cor():
    cor = (5.5, -3.25)
    out = rotate_about(cor, cor, dtheta_deg=42.0)
    assert out == pytest.approx(cor)
