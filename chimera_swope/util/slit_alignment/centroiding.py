"""Star centroiding with saturation masking and a binary OK/UNRELIABLE QA flag.

The orchestrator refuses to advance whenever ``qa == UNRELIABLE``. The
saturation mask is built from the FITS SATURATE header keyword if available,
falling back to ``calibration.detector.saturate_default``.
"""

from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from astropy.modeling import fitting, models


class CentroidQA(IntEnum):
    OK = 0
    UNRELIABLE = 1


@dataclass(frozen=True)
class CentroidResult:
    x: float
    y: float
    sigma: float
    qa: CentroidQA
    n_saturated: int


def centroid_star(
    image: np.ndarray,
    seed_xy: tuple[float, float],
    *,
    saturate: float,
    stamp_box_pix: int = 21,
    saturation_fraction: float = 0.95,
    linear_sigma_max_pix: float = 4.0,
    inner_box_pix: int = 9,
    inner_sat_fraction_threshold: float = 0.25,
) -> CentroidResult:
    """Centroid a star at ``seed_xy`` (image coords, 0-indexed (x, y)).

    Cuts a stamp of size ``stamp_box_pix`` around the seed, masks pixels
    above ``saturation_fraction · saturate``, fits a 2-D Gaussian, and
    returns the centroid in image coordinates plus a binary QA flag.
    """
    sx, sy = int(round(seed_xy[0])), int(round(seed_xy[1]))
    half = stamp_box_pix // 2
    y0 = max(0, sy - half)
    y1 = min(image.shape[0], sy + half + 1)
    x0 = max(0, sx - half)
    x1 = min(image.shape[1], sx + half + 1)
    stamp = image[y0:y1, x0:x1].astype(float)

    sat_mask = stamp >= (saturation_fraction * saturate)
    n_saturated = int(sat_mask.sum())

    yy, xx = np.mgrid[: stamp.shape[0], : stamp.shape[1]]
    weights = (~sat_mask).astype(float)

    bkg = float(np.median(stamp[~sat_mask])) if (~sat_mask).any() else 0.0
    amp_init = float(stamp[~sat_mask].max() - bkg) if (~sat_mask).any() else 1.0
    g_init = models.Gaussian2D(
        amplitude=max(amp_init, 1.0),
        x_mean=seed_xy[0] - x0,
        y_mean=seed_xy[1] - y0,
        x_stddev=2.0,
        y_stddev=2.0,
    )
    fitter = fitting.LevMarLSQFitter()
    try:
        g = fitter(g_init, xx, yy, stamp - bkg, weights=weights, maxiter=200)
    except Exception:
        return CentroidResult(
            x=float("nan"),
            y=float("nan"),
            sigma=float("nan"),
            qa=CentroidQA.UNRELIABLE,
            n_saturated=n_saturated,
        )

    cx_stamp = float(g.x_mean.value)
    cy_stamp = float(g.y_mean.value)
    sigma = float(max(abs(g.x_stddev.value), abs(g.y_stddev.value)))

    qa = CentroidQA.OK
    # Reject fits that didn't converge to a peak inside the stamp.
    if not (0 <= cx_stamp < stamp.shape[1] and 0 <= cy_stamp < stamp.shape[0]):
        qa = CentroidQA.UNRELIABLE
    elif not np.isfinite(sigma) or sigma > linear_sigma_max_pix:
        qa = CentroidQA.UNRELIABLE
    elif n_saturated > 0:
        # Reject if more than `inner_sat_fraction_threshold` of the inner box
        # is saturated.
        ihalf = inner_box_pix // 2
        cy_int = int(round(cy_stamp))
        cx_int = int(round(cx_stamp))
        iy0 = max(0, cy_int - ihalf)
        iy1 = min(stamp.shape[0], cy_int + ihalf + 1)
        ix0 = max(0, cx_int - ihalf)
        ix1 = min(stamp.shape[1], cx_int + ihalf + 1)
        inner = sat_mask[iy0:iy1, ix0:ix1]
        if inner.size > 0 and inner.sum() / inner.size > inner_sat_fraction_threshold:
            qa = CentroidQA.UNRELIABLE

    return CentroidResult(
        x=cx_stamp + x0,
        y=cy_stamp + y0,
        sigma=sigma,
        qa=qa,
        n_saturated=n_saturated,
    )
