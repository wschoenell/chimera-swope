"""NiceGUI port of dome_gui3.py — Swope status webpage.

Run:
    pip install nicegui requests
    python dome_gui_nicegui.py

Then open http://localhost:8080 in a browser.

Camera streams require a MediaMTX (or compatible) sidecar that re-publishes
the dome RTSP feeds as HLS. See mediamtx.yml and deploy.sh in this folder.
The page expects HLS at:
    http://<page-host>:HLS_PORT/<path>/index.m3u8
where <page-host> is whatever hostname the user typed in the browser, so
HLS_PORT must be reachable from the browser too (not only port 8080). The NVR
sends H.265, which desktop Chrome/Firefox on Linux cannot decode, so
mediamtx.yml transcodes it to H.264 before it reaches the page.

This file runs in NiceGUI "script mode": NiceGUI 3 re-executes the whole
script for every page load, so everything below is per client.
"""

import json
import math
import socket
from datetime import datetime, timezone

from nicegui import ui

TCS_HOST = "10.8.80.53"
# TCS_HOST = "localhost"
TCS_PORT = 50000
TCS_TIMEOUT = 2.0

# MediaMTX HLS port and the path names defined in mediamtx.yml. The full HLS
# URL is built client-side from window.location.hostname so the page works
# whether opened on swope-dev itself or from any LAN host.
HLS_PORT = 8888
CAMERAS = [
    ("Swope Visible", "swope_visible"),
    ("Swope Thermal", "swope_thermal"),
]

HLS_JS_URL = "https://cdn.jsdelivr.net/npm/hls.js@1.7.4/dist/hls.min.js"

# Browser-side player. swopeCamStart() is idempotent: it is called again on
# every websocket (re)connect, keeps a healthy player, and otherwise tears the
# old one down before starting over. Fatal errors are shown on top of the
# video and retried, except a codec the browser cannot decode (retrying would
# not help).
CAMERA_JS = """
<script>
window.swopeCams = window.swopeCams || {};
function swopeCamStart(path, port) {
  const v = document.getElementById('cam_' + path);
  const msg = document.getElementById('cam_msg_' + path);
  if (!v) return;
  const prev = window.swopeCams[path];
  if (prev && prev.video === v && !v.paused && v.readyState >= 3) return;
  if (prev) {
    clearTimeout(prev.retry);
    if (prev.hls) prev.hls.destroy();
  }
  const state = window.swopeCams[path] = {video: v, hls: null, retry: null};
  const src = 'http://' + window.location.hostname + ':' + port + '/' + path + '/index.m3u8';
  const say = (text) => {
    if (!msg) return;
    msg.textContent = text;
    msg.style.display = text ? 'flex' : 'none';
  };
  const restart = (why) => {
    say(why + ' (retrying in 10 s)');
    if (state.hls) { state.hls.destroy(); state.hls = null; }
    state.retry = setTimeout(() => swopeCamStart(path, port), 10000);
  };
  v.onplaying = () => say('');
  say('Connecting to ' + src);
  if (window.Hls && Hls.isSupported()) {
    const hls = state.hls = new Hls({lowLatencyMode: true, liveSyncDuration: 2});
    hls.on(Hls.Events.ERROR, (_, d) => {
      if (!d.fatal) return;
      console.warn('HLS error on ' + path + ':', d);
      const E = Hls.ErrorDetails;
      if ([E.MANIFEST_INCOMPATIBLE_CODECS_ERROR, E.BUFFER_INCOMPATIBLE_CODECS_ERROR,
           E.BUFFER_ADD_CODEC_ERROR].includes(d.details)) {
        say('This browser cannot decode the stream codec (' + d.details + ')');
        hls.destroy();
        state.hls = null;
        return;
      }
      restart('Stream error: ' + d.details);
    });
    hls.loadSource(src);
    hls.attachMedia(v);
  } else if (v.canPlayType('application/vnd.apple.mpegurl')) {
    v.onerror = () => restart('Stream error');
    v.src = src;
  } else {
    say(window.Hls ? 'This browser cannot play HLS'
                   : 'Could not load hls.js from cdn.jsdelivr.net');
  }
}
</script>
"""


def query_tcs(command: dict) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(TCS_TIMEOUT)
    sock.connect((TCS_HOST, TCS_PORT))
    sock.sendall(json.dumps(command).encode())
    response_bytes = sock.recv(2048)
    sock.close()
    return json.loads(response_bytes)


def ra_to_hms(ra_degrees: float) -> str:
    ra_hours = ra_degrees / 15.0
    hours = int(ra_hours)
    sign = -1 if hours < 0 else 1
    minutes = int((ra_hours - hours) * 60)
    seconds = (ra_hours - hours - minutes / 60) * 3600
    out = f"{abs(hours):02d} {abs(minutes):02d} {abs(seconds):04.1f}"
    return ("-" + out) if sign < 0 else out


