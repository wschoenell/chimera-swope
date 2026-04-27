"""Unit test for the algebraic circle fit in scripts/slit_alignment/calibrate_cor.py."""

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "slit_alignment"))

from calibrate_cor import CorFit, fit_circle  # noqa: E402


def _on_circle(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def test_fit_circle_recovers_known_center_and_radius():
    cx, cy, r = 1024.7, 1018.3, 50.0
    points = [_on_circle(cx, cy, r, deg) for deg in (0, 90, 180, 270)]
    fit = fit_circle(points)
    assert isinstance(fit, CorFit)
    assert fit.x_c == pytest.approx(cx, abs=1e-9)
    assert fit.y_c == pytest.approx(cy, abs=1e-9)
    assert fit.radius_pix == pytest.approx(r, abs=1e-9)
    assert max(abs(res) for res in fit.radius_residuals_pix) < 1e-9


def test_fit_circle_residuals_flag_outlier():
    cx, cy, r = 100.0, 200.0, 30.0
    points = [_on_circle(cx, cy, r, deg) for deg in (0, 90, 180, 270)]
    points[1] = (points[1][0] + 30.0, points[1][1])
    fit = fit_circle(points)
    assert max(abs(res) for res in fit.radius_residuals_pix) > 0.5


def test_fit_circle_requires_three_points():
    with pytest.raises(ValueError, match="at least 3"):
        fit_circle([(0.0, 0.0), (1.0, 0.0)])


def test_fit_circle_works_with_three_points():
    cx, cy, r = 50.0, 75.0, 12.0
    points = [_on_circle(cx, cy, r, deg) for deg in (0, 90, 180)]
    fit = fit_circle(points)
    assert fit.x_c == pytest.approx(cx, abs=1e-6)
    assert fit.y_c == pytest.approx(cy, abs=1e-6)
    assert fit.radius_pix == pytest.approx(r, abs=1e-6)
