"""On-sky and detector-plane geometry for the HSAT alignment workflow.

All functions are pure: numpy/math only, no Chimera or photutils imports.
Angular inputs/outputs are in degrees unless the name says ``_rad``.
Sky coordinates use the standard astronomy convention: RA and Dec in degrees,
position angle measured east from north.
"""

import math

from chimera.util.coord import CoordUtil


def position_angle_deg(
    ra_a_deg: float,
    dec_a_deg: float,
    ra_b_deg: float,
    dec_b_deg: float,
) -> float:
    """Position angle of B as seen from A (degrees east of north, in [-180, 180]).

    PA = atan2( sin(ΔRA)·cos(Dec_B),
                cos(Dec_A)·sin(Dec_B) − sin(Dec_A)·cos(Dec_B)·cos(ΔRA) )
    with ΔRA = RA_B − RA_A.
    """
    ra_a = math.radians(ra_a_deg)
    dec_a = math.radians(dec_a_deg)
    ra_b = math.radians(ra_b_deg)
    dec_b = math.radians(dec_b_deg)

    d_ra = ra_b - ra_a
    y = math.sin(d_ra) * math.cos(dec_b)
    x = math.cos(dec_a) * math.sin(dec_b) - math.sin(dec_a) * math.cos(
        dec_b
    ) * math.cos(d_ra)
    return math.degrees(math.atan2(y, x))


def angular_separation_arcsec(
    ra_a_deg: float,
    dec_a_deg: float,
    ra_b_deg: float,
    dec_b_deg: float,
) -> float:
    """Great-circle separation in arcseconds (haversine via chimera CoordUtil)."""
    vec1 = (math.radians(ra_a_deg), math.radians(dec_a_deg))
    vec2 = (math.radians(ra_b_deg), math.radians(dec_b_deg))
    return math.degrees(CoordUtil.gcdist(vec1, vec2)) * 3600.0


def rotate_about(
    p: tuple[float, float],
    cor: tuple[float, float],
    dtheta_deg: float,
) -> tuple[float, float]:
    """Rotate point ``p`` about ``cor`` by ``dtheta_deg`` (counter-clockwise in
    the detector frame, i.e. +x to +y at dtheta=+90°).
    """
    px, py = p
    cx, cy = cor
    dx = px - cx
    dy = py - cy
    c = math.cos(math.radians(dtheta_deg))
    s = math.sin(math.radians(dtheta_deg))
    return (cx + c * dx - s * dy, cy + s * dx + c * dy)
