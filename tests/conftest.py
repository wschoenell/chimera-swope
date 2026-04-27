"""Skip ``pytest.mark.hardware`` tests by default; opt in with --hardware.

Matches the project convention documented in pyproject.toml: tests that
need real instrument hardware on the LAN are categorised under the
``hardware`` marker and not run unless the operator passes ``--hardware``.
"""

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--hardware",
        action="store_true",
        default=False,
        help="run tests marked as 'hardware' (require real instruments on the LAN)",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--hardware"):
        return
    skip = pytest.mark.skip(reason="needs --hardware")
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)
