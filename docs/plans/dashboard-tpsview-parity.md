# Bring Python control-room dashboard to feature parity with TPSView.cpp

## Context

`TPSView.cpp:CTPSView::OnDraw` (in the Swope-TCS / TPS-Swope MFC app) is the legacy panel that observers use at the Swope telescope. The new browser-based control-room dashboard at `scripts/dashboard/dome_gui_nicegui.py` currently shows only a subset of that information. The goal is to bring the NiceGUI dashboard to feature parity, **excluding the four raw encoder readouts** (`Enc_HA1/2`, `Enc_Dec1/2`).

The TCS server already exposes nearly every field via the existing `STATUS` JSON command (see `Swope-TCS/Swope2.cpp`), so the great majority of the work is on the dashboard side: formatting, layout, and a couple of small client-side computations.

---

## Comparison: TPSView.cpp panel vs. current Python dashboard

### Already shown in the Python dashboard
| Field | TPSView source | Python source |
|---|---|---|
| Date | `pDoc->tdata.newtime` | system clock |
| UT | `pDoc->tdata.newtime` | system clock |
| JD | `pDoc->tdata.jd` | `data["JD"]` |
| LST / ST | `pDoc->tdata.lst` | `data["LST"]` |
| RA | corrected from `pDoc->telescope.ar` | `data["RA_ICRS"]` |
| Dec | corrected from `pDoc->telescope.dec` | `data["Dec_ICRS"]` |
| HA | `pDoc->telescope.ha` | `data["HA"]` |
| Alt | `pDoc->telescope.alt` | `data["Alt"]` |
| Azi | `pDoc->telescope.azm` | `data["Azi"]` |
| Airmass | `pDoc->telescope.airmass` | computed from Alt |
| Dome Az | `pDoc->cupola.az` | `data["Dome_az"]` |
| Focus | `pDoc->focuserpos` | `data["FocusPos"]` |
| Shutter | (not in TPSView) | `SHUTTER` command |
| Tracking on/off | `pDoc->trackon` | `data["Tracking"]` |
| Platform down | `pDoc->platformdown` | `data["Platformdown"]` |
| Dome lights | `pDoc->domelights` | `data["DomeLights"]` |
| Target name / RA / Dec | `pDoc->object.*` | `OBJ_Name / OBJ_RA / OBJ_Dec` |

### Missing from the Python dashboard (excluding encoders)

**A. Already available in the existing TCS `STATUS` response — pure dashboard work:**

| TPSView field | TCS STATUS key | Notes |
|---|---|---|
| Coords system label (CIRS/ICRS) | both `RA`/`Dec` and `RA_ICRS`/`Dec_ICRS` exist | label only |
| Refraction | `Refraction` | display in arcmin/arcsec |
| Tube temperature | `Temperature1` | °C |
| Top-ring temperature | `Temperature2` | °C |
| Focuser moving | `FocusMoving` | append " Mov" tag |
| Telescope slewing | `Slewing` | red "Slewing" indicator |
| Hard fault | `HardFault` | red banner |
| Hard limits | `HardLimits` (bitmask) | decode + red banner |
| Local console (NOT remote) | `LocalControl` | red banner when local |
| Tube fans state | `Tube_Fans` | red when on |
| Power off / soft-off | `Power_ON`, `Init_done` | red banner |
| Gear status | `Gear` | "Slow / Fast / Changing / NOT ready" |
| Dome auto sync | `Dome_auto`, `Dome_is_in_sync_with_tel` | append "Auto" to dome az |

**B. Computed client-side from already-available data:**

| Field | Computation |
|---|---|
| Position Angle (PA) | parallactic angle from `HA`, `Dec`, observatory latitude |
| Target HA | `LST - OBJ_RA` |
| Target Alt / Az | spherical transform from target HA, Dec, latitude |
| Target Airmass | from target Alt |
| ΔHA / ΔDec | telescope minus target |
| HA-too-high / HA-too-low alert | abs(HA) > 5h |
| Alt-too-low alert | Alt < 15° |
| TCS-not-connected indicator | when `query_tcs` raises |

**C. Computed client-side with `astropy` (not in TCS STATUS):**

| Field | Source |
|---|---|
| Sun altitude (with twilight color bands) | `astropy` `get_sun` at Las Campanas, current UTC |
| Moon RA / Dec / Alt, ΔHA/ΔDec separation, visibility gate | `astropy` `get_body('moon')` |

---

## Proposed implementation

