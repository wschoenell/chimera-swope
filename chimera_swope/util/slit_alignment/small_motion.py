"""Step-6 closed-form 2-star small-motion solver (HSAT Appendix A.2).

Given pre-correction detector positions of two stars (pa, pb), their target
positions on the slit centerline (ta, tb), and the field-rotator center of
rotation (CoR), find the unique rigid motion (Δx, Δy, Δθ) that maps both
pre-correction positions to their targets.

Linearized 3-DOF closed form. After solving, the rigid motion is re-applied
with the full sin/cos rotation and the residual is checked. If the residual
exceeds the requested tolerance, the linearization assumption was violated
(typically |Δθ| large combined with stars far from the CoR) and the function
raises ValueError. The orchestrator's sanity gate at SANITY_MAX_DTHETA_DEG
catches the same regime before commanding the telescope.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Correction:
    dx_pix: float
    dy_pix: float
    dtheta_deg: float
    residual_arcsec: float


def solve_correction(
    pa: tuple[float, float],
    pb: tuple[float, float],
    ta: tuple[float, float],
    tb: tuple[float, float],
    cor: tuple[float, float],
    plate_scale_arcsec_per_pix: float,
    tol_arcsec: float = 0.10,
) -> Correction:
    """Solve the 2-star small-motion correction.

    The rigid motion is `f(p) = R(Δθ)(p − cor) + cor + (Δx, Δy)`. Returns
    the (Δx_pix, Δy_pix, Δθ_deg, residual_arcsec) such that f(pa) ≈ ta and
    f(pb) ≈ tb. Raises ValueError if A and B are coincident or if the
    residual after the full-rotation re-check exceeds ``tol_arcsec``.
    """
    cx, cy = cor
    uax, uay = pa[0] - cx, pa[1] - cy
    ubx, uby = pb[0] - cx, pb[1] - cy

    dux = ubx - uax
    duy = uby - uay
    dtx = (tb[0] - cx) - (ta[0] - cx)
    dty = (tb[1] - cy) - (ta[1] - cy)

    denom = dux * dux + duy * duy
    if denom == 0.0:
        raise ValueError(
            "small-motion solver requires non-coincident A and B in detector frame"
        )
    dtheta_rad = (dux * dty - duy * dtx) / denom

    dx = (ta[0] - pa[0]) + dtheta_rad * uay
    dy = (ta[1] - pa[1]) - dtheta_rad * uax

    cos_t = math.cos(dtheta_rad)
    sin_t = math.sin(dtheta_rad)

    def _apply(p: tuple[float, float]) -> tuple[float, float]:
        ux, uy = p[0] - cx, p[1] - cy
        return (cx + cos_t * ux - sin_t * uy + dx, cy + sin_t * ux + cos_t * uy + dy)

    ra = _apply(pa)
    rb = _apply(pb)
    res_pix = max(
        math.hypot(ra[0] - ta[0], ra[1] - ta[1]),
        math.hypot(rb[0] - tb[0], rb[1] - tb[1]),
    )
    res_arcsec = res_pix * plate_scale_arcsec_per_pix

    if res_arcsec > tol_arcsec:
        raise ValueError(
            f"linearized solution residual {res_arcsec:.4f} arcsec exceeds "
            f"tolerance {tol_arcsec:.4f} arcsec; "
            f"Δθ ≈ {math.degrees(dtheta_rad):.3f}° likely violates the "
            "small-angle assumption. Investigate calibration."
        )

    return Correction(
        dx_pix=dx,
        dy_pix=dy,
        dtheta_deg=math.degrees(dtheta_rad),
        residual_arcsec=res_arcsec,
    )
