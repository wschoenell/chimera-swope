"""Detector-pixel → telescope-offset conversion (HSAT §detector→telescope offset).

Translates a detector-frame translation (Δx, Δy) in pixels at a given on-sky
position angle φ into the (ΔHA, ΔDec) arcseconds the TCS expects via
``SwopeTelescope.set_offset(ha, dec)``.

The four ±1 sign constants live in the calibration's ``[sign_conventions]``
block; the on-sky bring-up procedure flips them until residuals shrink
monotonically (see scripts/slit_alignment/CALIBRATION.md).
"""

import math
from dataclasses import dataclass

from chimera_swope.util.slit_alignment.calibration import SignConventions


@dataclass(frozen=True)
class TelescopeOffset:
    dha_arcsec: float
    ddec_arcsec: float


def detector_to_telescope_offset(
    dx_pix: float,
    dy_pix: float,
    phi_deg: float,
    dec_deg: float,
    signs: SignConventions,
    plate_scale_arcsec_per_pix: float,
) -> TelescopeOffset:
    """Convert a detector translation to a (ΔHA, ΔDec) arcsecond offset.

    ``phi_deg`` is the on-sky position angle (degrees east of north) of the
    detector +y axis. At φ=0 with default sign constants, +Δx maps to +east
    and +Δy maps to +north.
    """
    phi_rad = math.radians(phi_deg)
    p = plate_scale_arcsec_per_pix
    se = signs.dx_east_sign
    sn = signs.dy_north_sign

    de_arcsec = p * (se * dx_pix * math.cos(phi_rad) - sn * dy_pix * math.sin(phi_rad))
    dn_arcsec = p * (se * dx_pix * math.sin(phi_rad) + sn * dy_pix * math.cos(phi_rad))

    dra_arcsec = de_arcsec / math.cos(math.radians(dec_deg))
    dha_arcsec = signs.ra_to_ha_sign * dra_arcsec
    ddec_arcsec = dn_arcsec

    return TelescopeOffset(dha_arcsec=dha_arcsec, ddec_arcsec=ddec_arcsec)
