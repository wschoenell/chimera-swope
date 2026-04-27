"""Pure-function tests for the region-command formatter on Ds9AutoDisplay.

The connection-dependent methods (``get_two_seeds``, ``draw_regions``,
``clear_overlays``) are exercised by the hardware test suite when DS9 is
running with SAMP enabled.
"""

import pytest

from chimera_swope.controllers.ds9autodisplay import Ds9AutoDisplay


def test_point_region_default_color():
    cmd = Ds9AutoDisplay._region_command({"shape": "point", "x": 1024, "y": 1018})
    assert cmd == "region command {point 1024 1018 # color=green}"


def test_point_region_explicit_color():
    cmd = Ds9AutoDisplay._region_command(
        {"shape": "point", "x": 1024, "y": 1018, "color": "red"}
    )
    assert cmd == "region command {point 1024 1018 # color=red}"


def test_line_region_for_slit_trace():
    cmd = Ds9AutoDisplay._region_command(
        {"shape": "line", "x1": 0, "y1": 1024, "x2": 2048, "y2": 1026, "color": "cyan"}
    )
    assert cmd == "region command {line 0 1024 2048 1026 # color=cyan}"


def test_circle_region_with_explicit_radius():
    cmd = Ds9AutoDisplay._region_command(
        {"shape": "circle", "x": 100, "y": 200, "radius": 12, "color": "yellow"}
    )
    assert cmd == "region command {circle 100 200 12 # color=yellow}"


def test_circle_region_default_radius():
    cmd = Ds9AutoDisplay._region_command({"shape": "circle", "x": 100, "y": 200})
    assert cmd == "region command {circle 100 200 5 # color=green}"


def test_unsupported_shape_raises():
    with pytest.raises(ValueError, match="unsupported region shape"):
        Ds9AutoDisplay._region_command({"shape": "rectangle", "x": 0, "y": 0})
