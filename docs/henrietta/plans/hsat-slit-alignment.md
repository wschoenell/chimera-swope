# Henrietta Spectrograph Two-Star Alignment Tool (HSAT)

## Context

The current "slit alignment tool" in chimera-swope is two pieces of code that don't model the
optics:

- [ds9autodisplay.py:47-98](chimera-swope/chimera_swope/controllers/ds9autodisplay.py#L47-L98)
  computes a position angle from two operator clicks in DS9 as
  `PA = atan2(y2 − y1, x2 − x1) × 180/π`.
- [ui.py:480-494](chimera-swope/chimera_swope/cli/ui.py#L480-L494) (Rotator tab) reads that PA
  via the `Ds9AutoDisplay` proxy and lets the operator click "Move" to apply a single-axis
  rotator offset via `proxies["rotator"][0].move_by(state["offset_pa"])` at
  [ui.py:268](chimera-swope/chimera_swope/cli/ui.py#L268).

There is no center-of-rotation model, no plate-scale conversion, no slit trace, no
on-sky position-angle math, no centroid QA, and no fine-correction solve. Field rotation
plus a translation that puts star A at column X_T and both A and B on the slit centerline
cannot be expressed in this code, so 1 px alignment over 2000 px is unreachable.

Adapting the HSAT plan to chimera-swope replaces this with a 7-step procedure: click-to-centroid
acquisition, on-sky PA(A→B) computation against a calibrated slit rotation offset, plate-scale
translation toward a target column, slit insertion, slit-in confirmation, a small-motion
(Δx, Δy, Δθ) solve from Appendix A.2, and a final residual check.

User decisions (confirmed):
1. **New top-level "Slit Alignment" tab** — Henrietta and Rotator tabs unchanged.
2. **Reuse DS9 via SAMP** — extend `Ds9AutoDisplay` for click-to-centroid and overlays.
3. **Step-6 strategy is configurable** — slit-out confirmation is the default until the
   rotator calibration is trusted; the (Δx, Δy)-only fallback is exposed as a single bool
   flag in the GUI and TOML.
4. **Synthetic-truth sign-convention fixture**, plus a calibration plan with a CoR script
   and a markdown procedure for the rest (see §10).

## Scope discipline

This plan deliberately keeps v1 small. Items deferred until evidence demands them:
- in-workflow slit-edge re-fitting (calibrated trace is used directly);
- Newton iteration in the small-motion solver (sanity gate already prevents the regime
  where it would fire);
- a Step.PRECHECK slot (HSAT §4 has none);
- 3-retry verification loop (operator re-runs);
- "target list payload" upstream-ingestion GUI path (no upstream format defined yet);
- TOML schema versioning, `pa_zero_axis`, CCD dimensions, configurable thresholds —
  defaults live in code until an operator overrides one.

## Module layout

```
chimera_swope/util/slit_alignment/
├── __init__.py              # public API: load_calibration, AlignmentEngine
├── calibration.py           # TOML schema → frozen dataclasses; sign constants live here
├── geometry.py              # PA(A→B), haversine, slit trace y_s(x), rotation about CoR
├── centroiding.py           # photutils centroid_2dg + saturation mask + reliability flag
├── small_motion.py          # Step 6 closed-form 2-star solve
├── offsets.py               # (Δx, Δy, φ) px → (ΔHA, ΔDec) arcsec via sign constants
└── orchestrator.py          # AlignmentEngine: 7-step async state machine, sanity gates

chimera_swope/cli/
├── slit_alignment_panel.py  # NiceGUI panel mounted in a new top-level tab
└── ui.py                    # add tab "Slit Alignment" → slit_alignment_panel.render(...)

chimera_swope/controllers/
└── ds9autodisplay.py        # extend: get_two_seeds, draw_regions, clear_overlays,
                             # centroid_at(seed)  (already has SAMP wiring)

etc/
└── slit_alignment_calibration.example.toml

scripts/slit_alignment/
├── calibrate_cor.py         # 4-rotator-angle circle fit
└── CALIBRATION.md           # plate scale, slit traces, sign verification — procedure doc

tests/chimera_swope/slit_alignment/
├── test_geometry.py
├── test_small_motion.py
├── test_offsets.py
├── test_calibration.py
├── test_centroiding.py
├── test_orchestrator.py     # uses fakes; deterministic
└── test_hardware.py         # pytestmark = pytest.mark.hardware

tests/chimera_swope/data/slit_alignment/
├── synthetic_truth.toml     # reference sign constants + truth values
└── canned_frames/           # pre-made FITS for orchestrator integration test
```

Math leaves (`geometry`, `calibration`, `offsets`, `small_motion`, `centroiding`) import
only numpy / scipy / astropy / photutils — no Chimera, no NiceGUI. Exceptions raised by
those modules are plain `ValueError` (calibration / input errors) and a single
`AlignmentError` defined at the top of `orchestrator.py` for sanity-gate aborts and
unreliable centroids; no separate `exceptions.py` module.

## Calibration file (TOML)

Loader returns a frozen `Calibration` dataclass. Slit names match
[test_filterwheels.py:14-23](chimera-swope/tests/chimera_swope/test_filterwheels.py#L14-L23).

```toml
# etc/slit_alignment_calibration.example.toml

[detector]
plate_scale_arcsec_per_pix = 0.435
saturate_default           = 60000.0   # used if SATURATE not in FITS header

[center_of_rotation]
x_c = 1024.7   # detector pixels (1-indexed FITS)
y_c = 1018.3

[sign_conventions]      # all ±1; flipping one and running `pytest -k offsets` is the test
rotator_sign       = +1   # rotator_deg ↑  ⇒ field PA ↑
ra_to_ha_sign      = -1   # ΔHA = sign·ΔRA at fixed LST
dx_east_sign       = +1   # PA=0, +Δx px ⇒ +Δα·cosδ
dy_north_sign      = +1   # PA=0, +Δy px ⇒ +Δδ

[step6]
use_slit_out_confirmation = true   # default; bool toggle exposed in GUI

[slits."2\""]
theta_slit_deg = 0.087
y0_pix         = 1021.4
m_slope        = 0.00012
x_ref_pix      = 1024.0
half_width_pix = 2.30

[slits."10\""]
theta_slit_deg = 0.091
y0_pix         = 1019.8
m_slope        = 0.00010
x_ref_pix      = 1024.0
half_width_pix = 11.50

[slits."15\"+wings"]
theta_slit_deg = 0.085
y0_pix         = 1020.1
m_slope        = 0.00011
x_ref_pix      = 1024.0
half_width_pix = 17.25
```

`Calibration.slit(name)` returns `SlitGeom(theta_slit_deg, y0, m, x_ref, half_width)`.
Trace evaluator: `y_slit(x) = y0 + m·(x − x_ref)`.

Operational thresholds are baked into `orchestrator.py` as named module constants (and
trivially overridable in tests via monkeypatch):

```python
SOLVER_TOL_ARCSEC        = 0.10
SANITY_MAX_DXDY_ARCSEC   = 5.0
SANITY_MAX_DTHETA_DEG    = 0.5
LINEAR_SIGMA_MAX_PIX     = 0.40
SATURATION_FRACTION      = 0.95
STAMP_BOX_PIX            = 21
```

Externalize one to TOML the first time an operator wants to override it.

## Step-6 small-motion solve (Appendix A.2)

Star A pre-correction at `pA = (xA, yA)`, star B at `pB`. CoR `c = (X_C, Y_C)`. Target
points on the slit trace: `tA = (X_T, y_s(X_T))`,
`tB = (xB_predicted, y_s(xB_predicted))` where `xB_predicted = xA + s_AB / p` (s_AB
from Appendix A.1, p = plate scale).

Rigid motion: `f(p) = R(Δθ)(p − c) + c + (Δx, Δy)`. For small Δθ,
`R(Δθ) ≈ [[1, −Δθ], [Δθ, 1]]`. Define `uA = pA − c`, `uB = pB − c`,
`du* = uB* − uA*`, `dt* = tB* − tA*`. Closed-form 2-star solution:

```
Δθ = (dux·dty − duy·dtx) / (dux² + duy²)
Δx = (tAx − uAx) + Δθ · uAy
Δy = (tAy − uAy) − Δθ · uAx
```

After solving, re-apply `f` with the full `sin/cos` rotation and report the residual
`max(‖f(pA) − tA‖, ‖f(pB) − tB‖)` in pixels. If the residual exceeds
`SOLVER_TOL_ARCSEC / p`, raise `AlignmentError`: that means the linearization assumption
is violated (typically `|Δθ| > ~1°`), which is itself a calibration problem the operator
must investigate. The sanity gate at `SANITY_MAX_DTHETA_DEG = 0.5` catches the same
condition before commanding.

`small_motion.solve_correction(pA, pB, tA, tB, cor)` returns
`Correction(dx_pix, dy_pix, dtheta_deg, residual_arcsec)`.

## Detector → telescope offset (`offsets.py`)

`phi` is the on-sky PA (degrees east of north) of the detector +y axis. Constants
`σ_E, σ_N, σ_HA` from `[sign_conventions]`.

```
phi_rad = math.radians(phi)
dE_arcsec =  p · (σ_E·dx · cos(phi_rad) − σ_N·dy · sin(phi_rad))   # α·cosδ
dN_arcsec =  p · (σ_E·dx · sin(phi_rad) + σ_N·dy · cos(phi_rad))   # δ
dRA_arcsec  = dE_arcsec / cos(dec_rad)
dHA_arcsec  = σ_HA · dRA_arcsec
dDec_arcsec = dN_arcsec
```

Pass `(dHA_arcsec, dDec_arcsec)` to
[`SwopeTelescope.set_offset`](chimera-swope/chimera_swope/instruments/swopetelescope.py#L63-L69)
which forwards to
[`SwopeTCS.set_offset(ha, dec)`](chimera-swope/chimera_swope/util/swope/tcs/swope_tcs.py#L162-L165).

## Centroiding policy (`centroiding.py`)

```python
class CentroidQA(IntEnum):
    OK         = 0   # usable for the workflow
    UNRELIABLE = 1   # orchestrator refuses to advance
```

Cut a `STAMP_BOX_PIX = 21` stamp around the seed pixel; SATURATE from FITS header
(fallback `detector.saturate_default`); mask `≥ SATURATION_FRACTION · SATURATE`. Run
`photutils.centroid_2dg` on the masked stamp. The flag is `OK` when (a) the fit
converges with `1σ_fit < LINEAR_SIGMA_MAX_PIX` and (b) the central pixel is unmasked or
≤25 % of the inner 9×9 is saturated AND the centroid lands > 2 px inside the
unsaturated annulus. Otherwise `UNRELIABLE`.

(If a future operator wants to distinguish "linear" from "saturated-recoverable" for
diagnostics, split the enum then; today both states act identically.)

Returns `CentroidResult(x, y, sigma, qa, n_saturated)`. Seeds come from
`Ds9AutoDisplay.get_two_seeds()` — exposes the existing `imexam` round-trip already
present at [ds9autodisplay.py:58-65](chimera-swope/chimera_swope/controllers/ds9autodisplay.py#L58-L65)
without the PA computation — or from DAOStarFinder when the operator opts for
"auto-detect" (existing pattern in
[ds9autodisplay.py:68-98](chimera-swope/chimera_swope/controllers/ds9autodisplay.py#L68-L98)).

## GUI integration

A new top-level NiceGUI tab `"Slit Alignment"` is added to
[ui.py:434-547](chimera-swope/chimera_swope/cli/ui.py#L434-L547). It hosts a panel
rendered by `slit_alignment_panel.render(state, proxies, bus, calibration_path)` with
the four sub-panels from HSAT §5:

```
Slit Alignment tab
├─ Field-input panel
│    Star A RA / Dec / equinox       Star B RA / Dec / equinox
│    Slit (dropdown from calibration.slits)
│    Star A target column X_T  (or "use calibrated slit center")
│    Calibration file path  [Reload]
│    [x] Slit-out confirmation image before Step 6   ← bool from §3
│    Exposure time (s)
├─ Workflow stepper (ui.stepper, 7 steps with status icons; Run / Pause / Abort)
├─ Telemetry  (1-Hz timer like ui.py:583 — RA, Dec, HA, rotator, slit, last QA)
└─ Log panel (ui.log; same content also written to disk via Python logging)
```

DS9 stays as the image viewer. Two new methods on `Ds9AutoDisplay`:

- `get_two_seeds() -> [(x1, y1), (x2, y2)]` — operator clicks two points in DS9 (wraps
  the `imexam` round-trip already present in `get_pa(detect_stars=False)`).
- `draw_regions(specs)` / `clear_overlays()` — thin wrapper over the existing
  [region command at line 92](chimera-swope/chimera_swope/controllers/ds9autodisplay.py#L92).
  `specs` is a list of dicts like `{"shape": "point", "x": …, "y": …, "color": "red"}`;
  the panel composes calls for CoR, slit trace, target points.
- `centroid_at(seed_xy) -> CentroidResult` — calls the new `centroiding` module.

## Workflow orchestrator (`orchestrator.py`)

```python
class Step(IntEnum):
    ACQUIRE_AND_PLACE_A_AT_COR = 1   # HSAT step 1
    ROTATE_TO_PA_AB              = 2  # HSAT step 2
    TRANSLATE_A_TO_X_T           = 3  # HSAT step 3
    INSERT_SLIT                  = 4  # HSAT step 4
    SLIT_IN_CONFIRMATION         = 5  # HSAT step 5 (calibrated trace; no edge re-fit in v1)
    SOLVE_AND_OFFSET             = 6  # HSAT step 6
    VERIFY                       = 7  # HSAT step 7
```

`AlignmentEngine(telescope, rotator, slit_wheel, camera, ds9, calibration, on_log)`
exposes `async run(target: AlignmentTarget, *, use_slit_out_confirmation: bool) -> RunReport`.
Each step is `async def step_<name>(self) -> StepResult`; hardware calls go through
`await run.io_bound(proxy.method, ...)` (NiceGUI pattern from
[ui.py:278](chimera-swope/chimera_swope/cli/ui.py#L278)). Aborts checked between steps
via `asyncio.Event`.

Step-6 strategy is the single bool `use_slit_out_confirmation`:

- `True` (default) — at the end of step 3, command `slit_wheel.set_filter("Full Field")`,
  take an exposure, centroid both A and B; cache `pA, pB` for step 6's full 3-DOF solve.
- `False` — skip the extra exposure; step 6 solves only `(Δx, Δy)` from A's slit-in
  centroid and trusts the calibrated rotator (Δθ ≡ 0).

Step 5 in v1 takes the slit-in confirmation image, optionally overlays the calibrated
slit trace on DS9, and prepares targets `tA, tB` from the calibration trace (no
in-workflow edge re-fit).

Sanity gates per HSAT §4.6:
- centroid QA must be `OK`;
- after coarse rotation, residual PA ≤ 0.5°;
- `|Δx,Δy|` ≤ `SANITY_MAX_DXDY_ARCSEC` and `|Δθ|` ≤ `SANITY_MAX_DTHETA_DEG`
  before commanding (warn + confirm in GUI if exceeded);
- final verification residual ≤ 1 px on each constrained quantity, else surface the
  residual and let the operator click Run again (no automatic retry loop in v1).

## Files modified / created

Modified:
- [chimera-swope/chimera_swope/cli/ui.py](chimera-swope/chimera_swope/cli/ui.py) — add new tab.
- [chimera-swope/chimera_swope/controllers/ds9autodisplay.py](chimera-swope/chimera_swope/controllers/ds9autodisplay.py) — add helpers above.

Created (paths under `/Users/william/workspace/chimera/chimera-swope/`):
- `chimera_swope/util/slit_alignment/{__init__,calibration,geometry,centroiding,small_motion,offsets,orchestrator}.py`
- `chimera_swope/cli/slit_alignment_panel.py`
- `etc/slit_alignment_calibration.example.toml`
- `scripts/slit_alignment/calibrate_cor.py`
- `scripts/slit_alignment/CALIBRATION.md`
- `tests/chimera_swope/slit_alignment/test_*.py`
- `tests/chimera_swope/data/slit_alignment/{synthetic_truth.toml, canned_frames/}`

Reused (unchanged):
- [SwopeTelescope.set_offset](chimera-swope/chimera_swope/instruments/swopetelescope.py#L63-L69),
  [SwopeRotator.move_to / move_by](chimera-swope/chimera_swope/instruments/swoperotator.py#L24-L34),
  [HenriettaCamera.expose](chimera-swope/chimera_swope/instruments/henriettainstrument.py#L146-L158),
  [HenriettaSlitWheel.set_filter](chimera-swope/chimera_swope/instruments/henriettainstrument.py#L84-L86).
- [chimera.util.position.Position.from_ra_dec / to_epoch](chimera/src/chimera/util/position.py#L94-L344) for parsing & precession.
- [chimera.util.coord.CoordUtil.gcdist](chimera/src/chimera/util/coord.py#L353-L372) for haversine.
- [photutils centroid + DAOStarFinder usage pattern](chimera-swope/chimera_swope/controllers/ds9autodisplay.py#L68-L98).

## Test scenarios

All pure-math tests run without `pytest.mark.hardware` and without instrument
connectivity. Hardware tests carry the marker and are skipped by default
(per [pyproject.toml:42-47](chimera-swope/pyproject.toml#L42-L47)).

### Geometry (`test_geometry.py`)
- `test_pa_axis_aligned` — A=(0,0), B=(0, +1°) → PA = 0°.
- `test_pa_due_east` — at δ=30°, B due east of A → PA = 90°.
- `test_pa_45_degrees` — synthetic A,B with known answer.
- `test_separation_haversine_uses_gcdist` — compare against
  `CoordUtil.gcdist` for two coordinates with arc-second separation.
- `test_slit_trace_evaluation` — given `(y0, m, x_ref)`,
  `y_slit(x_ref) == y0`, `y_slit(x_ref + 100) == y0 + 100·m`.
- `test_rotation_about_cor_preserves_distance` — rotate `(p − c)` by Δθ, verify
  `‖p − c‖` invariant.

### Step 6 solver (`test_small_motion.py`)
- `test_pure_translation_recovers_dxdy` — truth Δθ=0, residual ≤ 1e-9 px.
- `test_pure_rotation_recovers_dtheta` — truth Δx=Δy=0, Δθ=0.5°.
- `test_combined_small_motion_residual_below_0_05_pix` — random small motion within
  the linearization range.
- `test_raises_when_linearization_invalid` — Δθ=2° truth; expect `AlignmentError`
  because linearized residual exceeds tol (operator must recalibrate, not iterate).
- `test_solver_raises_on_singular_geometry` — A and B coincident.

### Detector → sky offsets (`test_offsets.py`)
- `test_pa_zero_dx_pos_is_east` — `(dx=10, dy=0, phi=0)` → `dE = +10·p`, `dN = 0`,
  `dHA = −dE/cos δ`.
- `test_pa_90_swaps_axes` — at PA=90°, +Δx maps to +Δδ.
- `test_pa_180_flips_signs` — at PA=180°, +Δx maps to −Δα·cosδ.
- `test_dec_cosine_factor` — same `dE_arcsec` at δ=0° and δ=60° produces 2× ΔRA at δ=60°.
- `test_ra_to_ha_sign_constant` — fixture from `data/synthetic_truth.toml`; flipping
  `ra_to_ha_sign` makes the test fail (canary for §10 calibration).

### Calibration (`test_calibration.py`)
- `test_load_example_toml_round_trip`.
- `test_missing_slit_raises_value_error`.
- `test_invalid_sign_constant_raises` — values must be ±1.
- `test_step6_default_strategy_round_trip` — `use_slit_out_confirmation` parses as bool.

### Centroiding (`test_centroiding.py`)
- `test_clean_2d_gaussian_returns_OK` — synthetic 2-D Gaussian array, fit recovers
  centre to 0.05 px, QA=OK.
- `test_one_saturated_central_pixel_returns_OK` — small saturation tolerated.
- `test_heavily_saturated_returns_UNRELIABLE` — central 9×9 saturated.

### Orchestrator integration (`test_orchestrator.py`, no hardware marker)
Fakes for telescope/rotator/camera/slit/ds9 in `tests/.../fakes.py`. `FakeCamera`
generates a FITS array on the fly with two Gaussians injected at controllable pixel
positions (the truth state is propagated as the fake telescope/rotator records
incoming offsets and updates the simulated frame).

- `test_full_seven_step_run` — parametrize over `use_slit_out_confirmation` ∈ {True, False};
  from a known sky-truth setup, drive through all 7 steps and assert recorded
  `set_offset` and `move_to` calls match truth to ≤ 0.05″.
- `test_aborts_when_centroid_unreliable` — inject a saturated A; assert engine halts
  with `AlignmentError` at step 1.
- `test_sanity_gate_blocks_large_step6_correction` — synthetic miscalibration so
  Δθ exceeds `SANITY_MAX_DTHETA_DEG`; assert engine raises `AlignmentError` unless
  `confirm_large=True`.

### Hardware (`test_hardware.py`, `pytestmark = pytest.mark.hardware`)
- `test_dry_run_steps_1_through_5_against_real_proxies` — `engine.dry_run=True`
  (suppress `set_offset` and `move_to` commits); asserts every proxy call returns cleanly.

## §10 — On-sky calibration plan

`slit_alignment_calibration.toml` is only as good as the constants you measure for it.
The synthetic test fixture (per the user's choice) verifies the *math* against a chosen
sign basis, but the *truth* must come from the sky.

### `scripts/slit_alignment/calibrate_cor.py` (the only Day-1 script)

The center of rotation is the only constant whose calibration is non-trivial enough to
warrant a dedicated script.

- Procedure: take 4 frames of the same field at rotator angles 0°, 90°, 180°, 270°.
  Detect a bright star in each (DAOStarFinder), fit the circle that those four detector
  positions trace; centre is `(X_C, Y_C)`.
- Output: writes `[center_of_rotation]` block back into the TOML (or prints a patch).
- Sanity check inside the script: residual radius scatter ≤ 0.5 px.
- CLI: `python -m scripts.slit_alignment.calibrate_cor F0.fits F90.fits F180.fits F270.fits --update etc/slit_alignment_calibration.toml`.

### `scripts/slit_alignment/CALIBRATION.md` (procedure doc for the rest)

Markdown checklist that an operator follows on a calibration night. Each section ends
with the TOML keys to update by hand.

1. **Plate scale** — frame an open cluster; pick 6 well-isolated unsaturated stars;
   cross-match to Gaia DR3 with astropy; write the median (sky-sep)/(pixel-sep) into
   `[detector] plate_scale_arcsec_per_pix`. Single astropy block; no script needed.
2. **Slit traces** — with each slit inserted, take a continuum lamp; fit slit edges per
   row interactively in DS9 or with a one-off astropy snippet; fit a line
   `y = y0 + m·(x − x_ref)` to the centerline; record per-slit
   `(theta_slit_deg, y0, m, x_ref, half_width_pix)`.
3. **Sign-convention bring-up** — run one alignment on a known visual binary with all
   four ±1 constants set to +1. Observe which axis goes the wrong way; flip the
   corresponding constant; repeat until residuals shrink monotonically. Three iterations
   maximum (16 combinations, but in practice only one or two flips are needed).

Re-running these procedures on a calibration night reproduces the entire
`slit_alignment_calibration.toml` from raw frames.

## Verification

End-to-end checks before declaring done:

1. **Pure math passes offline**: `pytest tests/chimera_swope/slit_alignment/ -m "not hardware"`
   green.
2. **Orchestrator integration with fakes**: same command runs `test_orchestrator.py`
   without hardware and asserts truth recovery ≤ 0.05″.
3. **Calibration round-trip**: `python -m chimera_swope.util.slit_alignment.calibration etc/slit_alignment_calibration.example.toml` loads without error.
4. **GUI smoke test**: `chimera-ui` opens, the new "Slit Alignment" tab renders, the
   slit dropdown is populated from the calibration file, and clicking through Run /
   Pause / Abort with the dry-run flag set produces log entries without raising.
5. **Hardware dry-run** (on a clear night, telescope on a known field):
   `pytest --hardware tests/chimera_swope/slit_alignment/test_hardware.py` green.
6. **On-sky acceptance** (HSAT §8): run the full procedure on a calibration star pair
   under varied airmass and PA; end residuals ≤ 1 px on each constrained quantity for
   N consecutive trials. Audit log on disk reproduces the session offline.

## Critical files (top of read list)

- [chimera-swope/chimera_swope/cli/ui.py](chimera-swope/chimera_swope/cli/ui.py) — tab
  registration, NiceGUI patterns, proxy plumbing.
- [chimera-swope/chimera_swope/controllers/ds9autodisplay.py](chimera-swope/chimera_swope/controllers/ds9autodisplay.py)
  — SAMP wiring and the existing PA/centroid path being replaced.
- [chimera-swope/chimera_swope/instruments/swopetelescope.py](chimera-swope/chimera_swope/instruments/swopetelescope.py)
  / [util/swope/tcs/swope_tcs.py](chimera-swope/chimera_swope/util/swope/tcs/swope_tcs.py)
  — TCS offset surface (HA, Dec arcsec).
- [chimera-swope/chimera_swope/instruments/swoperotator.py](chimera-swope/chimera_swope/instruments/swoperotator.py)
  — rotator API (deg).
- [chimera-swope/chimera_swope/instruments/henriettainstrument.py](chimera-swope/chimera_swope/instruments/henriettainstrument.py)
  — camera + slit-wheel API.
- [chimera/src/chimera/util/position.py](chimera/src/chimera/util/position.py)
  / [util/coord.py](chimera/src/chimera/util/coord.py) — coordinate parsing & haversine.
- [chimera-swope/tests/chimera_swope/test_filterwheels.py](chimera-swope/tests/chimera_swope/test_filterwheels.py)
  — slit-name list + pytest-fixture pattern to mirror.
