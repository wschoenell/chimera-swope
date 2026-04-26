import datetime
import os

from astropy.io import fits
from chimera.controllers.imageserver.imagerequest import ImageRequest
from chimera.controllers.imageserver.util import get_image_server
from chimera.core.chimeraobject import ChimeraObject
from chimera.instruments.camera import CameraBase
from chimera.instruments.filterwheel import FilterWheelBase
from chimera.interfaces.camera import CameraFeature, CameraStatus
from chimera.interfaces.filterwheel import InvalidFilterPositionException
from chimera.util.image import Image

from chimera_swope.util.henrietta.henrietta import Henrietta


class HenriettaBase(Henrietta, ChimeraObject):
    __config__ = {"henrietta_host": "127.0.0.1", "henrietta_port": 52801}

    def __init__(self):
        ChimeraObject.__init__(self)
        Henrietta.__init__(
            self, ip_address=self["henrietta_host"], port=self["henrietta_port"]
        )
        self.open()


_WHEEL_MAPPING = {
    "HenriettaSlitWheel": ("slit", "move_slit"),
    "HenriettaGrismWheel": ("grism", "move_grism"),
    "HenriettaDiffuserWheel": ("diffuser", "move_diffuser"),
    "HenriettaFilterWheel": ("filter", "move_filter"),
    "HenriettaSlideWheel": ("slide", "move_slide"),
}


class HenriettaWheel(FilterWheelBase):
    __config__ = {
        "henrietta": "127.0.0.1:6379/HenriettaBase/henrietta",
        # Optional comma-separated override; when empty the names are read
        # from the Henrietta GUI on startup. Use comma (not whitespace) so
        # multi-word names like '1" Pinholes' or 'Full Field' work.
        "filters": "",
    }

    def __init__(self):
        FilterWheelBase.__init__(self)
        self._filters: list[str] = []

    def __start__(self):
        self.henrietta: HenriettaBase = self.get_proxy(self["henrietta"])

        class_name = self.__class__.__name__
        if class_name not in _WHEEL_MAPPING:
            raise ValueError(f"Unknown wheel class: {class_name}")
        self.wheel_name, method_name = _WHEEL_MAPPING[class_name]
        self.move_method = getattr(self.henrietta, method_name)

        override = (self["filters"] or "").strip()
        if override:
            self._filters = [f.strip() for f in override.split(",") if f.strip()]
        else:
            self._filters = self.henrietta.get_wheel_names(self.wheel_name)

        return super().__start__()

    def get_filters(self):
        return list(self._filters)

    def _resolve_filter(self, name):
        if name in self._filters:
            return self._filters.index(name)
        lower = [f.lower() for f in self._filters]
        if name.lower() in lower:
            return lower.index(name.lower())
        raise InvalidFilterPositionException(
            f"Unknown filter '{name}' for {self.wheel_name} wheel. "
            f"Available: {self._filters}"
        )

    def set_filter(self, filter):
        self.move_method(self._resolve_filter(filter))
        return True

    def get_filter(self):
        return self.henrietta.get_wheels()[self.wheel_name]


class HenriettaSlitWheel(HenriettaWheel):
    pass


class HenriettaGrismWheel(HenriettaWheel):
    pass


class HenriettaDiffuserWheel(HenriettaWheel):
    pass


class HenriettaFilterWheel(HenriettaWheel):
    pass


class HenriettaSlideWheel(HenriettaWheel):
    pass


