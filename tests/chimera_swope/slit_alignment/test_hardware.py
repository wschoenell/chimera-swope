"""Hardware-marked smoke test for the slit-alignment wiring.

Runs only when the chimera bus is up and instrument proxies are reachable
on the LAN. Verifies that:
  - the standard set of proxies the orchestrator depends on are pingable;
  - the Ds9AutoDisplay proxy exposes the new methods added in step 6
    (``get_two_seeds``, ``draw_regions``, ``clear_overlays``);
  - the slit-wheel proxy exposes the slit names the calibration TOML
    declares.

Skipped by default. Run with ``pytest --hardware tests/chimera_swope/slit_alignment/test_hardware.py``.
"""

from pathlib import Path

import pytest
from chimera.core.bus import Bus
from chimera.core.proxy import Proxy

from chimera_swope.util.slit_alignment import load_calibration

pytestmark = pytest.mark.hardware

EXAMPLE_TOML = (
    Path(__file__).resolve().parents[3]
    / "etc"
    / "slit_alignment_calibration.example.toml"
)

PROXY_PATHS = {
    "telescope": "127.0.0.1:6379/SwopeTelescope/0",
    "rotator": "127.0.0.1:6379/SwopeRotator/0",
    "camera": "127.0.0.1:6379/HenriettaCamera/0",
    "slit_wheel": "127.0.0.1:6379/HenriettaSlitWheel/slit_wheel",
    "ds9": "127.0.0.1:6379/Ds9AutoDisplay/display",
}


@pytest.fixture(scope="module")
def bus():
    return Bus("tcp://127.0.0.1:0")


@pytest.fixture
def proxies(bus):
    out = {}
    for name, path in PROXY_PATHS.items():
        try:
            p = Proxy(path, bus)
            p.ping()
            out[name] = p
        except Exception as exc:
            pytest.skip(f"{name} proxy at {path} unreachable: {exc}")
    return out


def test_calibration_example_loads_against_live_slit_wheel(proxies):
    cal = load_calibration(EXAMPLE_TOML)
    live_slits = set(proxies["slit_wheel"].get_filters())
    cal_slits = set(cal.slits.keys())
    # Every slit the calibration mentions must exist on the wheel; extras on
    # the wheel are fine (the calibration covers a subset).
    missing = cal_slits - live_slits
    assert not missing, f"calibration references slits the wheel lacks: {missing}"


def test_ds9autodisplay_exposes_new_methods(proxies):
    ds9 = proxies["ds9"]
    # Each method must be callable through the proxy. We don't actually click
    # in DS9 here; we just verify the names are bound.
    assert hasattr(ds9, "get_two_seeds")
    assert hasattr(ds9, "draw_regions")
    assert hasattr(ds9, "clear_overlays")


def test_telescope_returns_ra_dec(proxies):
    ra_h, dec_d = proxies["telescope"].get_position_ra_dec()
    assert 0.0 <= ra_h < 24.0
    assert -90.0 <= dec_d <= 90.0


def test_rotator_returns_position(proxies):
    pos = proxies["rotator"].get_position()
    assert isinstance(pos, int | float)


def test_camera_responds_to_ping(proxies):
    # ping was done in the fixture; here we just confirm the proxy was kept.
    assert proxies["camera"] is not None
