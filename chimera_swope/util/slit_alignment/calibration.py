"""Slit-alignment calibration: TOML schema -> frozen dataclasses.

The on-disk format is documented in `etc/slit_alignment_calibration.example.toml`.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Detector:
    plate_scale_arcsec_per_pix: float
    saturate_default: float


@dataclass(frozen=True)
class CenterOfRotation:
    x_c: float
    y_c: float


@dataclass(frozen=True)
class SignConventions:
    rotator_sign: int
    ra_to_ha_sign: int
    dx_east_sign: int
    dy_north_sign: int


@dataclass(frozen=True)
class Step6Config:
    use_slit_out_confirmation: bool
    slit_out_filter_name: str = "Full Field"


@dataclass(frozen=True)
class CentroidingConfig:
    linear_sigma_max_pix: float = 4.0
    stamp_box_pix: int = 21
    saturation_fraction: float = 0.95


@dataclass(frozen=True)
class SlitGeom:
    name: str
    theta_slit_deg: float
    y0_pix: float
    m_slope: float
    x_ref_pix: float
    half_width_pix: float

    def y_slit(self, x: float) -> float:
        """Slit centerline y-coordinate at column x."""
        return self.y0_pix + self.m_slope * (x - self.x_ref_pix)


@dataclass(frozen=True)
class Calibration:
    detector: Detector
    center_of_rotation: CenterOfRotation
    sign_conventions: SignConventions
    step6: Step6Config
    slits: Mapping[str, SlitGeom]
    centroiding: CentroidingConfig = CentroidingConfig()

    def slit(self, name: str) -> SlitGeom:
        try:
            return self.slits[name]
        except KeyError:
            raise ValueError(
                f"slit {name!r} not in calibration; "
                f"known slits: {sorted(self.slits)}"
            ) from None


def _check_sign(value: int, key: str) -> int:
    if value not in (-1, 1):
        raise ValueError(f"sign convention {key!r} must be +1 or -1, got {value!r}")
    return int(value)


def load_calibration(path: str | os.PathLike) -> Calibration:
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    det = raw["detector"]
    detector = Detector(
        plate_scale_arcsec_per_pix=float(det["plate_scale_arcsec_per_pix"]),
        saturate_default=float(det["saturate_default"]),
    )

    cor_raw = raw["center_of_rotation"]
    cor = CenterOfRotation(x_c=float(cor_raw["x_c"]), y_c=float(cor_raw["y_c"]))

    sc_raw = raw["sign_conventions"]
    signs = SignConventions(
        rotator_sign=_check_sign(sc_raw["rotator_sign"], "rotator_sign"),
        ra_to_ha_sign=_check_sign(sc_raw["ra_to_ha_sign"], "ra_to_ha_sign"),
        dx_east_sign=_check_sign(sc_raw["dx_east_sign"], "dx_east_sign"),
        dy_north_sign=_check_sign(sc_raw["dy_north_sign"], "dy_north_sign"),
    )

    s6_raw = raw["step6"]
    step6 = Step6Config(
        use_slit_out_confirmation=bool(s6_raw["use_slit_out_confirmation"]),
        slit_out_filter_name=str(s6_raw.get("slit_out_filter_name", "Full Field")),
    )

    slits_raw = raw.get("slits", {})
    if not slits_raw:
        raise ValueError("calibration must define at least one slit under [slits.*]")
    slits = {
        name: SlitGeom(
            name=name,
            theta_slit_deg=float(s["theta_slit_deg"]),
            y0_pix=float(s["y0_pix"]),
            m_slope=float(s["m_slope"]),
            x_ref_pix=float(s["x_ref_pix"]),
            half_width_pix=float(s["half_width_pix"]),
        )
        for name, s in slits_raw.items()
    }

    cent_raw = raw.get("centroiding", {})
    centroiding = CentroidingConfig(
        linear_sigma_max_pix=float(cent_raw.get("linear_sigma_max_pix", 4.0)),
        stamp_box_pix=int(cent_raw.get("stamp_box_pix", 21)),
        saturation_fraction=float(cent_raw.get("saturation_fraction", 0.95)),
    )

    return Calibration(
        detector=detector,
        center_of_rotation=cor,
        sign_conventions=signs,
        step6=step6,
        slits=MappingProxyType(slits),
        centroiding=centroiding,
    )