class HenriettaCamera(CameraBase):
    __config__ = {
        "henrietta": "127.0.0.1:6379/HenriettaBase/henrietta",
        "fits_link": os.path.expanduser("~/hen.fits"),
        "ccd_width": 2048,
        "ccd_height": 2048,
        "pixel_size_x": 18.0,
        "pixel_size_y": 18.0,
    }

    def __init__(self):
        CameraBase.__init__(self)

        # TODO: move this out
        from chimera.interfaces.camera import ReadoutMode

        self._my_readout_mode = 1 << 3
        self._binnings = {"1x1": self._my_readout_mode}
        readout_mode = ReadoutMode()
        readout_mode.mode = 0
        readout_mode.gain = 1.0
        readout_mode.width = 2048
        readout_mode.height = 2048
        readout_mode.pixel_width = 18.0
        readout_mode.pixel_height = 18.0
        self._readout_modes = {self._my_readout_mode: readout_mode}

        self.supported_features = {CameraFeature.TEMPERATURE_CONTROL: True}

    def __start__(self):
        self.henrietta: Henrietta = self.get_proxy(self["henrietta"])

    def get_current_ccd(self):
        return self._my_ccd

    def get_readout_modes(self):
        return self._readout_modes

    def get_binnings(self):
        return self._binnings

    def is_cooling(self):
        return False

    def get_physical_size(self):
        return (self["ccd_width"], self["ccd_height"])

    def get_pixel_size(self):
        return (self["pixel_size_x"], self["pixel_size_y"])

    def get_temperature(self):
        return 0.0  # self.henrietta.get_temperatures()

    def _readout(self, image_request: ImageRequest):
        self.readout_begin(image_request)

        out_fname = self._last_fits_path

        image_request.headers += self.get_metadata(image_request)
        cards = list(image_request.headers) + [
            ("FRAMETMP", self.get_temperature(), "frame temperature [C]"),
        ]

        with fits.open(out_fname, mode="update") as hdul:
            hdr = hdul[0].header
            for card in cards:
                key = card[0]
                if key in hdr:
                    self.log.debug(f"skip {key}: already present in {out_fname}")
                    continue
                hdr.append(card, end=True)

        server = get_image_server(self)
        image = Image.from_file(out_fname)
        if server:
            image.http(server.register(out_fname))

        if self.abort.is_set():
            self.readout_complete(None, CameraStatus.ABORTED)
            return None

        self.readout_complete(image.url(), CameraStatus.OK)
        return image

    def _expose(self, request: ImageRequest):
        # set objname on the ui
        objname = ""
        if "object_name" in request and request["object_name"] is not None:
            objname = request["object_name"]
        self.henrietta.set_object_name(objname)

        assert self.henrietta.set_exposure_type(request["type"])
        self.__last_frame_start = datetime.datetime.now(datetime.UTC)
        self._last_fits_path = self.henrietta.expose(request["exptime"])
        request["exptime"] = self.henrietta.exposure_time()
        self.expose_complete(request, CameraStatus.OK)

    def is_exposing(self):
        return self.henrietta.is_exposing()

    def get_metadata(self, request):
        # Check first if there is metadata from an metadata override method.
        md = self.get_metadata_override(request)
        if md is not None:
            return md
        # If not, just go on with the instrument's default metadata.
        md = [
            ("EXPTIME", float(request["exptime"]), "exposure time in seconds"),
            ("IMAGETYP", request["type"].strip(), "Image type"),
            ("SHUTTER", str(request["shutter"]), "Requested shutter state"),
            ("INSTRUME", str(self["camera_model"]), "Name of instrument"),
            ("CCD", str(self["ccd_model"]), "CCD Model"),
            ("CCD_DIMX", self.get_physical_size()[0], "CCD X Dimension Size"),
            ("CCD_DIMY", self.get_physical_size()[1], "CCD Y Dimension Size"),
            ("CCDPXSZX", self.get_pixel_size()[0], "CCD X Pixel Size [micrometer]"),
            ("CCDPXSZY", self.get_pixel_size()[1], "CCD Y Pixel Size [micrometer]"),
        ]

        # if request["window"] is not None:
        #     md += [("DETSEC", request["window"], "Detector coodinates of the image")]

        # if "frame_temperature" in list(self.extra_header_info.keys()):
        #     md += [
        #         (
        #             "CCD-TEMP",
        #             self.extra_header_info["frame_temperature"],
        #             "CCD Temperature at Exposure Start [deg. C]",
        #         )
        #     ]

        # if "frame_start_time" in list(self.extra_header_info.keys()):
        #     md += [
        #         (
        #             "DATE-OBS",
        #             ImageUtil.format_date(
        #                 self.extra_header_info.get("frame_start_time")
        #             ),
        #             "Date exposure started",
        #         )
        #     ]

        # mode, binning, top, left, width, height = self._get_readout_mode_info(
        #     request["binning"], request["window"]
        # )
        # # Binning keyword: http://iraf.noao.edu/projects/ccdmosaic/imagedef/mosaic/MosaicV1.html
        # #    CCD on-chip summing given as two or four integer numbers.  These define
        # # the summing of CCD pixels in the amplifier readout order.  The first
        # # two numbers give the number of pixels summed in the serial and parallel
        # # directions respectively.  If the first pixel read out consists of fewer
        # # unbinned pixels along either direction the next two numbers give the
        # # number of pixels summed for the first serial and parallel pixels.  From
        # # this it is implicit how many pixels are summed for the last pixels
        # # given the size of the CCD section (CCDSEC).  It is highly recommended
        # # that controllers read out all pixels with the same summing in which
        # # case the size of the CCD section will be the summing factors times the
        # # size of the data section.
        # md += [("CCDSUM", binning.replace("x", " "), "CCD on-chip summing")]

        # focal_length = self["telescope_focal_length"]
        # if (
        #     focal_length is not None
        # ):  # If there is no telescope_focal_length defined, don't store WCS
        #     bin_factor = self.extra_header_info.get("binning_factor", 1.0)
        #     pix_w, pix_h = self.get_pixel_size()
        #     focal_length = self["telescope_focal_length"]

        #     scale_x = bin_factor * (((180 / pi) / focal_length) * (pix_w * 0.001))
        #     scale_y = bin_factor * (((180 / pi) / focal_length) * (pix_h * 0.001))

        #     full_width, full_height = self.get_physical_size()
        #     CRPIX1 = ((int(full_width / 2.0)) - left) - 1
        #     CRPIX2 = ((int(full_height / 2.0)) - top) - 1

        #     # Adding WCS coordinates according to FITS standard.
        #     # Quick sheet: http://www.astro.iag.usp.br/~moser/notes/GAi_FITSimgs.html
        #     # http://adsabs.harvard.edu/abs/2002A%26A...395.1061G
        #     # http://adsabs.harvard.edu/abs/2002A%26A...395.1077C
        #     md += [
        #         ("CRPIX1", CRPIX1, "coordinate system reference pixel"),
        #         ("CRPIX2", CRPIX2, "coordinate system reference pixel"),
        #         (
        #             "CD1_1",
        #             scale_x * cos(self["rotation"] * pi / 180.0),
        #             "transformation matrix element (1,1)",
        #         ),
        #         (
        #             "CD1_2",
        #             -scale_y * sin(self["rotation"] * pi / 180.0),
        #             "transformation matrix element (1,2)",
        #         ),
        #         (
        #             "CD2_1",
        #             scale_x * sin(self["rotation"] * pi / 180.0),
        #             "transformation matrix element (2,1)",
        #         ),
        #         (
        #             "CD2_2",
        #             scale_y * cos(self["rotation"] * pi / 180.0),
        #             "transformation matrix element (2,2)",
        #         ),
        #     ]

        return md
