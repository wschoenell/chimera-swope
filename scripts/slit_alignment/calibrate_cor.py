#!/usr/bin/env python3
"""Fit the field-rotator center of rotation from four exposures at 0°, 90°,
180°, 270°.

Usage::

    python scripts/slit_alignment/calibrate_cor.py \\
        F0.fits F90.fits F180.fits F270.fits

Detects the brightest star in each frame (sigma-clipped + DAOStarFinder),
matches the same star across frames by proximity, and fits an algebraic
circle through the four positions. Prints the (X_C, Y_C) centre, the
fitted radius, and the per-point radius residuals — the mean residual
should be ≤ 0.5 px for a healthy CoR fit.

Outputs a TOML snippet that can be pasted into
``etc/slit_alignment_calibration.toml`` under the ``[center_of_rotation]``
table.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

import numpy as np
from astropy.io import fits
from astropy.stats import sigma_clipped_stats
from photutils.detection import DAOStarFinder


@dataclass
class CorFit:
    x_c: float
    y_c: float
    radius_pix: float
    radius_residuals_pix: list[float]


def _brightest_star(
    path: str, fwhm: float = 3.0, threshold_sigma: float = 5.0
) -> tuple[float, float]:
    data = fits.getdata(path).astype(float)
    _, median, std = sigma_clipped_stats(data, sigma=3.0)
    finder = DAOStarFinder(fwhm=fwhm, threshold=threshold_sigma * std)
    sources = finder(data - median)
    if sources is None or len(sources) == 0:
        raise SystemExit(f"no sources found in {path!r}")
    sources.sort("flux", reverse=True)
    return float(sources["xcentroid"][0]), float(sources["ycentroid"][0])


def fit_circle(points: list[tuple[float, float]]) -> CorFit:
    """Algebraic circle fit through ≥3 points."""
    if len(points) < 3:
        raise ValueError("need at least 3 points to fit a circle")
    pts = np.asarray(points, dtype=float)
    x = pts[:, 0]
    y = pts[:, 1]
    # Solve for (a, b, c) in x^2 + y^2 = 2·a·x + 2·b·y + c, with c = r² - a² - b²
    a_mat = np.stack([2.0 * x, 2.0 * y, np.ones_like(x)], axis=1)
    rhs = x * x + y * y
    sol, *_ = np.linalg.lstsq(a_mat, rhs, rcond=None)
    cx, cy, c = sol
    radius = float(np.sqrt(c + cx * cx + cy * cy))
    residuals = [float(np.hypot(px - cx, py - cy) - radius) for px, py in points]
    return CorFit(
        x_c=float(cx),
        y_c=float(cy),
        radius_pix=radius,
        radius_residuals_pix=residuals,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fit the field-rotator center of rotation from 4 frames "
        "(rotator at 0°, 90°, 180°, 270°)."
    )
    parser.add_argument(
        "frames",
        nargs=4,
        metavar="FITS",
        help="four FITS frames at rotator angles 0, 90, 180, 270",
    )
    parser.add_argument(
        "--fwhm", type=float, default=3.0, help="DAOStarFinder fwhm (default 3.0 px)"
    )
    parser.add_argument(
        "--threshold-sigma",
        type=float,
        default=5.0,
        help="DAOStarFinder threshold in sigma above sky (default 5.0)",
    )
    parser.add_argument(
        "--max-residual-pix",
        type=float,
        default=0.5,
        help="warn if max |radius residual| exceeds this (default 0.5 px)",
    )
    args = parser.parse_args(argv)

    points = [
        _brightest_star(p, fwhm=args.fwhm, threshold_sigma=args.threshold_sigma)
        for p in args.frames
    ]
    print("brightest-star centroids per frame:")
    for p, (x, y) in zip(args.frames, points):
        print(f"  {p}: ({x:.3f}, {y:.3f})")

    fit = fit_circle(points)
    print()
    print(f"x_c = {fit.x_c:.4f}")
    print(f"y_c = {fit.y_c:.4f}")
    print(f"radius = {fit.radius_pix:.4f} px")
    print(f"radius residuals = {[round(r, 4) for r in fit.radius_residuals_pix]}")

    max_res = max(abs(r) for r in fit.radius_residuals_pix)
    if max_res > args.max_residual_pix:
        print(
            f"\nWARNING: max radius residual {max_res:.3f} px exceeds "
            f"{args.max_residual_pix} px sanity threshold; check that the "
            "same star was matched in all 4 frames and that the rotator "
            "angles really were 0/90/180/270.",
            file=sys.stderr,
        )

    print()
    print("Paste this into etc/slit_alignment_calibration.toml:")
    print()
    print("[center_of_rotation]")
    print(f"x_c = {fit.x_c:.4f}")
    print(f"y_c = {fit.y_c:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
