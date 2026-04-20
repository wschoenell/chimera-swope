from __future__ import annotations

from typing import Protocol

from henrietta.ln2fill.config import DLIConfig


class OutletControl(Protocol):
    def on(self) -> None: ...
    def off(self) -> None: ...
    def is_on(self) -> bool: ...


class DLIOutlet:
    def __init__(self, cfg: DLIConfig) -> None:
        import dlipower

        self._cfg = cfg
        self._switch = dlipower.PowerSwitch(
            hostname=cfg.host,
            userid=cfg.username,
            password=cfg.password,
        )

    def on(self) -> None:
        self._switch.on(self._cfg.outlet)

    def off(self) -> None:
        self._switch.off(self._cfg.outlet)

    def is_on(self) -> bool:
        state = self._switch[self._cfg.outlet - 1].state
        return str(state).upper() == "ON"


class DryRunOutlet:
    def __init__(self) -> None:
        self._on = False

    def on(self) -> None:
        self._on = True

    def off(self) -> None:
        self._on = False

    def is_on(self) -> bool:
        return self._on
