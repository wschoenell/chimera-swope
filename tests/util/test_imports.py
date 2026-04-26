"""Smoke tests for the post-merge subpackage layout.

Catches regressions of `chimera_swope.util.{galil,henrietta,swope}` import
paths if anyone moves the subtrees again.
"""


def test_galil_importable():
    from chimera_swope.util.galil.galil import Galil  # noqa: F401


def test_henrietta_importable():
    from chimera_swope.util.henrietta.henrietta import Henrietta  # noqa: F401


def test_henrietta_swope_ccd_importable():
    from chimera_swope.util.henrietta.swope_ccd import SwopeCCD  # noqa: F401


def test_henrietta_ln2fill_importable():
    from chimera_swope.util.henrietta.ln2fill import (  # noqa: F401
        FillConfig,
        FillController,
        FillEvent,
        FillState,
        load_config,
    )


def test_swope_tcs_importable():
    from chimera_swope.util.swope.tcs.swope_tcs import (  # noqa: F401
        SwopeDomeShutter,
        SwopeFocuser,
        SwopeScreenPos,
        SwopeSlewCoarse,
        SwopeTCS,
    )


def test_swope_temps_importable():
    from chimera_swope.util.swope.data.swope_temps import SwopeTemps  # noqa: F401
