from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from henrietta.ln2fill import (
    FillConfig,
    FillController,
    FillEvent,
    FillState,
    load_config,
)
from henrietta.ln2fill.config import default_config_path
from nicegui import ui

log = logging.getLogger(__name__)


def _mmss(seconds: float) -> str:
    s = int(seconds)
    m, s = divmod(s, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m:d}m {s:02d}s"


def _fmt_ts(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return iso


def _load() -> FillConfig | None:
    path = os.environ.get("LN2FILL_CONFIG") or str(default_config_path())
    if not Path(path).exists():
        return None
    try:
        return load_config(path)
    except Exception:
        log.exception("failed to load LN2 config from %s", path)
        return None


def render() -> None:
    """Render the LN2 tab into the current nicegui container."""

    cfg = _load()
    if cfg is None:
        ui.label(
            "LN2 fill config not found. Create ~/.ln2fill/config.toml "
            "(see henrietta-python/config.example.toml)."
        ).classes("text-red-600")
        return

    controller = FillController(cfg)
    ui_state = {"confirm_name": ""}

    with ui.column().classes("gap-4 w-full"):
        last_label = ui.label().classes("text-sm")
        state_pill = ui.label("IDLE").classes("p-2 rounded bg-gray-300")

        with ui.row().classes("gap-4 items-center"):
            elapsed_label = ui.label("00:00").classes("text-3xl font-mono")
            volts_label = ui.label("sensor: -- V").classes("text-sm")

        start_btn = ui.button("Start LN2 top-off", color="green", icon="water_drop")
        stop_btn = ui.button("Stop fill", color="red", icon="stop").props("outline")

    def _refresh_last_fill() -> None:
        rec = controller.last_fill()
        if rec is None:
            last_label.text = "No previous fill recorded."
        else:
            last_label.text = (
                f"Last fill: {_fmt_ts(rec.started_at)} — by {rec.operator} "
                f"({_mmss(rec.duration_s)}, {rec.stop_reason})"
            )

    def _refresh_status() -> None:
        status = controller.status()
        elapsed_label.text = _mmss(status.elapsed_s)
        v = status.last_sensor_volts
        volts_label.text = f"sensor: {v:.2f} V" if v is not None else "sensor: -- V"

        is_idle = status.state == FillState.IDLE
        start_btn.set_visibility(is_idle)
        stop_btn.set_visibility(not is_idle)

        state_pill.text = status.state.value.upper()
        if status.state == FillState.FILLING:
            state_pill.classes(replace="p-2 rounded bg-amber-400 animate-pulse")
        elif status.state == FillState.IDLE:
            state_pill.classes(replace="p-2 rounded bg-gray-300")
        else:
            state_pill.classes(replace="p-2 rounded bg-blue-300")

    def _on_event(_event: FillEvent) -> None:
        # Called from the controller's background thread; nicegui is
        # thread-safe for these simple label/prop updates.
        try:
            _refresh_status()
            _refresh_last_fill()
        except Exception:
            log.exception("ln2 panel refresh failed")

    controller.on_event(_on_event)

    def _open_confirm_dialog() -> None:
        with ui.dialog() as dialog, ui.card():
            ui.label("Type your full name to confirm LN2 top-off:")
            name_input = ui.input("Name").classes("w-full")
            with ui.row():
                ui.button("Cancel", on_click=dialog.close, color="grey").props("flat")

                def _confirm() -> None:
                    name = (name_input.value or "").strip()
                    if not name:
                        ui.notify("Please type your name", type="warning")
                        return
                    try:
                        controller.start(name)
                    except Exception as e:
                        ui.notify(f"Could not start fill: {e}", type="negative")
                        return
                    ui_state["confirm_name"] = name
                    dialog.close()
                    ui.notify(f"LN2 fill started by {name}", type="positive")
                    _refresh_status()

                ui.button("Confirm", on_click=_confirm, color="green")
        dialog.open()

    start_btn.on("click", lambda _: _open_confirm_dialog())
    stop_btn.on("click", lambda _: controller.stop("manual"))

    ui.timer(1.0, _refresh_status)
    _refresh_status()
    _refresh_last_fill()
