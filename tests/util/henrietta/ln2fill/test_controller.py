from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from chimera_swope.util.henrietta.ln2fill.config import (
    DLIConfig,
    FillConfig,
    FillParams,
    GalilConfig,
    LogConfig,
    TelegramConfig,
)
from chimera_swope.util.henrietta.ln2fill.controller import (
    FillController,
    FillEvent,
    FillState,
)
from chimera_swope.util.henrietta.ln2fill.fill_log import FillLog


def _make_cfg(tmp_path: Path, *, poll=0.01, max_duration=60) -> FillConfig:
    return FillConfig(
        dli=DLIConfig(host="h", username="u", password="p", outlet=6),
        galil=GalilConfig(
            host="h",
            port=23,
            analog_input=1,
            overflow_threshold_volts=2.5,
            poll_interval_seconds=poll,
        ),
        fill=FillParams(max_duration_seconds=max_duration, dry_run=True),
        telegram=TelegramConfig(bot_token="", chat_id="", enabled=False),
        log=LogConfig(path=tmp_path / "history.json"),
    )


class FakeOutlet:
    def __init__(self) -> None:
        self.events: list[str] = []
        self._on = False

    def on(self) -> None:
        self.events.append("on")
        self._on = True

    def off(self) -> None:
        self.events.append("off")
        self._on = False

    def is_on(self) -> bool:
        return self._on


class FakeSensor:
    def __init__(self, volts_sequence: list[float]) -> None:
        self._seq = list(volts_sequence)
        self._i = 0
        self.opened = 0
        self.closed = 0

    def read_volts(self) -> float:
        if self._i >= len(self._seq):
            return self._seq[-1]
        v = self._seq[self._i]
        self._i += 1
        return v


class FakeSensorFactory:
    def __init__(self, sensor: FakeSensor) -> None:
        self._sensor = sensor

    def __call__(self):
        @contextmanager
        def _cm():
            self._sensor.opened += 1
            try:
                yield self._sensor
            finally:
                self._sensor.closed += 1

        return _cm()


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def send(self, text: str) -> bool:
        self.messages.append(text)
        return True


def _wait_for_state(ctrl: FillController, state: FillState, timeout=2.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if ctrl.status().state == state:
            return
        time.sleep(0.01)
    raise AssertionError(f"did not reach {state}, currently {ctrl.status().state}")


def _wait_for_idle(ctrl: FillController, timeout=2.0) -> None:
    _wait_for_state(ctrl, FillState.IDLE, timeout)


def test_sensor_trip_stops_fill(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    outlet = FakeOutlet()
    sensor = FakeSensor([5.0, 5.0, 0.1])
    notifier = FakeNotifier()

    ctrl = FillController(
        cfg,
        outlet=outlet,
        sensor_factory=FakeSensorFactory(sensor),
        notifier=notifier,
        fill_log=FillLog(cfg.log.path),
    )
    ctrl.start("alice")
    _wait_for_idle(ctrl)

    assert outlet.events == ["on", "off"]
    assert sensor.opened == 1
    assert sensor.closed == 1
    rec = ctrl.last_fill()
    assert rec is not None
    assert rec.stop_reason == "sensor_trip"
    assert rec.operator == "alice"
    assert any("started" in m for m in notifier.messages)
    assert any("stopped" in m and "sensor_trip" in m for m in notifier.messages)


def test_timer_stops_fill(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path, poll=0.01, max_duration=0)
    outlet = FakeOutlet()
    sensor = FakeSensor([5.0, 5.0, 5.0, 5.0])

    ctrl = FillController(
        cfg,
        outlet=outlet,
        sensor_factory=FakeSensorFactory(sensor),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    ctrl.start("bob")
    _wait_for_idle(ctrl)

    rec = ctrl.last_fill()
    assert rec is not None
    assert rec.stop_reason == "timer"


def test_manual_stop(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path, poll=0.05, max_duration=60)
    outlet = FakeOutlet()
    sensor = FakeSensor([5.0] * 100)

    ctrl = FillController(
        cfg,
        outlet=outlet,
        sensor_factory=FakeSensorFactory(sensor),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    ctrl.start("carol")
    _wait_for_state(ctrl, FillState.FILLING)
    time.sleep(0.05)
    ctrl.stop()
    _wait_for_idle(ctrl)

    rec = ctrl.last_fill()
    assert rec is not None
    assert rec.stop_reason == "manual"
    assert outlet.events[-1] == "off"


def test_sensor_error_closes_valve(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)

    class BoomSensor:
        opened = 0
        closed = 0

        def read_volts(self) -> float:
            raise RuntimeError("galil gone")

    boom = BoomSensor()

    @contextmanager
    def factory():
        type(boom).opened += 1
        try:
            yield boom
        finally:
            type(boom).closed += 1

    outlet = FakeOutlet()
    ctrl = FillController(
        cfg,
        outlet=outlet,
        sensor_factory=lambda: factory(),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    ctrl.start("dave")
    _wait_for_idle(ctrl)

    assert outlet.events == ["on", "off"]
    assert BoomSensor.opened == 1
    assert BoomSensor.closed == 1
    rec = ctrl.last_fill()
    assert rec is not None
    assert rec.stop_reason.startswith("error:")


def test_double_start_rejected(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path, poll=0.05, max_duration=60)
    outlet = FakeOutlet()
    sensor = FakeSensor([5.0] * 100)

    ctrl = FillController(
        cfg,
        outlet=outlet,
        sensor_factory=FakeSensorFactory(sensor),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    ctrl.start("eve")
    _wait_for_state(ctrl, FillState.FILLING)
    with pytest.raises(RuntimeError):
        ctrl.start("mallory")
    ctrl.stop()
    _wait_for_idle(ctrl)


def test_operator_required(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    ctrl = FillController(
        cfg,
        outlet=FakeOutlet(),
        sensor_factory=FakeSensorFactory(FakeSensor([5.0])),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    with pytest.raises(ValueError):
        ctrl.start("")
    with pytest.raises(ValueError):
        ctrl.start("   ")


def test_events_fire(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    sensor = FakeSensor([5.0, 0.1])

    ctrl = FillController(
        cfg,
        outlet=FakeOutlet(),
        sensor_factory=FakeSensorFactory(sensor),
        notifier=FakeNotifier(),
        fill_log=FillLog(cfg.log.path),
    )
    events: list[FillEvent] = []
    ctrl.on_event(events.append)
    ctrl.start("frank")
    _wait_for_idle(ctrl)

    assert FillEvent.STARTED in events
    assert FillEvent.STOPPED in events
    assert FillEvent.SENSOR_READ in events
