"""In-memory fakes for the alignment-orchestrator integration test.

Tracks star pixel positions directly in the detector frame and inverts the
orchestrator's own ``detector_to_telescope_offset`` to apply the implied
pixel motion when ``set_offset`` is called. Field rotation rotates the
star positions about the CoR. This sidesteps the full sky→pixel projection
without losing the orchestrator's end-to-end behaviour.
"""

import math
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits

from chimera_swope.util.slit_alignment.calibration import Calibration
from chimera_swope.util.slit_alignment.geometry import rotate_about


@dataclass
class FakeWorld:
    cal: Calibration
    pointing_dec_deg: float
    image_shape: tuple[int, int] = (256, 256)
    star_a_pix: tuple[float, float] = (128.0, 128.0)
    star_b_pix: tuple[float, float] = (140.0, 128.0)
    rotator_angle_deg: float = 0.0  # tracked but not interpreted; passed through.
    slit_in: bool = False
    saturate_a: bool = False
    fits_paths: list[Path] = field(default_factory=list)
    # Records of every commanded offset/rotation/slit move:
    set_offset_log: list[tuple[float, float]] = field(default_factory=list)
    move_to_log: list[float] = field(default_factory=list)
    set_filter_log: list[str] = field(default_factory=list)

    def apply_offset(
        self, ha_arcsec: float, dec_arcsec: float, *, phi_deg: float
    ) -> None:
        """Inverse of detector_to_telescope_offset: derive (dx_pix, dy_pix) and
        translate both stars in the detector frame by it."""
        signs = self.cal.sign_conventions
        p = self.cal.detector.plate_scale_arcsec_per_pix
        phi = math.radians(phi_deg)
        dra_arcsec = ha_arcsec / signs.ra_to_ha_sign
        de = dra_arcsec * math.cos(math.radians(self.pointing_dec_deg))
        dn = dec_arcsec
        sigma_e_dx = de * math.cos(phi) + dn * math.sin(phi)
        sigma_n_dy = -de * math.sin(phi) + dn * math.cos(phi)
        dx_pix = sigma_e_dx / (p * signs.dx_east_sign)
        dy_pix = sigma_n_dy / (p * signs.dy_north_sign)
        ax, ay = self.star_a_pix
        bx, by = self.star_b_pix
        self.star_a_pix = (ax + dx_pix, ay + dy_pix)
        self.star_b_pix = (bx + dx_pix, by + dy_pix)

    def apply_rotator(self, new_angle_deg: float) -> None:
        """Field rotation about the CoR. The change in rotator angle rotates the
        star positions by the negative of that change (so increasing the rotator
        appears as a counter-rotation of the field on the detector)."""
        delta = new_angle_deg - self.rotator_angle_deg
        cor = (self.cal.center_of_rotation.x_c, self.cal.center_of_rotation.y_c)
        self.star_a_pix = rotate_about(self.star_a_pix, cor, -delta)
        self.star_b_pix = rotate_about(self.star_b_pix, cor, -delta)
        self.rotator_angle_deg = new_angle_deg

    def write_fits(self, *, name: str) -> str:
        """Render the current world to a FITS file with two Gaussians at the
        current star pixel positions."""
        h, w = self.image_shape
        yy, xx = np.mgrid[:h, :w]
        sigma = 1.5
        amp = 30000.0
        bkg = 100.0

        ax, ay = self.star_a_pix
        bx, by = self.star_b_pix
        data = (
            amp * np.exp(-((xx - ax) ** 2 + (yy - ay) ** 2) / (2 * sigma**2))
            + amp * np.exp(-((xx - bx) ** 2 + (yy - by) ** 2) / (2 * sigma**2))
            + bkg
        )
        # Saturation injection on A (test fixture)
        if self.saturate_a:
            ay_i, ax_i = int(round(ay)), int(round(ax))
            data[
                max(0, ay_i - 5) : ay_i + 6,
                max(0, ax_i - 5) : ax_i + 6,
            ] = self.cal.detector.saturate_default

        hdu = fits.PrimaryHDU(data=data.astype(np.float32))
        hdu.header["SATURATE"] = self.cal.detector.saturate_default
        path = Path(
            tempfile.NamedTemporaryFile(
                prefix=f"hsat-{name}-", suffix=".fits", delete=False
            ).name
        )
        hdu.writeto(path, overwrite=True)
        self.fits_paths.append(path)
        return str(path)

    def cleanup(self) -> None:
        for p in self.fits_paths:
            try:
                p.unlink()
            except FileNotFoundError:
                pass


class FakeTelescope:
    def __init__(self, world: FakeWorld, get_phi_deg) -> None:
        self.world = world
        self.get_phi_deg = get_phi_deg

    def get_position_ra_dec(self) -> tuple[float, float]:
        # Not used in the pixel-domain fakes; return placeholder.
        return 0.0, self.world.pointing_dec_deg

    def set_offset(self, ha_arcsec: float, dec_arcsec: float) -> Any:
        self.world.set_offset_log.append((ha_arcsec, dec_arcsec))
        self.world.apply_offset(ha_arcsec, dec_arcsec, phi_deg=self.get_phi_deg())


class FakeRotator:
    def __init__(self, world: FakeWorld) -> None:
        self.world = world

    def get_position(self) -> float:
        return self.world.rotator_angle_deg

    def move_to(self, angle_deg: float) -> Any:
        self.world.move_to_log.append(angle_deg)
        self.world.apply_rotator(angle_deg)


class FakeSlitWheel:
    def __init__(self, world: FakeWorld) -> None:
        self.world = world

    def set_filter(self, name: str) -> Any:
        self.world.set_filter_log.append(name)


class FakeCamera:
    """Minimal stand-in matching the chimera CameraBase.expose(ImageRequest)
    contract: returns an iterable of one FITS path."""

    def __init__(self, world: FakeWorld) -> None:
        self.world = world
        self.exposures: list[str] = []

    def expose(self, request: Any = None, **kwargs: Any) -> tuple[str, ...]:
        # request may be an ImageRequest (dict-like) or None; we only need a
        # name for the temp file.
        try:
            object_name = (
                request["object_name"]
                if request
                else kwargs.get("object_name", "frame")
            )
        except Exception:
            object_name = "frame"
        path = self.world.write_fits(name=str(object_name))
        self.exposures.append(path)
        return (path,)


class FakeDs9:
    """Returns the world's truth pixel positions as if the operator clicked
    them in DS9. Order: A then B."""

    def __init__(self, world: FakeWorld) -> None:
        self.world = world
        self.draw_log: list[list[dict]] = []
        self.clear_count = 0

    def get_two_seeds(self) -> list[tuple[float, float]]:
        return [self.world.star_a_pix, self.world.star_b_pix]

    def draw_regions(self, specs: list[dict]) -> Any:
        self.draw_log.append(list(specs))

    def clear_overlays(self) -> Any:
        self.clear_count += 1
