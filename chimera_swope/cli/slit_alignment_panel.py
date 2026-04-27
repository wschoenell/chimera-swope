"""NiceGUI panel for the HSAT two-star alignment workflow.

Mounted in a new top-level "Slit Alignment" tab. The panel collects the
per-target inputs, drives the AlignmentEngine async, and streams log lines
plus per-step status into the GUI. DS9 stays as the image viewer; this
panel only orchestrates and reports.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nicegui import ui

from chimera_swope.util.slit_alignment import (
    Calibration,
    load_calibration,
)
from chimera_swope.util.slit_alignment.orchestrator import (
    AlignmentEngine,
    AlignmentError,
    AlignmentTarget,
    Step,
)

log = logging.getLogger(__name__)

DEFAULT_CALIBRATION_PATH = "etc/slit_alignment_calibration.toml"


def _try_load(path: str) -> tuple[Calibration | None, str | None]:
    if not Path(path).exists():
        return None, f"calibration file not found: {path}"
    try:
        return load_calibration(path), None
    except Exception as exc:  # pragma: no cover — surfaced to operator in UI
        return None, f"failed to load calibration: {exc}"


DS9_PROXY_PATH = "127.0.0.1:6379/Ds9AutoDisplay/display"


def render(
    *,
    proxies: dict[str, list[Any]],
    bus: Any | None = None,
    initial_calibration_path: str | None = None,
    pick_proxy: Callable[[dict[str, list[Any]], str], Any | None] | None = None,
) -> None:
    """Render the Slit Alignment panel into the current NiceGUI container.

    ``proxies`` is the same dict used by ``cli/ui.py`` (instrument-class →
    list of proxies). ``bus`` is optional; when provided, the panel
    lazy-connects to ``Ds9AutoDisplay`` since cli/ui.py's controller-
    discovery loop is currently disabled. ``pick_proxy`` is optional for
    tests; if None, picks the first proxy in each category.
    """
    if pick_proxy is None:

        def pick_proxy(p, key):
            return p[key][0] if p.get(key) else None

    def _ensure_ds9() -> Any | None:
        existing = pick_proxy(proxies, "display")
        if existing is not None:
            return existing
        if bus is None:
            return None
        try:
            from chimera.core.proxy import Proxy

            proxy = Proxy(DS9_PROXY_PATH, bus)
            proxy.ping()
            proxies.setdefault("display", []).append(proxy)
            return proxy
        except Exception as exc:
            log.warning("Could not lazy-connect to Ds9AutoDisplay: %s", exc)
            return None

    state: dict[str, Any] = {
        "ra_a": "10.0",
        "dec_a": "0.0",
        "ra_b": "10.001",
        "dec_b": "0.0",
        "slit_name": "",
        "x_t": "",
        "calibration_path": initial_calibration_path
        or os.environ.get("HSAT_CALIBRATION", DEFAULT_CALIBRATION_PATH),
        "use_slit_out": True,
        "exptime_sec": 5.0,
        "calibration": None,  # Calibration | None
        "engine_task": None,  # asyncio.Task | None
    }

    container = ui.column().classes("gap-3 w-full max-w-none")
    with container:
        ui.label("Henrietta Slit Alignment").classes("text-xl font-semibold")

        # ---- Field input panel --------------------------------------------
        with ui.card().classes("w-full"), ui.column().classes("gap-2"):
            ui.label("Targets").classes("text-md font-medium")
            with ui.row().classes("gap-2"):
                ui.input("Star A RA (deg)").bind_value(state, "ra_a").props("dense")
                ui.input("Star A Dec (deg)").bind_value(state, "dec_a").props("dense")
                ui.input("Star B RA (deg)").bind_value(state, "ra_b").props("dense")
                ui.input("Star B Dec (deg)").bind_value(state, "dec_b").props("dense")
            with ui.row().classes("gap-2 items-end"):
                slit_select = (
                    ui.select([], label="Slit")
                    .bind_value(state, "slit_name")
                    .props("dense")
                    .classes("w-40")
                )
                ui.input("X_T (blank → slit center)").bind_value(state, "x_t").props(
                    "dense"
                )
                ui.checkbox("Slit-out confirmation").bind_value(state, "use_slit_out")
                ui.number("Exposure (s)").bind_value(state, "exptime_sec").props(
                    "dense"
                ).classes("w-32")
            with ui.row().classes("gap-2 items-end"):
                ui.input("Calibration TOML").bind_value(
                    state, "calibration_path"
                ).classes("w-96").props("dense")
                reload_btn = ui.button("Reload", icon="refresh").props("outline")
            calibration_status = ui.label("").classes("text-sm")

        # ---- Workflow stepper ---------------------------------------------
        with ui.card().classes("w-full"), ui.column().classes("gap-2"):
            ui.label("Workflow").classes("text-md font-medium")
            step_labels: dict[Step, ui.label] = {}
            with ui.column().classes("gap-1"):
                for step in Step:
                    step_labels[step] = ui.label(f"{step.value}. {step.name}").classes(
                        "font-mono text-slate-500"
                    )
            with ui.row().classes("gap-2"):
                run_btn = ui.button("Run", icon="play_arrow", color="green")
                abort_btn = ui.button("Abort", icon="stop", color="red").props(
                    "outline"
                )

        # ---- Telemetry ----------------------------------------------------
        with ui.card().classes("w-full"), ui.column().classes("gap-1"):
            ui.label("Telemetry").classes("text-md font-medium")
            telem_ra = ui.label("RA: --")
            telem_dec = ui.label("Dec: --")
            telem_rot = ui.label("Rotator: --")
            telem_slit = ui.label("Slit: --")

        # ---- Log panel ----------------------------------------------------
        with (
            ui.card().classes("w-full max-w-none"),
            ui.column().classes("gap-1 w-full"),
        ):
            ui.label("Log").classes("text-md font-medium")
            log_view = ui.log(max_lines=1000).classes(
                "h-[36rem] w-full max-w-none font-mono text-xs"
            )

    # ---- Behaviour --------------------------------------------------------

    def _populate_slits() -> None:
        cal = state["calibration"]
        if cal is None:
            slit_select.options = []
            slit_select.update()
            return
        slit_select.options = list(cal.slits.keys())
        if state["slit_name"] not in cal.slits and slit_select.options:
            state["slit_name"] = slit_select.options[0]
        slit_select.update()

    def _reload_calibration() -> None:
        cal, err = _try_load(state["calibration_path"])
        state["calibration"] = cal
        if err:
            calibration_status.text = err
            calibration_status.classes(replace="text-sm text-red-600")
            log_view.push(f"calibration load failed: {err}")
        else:
            calibration_status.text = (
                f"loaded {len(cal.slits)} slits; CoR=({cal.center_of_rotation.x_c:.1f},"
                f'{cal.center_of_rotation.y_c:.1f}); p={cal.detector.plate_scale_arcsec_per_pix:.4f}"'
            )
            calibration_status.classes(replace="text-sm text-slate-600")
            log_view.push(f"calibration loaded from {state['calibration_path']}")
        _populate_slits()

    reload_btn.on("click", lambda _: _reload_calibration())
    _reload_calibration()

    def _reset_step_labels() -> None:
        for step, lbl in step_labels.items():
            lbl.text = f"{step.value}. {step.name}"
            lbl.classes(replace="font-mono text-slate-500")

    def _mark_step(step: Step, ok: bool, message: str) -> None:
        icon = "✓" if ok else "✗"
        color = "text-green-600" if ok else "text-red-600"
        step_labels[step].text = f"{icon} {step.value}. {step.name} — {message}"
        step_labels[step].classes(replace=f"font-mono {color}")

    def _make_engine() -> AlignmentEngine | None:
        cal = state["calibration"]
        if cal is None:
            ui.notify("Load a calibration file first", type="warning")
            return None
        tel = pick_proxy(proxies, "telescope")
        rot = pick_proxy(proxies, "rotator")
        cam = pick_proxy(proxies, "camera")
        slit = pick_proxy(proxies, "filterwheel") or pick_proxy(proxies, "slit_wheel")
        ds9 = _ensure_ds9()
        missing = [
            name
            for name, p in (
                ("telescope", tel),
                ("rotator", rot),
                ("camera", cam),
                ("slit_wheel", slit),
                ("ds9", ds9),
            )
            if p is None
        ]
        if missing:
            ui.notify(f"Missing proxies: {', '.join(missing)}", type="negative")
            return None

        def _on_step(result):
            with container:
                _mark_step(result.step, result.ok, result.message)

        return AlignmentEngine(
            telescope=tel,
            rotator=rot,
            slit_wheel=slit,
            camera=cam,
            ds9=ds9,
            calibration=cal,
            on_log=lambda msg: log_view.push(msg),
            on_step=_on_step,
            exptime_sec=float(state["exptime_sec"]),
            slit_out_filter_name=cal.step6.slit_out_filter_name,
        )

    def _build_target() -> AlignmentTarget | None:
        try:
            ra_a = float(state["ra_a"])
            dec_a = float(state["dec_a"])
            ra_b = float(state["ra_b"])
            dec_b = float(state["dec_b"])
        except ValueError as exc:
            ui.notify(f"RA/Dec must be decimal degrees: {exc}", type="warning")
            return None
        if not state["slit_name"]:
            ui.notify("Select a slit", type="warning")
            return None
        x_t_str = (state["x_t"] or "").strip()
        x_t = float(x_t_str) if x_t_str else None
        return AlignmentTarget(
            name_a="A",
            ra_a_deg=ra_a,
            dec_a_deg=dec_a,
            name_b="B",
            ra_b_deg=ra_b,
            dec_b_deg=dec_b,
            slit_name=state["slit_name"],
            target_column_x=x_t,
        )

    async def _run() -> None:
        # Re-enter the panel's slot stack so ui.notify() and any other
        # element creation called from this coroutine has a parent slot.
        # Without this, NiceGUI raises "current slot cannot be determined"
        # on every Run click because the task is detached from the request
        # context that originally rendered the panel.
        with container:
            engine = _make_engine()
            if engine is None:
                return
            target = _build_target()
            if target is None:
                return
            _reset_step_labels()
            log_view.push(f"--- starting alignment for slit {target.slit_name} ---")
            try:
                report = await engine.run(
                    target, use_slit_out_confirmation=state["use_slit_out"]
                )
                for s in report.steps:
                    _mark_step(s.step, s.ok, s.message)
                if report.final_residual_arcsec is not None:
                    log_view.push(
                        f'final residual: {report.final_residual_arcsec:.3f}"'
                    )
            except AlignmentError as exc:
                log_view.push(f"ALIGNMENT FAILED: {exc}")
                ui.notify(f"Alignment failed: {exc}", type="negative")
            except Exception as exc:
                log.exception("unexpected error in alignment run")
                log_view.push(f"UNEXPECTED ERROR: {exc}")
                ui.notify(f"Error: {exc}", type="negative")

    def _kick_off_run() -> None:
        # Guard must fire BEFORE we replace state["engine_task"] — otherwise
        # the check inside _run would see its own freshly-assigned task and
        # always report "already running".
        existing = state["engine_task"]
        if existing is not None and not existing.done():
            ui.notify("Alignment already running", type="info")
            return
        state["engine_task"] = asyncio.create_task(_run())

    def _abort() -> None:
        task = state["engine_task"]
        if task is None or task.done():
            ui.notify("Nothing to abort", type="info")
            return
        task.cancel()
        log_view.push("abort requested")

    run_btn.on("click", lambda _: _kick_off_run())
    abort_btn.on("click", lambda _: _abort())

    # ---- Telemetry refresh ------------------------------------------------

    def _refresh_telem() -> None:
        tel = pick_proxy(proxies, "telescope")
        rot = pick_proxy(proxies, "rotator")
        slit_proxy = pick_proxy(proxies, "filterwheel") or pick_proxy(
            proxies, "slit_wheel"
        )
        try:
            if tel:
                ra_h, dec_d = tel.get_position_ra_dec()
                telem_ra.text = f"RA: {ra_h:.4f} h"
                telem_dec.text = f"Dec: {dec_d:.4f}°"
        except Exception:  # pragma: no cover
            pass
        try:
            if rot:
                telem_rot.text = f"Rotator: {rot.get_position():.3f}°"
        except Exception:  # pragma: no cover
            pass
        try:
            if slit_proxy:
                telem_slit.text = f"Slit: {slit_proxy.get_filter()}"
        except Exception:  # pragma: no cover
            pass

    ui.timer(1.0, _refresh_telem)
    _refresh_telem()
