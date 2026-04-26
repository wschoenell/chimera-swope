from __future__ import annotations

from typing import Protocol

import requests
from requests.auth import HTTPDigestAuth

from henrietta.ln2fill.config import DLIConfig


class OutletControl(Protocol):
    def on(self) -> None: ...
    def off(self) -> None: ...
    def is_on(self) -> bool: ...


class DLIOutlet:
    """Controls a single outlet on a DLI Web Power Switch via its REST API.

    Bypasses the ``dlipower`` library, which screen-scrapes HTML and crashes
    on transient network timeouts. The REST API (available on Pro and
    recent firmware) is simpler and fails cleanly.
    """

    _TIMEOUT = 5.0

    def __init__(self, cfg: DLIConfig) -> None:
        self._cfg = cfg
        self._auth = HTTPDigestAuth(cfg.username, cfg.password)
        # REST API uses 0-based outlet indices; config is 1-based.
        self._index = cfg.outlet - 1
        self._base = f"http://{cfg.host}/restapi/relay/outlets/{self._index}/state/"

    def _put_state(self, value: bool) -> None:
        r = requests.put(
            self._base,
            data={"value": "true" if value else "false"},
            headers={"X-CSRF": "x", "Accept": "application/json"},
            auth=self._auth,
            timeout=self._TIMEOUT,
        )
        r.raise_for_status()

    def on(self) -> None:
        self._put_state(True)

    def off(self) -> None:
        self._put_state(False)

    def is_on(self) -> bool:
        r = requests.get(
            self._base,
            headers={"X-CSRF": "x", "Accept": "application/json"},
            auth=self._auth,
            timeout=self._TIMEOUT,
        )
        r.raise_for_status()
        return bool(r.json())


class DryRunOutlet:
    def __init__(self) -> None:
        self._on = False

    def on(self) -> None:
        self._on = True

    def off(self) -> None:
        self._on = False

    def is_on(self) -> bool:
        return self._on
