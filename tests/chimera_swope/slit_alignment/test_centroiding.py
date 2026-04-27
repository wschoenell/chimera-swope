import numpy as np
import pytest

from chimera_swope.util.slit_alignment.centroiding import (
    CentroidQA,
    CentroidResult,
    centroid_star,
)

SATURATE = 60000.0
RNG = np.random.default_rng(42)


def _gaussian_image(
    shape: tuple[int, int],
    cx: float,
    cy: float,
    *,
    amplitude: float = 30000.0,
    sigma: float = 1.5,
    bkg: float = 50.0,
    noise_sigma: float = 5.0,
    seed: int = 0,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[: shape[0], : shape[1]]
    g = amplitude * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * sigma**2))
    return g + bkg + rng.normal(0.0, noise_sigma, size=shape)


def test_clean_2d_gaussian_returns_ok():
    img = _gaussian_image((61, 61), cx=30.4, cy=29.6, amplitude=20000.0, sigma=1.7)
    res = centroid_star(img, seed_xy=(30, 30), saturate=SATURATE)
    assert isinstance(res, CentroidResult)
    assert res.qa == CentroidQA.OK
    assert res.x == pytest.approx(30.4, abs=0.05)
    assert res.y == pytest.approx(29.6, abs=0.05)
    assert res.sigma == pytest.approx(1.7, rel=0.1)
    assert res.n_saturated == 0


def test_one_saturated_central_pixel_returns_ok():
    img = _gaussian_image((61, 61), cx=30.0, cy=30.0, amplitude=80000.0, sigma=1.5)
    img[30, 30] = SATURATE  # central pixel saturated
    res = centroid_star(img, seed_xy=(30, 30), saturate=SATURATE)
    assert res.qa == CentroidQA.OK
    assert res.n_saturated >= 1
    # Centroid still close to truth.
    assert res.x == pytest.approx(30.0, abs=0.2)
    assert res.y == pytest.approx(30.0, abs=0.2)


def test_heavily_saturated_returns_unreliable():
    img = _gaussian_image((61, 61), cx=30.0, cy=30.0, amplitude=20000.0, sigma=1.5)
    # Saturate the central 9x9 block completely.
    img[26:35, 26:35] = SATURATE
    res = centroid_star(img, seed_xy=(30, 30), saturate=SATURATE)
    assert res.qa == CentroidQA.UNRELIABLE
    assert res.n_saturated >= 81


def test_sigma_too_large_returns_unreliable():
    # Pure noise stamp with no real peak -> Gaussian fit will either fail to
    # converge to a tight peak or produce a huge sigma -> UNRELIABLE.
    rng = np.random.default_rng(7)
    img = rng.normal(100.0, 10.0, size=(61, 61))
    res = centroid_star(
        img,
        seed_xy=(30, 30),
        saturate=SATURATE,
        linear_sigma_max_pix=4.0,
    )
    assert res.qa == CentroidQA.UNRELIABLE


def test_seed_near_image_edge_clipped_stamp():
    # Seed close to the corner: stamp is clipped but centroiding still works.
    img = _gaussian_image((61, 61), cx=2.5, cy=3.5, amplitude=20000.0, sigma=1.5)
    res = centroid_star(img, seed_xy=(3, 4), saturate=SATURATE)
    assert res.qa == CentroidQA.OK
    assert res.x == pytest.approx(2.5, abs=0.2)
    assert res.y == pytest.approx(3.5, abs=0.2)


def test_qa_value_for_orchestrator_gating():
    # CentroidQA is an IntEnum so orchestrator gating can rely on equality
    # against either the enum or 0/1.
    img = _gaussian_image((61, 61), cx=30.0, cy=30.0, amplitude=20000.0, sigma=1.5)
    res = centroid_star(img, seed_xy=(30, 30), saturate=SATURATE)
    assert res.qa == 0
    assert res.qa == CentroidQA.OK


def test_centroid_result_is_immutable():
    img = _gaussian_image((61, 61), cx=30.0, cy=30.0, amplitude=20000.0, sigma=1.5)
    res = centroid_star(img, seed_xy=(30, 30), saturate=SATURATE)
    with pytest.raises((AttributeError, Exception)):
        res.x = 0.0  # type: ignore[misc]