### Files to modify
- `scripts/dashboard/dome_gui_nicegui.py` — only file that needs editing.

### New helpers (added at module level, near `ra_to_hms`/`dec_to_dms`)

```python
SWOPE_LAT_DEG = -29.0146   # Las Campanas (Swope)
SWOPE_LON_DEG = -70.6926

def parallactic_angle_deg(ha_deg, dec_deg, lat_deg=SWOPE_LAT_DEG): ...
def hadec_to_altaz(ha_deg, dec_deg, lat_deg=SWOPE_LAT_DEG): ...
def hard_limits_text(bitmask: int) -> str: ...     # decode HardLimits bits
def gear_text(gear_value) -> str: ...              # 0..3 → label
def sun_altitude_deg(now_utc) -> float: ...        # astropy
def moon_radec_alt_deg(now_utc) -> tuple: ...      # astropy
```

### Layout changes inside `_build_ui`

Keep the current two-row structure, but extend the existing left card and add a new "Status & alerts" card:

1. **Left card (Date/UT/...)** — append:
   - Tube fans line
   - Local control line
   - Coord-system tag ("ICRS" / "CIRS") next to RA/Dec
   - Sun altitude line (color-coded by twilight band: day red / civil orange / nautical yellow / astronomical light-blue)

2. **Coords card (existing 4-column grid)** — add cells for:
   - Refraction
   - Position Angle
   - Tube temp / Top-ring temp (small row at the bottom)
   - "Auto" badge appended to the Daz cell when `Dome_auto` is true

3. **Target sub-grid (existing)** — add Tgt HA, Tgt Alt, Tgt Az, Tgt AM, ΔHA, ΔDec.

4. **New card "Status & alerts"** placed in row 1 (or just below it, before the dome SVG row) — this is where TPSView's red banners live. One label per condition, hidden when inactive:
   - TCS connection lost
   - Hard fault
   - Hard limits (decoded)
   - Telescope slewing
   - HA too high / HA too low
   - Altitude too low
   - Console NOT in remote
   - Power off / soft-off
   - Gear status (always visible — green when "Fast", yellow "Slow/Changing", red "NOT ready")
   - Focuser moving (append " Mov" to Focus value rather than separate banner)

5. **New card "Moon"** placed alongside the dome SVG in row 2:
   - Visibility gate (only show when Sun alt < 0° **or** moon alt > 0°)
   - Moon RA / Dec
   - ΔHA / ΔDec separation from telescope

### `_update_values` changes

- Wrap STATUS query so a connection failure flips a single `tcs_connected` flag and shows the "TCS not connected" banner; remaining UI elements just keep stale values.
- Read the new STATUS keys (`Refraction`, `Temperature1`, `Temperature2`, `FocusMoving`, `Slewing`, `HardFault`, `HardLimits`, `LocalControl`, `Tube_Fans`, `Power_ON`, `Init_done`, `Gear`, `Dome_auto`).
- Compute PA, target Alt/Az/HA/airmass, ΔHA/ΔDec.
- Compute sun altitude and moon position once per tick (astropy is fine at the 2 s cadence; cache the `EarthLocation`).
- Apply red/yellow/green Tailwind classes via `lbl.classes(replace=...)` exactly as the existing platform/lights labels do.

### Dependency

Add `astropy` to whatever `requirements.txt` / pip extras the dashboard uses (currently only `nicegui` and `requests` are mentioned in the docstring).

---

## Verification

1. **Run with TCS connected to the real telescope**:
   ```
   pip install nicegui requests astropy
   python scripts/dashboard/dome_gui_nicegui.py
   ```
   Open `http://localhost:8080` and confirm every new field renders with sensible values.

2. **Sanity-check formulas** by comparing five sample positions side-by-side against the running TPSView.cpp on the control-room Mac:
   - PA, target Alt/Az, sun altitude, moon RA/Dec/separation should all match within rounding.

3. **Force alert states** to confirm red banners appear:
   - Slew the telescope → "Slewing" banner.
   - Disconnect the TCS network port → "TCS not connected" within 2 s.
   - Park near the HA limit → HA-too-high/low banner.
   - Switch console to LOCAL → "Console NOT in remote".
   - Park dome with auto off → "Auto" badge disappears.

4. **Twilight color check** by re-running near sunset and confirming sun-altitude background cycles red → orange → yellow → light blue → none.

5. **Encoder values must NOT appear** in any new card — explicit non-goal.
