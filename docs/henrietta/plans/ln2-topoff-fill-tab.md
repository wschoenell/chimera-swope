# LN2 Top-Off Fill Tab

## Context

The Henrietta cryostat needs periodic LN2 top-off fills. Today this is manual: an operator physically opens a valve and times it. There is a half-built `LN2Cool` prototype at [ln2cool.py](../../../henrietta/ln2cool/ln2cool.py) that knows how to toggle a DLI outlet and read Lakeshore temps, but it has no UI, no overflow-sensor cutoff, no audit trail, no notifications, and bugs (references undefined `power_switch`).

This plan builds a proper LN2 top-off workflow:
- External, reusable Python module (so the same logic can back a NiceGUI tab, the Henrietta ObjC app via a future TCP endpoint, or a CLI).
- A UI tab that drives it with a typed-name confirmation, a live timer, and a "last fill" status badge.
- Dual stop conditions: timer (default 15 min) or overflow sensor trip (Galil analog input reads ≈ 0 V).
- Telegram notifications at start and stop with elapsed time and responsible operator.
- Galil socket opened only during a fill and closed afterwards (firmware load concern).

The UI tab goes into the existing LN2 placeholder in [chimera-swope/chimera_swope/cli/ui.py:547](../../../chimera/chimera-swope/chimera_swope/cli/ui.py#L547), but **all fill logic lives in an external package** so chimera-swope only owns presentation.

## Architecture

```
┌────────────────────────┐       ┌──────────────────────────┐
│ chimera-swope LN2 tab  │──────▶│  ln2fill package         │
│ (NiceGUI, presentation)│       │  - FillController (FSM)  │
└────────────────────────┘       │  - DLIOutlet             │
                                 │  - GalilOverflowSensor   │
┌────────────────────────┐       │  - TelegramNotifier      │
│ Henrietta ObjC (future)│──────▶│  - Config (TOML)         │
└────────────────────────┘       │  - FillLog (JSON)        │
                                 └──────────────────────────┘
                                         │         │        │
                                    ┌────▼──┐  ┌───▼───┐  ┌─▼────────┐
                                    │ DLI   │  │ Galil │  │ Telegram │
                                    │ PDU   │  │ AN[1] │  │ Bot API  │
                                    └───────┘  └───────┘  └──────────┘
```

## New submodule: `henrietta.ln2fill`

Location: **`/Users/william/workspace/henrietta-python/src/henrietta/ln2fill/`** — a subpackage of the existing `henrietta` package (sibling of [henrietta.py](../../../henrietta-python/src/henrietta/henrietta.py) and [swope_ccd.py](../../../henrietta-python/src/henrietta/swope_ccd.py)). Importable as `from henrietta.ln2fill import FillController`. Reuses henrietta-python's existing pyproject/test tooling.

Layout:
```
henrietta-python/
├── pyproject.toml                  # add deps: dlipower, requests, galil (path or pypi)
├── config.example.toml             # new, at repo root
└── src/henrietta/ln2fill/
    ├── __init__.py                 # re-export FillController, FillConfig, FillState
    ├── config.py                   # FillConfig dataclass, load_config(path) from TOML
    ├── dli.py                      # DLIOutlet: open/close outlet via dlipower
    ├── galil_sensor.py             # GalilOverflowSensor: connect→read AN[n]→close
    ├── telegram.py                 # send_message(bot_token, chat_id, text)
    ├── fill_log.py                 # FillRecord, append/read JSON log
    └── controller.py               # FillController: state machine + background thread
└── tests/ln2fill/
    ├── test_controller.py          # uses fakes for DLI/Galil/Telegram
    └── test_config.py
```

Python 3.13 is required by henrietta-python's pyproject — use the stdlib `tomllib` (no `tomli` fallback needed).

### `FillConfig` (config.py)
Dataclass loaded from TOML. Fields and defaults:
```toml
[dli]
host = "10.8.80.115"
username = "admin"
password = "Henrietta12"     # ← do not commit real file; keep config.toml in .gitignore
outlet = 6

[galil]
host = "10.8.80.111"
port = 23
analog_input = 1
overflow_threshold_volts = 2.5  # reading below this = overflow trip
poll_interval_seconds = 2.0

[fill]
max_duration_seconds = 900       # 15 min

[telegram]
bot_token = "…"
chat_id = "…"
enabled = true

[log]
path = "~/.ln2fill/history.json"
```
`load_config(path)` resolves `~` and returns a `FillConfig`.

### `DLIOutlet` (dli.py)
Thin wrapper around `dlipower.PowerSwitch`. Methods: `on()`, `off()`, `is_on() -> bool`. Constructed from `FillConfig.dli`. Uses the same pattern as [ln2cool.py:24](../../../henrietta/ln2cool/ln2cool.py#L24).

### `GalilOverflowSensor` (galil_sensor.py)
Owns a `galil.Galil` instance with `auto_connect=False`. Context manager:
```python
with GalilOverflowSensor(cfg.galil) as sensor:
    while filling:
        v = sensor.read_volts()   # calls galil.get_analog(cfg.analog_input)
        if v < cfg.overflow_threshold_volts:
            ...
```
`__enter__` calls `Galil.connect()`; `__exit__` calls `Galil.close()`. Reuses [galil.get_analog](../../../galil/src/galil/galil.py#L163). Socket is open **only** inside the `with`-block — satisfies the "keep sockets open only during the filling" requirement.

### `TelegramNotifier` (telegram.py)
One function: `send(bot_token, chat_id, text) -> bool`. POSTs to `https://api.telegram.org/bot<TOKEN>/sendMessage`. Silently logs + returns False on failure (notifications must never block a fill start/stop).

### `FillLog` (fill_log.py)
Append-only JSON list at `config.log.path`. Record:
```json
{"started_at": "2026-04-19T18:02:11Z", "ended_at": "...", "duration_s": 612,
 "operator": "William Schoenell", "stop_reason": "sensor_trip|timer|manual|error"}
```
`latest() -> FillRecord | None` for the status badge.

### `FillController` (controller.py) — the core
State machine: `IDLE → STARTING → FILLING → STOPPING → IDLE`. Single active fill enforced.

Public API:
```python
class FillController:
    def __init__(self, cfg: FillConfig): ...
    def start(self, operator: str) -> None:        # raises if not IDLE
    def stop(self, reason: str = "manual") -> None # idempotent
    def status(self) -> FillStatus                  # state, elapsed, last_sensor_v
    def last_fill(self) -> FillRecord | None        # for the badge
    def on_event(self, cb: Callable[[FillEvent], None]) -> None  # UI subscribes
```

Execution model: `start()` spawns a background thread. The thread:
1. Records start, emits `FillEvent.STARTED`.
2. Calls `TelegramNotifier.send("LN2 fill started by {operator}")`.
3. Calls `DLIOutlet.on()`.
4. Opens `GalilOverflowSensor` (socket opens here).
5. Loops: sleep `poll_interval_seconds`, read voltage. Stop if voltage < threshold (reason=`sensor_trip`) or elapsed ≥ `max_duration_seconds` (reason=`timer`) or `stop()` called (reason=`manual`).
6. `finally`: `DLIOutlet.off()`, sensor context exits (socket closes), log append, Telegram stop message with elapsed + operator + reason, emit `FillEvent.STOPPED`.

Every failure path in steps 3–5 still runs the `finally` — the valve **must** close even if the Galil socket errors.

## UI tab: chimera-swope LN2 panel

File: [chimera-swope/chimera_swope/cli/ui.py](../../../chimera/chimera-swope/chimera_swope/cli/ui.py). Replace the empty `ui.tab_panel("LN2")` body.

Also revert the temporary `first_tab = "LN2"` override at line 559 — that was placeholder-only.

Contents (NiceGUI):
- **Status badge row**
  - "Last fill: 2026-04-19 18:12 UTC — by William Schoenell (10m 12s, sensor trip)" — reads `controller.last_fill()` on load and re-renders on `FillEvent.STOPPED`.
  - Current state pill: IDLE (grey) / FILLING (amber, pulsing) / ERROR (red).
- **Live panel** (visible during a fill)
  - Elapsed timer (mm:ss), updates every 1 s.
  - Last sensor reading (V), updates every `poll_interval_seconds`.
  - "Stop fill" button (manual stop).
- **Start panel** (visible when IDLE)
  - Single button: "Start LN2 top-off".
  - On click: open a `ui.dialog` with a text input labeled "Type your full name to confirm" and Cancel/Confirm buttons. Confirm is disabled until input is non-empty. On Confirm: `controller.start(name)`; dialog closes; UI switches to live panel. The typed name becomes the `operator` field in the log + Telegram.

Wiring:
- At setup, construct one `FillController` from `FillConfig.load(...)`. Path resolution: `$LN2FILL_CONFIG` env var → `~/.ln2fill/config.toml` → `./ln2fill.toml`.
- Subscribe to `FillEvent` via `controller.on_event(...)` and use `ui.timer` + `ui.notify` to refresh.
- Dependency: add `henrietta` (the henrietta-python package) to chimera-swope's `pyproject.toml`. Import in the tab module: `from henrietta.ln2fill import FillController, FillConfig`.

## Files to create / modify

**Create (inside `/Users/william/workspace/henrietta-python/`):**
- `src/henrietta/ln2fill/__init__.py`, `config.py`, `dli.py`, `galil_sensor.py`, `telegram.py`, `fill_log.py`, `controller.py`
- `tests/ln2fill/test_controller.py`, `tests/ln2fill/test_config.py`
- `config.example.toml` at repo root

**Modify:**
- [chimera-swope/chimera_swope/cli/ui.py](../../../chimera/chimera-swope/chimera_swope/cli/ui.py): replace `ui.tab_panel("LN2")` body, revert `first_tab = "LN2"` override at line 559.
- [chimera-swope/pyproject.toml](../../../chimera/chimera-swope/pyproject.toml): add `henrietta` (henrietta-python) dependency.
- [henrietta-python/pyproject.toml](../../../henrietta-python/pyproject.toml): add `dlipower`, `requests`, and `galil` dependencies.

**Reuse (do not duplicate):**
- [galil.Galil.get_analog](../../../galil/src/galil/galil.py#L163) and `connect/close`.
- `dlipower.PowerSwitch` (external library, already a dep of `ln2cool.py`).

**Leave untouched:**
- [ln2cool.py](../../../henrietta/ln2cool/ln2cool.py) — superseded but out of scope for this change; keep as a reference until we migrate callers.

## Verification

Unit (fast, no hardware):
- From `/Users/william/workspace/henrietta-python/`: `pytest tests/ln2fill/` with fakes for `DLIOutlet`, `GalilOverflowSensor`, `TelegramNotifier`. Cover: sensor trip stops fill, timer stops fill, manual stop, Galil read error still closes the valve, double-`start` is rejected, operator name required.

Integration (hardware, dry-run mode):
- Config flag `fill.dry_run = true` → `DLIOutlet.on/off` no-ops but everything else runs.
- Point at the real Galil, the real DLI, and a private Telegram test chat. Run a 30-second "fill" and confirm: Telegram start+stop messages arrive, status badge updates, history file grows, Galil voltage is logged.

End-to-end:
- Run `chimera-swope` NiceGUI. Open the LN2 tab. Click Start → confirm dialog appears → type name → confirm. Verify outlet 6 switches on, timer runs, stop button works, status badge updates with the new entry.

## Commits

Two commits, one per repo. Both follow the user's preferences: no Co-Authored-By, no "Generated with Claude Code" tagline, imperative subject, body explains *why*.

1. In `/Users/william/workspace/henrietta-python`:
   - subject: `Add ln2fill subpackage for LN2 top-off control`
   - body: 3–5 lines on the problem (manual fills with no cutoff/audit/notification), the module split (FSM controller + DLI/Galil/Telegram/log subclasses), and dual stop conditions.

2. In `/Users/william/workspace/chimera/chimera-swope`:
   - subject: `Wire LN2 top-off tab to henrietta.ln2fill`
   - body: note that the tab only owns presentation; all fill logic lives in `henrietta.ln2fill`.

## Confirmed decisions (from user)

- UI tab lives in chimera-swope's existing LN2 placeholder.
- Python code lives under `henrietta-python/src/henrietta/ln2fill/` as a submodule.
- Secrets (DLI password, Telegram bot token) live in `~/.ln2fill/config.toml` (gitignored).
- Overflow threshold defaults to 2.5 V midpoint, configurable per observatory.
