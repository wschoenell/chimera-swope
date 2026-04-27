"""HSAT 7-step alignment workflow orchestrator.

Drives the seven steps from the plan against duck-typed proxies for the
telescope, rotator, slit wheel, camera, and DS9 controller. Math leaves
(geometry, small_motion, offsets, centroiding) carry the on-sky and
detector-plane logic; this module strings them together into an
asyncio-driven state machine with sanity gates between steps.

Hardware calls go through ``asyncio.to_thread`` so the engine can be driven
from a NiceGUI button without blocking the event loop. Tests drive it from
a sync ``asyncio.run`` against in-memory fakes.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Protocol

import numpy as np
from astropy.io import fits
from chimera.core.proxy import Proxy

from chimera_swope.util.slit_alignment.calibration import Calibration
from chimera_swope.util.slit_alignment.centroiding import (
    CentroidQA,
    CentroidResult,
    centroid_star,
)
from chimera_swope.util.slit_alignment.geometry import (
    pa_from_pixel_offset,
    rotate_about,
)
from chimera_swope.util.slit_alignment.offsets import detector_to_telescope_offset
from chimera_swope.util.slit_alignment.small_motion import solve_correction

SOLVER_TOL_ARCSEC = 0.10
SANITY_MAX_DXDY_ARCSEC = 5.0
SANITY_MAX_DTHETA_DEG = 0.5
EPS_COR_PIX = 5.0
VERIFY_TOL_PIX = 1.0


def _supports_set_offset(telescope: Any) -> bool:
    # chimera Proxy objects expose every attribute as a ProxyMethod, so a plain
    # hasattr() check always returns True even for instruments that don't
    # implement set_offset (e.g. chimera-framework's FakeTelescope). Use the
    # bus-aware features() probe for proxies and fall back to hasattr for plain
    # in-memory test fakes.
    if isinstance(telescope, Proxy):
        return bool(telescope.features("SwopeTelescope"))
    return hasattr(telescope, "set_offset")


class AlignmentError(Exception):
    """Sanity-gate or precondition failure during alignment."""


class Step(IntEnum):
    ACQUIRE_AND_PLACE_A_AT_COR = 1
    ROTATE_TO_PA_AB = 2
    TRANSLATE_A_TO_X_T = 3
    INSERT_SLIT = 4
    SLIT_IN_CONFIRMATION = 5
    SOLVE_AND_OFFSET = 6
    VERIFY = 7


@dataclass(frozen=True)
class AlignmentTarget:
    slit_name: str
    seed_a_pix: tuple[
        float, float
    ]  # operator's DS9 click on A in the acquisition frame
    seed_b_pix: tuple[float, float]  # operator's DS9 click on B in the same frame
    target_column_x: float | None = None  # X_T; None -> slit center column


@dataclass(frozen=True)
class StepResult:
    step: Step
    ok: bool
    message: str
    data: dict[str, Any]


@dataclass
class RunReport:
    steps: list[StepResult] = field(default_factory=list)
    final_residual_arcsec: float | None = None


class _Telescope(Protocol):
    def get_position_ra_dec(self) -> tuple[float, float]: ...  # (ra_hours, dec_deg)
    def set_offset(self, ha_arcsec: float, dec_arcsec: float) -> Any: ...


class _Rotator(Protocol):
    def get_position(self) -> float: ...
    def move_to(self, angle_deg: float) -> Any: ...


class _SlitWheel(Protocol):
    def set_filter(self, name: str) -> Any: ...


class _Camera(Protocol):
    def expose(self, request: Any) -> Any: ...  # ImageRequest -> tuple[str, ...]


class _Ds9(Protocol):
    def get_two_seeds(self) -> list[tuple[float, float]]: ...
    def draw_regions(self, specs: list[dict]) -> Any: ...
    def clear_overlays(self) -> Any: ...


class AlignmentEngine:
    def __init__(
        self,
        *,
        telescope: _Telescope,
        rotator: _Rotator,
        slit_wheel: _SlitWheel,
        camera: _Camera,
        ds9: _Ds9,
        calibration: Calibration,
        on_log: Callable[[str], None] | None = None,
        on_step: Callable[["StepResult"], None] | None = None,
        dry_run: bool = False,
        slit_out_filter_name: str = "Full Field",
        exptime_sec: float = 5.0,
        max_offset_arcsec: float = 600.0,
    ) -> None:
        self.telescope = telescope
        self.rotator = rotator
        self.slit_wheel = slit_wheel
        self.camera = camera
        self.ds9 = ds9
        self.cal = calibration
        self.on_log = on_log or (lambda _msg: None)
        self.on_step = on_step or (lambda _result: None)
        self.dry_run = dry_run
        self.slit_out_filter_name = slit_out_filter_name
        self.exptime_sec = exptime_sec
        # Hard cap on any single commanded offset. Step 1 and step 3 don't
        # use SANITY_MAX_DXDY_ARCSEC because that gate is for the small
        # Step-6 correction; here we just guard against runaway centroids
        # in unrealistic frames (e.g. FakeCamera) blowing the telescope
        # out of legal range.
        self.max_offset_arcsec = max_offset_arcsec

        self.report = RunReport()
        # Cached state across steps:
        self._pa_after_rotate: float | None = None
        # Predicted current detector pixel positions of A and B. Initialised
        # from the target seeds at run() start; updated after each commanded
        # offset/rotation so the next step has a "close enough" seed for
        # centroid_2dg to converge from.
        self._a_predicted: tuple[float, float] | None = None
        self._b_predicted: tuple[float, float] | None = None
        self._slit_out_centroids: tuple[CentroidResult, CentroidResult] | None = None

    # ---- public entry point ------------------------------------------------

    async def run(
        self, target: AlignmentTarget, *, use_slit_out_confirmation: bool | None = None
    ) -> RunReport:
        if use_slit_out_confirmation is None:
            use_slit_out_confirmation = self.cal.step6.use_slit_out_confirmation

        # Bootstrap the prediction cache from the operator's pre-collected seeds.
        self._a_predicted = target.seed_a_pix
        self._b_predicted = target.seed_b_pix
        self._pa_after_rotate = None
        self._slit_out_centroids = None

        await self._step_acquire_and_place_a_at_cor(target)
        await self._step_rotate_to_pa_ab(target)
        await self._step_translate_a_to_x_t(target, use_slit_out_confirmation)
        await self._step_insert_slit(target)
        await self._step_slit_in_confirmation(target)
        await self._step_solve_and_offset(target, use_slit_out_confirmation)
        await self._step_verify(target)
        return self.report

    # ---- step bodies -------------------------------------------------------

    async def _step_acquire_and_place_a_at_cor(self, target: AlignmentTarget) -> None:
        path = await self._expose("acquire_A")
        cent_a = self._centroid(path, self._a_predicted)
        self._gate_centroid(cent_a, "A")

        cor = self.cal.center_of_rotation
        dx = cor.x_c - cent_a.x
        dy = cor.y_c - cent_a.y
        residual_pix = float(np.hypot(dx, dy))
        if residual_pix > EPS_COR_PIX:
            await self._send_offset_from_dxdy(dx, dy)
            if not self.dry_run:
                # After commanding the offset, both A and B translate by (dx, dy)
                # in the detector frame (telescope moves the field). In dry_run
                # the world doesn't move, so leave predictions where they are
                # so subsequent centroids still find the actual stars.
                self._a_predicted = (cor.x_c, cor.y_c)
                self._apply_translation_to_b_prediction(dx, dy)
        else:
            # No offset commanded; snap A's prediction to where we measured it.
            self._a_predicted = (cent_a.x, cent_a.y)
        self._record(
            Step.ACQUIRE_AND_PLACE_A_AT_COR,
            ok=True,
            message=f"A centroid {cent_a.x:.2f},{cent_a.y:.2f}; placed at CoR (Δ={residual_pix:.2f}px)",
            data={"a_x": cent_a.x, "a_y": cent_a.y, "residual_pix": residual_pix},
        )

    async def _step_rotate_to_pa_ab(self, target: AlignmentTarget) -> None:
        # Compute on-sky PA(A→B) from the predicted pixel positions and the
        # rotator's current sky orientation. This is invariant under step 1's
        # translation, so the cached predictions are valid.
        rot_now = float(await asyncio.to_thread(self.rotator.get_position))
        sigma_rot = self.cal.sign_conventions.rotator_sign
        phi_now = rot_now * sigma_rot
        pa_ab = pa_from_pixel_offset(self._a_predicted, self._b_predicted, phi_now)

        slit = self.cal.slit(target.slit_name)
        # Rotator command angle puts the slit (along detector +x with calibrated
        # tilt θ_slit) parallel to the on-sky A→B vector. The +90° converts
        # from "PA of detector +y" (the rotator's natural angle) to the angle
        # that lays detector +x along PA(A→B) on sky.
        commanded = sigma_rot * (pa_ab + 90.0 - slit.theta_slit_deg)
        await self._move_rotator(commanded)
        if not self.dry_run:
            # New on-sky PA of detector +y, used as phi_deg for subsequent
            # detector_to_telescope_offset calls.
            self._pa_after_rotate = commanded * sigma_rot
            # Field rotation in the detector frame: stars rotate by
            # -(commanded - rot_now)·σ_rot about the CoR. Update predictions.
            delta = (commanded - rot_now) * sigma_rot
            self._apply_rotation_to_predictions(delta)

        self._record(
            Step.ROTATE_TO_PA_AB,
            ok=True,
            message=f"PA(A→B)={pa_ab:.3f}°; rotator commanded to {commanded:.3f}°",
            data={"pa_ab": pa_ab, "rotator_commanded": commanded, "phi_now": phi_now},
        )

    async def _step_translate_a_to_x_t(
        self, target: AlignmentTarget, use_slit_out_confirmation: bool
    ) -> None:
        path = await self._expose("translate_A")
        cent_a = self._centroid(path, self._a_predicted)
        self._gate_centroid(cent_a, "A")

        slit = self.cal.slit(target.slit_name)
        x_t = (
            target.target_column_x
            if target.target_column_x is not None
            else slit.x_ref_pix
        )
        target_y = slit.y_slit(x_t)
        dx = x_t - cent_a.x
        dy = target_y - cent_a.y
        await self._send_offset_from_dxdy(dx, dy)
        if not self.dry_run:
            # Update predictions to post-offset positions.
            self._a_predicted = (x_t, target_y)
            self._apply_translation_to_b_prediction(dx, dy)

        self._slit_out_centroids = None
        if use_slit_out_confirmation:
            # Take a slit-out exposure and centroid both A and B; cache for Step 6.
            # The predictions are good seeds for centroid_2dg.
            await self._set_slit(self.slit_out_filter_name)
            slit_out_path = await self._expose("slit_out_AB")
            ca = self._centroid(slit_out_path, self._a_predicted)
            cb = self._centroid(slit_out_path, self._b_predicted)
            self._gate_centroid(ca, "A (slit-out)")
            self._gate_centroid(cb, "B (slit-out)")
            self._slit_out_centroids = (ca, cb)
            # Snap predictions to measured positions.
            self._a_predicted = (ca.x, ca.y)
            self._b_predicted = (cb.x, cb.y)

        self._record(
            Step.TRANSLATE_A_TO_X_T,
            ok=True,
            message=f"A → ({x_t:.1f}, {target_y:.2f}); slit-out confirmation: {use_slit_out_confirmation}",
            data={"x_t": x_t, "target_y": target_y, "applied_dx": dx, "applied_dy": dy},
        )

    async def _step_insert_slit(self, target: AlignmentTarget) -> None:
        await self._set_slit(target.slit_name)
        self._record(
            Step.INSERT_SLIT,
            ok=True,
            message=f"slit inserted: {target.slit_name}",
            data={},
        )

    async def _step_slit_in_confirmation(self, target: AlignmentTarget) -> None:
        path = await self._expose("slit_in_confirm")
        # v1: use the calibrated trace as the alignment reference (no in-workflow
        # edge re-fit). The image is just a sanity check that the slit moved in.
        slit = self.cal.slit(target.slit_name)
        await self._draw_overlays(slit, target)
        self._record(
            Step.SLIT_IN_CONFIRMATION,
            ok=True,
            message="slit-in confirmation captured; using calibrated trace",
            data={"path": path},
        )

    async def _step_solve_and_offset(
        self, target: AlignmentTarget, use_slit_out_confirmation: bool
    ) -> None:
        slit = self.cal.slit(target.slit_name)
        x_t = (
            target.target_column_x
            if target.target_column_x is not None
            else slit.x_ref_pix
        )
        cor_xy = (
            self.cal.center_of_rotation.x_c,
            self.cal.center_of_rotation.y_c,
        )

        if use_slit_out_confirmation and self._slit_out_centroids is not None:
            ca, cb = self._slit_out_centroids
            # tb preserves B's offset from A under the rigid correction; the
            # solver then has a self-consistent system and the residual is
            # third-order in Δθ. Computing tb from cb's pre-correction column
            # would over-constrain the 3-DOF solve.
            t_a = (x_t, slit.y_slit(x_t))
            tb_x = x_t + (cb.x - ca.x)
            t_b = (tb_x, slit.y_slit(tb_x))
            corr = solve_correction(
                (ca.x, ca.y),
                (cb.x, cb.y),
                t_a,
                t_b,
                cor_xy,
                plate_scale_arcsec_per_pix=self.cal.detector.plate_scale_arcsec_per_pix,
                tol_arcsec=SOLVER_TOL_ARCSEC,
            )
            self._gate_correction(corr)
            await self._send_offset_from_dxdy(corr.dx_pix, corr.dy_pix)
            await self._move_rotator_by(corr.dtheta_deg)
            if not self.dry_run:
                # Update predictions: translation by (dx, dy) and rotation by dtheta.
                self._apply_translation_to_predictions(corr.dx_pix, corr.dy_pix)
                self._apply_rotation_to_predictions(corr.dtheta_deg)
            self._record(
                Step.SOLVE_AND_OFFSET,
                ok=True,
                message=(
                    f"3-DOF solve: Δx={corr.dx_pix:.2f}px Δy={corr.dy_pix:.2f}px "
                    f'Δθ={corr.dtheta_deg:.4f}° residual={corr.residual_arcsec:.4f}"'
                ),
                data={
                    "dx_pix": corr.dx_pix,
                    "dy_pix": corr.dy_pix,
                    "dtheta_deg": corr.dtheta_deg,
                    "residual_arcsec": corr.residual_arcsec,
                },
            )
        else:
            # Weakened: solve only (Δx, Δy) using A's slit-in centroid.
            slit_in_path = await self._expose("solve_dxdy_only")
            ca = self._centroid(slit_in_path, self._a_predicted)
            self._gate_centroid(ca, "A")
            dx = x_t - ca.x
            dy = slit.y_slit(x_t) - ca.y
            await self._send_offset_from_dxdy(dx, dy)
            if not self.dry_run:
                self._a_predicted = (x_t, slit.y_slit(x_t))
                self._apply_translation_to_b_prediction(dx, dy)
            self._record(
                Step.SOLVE_AND_OFFSET,
                ok=True,
                message=f"weakened solve (no Δθ): Δx={dx:.2f}px Δy={dy:.2f}px",
                data={"dx_pix": dx, "dy_pix": dy, "dtheta_deg": 0.0},
            )

    async def _step_verify(self, target: AlignmentTarget) -> None:
        path = await self._expose("verify")
        cent_a = self._centroid(path, self._a_predicted)
        self._gate_centroid(cent_a, "A")

        slit = self.cal.slit(target.slit_name)
        x_t = (
            target.target_column_x
            if target.target_column_x is not None
            else slit.x_ref_pix
        )
        residual_x = abs(cent_a.x - x_t)
        residual_y = abs(cent_a.y - slit.y_slit(x_t))
        residual_pix = float(np.hypot(residual_x, residual_y))
        residual_arcsec = residual_pix * self.cal.detector.plate_scale_arcsec_per_pix
        self.report.final_residual_arcsec = residual_arcsec

        ok = residual_x <= VERIFY_TOL_PIX and residual_y <= VERIFY_TOL_PIX
        self._record(
            Step.VERIFY,
            ok=ok,
            message=(
                f"residuals Δx={residual_x:.2f}px Δy={residual_y:.2f}px "
                f'({residual_arcsec:.3f}")'
            ),
            data={
                "residual_x_pix": residual_x,
                "residual_y_pix": residual_y,
                "residual_arcsec": residual_arcsec,
            },
        )

    # ---- helpers -----------------------------------------------------------

    def _centroid(self, fits_path: str, seed_xy: tuple[float, float]) -> CentroidResult:
        with fits.open(fits_path) as hdul:
            data = np.asarray(hdul[0].data, dtype=float)
            saturate = float(
                hdul[0].header.get("SATURATE", self.cal.detector.saturate_default)
            )
        cc = self.cal.centroiding
        return centroid_star(
            data,
            seed_xy,
            saturate=saturate,
            stamp_box_pix=cc.stamp_box_pix,
            saturation_fraction=cc.saturation_fraction,
            linear_sigma_max_pix=cc.linear_sigma_max_pix,
        )

    def _gate_centroid(self, cent: CentroidResult, label: str) -> None:
        if cent.qa != CentroidQA.OK:
            raise AlignmentError(f"centroid for {label} flagged UNRELIABLE: {cent}")

    def _gate_correction(self, corr) -> None:
        p = self.cal.detector.plate_scale_arcsec_per_pix
        d_arcsec = float(np.hypot(corr.dx_pix, corr.dy_pix)) * p
        if d_arcsec > SANITY_MAX_DXDY_ARCSEC:
            raise AlignmentError(
                f'step-6 |Δx,Δy|={d_arcsec:.2f}" exceeds sanity limit '
                f'{SANITY_MAX_DXDY_ARCSEC}"'
            )
        if abs(corr.dtheta_deg) > SANITY_MAX_DTHETA_DEG:
            raise AlignmentError(
                f"step-6 |Δθ|={abs(corr.dtheta_deg):.3f}° exceeds sanity limit "
                f"{SANITY_MAX_DTHETA_DEG}°"
            )

    async def _send_offset_from_dxdy(self, dx_pix: float, dy_pix: float) -> None:
        # Use the on-sky PA after rotation; if step 1 hasn't rotated yet, derive
        # phi from the rotator's current angle.
        if self._pa_after_rotate is not None:
            phi_deg = self._pa_after_rotate
        else:
            rot = float(await asyncio.to_thread(self.rotator.get_position))
            phi_deg = rot * self.cal.sign_conventions.rotator_sign
        # Pull the field's pointing dec for the cos(δ) factor. Per HSAT §11
        # the half-FoV uncertainty is ≤0.21% on cos(δ) at every Henrietta dec,
        # so we don't bother with per-star fine corrections.
        dec_deg = await self._pointing_dec_deg()
        offs = detector_to_telescope_offset(
            dx_pix=dx_pix,
            dy_pix=dy_pix,
            phi_deg=phi_deg,
            dec_deg=dec_deg,
            signs=self.cal.sign_conventions,
            plate_scale_arcsec_per_pix=self.cal.detector.plate_scale_arcsec_per_pix,
        )
        magnitude = float(np.hypot(offs.dha_arcsec, offs.ddec_arcsec))
        if magnitude > self.max_offset_arcsec:
            raise AlignmentError(
                f'refusing to command offset of {magnitude:.1f}" '
                f'(>{self.max_offset_arcsec:.0f}" sanity cap); '
                "centroid almost certainly latched onto noise — "
                "verify DS9 seed and exposure quality before retrying."
            )
        if self.dry_run:
            self.on_log(
                f'[dry_run] set_offset(ha={offs.dha_arcsec:.3f}", '
                f'dec={offs.ddec_arcsec:.3f}")'
            )
            return
        if _supports_set_offset(self.telescope):
            await asyncio.to_thread(
                self.telescope.set_offset, offs.dha_arcsec, offs.ddec_arcsec
            )
            self.on_log(
                f'set_offset(ha={offs.dha_arcsec:.3f}", dec={offs.ddec_arcsec:.3f}")'
            )
        else:
            # Chimera's standard TelescopeBase.move_offset takes ΔRA, not ΔHA.
            dra = offs.dha_arcsec / self.cal.sign_conventions.ra_to_ha_sign
            await asyncio.to_thread(self.telescope.move_offset, dra, offs.ddec_arcsec)
            self.on_log(f'move_offset(ra={dra:.3f}", dec={offs.ddec_arcsec:.3f}")')

    async def _move_rotator(self, angle_deg: float) -> None:
        if not self.dry_run:
            await asyncio.to_thread(self.rotator.move_to, angle_deg)
        self.on_log(f"rotator.move_to({angle_deg:.3f}°)")

    async def _move_rotator_by(self, delta_deg: float) -> None:
        current = float(await asyncio.to_thread(self.rotator.get_position))
        await self._move_rotator(current + delta_deg)

    async def _set_slit(self, name: str) -> None:
        if not self.dry_run:
            await asyncio.to_thread(self.slit_wheel.set_filter, name)
        self.on_log(f"slit_wheel.set_filter({name!r})")

    async def _expose(self, object_name: str) -> str:
        from chimera.controllers.imageserver.imagerequest import ImageRequest

        request = ImageRequest(
            exptime=self.exptime_sec,
            type="object",
            object_name=object_name,
            frames=1,
        )
        result = await asyncio.to_thread(self.camera.expose, request)
        # CameraBase.expose returns an iterable of frame identifiers; each
        # frame is typically a comma-joined "path,http_url" pair when the
        # ImageServer is registered. Prefer the local on-disk path so we
        # don't have to refetch over HTTP.
        if not result:
            raise AlignmentError("camera.expose returned no frames")
        path = self._resolve_local_path(str(result[0]))
        self.on_log(f"camera.expose -> {path}")
        return path

    @staticmethod
    def _resolve_local_path(raw: str) -> str:
        """Pick the local-filesystem entry from a chimera Image.url()
        response. Image stores a comma-separated list of representations
        (file path, registered HTTP URL, etc.); pick the one that exists
        on disk."""
        import os

        candidates = [c.strip() for c in raw.split(",") if c.strip()]
        for c in candidates:
            if c.startswith(("http://", "https://", "file://")):
                continue
            if os.path.exists(c):
                return c
        # Fall back: any candidate that exists, even with a scheme stripped.
        for c in candidates:
            if c.startswith("file://") and os.path.exists(c[len("file://") :]):
                return c[len("file://") :]
        # Last resort: the first candidate (the centroid step will surface
        # the FileNotFoundError).
        return candidates[0] if candidates else raw

    async def _pointing_dec_deg(self) -> float:
        """Field pointing declination in degrees, used for the cos(δ) factor."""
        ra_dec = await asyncio.to_thread(self.telescope.get_position_ra_dec)
        # SwopeTelescope returns (ra_hours, dec_deg). chimera FakeTelescope may
        # return Position/Coord objects; coerce to float degrees.
        dec = ra_dec[1]
        if hasattr(dec, "to_d"):
            dec = float(dec.to_d())
        else:
            dec = float(dec)
        return dec

    def _apply_translation_to_predictions(self, dx: float, dy: float) -> None:
        if self._a_predicted is not None:
            self._a_predicted = (self._a_predicted[0] + dx, self._a_predicted[1] + dy)
        if self._b_predicted is not None:
            self._b_predicted = (self._b_predicted[0] + dx, self._b_predicted[1] + dy)

    def _apply_translation_to_b_prediction(self, dx: float, dy: float) -> None:
        if self._b_predicted is not None:
            self._b_predicted = (self._b_predicted[0] + dx, self._b_predicted[1] + dy)

    def _apply_rotation_to_predictions(self, delta_deg: float) -> None:
        # When the rotator advances by `delta_deg` (in sky-PA terms), the field
        # on the detector rotates by `-delta_deg` about the CoR.
        cor_xy = (self.cal.center_of_rotation.x_c, self.cal.center_of_rotation.y_c)
        if self._a_predicted is not None:
            self._a_predicted = rotate_about(self._a_predicted, cor_xy, -delta_deg)
        if self._b_predicted is not None:
            self._b_predicted = rotate_about(self._b_predicted, cor_xy, -delta_deg)

    async def _draw_overlays(self, slit, target: AlignmentTarget) -> None:
        cor = self.cal.center_of_rotation
        x_t = (
            target.target_column_x
            if target.target_column_x is not None
            else slit.x_ref_pix
        )
        # Slit centerline as a long line through the trace endpoints in pixel range.
        x_lo, x_hi = 1.0, 4096.0
        specs = [
            {"shape": "point", "x": cor.x_c, "y": cor.y_c, "color": "magenta"},
            {
                "shape": "line",
                "x1": x_lo,
                "y1": slit.y_slit(x_lo),
                "x2": x_hi,
                "y2": slit.y_slit(x_hi),
                "color": "cyan",
            },
            {"shape": "point", "x": x_t, "y": slit.y_slit(x_t), "color": "yellow"},
        ]
        await asyncio.to_thread(self.ds9.draw_regions, specs)

    def _record(self, step: Step, *, ok: bool, message: str, data: dict) -> None:
        result = StepResult(step=step, ok=ok, message=message, data=data)
        self.report.steps.append(result)
        self.on_log(f"[{step.name}] {'OK' if ok else 'FAIL'} — {message}")
        try:
            self.on_step(result)
        except (
            Exception
        ):  # pragma: no cover — UI callback failures shouldn't kill the run
            pass
