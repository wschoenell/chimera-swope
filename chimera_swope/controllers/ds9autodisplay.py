# This is an example of an simple instrument.

import numpy as np

# todo: move to another class
from astropy.io import fits
from astropy.samp import SAMPHubError, SAMPIntegratedClient
from astropy.stats import sigma_clipped_stats
from chimera.core.chimeraobject import ChimeraObject
from chimera.core.event import event
from chimera.interfaces.camera import CameraStatus
from photutils.detection import DAOStarFinder

# todo: move to another class


class Ds9AutoDisplay(ChimeraObject):
    __config__ = {"camera": "127.0.0.1:6379/FakeCamera/fake"}
    # __config__ = {"camera": "/Camera/0"}

    def __init__(self):
        ChimeraObject.__init__(self)
        self.ds9_client = SAMPIntegratedClient()

    def __start__(self):
        # Subscribe to the camera's readout_complete event so every new frame
        # is pushed to DS9 automatically. image_url has the shape
        # "file:///path/to.fits,http://host:port/uuid"; take the file:// half.
        def ds9_clbk(image_url, status):
            if status != CameraStatus.OK or not image_url:
                return
            if not self.connect_ds9():
                return
            url = image_url.split(",", 1)[0]
            self.log.info(f"Sending {url} to DS9")
            self.ds9_client.ecall_and_wait("c1", "ds9.set", "10", cmd="frame clear")
            self.ds9_client.ecall_and_wait("c1", "ds9.set", "10", cmd=f"url {url}")
            self.ds9_client.ecall_and_wait("c1", "ds9.set", "10", cmd="zscale")

        cam = self.get_proxy(self["camera"])
        cam.ping()
        cam.readout_complete += ds9_clbk

    def connect_ds9(self):
        # Try pinging DS9 first
        try:
            if self.ds9_client.client is not None and self.ds9_client.ping() == "OK":
                return True
        except ConnectionRefusedError:
            pass
        # Connect to DS9 via SAMP
        try:
            self.ds9_client.connect()
            self.log.info("Connected to DS9 via SAMP")
            return True
        except (ConnectionRefusedError, SAMPHubError):
            self.log.error(
                "Failed to connect to DS9. Is DS9 running with SAMP enabled?"
            )
            return False

    def get_current_image_fname(self):
        result = self.ds9_client.ecall_and_wait("c1", "ds9.get", "0", cmd="file")
        fname = result["samp.result"]["value"].strip()
        return fname or None

    def get_pa(self, detect_stars=True):
        if not self.connect_ds9():
            self.log.error("Cannot get PA: not connected to DS9")
            return

        image_fname = self.get_current_image_fname()
        if image_fname is None and detect_stars:
            self.log.info("No image loaded in DS9")
            return

        pts = []
        for _ in range(2):
            coord = self.ds9_client.ecall_and_wait("c1", "ds9.get", "0", cmd="imexam")
            pts.append([float(f) for f in coord["samp.result"]["value"].split()])

        if not detect_stars:
            (x1, y1), (x2, y2) = pts
            print(f"Points: {pts}")
            self.update_pa(float(np.atan2(y2 - y1, x2 - x1) * 180 / np.pi))
            return

        # detect stars in the image - needs scipy, which is not available on the old intel macs
        data = fits.getdata(image_fname)
        _, median, std = sigma_clipped_stats(data, sigma=3.0)
        daofind = DAOStarFinder(fwhm=3.0, threshold=5.0 * std)
        sources = daofind(data - median)

        if sources is None:
            self.log.info("No stars found")
            return

        self.log.info(f"Found {len(sources)} stars")

        self.ds9_client.ecall_and_wait("c1", "ds9.set", "10", cmd="regions delete all")

        for i, pt in enumerate(pts):
            idx = np.argmin(
                (pt[0] - sources["xcentroid"]) ** 2
                + (pt[1] - sources["ycentroid"]) ** 2
            )
            x, y = sources["xcentroid"][idx], sources["ycentroid"][idx]
            self.ds9_client.ecall_and_wait(
                "c1",
                "ds9.set",
                "10",
                cmd=f"region command {{point {x} {y} # color=red}}",
            )
            print(f"Found star at {x},{y}")
            pts[i] = [x, y]

        (x1, y1), (x2, y2) = pts
        self.update_pa(float(np.atan2(y2 - y1, x2 - x1) * 180 / np.pi))

    def calculate_offsets(self, ra_east, dec_east, ra_west, dec_west):
        # 1 - run astrometry.net on the image to get WCS solution
        # self.image_fname
        # 2 - convert ra/dec to x/y using WCS
        # 3 - calculate PA from x/y
        # 4 - calculate center offset
        pass

    def get_two_seeds(self):
        """Prompt the operator to click two points in DS9 (imexam); return
        the (x, y) pixel coordinates as a list of two tuples."""
        if not self.connect_ds9():
            self.log.error("Cannot get seeds: not connected to DS9")
            return []
        pts = []
        for _ in range(2):
            coord = self.ds9_client.ecall_and_wait("c1", "ds9.get", "0", cmd="imexam")
            pts.append(tuple(float(f) for f in coord["samp.result"]["value"].split()))
        return pts

    def draw_regions(self, specs):
        """Draw a list of DS9 region specs. Each spec is a dict shaped like
        ``{"shape": "point", "x": 1024, "y": 1018, "color": "green"}`` or
        ``{"shape": "line", "x1": ..., "y1": ..., "x2": ..., "y2": ...}``.
        Used by the slit-alignment panel to overlay CoR, slit trace, and
        target points."""
        if not self.connect_ds9():
            return
        for spec in specs:
            self.ds9_client.ecall_and_wait(
                "c1", "ds9.set", "10", cmd=self._region_command(spec)
            )

    def clear_overlays(self):
        """Delete all DS9 regions in the current frame."""
        if not self.connect_ds9():
            return
        self.ds9_client.ecall_and_wait("c1", "ds9.set", "10", cmd="regions delete all")

    @staticmethod
    def _region_command(spec):
        shape = spec["shape"]
        color = spec.get("color", "green")
        if shape == "point":
            return f"region command {{point {spec['x']} {spec['y']} # color={color}}}"
        if shape == "line":
            return (
                f"region command {{line {spec['x1']} {spec['y1']} "
                f"{spec['x2']} {spec['y2']} # color={color}}}"
            )
        if shape == "circle":
            return (
                f"region command {{circle {spec['x']} {spec['y']} "
                f"{spec.get('radius', 5)} # color={color}}}"
            )
        raise ValueError(f"unsupported region shape: {shape!r}")

    @event
    def update_pa(self, pa):
        pass
