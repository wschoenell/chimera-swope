from __future__ import annotations

from typing import Protocol

from henrietta.ln2fill.config import GalilConfig


class Sensor(Protocol):
    def read_volts(self) -> float: ...


class GalilOverflowSensor:
    """Reads an analog input on the Galil. Socket is open only inside the context."""

    def __init__(self, cfg: GalilConfig) -> None:
        self._cfg = cfg
        self._galil = None

    def __enter__(self) -> "GalilOverflowSensor":
        from galil.galil import Galil

        self._galil = Galil(
            ip_address=self._cfg.host, port=self._cfg.port, auto_connect=False
        )
        self._galil.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        # Close the socket directly; Galil.close() would issue motor_off on
        # axis A, which is unrelated to reading an analog input.
        try:
            if self._galil is not None and self._galil._socket is not None:
                self._galil._socket.close()
                self._galil._socket = None
                self._galil.connected = False
        finally:
            self._galil = None

    def read_volts(self) -> float:
        if self._galil is None:
            raise RuntimeError("GalilOverflowSensor used outside of context")
        return self._galil.get_analog(self._cfg.analog_input)