def dec_to_dms(dec_degrees: float) -> str:
    sign = "-" if dec_degrees < 0 else "+"
    dec_degrees = abs(dec_degrees)
    degrees = int(dec_degrees)
    minutes = int((dec_degrees - degrees) * 60)
    seconds = (dec_degrees - degrees - minutes / 60) * 3600
    return f"{sign}{degrees:02d} {minutes:02d} {seconds:04.1f}"


class DomeGUI:
    CENTER_X = 100
    CENTER_Y = 100
    RADIUS = 80
    SHORT_SIDE = RADIUS * 0.2
    LONG_SIDE = RADIUS

    def __init__(self):
        self.angle = 0.0
        self.azimuth_rq = 0.0
        self.altitude = 0.0

        self._build_ui()
        ui.timer(2.0, self._update_values)

    # ---- SVG dome view ---------------------------------------------------

    def _build_dome_svg(self) -> str:
        rad = math.radians(self.angle - 90)
        cos_v = math.cos(rad)
        sin_v = math.sin(rad)
        s, l = self.SHORT_SIDE, self.LONG_SIDE
        cx, cy = self.CENTER_X, self.CENTER_Y

        pts = [
            (cx + cos_v * (-s) - sin_v * (-s), cy + sin_v * (-s) + cos_v * (-s)),
            (cx + cos_v * (l) - sin_v * (-s), cy + sin_v * (l) + cos_v * (-s)),
            (cx + cos_v * (l) - sin_v * (s), cy + sin_v * (l) + cos_v * (s)),
            (cx + cos_v * (-s) - sin_v * (s), cy + sin_v * (-s) + cos_v * (s)),
        ]
        poly_pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)

        # Red target point: convert (azimuth, altitude) to canvas coords
        try:
            distance = self.RADIUS * (1 - self.altitude / 90)
            az = 90 - self.azimuth_rq
            r = math.radians(az)
            px = cx + distance * math.cos(r)
            py = cy - distance * math.sin(r)
            point_svg = f'<circle cx="{px:.2f}" cy="{py:.2f}" r="5" fill="red" />'
        except Exception:
            point_svg = ""

        return f"""
        <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
            <circle cx="{cx}" cy="{cy}" r="{self.RADIUS}"
                    stroke="currentColor" stroke-width="3" fill="none" />
            <polygon points="{poly_pts}"
                     stroke="blue" stroke-width="3" fill="none" />
            {point_svg}
        </svg>
        """

    # ---- UI --------------------------------------------------------------

    def _build_ui(self):
        ui.page_title("Swope Status")

        dark = ui.dark_mode(value=True)
        with ui.row().classes("w-full justify-end"):
            ui.switch("Dark").bind_value(dark, "value")

        with ui.row().classes("w-full no-wrap"):
            # Upper-left: date/UT/JD/Telescope/Shutter/Platform/Lights
            with ui.card().classes("w-64"):
                self.date_lbl = ui.label("Date: --").classes("text-base")
                with ui.row().classes("items-center gap-2"):
                    ui.label("UT").classes("text-base")
                    self.ut_lbl = ui.label("--").classes("text-base")
                with ui.row().classes("items-center gap-2"):
                    ui.label("JD").classes("text-base")
                    self.jd_lbl = ui.label("--").classes("text-base")
                with ui.row().classes("items-center gap-2"):
                    ui.label("Telescope:").classes("text-base")
                    self.tel_lbl = ui.label("Idle").classes("text-base")
                with ui.row().classes("items-center gap-2"):
                    ui.label("Shutter:").classes("text-base")
                    self.shutter_lbl = ui.label("nan").classes("text-base")
                self.platform_lbl = ui.label("Platform").classes("text-base")
                self.lights_lbl = ui.label("Lights").classes("text-base")

            # Upper-right: RA/Dec/HA/ST/Alt/Az/Daz/AM/Focus
            with ui.card().classes("flex-grow"):
                with ui.grid(columns=4).classes("gap-2"):
                    ui.label("RA").classes("text-2xl")
                    self.ra_lbl = ui.label("--").classes("text-2xl text-green-600")
                    ui.label("Dec.").classes("text-2xl")
                    self.dec_lbl = ui.label("--").classes("text-2xl text-green-600")

                    ui.label("HA").classes("text-2xl")
                    self.ha_lbl = ui.label("--").classes("text-2xl")
                    ui.label("ST").classes("text-2xl")
                    self.st_lbl = ui.label("--").classes("text-2xl")

                    ui.label("Alt").classes("text-2xl")
                    self.alt_lbl = ui.label("--").classes("text-2xl")
                    ui.label("Azi.").classes("text-2xl")
                    self.az_lbl = ui.label("--").classes("text-2xl")

                    ui.label("Daz").classes("text-2xl")
                    self.daz_lbl = ui.label("--").classes("text-2xl")
                    ui.label("AM").classes("text-2xl")
                    self.am_lbl = ui.label("--").classes("text-2xl")

                    ui.label("Focus").classes("text-2xl")
                    self.focus_lbl = ui.label("NaN").classes("text-2xl")

                ui.separator()
                self.target_id_lbl = ui.label("Target ID:").classes(
                    "text-base font-bold"
                )
                with ui.grid(columns=4).classes("gap-2"):
                    ui.label("Tgt RA").classes("text-base")
                    self.target_ra_lbl = ui.label("--").classes("text-base")
                    ui.label("Tgt Dec").classes("text-base")
                    self.target_dec_lbl = ui.label("--").classes("text-base")

        # Row 2: dome SVG + camera HLS players (via MediaMTX sidecar).
        ui.add_head_html(f'<script src="{HLS_JS_URL}"></script>' + CAMERA_JS)
        with ui.row().classes("w-full no-wrap"):
            with ui.card().classes("w-64"):
                self.dome_svg = ui.html(self._build_dome_svg(), sanitize=False)
            for label, path in CAMERAS:
                with ui.card().classes("flex-grow"):
                    ui.label(label).classes("text-base font-bold")
                    ui.html(
                        f'<div style="position: relative;">'
                        f'<video id="cam_{path}" controls autoplay muted playsinline '
                        f'style="width: 100%; max-height: 360px; background: black;"></video>'
                        f'<div id="cam_msg_{path}" style="position: absolute; inset: 0; '
                        f"display: none; align-items: center; justify-content: center; "
                        f"padding: 1rem; text-align: center; color: #ccc; "
                        f'pointer-events: none;"></div></div>',
                        sanitize=False,
                    )
        # Per-client hook. app.on_connect() here would add one more global
        # handler on every page load (this script re-runs per client).
        ui.context.client.on_connect(self._init_cameras)

    # ---- Updates ---------------------------------------------------------

    def _update_values(self):
        try:
            data = query_tcs({"Command": "STATUS"})
        except Exception as e:
            print(f"Error fetching values: {e}")
            return

        try:
            shutter_status = query_tcs({"Command": "SHUTTER"})
            shutter = [0, "Open", "Close"][shutter_status["Shutter"]]
        except Exception:
            shutter = "?"
            print("error fetching shutter")

        now = datetime.now(timezone.utc)  # noqa: UP017 - swope-dev runs Python 3.10, no datetime.UTC
        self.ut_lbl.set_text(now.strftime("%H:%M:%S"))
        self.date_lbl.set_text("Date: " + now.strftime("%Y-%m-%d"))

        try:
            self.target_id_lbl.set_text("Target ID: " + data["OBJ_Name"])
            self.target_ra_lbl.set_text(ra_to_hms(data["OBJ_RA"]))
            self.target_dec_lbl.set_text(dec_to_dms(data["OBJ_Dec"]))
        except Exception:
            self.target_id_lbl.set_text("Target ID: NaN")
            self.target_ra_lbl.set_text("NaN")
            self.target_dec_lbl.set_text("NaN")

        azimuth = float(data["Azi"])
        altitude = float(data["Alt"])
        platform_status = data["Platformdown"]
        domelights_status = data["DomeLights"]

        self.angle = float(data["Dome_az"])
        self.azimuth_rq = float(data["Dome_az_rq"])
        self.altitude = altitude

        self.ra_lbl.set_text(ra_to_hms(data["RA_ICRS"]))
        self.dec_lbl.set_text(dec_to_dms(data["Dec_ICRS"]))
        self.az_lbl.set_text(f"{azimuth:05.1f}")
        self.alt_lbl.set_text(f"{altitude:05.1f}")
        self.ha_lbl.set_text(ra_to_hms(data["HA"]))
        self.st_lbl.set_text(ra_to_hms(data["LST"]))
        self.daz_lbl.set_text(f"{self.angle:04.1f}")
        try:
            am = 1.0 / math.cos(math.radians(90.0 - altitude))
            self.am_lbl.set_text(f"{am:.2f}")
        except ZeroDivisionError:
            self.am_lbl.set_text("inf")
        self.jd_lbl.set_text(f"{data['JD']:.1f}")
        self.focus_lbl.set_text(str(data["FocusPos"]))
        self.shutter_lbl.set_text(str(shutter))

        self.tel_lbl.set_text("Tracking" if data["Tracking"] == 1 else "Idle")

        platform_text = ["Platform raised", "Platform down"][platform_status]
        platform_color = ["text-red-600", ""][platform_status]
        self.platform_lbl.set_text(platform_text)
        self.platform_lbl.classes(replace=f"text-base {platform_color}")

        lights_text = ["Lights off", "Lights On"][domelights_status]
        lights_color = ["text-red-600", ""][int(not domelights_status)]
        self.lights_lbl.set_text(lights_text)
        self.lights_lbl.classes(replace=f"text-base {lights_color}")

        self.dome_svg.set_content(self._build_dome_svg())

    def _init_cameras(self):
        # Runs on each websocket (re)connect, once the <video> elements exist.
        for _, path in CAMERAS:
            ui.run_javascript(f"swopeCamStart('{path}', {HLS_PORT})")


DomeGUI()
ui.run(title="Swope Status", port=8080, reload=False)
