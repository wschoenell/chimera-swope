from __future__ import annotations

import socket
from typing import Protocol

from henrietta.ln2fill.config import GalilConfig


class Sensor(Protocol):
    def read_volts(self) -> float: ...


class GalilOverflowSensor:
    """Reads an analog input on the Galil. Socket is open only inside the context.

    Uses a minimal direct socket rather than the full `galil` library so this
    subpackage has no hard dependency on motion-control code — we only need
    one read-analog command.
    """

    _RECV_BUF = 1024

    def __init__(self, cfg: GalilConfig) -> None:
        self._cfg = cfg
        self._socket: socket.socket | None = None

    def __enter__(self) -> "GalilOverflowSensor":
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5.0)
        s.connect((self._cfg.host, self._cfg.port))
        self._socket = s
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._socket is not None:
                self._socket.close()
        finally:
            self._socket = None

    def read_volts(self) -> float:
        if self._socket is None:
            raise RuntimeError("GalilOverflowSensor used outside of context")
        cmd = f"MG @AN[{self._cfg.analog_input}]\r".encode()
        self._socket.sendall(cmd)
        data = (
            self._socket.recv(self._RECV_BUF).decode("ascii", errors="replace").strip()
        )
        # Galil replies like "  1.2345\r\n:" or "?" on error.
        if data.startswith("?"):
            raise RuntimeError(f"Galil error reading analog input: {data!r}")
        token = data.split("\r")[0].strip().rstrip(":").strip()
        return float(token)
