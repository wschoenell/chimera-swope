from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, ContextManager, Protocol

from henrietta.ln2fill.config import FillConfig
from henrietta.ln2fill.dli import DLIOutlet, DryRunOutlet, OutletControl
from henrietta.ln2fill.fill_log import FillLog, FillRecord
from henrietta.ln2fill.galil_sensor import GalilOverflowSensor, Sensor
from henrietta.ln2fill.telegram import TelegramNotifier

log = logging.getLogger(__name__)


class FillState(str, Enum):
    IDLE = "idle"
    STARTING = "starting"
    FILLING = "filling"
    STOPPING = "stopping"


class FillEvent(str, Enum):
    STARTED = "started"
    STOPPED = "stopped"
    SENSOR_READ = "sensor_read"


@dataclass
class FillStatus:
    state: FillState
    operator: str | None
    started_at: float | None
    elapsed_s: float
    last_sensor_volts: float | None
    stop_reason: str | None


class _SensorFactory(Protocol):
    def __call__(self) -> ContextManager[Sensor]: ...


class _NotifierLike(Protocol):
    def send(self, text: str) -> bool: ...


class FillController:
    def __init__(
        self,
        cfg: FillConfig,
        *,
        outlet: OutletControl | None = None,
        sensor_factory: _SensorFactory | None = None,
        notifier: _NotifierLike | None = None,
        fill_log: FillLog | None = None,
    ) -> None:
        self._cfg = cfg
        self._outlet = outlet if outlet is not None else self._default_outlet()
        self._sensor_factory = (
            sensor_factory
            if sensor_factory is not None
            else (lambda: GalilOverflowSensor(cfg.galil))
        )
        self._notifier = (
            notifier if notifier is not None else TelegramNotifier(cfg.telegram)
        )
        self._log = fill_log if fill_log is not None else FillLog(cfg.log.path)

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._state = FillState.IDLE
        self._operator: str | None = None
        self._started_at: float | None = None
        self._last_sensor_volts: float | None = None
        self._stop_reason: str | None = None

        self._listeners: list[Callable[[FillEvent], None]] = []

    def _default_outlet(self) -> OutletControl:
        if self._cfg.fill.dry_run:
            return DryRunOutlet()
        return DLIOutlet(self._cfg.dli)

    # --- public API --------------------------------------------------------

    def start(self, operator: str) -> None:
        operator = (operator or "").strip()
        if not operator:
            raise ValueError("operator name is required")

        with self._lock:
            if self._state != FillState.IDLE:
                raise RuntimeError(f"cannot start: state is {self._state.value}")
            self._state = FillState.STARTING
            self._operator = operator
            self._started_at = time.time()
            self._stop_reason = None
            self._last_sensor_volts = None
            self._stop_event.clear()

        self._thread = threading.Thread(target=self._run, name="ln2fill", daemon=True)
        self._thread.start()

    def stop(self, reason: str = "manual") -> None:
        with self._lock:
            if self._state in (FillState.IDLE, FillState.STOPPING):
                return
            if self._stop_reason is None:
                self._stop_reason = reason
        self._stop_event.set()

    def status(self) -> FillStatus:
        with self._lock:
            elapsed = (
                time.time() - self._started_at if self._started_at is not None else 0.0
            )
            return FillStatus(
                state=self._state,
                operator=self._operator,
                started_at=self._started_at,
                elapsed_s=elapsed,
                last_sensor_volts=self._last_sensor_volts,
                stop_reason=self._stop_reason,
            )

    def last_fill(self) -> FillRecord | None:
        return self._log.latest()

    def on_event(self, cb: Callable[[FillEvent], None]) -> None:
        self._listeners.append(cb)

    # --- internals ---------------------------------------------------------

    def _emit(self, event: FillEvent) -> None:
        for cb in list(self._listeners):
            try:
                cb(event)
            except Exception:
                log.exception("listener error for %s", event)

    def _run(self) -> None:
        started_at = self._started_at or time.time()
        operator = self._operator or "unknown"
        start_iso = _iso(started_at)

        self._notifier.send(f"LN2 fill started by {operator}")
        self._emit(FillEvent.STARTED)

        try:
            self._outlet.on()
            with self._lock:
                self._state = FillState.FILLING

            with self._sensor_factory() as sensor:
                self._fill_loop(sensor, started_at)
        except Exception as e:
            log.exception("fill aborted")
            with self._lock:
                if self._stop_reason is None:
                    self._stop_reason = f"error:{type(e).__name__}"
        finally:
            with self._lock:
                self._state = FillState.STOPPING
                reason = self._stop_reason or "unknown"
            try:
                self._outlet.off()
            except Exception:
                log.exception("failed to close outlet")

            ended_at = time.time()
            duration = ended_at - started_at

            record = FillRecord(
                started_at=start_iso,
                ended_at=_iso(ended_at),
                duration_s=round(duration, 1),
                operator=operator,
                stop_reason=reason,
            )
            try:
                self._log.append(record)
            except Exception:
                log.exception("failed to append fill log")

            self._notifier.send(
                f"LN2 fill stopped ({reason}) by {operator} after {_mmss(duration)}"
            )

            with self._lock:
                self._state = FillState.IDLE
                self._operator = None
                self._started_at = None

            self._emit(FillEvent.STOPPED)

    def _fill_loop(self, sensor: Sensor, started_at: float) -> None:
        poll = self._cfg.galil.poll_interval_seconds
        threshold = self._cfg.galil.overflow_threshold_volts
        max_duration = self._cfg.fill.max_duration_seconds

        while not self._stop_event.is_set():
            try:
                volts = sensor.read_volts()
            except Exception:
                log.exception("sensor read failed; stopping for safety")
                with self._lock:
                    if self._stop_reason is None:
                        self._stop_reason = "error:sensor_read"
                return

            with self._lock:
                self._last_sensor_volts = volts
            self._emit(FillEvent.SENSOR_READ)

            if volts < threshold:
                with self._lock:
                    if self._stop_reason is None:
                        self._stop_reason = "sensor_trip"
                return

            if time.time() - started_at >= max_duration:
                with self._lock:
                    if self._stop_reason is None:
                        self._stop_reason = "timer"
                return

            self._stop_event.wait(poll)


def _iso(ts: float) -> str:
    return (
        datetime.fromtimestamp(ts, tz=timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _mmss(seconds: float) -> str:
    s = int(round(seconds))
    m, s = divmod(s, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m:d}m {s:02d}s"
