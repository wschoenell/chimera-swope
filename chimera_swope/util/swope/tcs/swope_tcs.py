import codecs
import enum
import json
import logging
import socket
import threading
import time

log = logging.getLogger(__name__)

_JSON_DECODER = json.JSONDecoder()


class SwopeDomeShutter(enum.Enum):
    # TODO verify values
    STOP = 0
    OPEN = 1
    CLOSE = 2


class SwopeFocuser(enum.Enum):
    STOP = enum.auto()  # Stops movement
    AUTO = enum.auto()  # Enables autofocus
    MANUAL = enum.auto()  # Disables autofocus


class SwopeScreenPos(enum.Enum):
    STOP = 0
    UP = 1
    DOWN = 2


class SwopeSlewCoarse:
    NORMAL = 0
    COARSE_STOP = 1
    COARSE_TRACK = 2


class SwopeTCS:
    def __init__(self, host: str = "localhost") -> None:
        self._host = host
        self._connection: socket.socket | None = None
        self._lock = threading.Lock()
        self._recv_buffer = ""
        self._utf8_decoder = codecs.getincrementaldecoder("utf-8")()
        self._connect()
        self._last_status_time = 0
        self._status = {}

    def _connect(self) -> None:
        self._connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._connection.connect((self._host, 50000))
        self._recv_buffer = ""
        self._utf8_decoder.reset()

    def _close(self) -> None:
        if self._connection is not None:
            try:
                self._connection.close()
            except OSError:
                pass
            self._connection = None
        self._recv_buffer = ""
        self._utf8_decoder.reset()

    def _read_one_json(self) -> dict:
        # TCP is a stream: one recv() may return a partial response, a complete
        # response, or several responses concatenated. Buffer raw bytes and use
        # raw_decode to consume exactly one JSON object per call, leaving any
        # trailing bytes for the next read.
        while True:
            stripped = self._recv_buffer.lstrip()
            if stripped:
                try:
                    obj, end = _JSON_DECODER.raw_decode(stripped)
                except json.JSONDecodeError:
                    pass  # incomplete object, need more data
                else:
                    self._recv_buffer = stripped[end:]
                    return obj
            chunk = self._connection.recv(64 * 1024)
            if not chunk:
                raise ConnectionResetError("TCS closed the connection")
            self._recv_buffer += self._utf8_decoder.decode(chunk)

    def _send_recv(self, cmd) -> dict:
        self._connection.send(json.dumps(cmd).encode())
        return self._read_one_json()

    def send_command(self, cmd):
        # Serialize send/recv pairs so concurrent callers (e.g. status poller
        # vs. action thread) cannot interleave commands on the shared socket.
        with self._lock:
            try:
                ret = self._send_recv(cmd)
            except (
                BrokenPipeError,
                ConnectionResetError,
                ConnectionAbortedError,
                OSError,
            ) as e:
                log.warning(
                    "TCS connection lost (%s); reconnecting and retrying once", e
                )
                self._close()
                self._connect()
                ret = self._send_recv(cmd)
        status = ret.pop("ok", True)
        if not status:
            raise Exception(f"Command failed: {cmd} -> {json.dumps(ret)}")
        return ret if len(ret) > 0 else True

    def set_nextobj(
        self,
        ra: float,
        dec: float,
        equinox: float = 2000,
        objname: str | None = None,
        dome_az: float | None = None,
    ) -> bool:
        """Set the coordinates of a new target"""
        cmd = {"Command": "NEXTOBJ", "RA": ra, "Dec": dec, "Equinox": equinox}
        if objname is not None:
            cmd["OBJNAME"] = objname
        if dome_az is not None:
            cmd["DOMEAZ"] = dome_az
        return self.send_command(cmd)

    def set_slew(self, coarse: SwopeSlewCoarse = SwopeSlewCoarse.NORMAL) -> bool:
        """Go to coordinates loaded by NEXTOBJ."""
        cmd = {"Command": "SLEW", "Coarse": coarse}
        return self.send_command(cmd)

    def set_slew_stop(self) -> bool:
        """Stop movements."""
        cmd = {"Command": "SLEWSTOP"}
        return self.send_command(cmd)

    def get_status(self, force_update: bool = False) -> dict:
        """Responds with system variables."""
        if (
            not force_update and (time.time() - self._last_status_time) < 1
        ):  # limit to 1 request per second
            return self._status
        cmd = {"Command": "STATUS"}
        n_retries = 3
        while n_retries > 0:
            try:
                self._status = self.send_command(
                    cmd
                )  # sometimes status command returns incomplete data, so retry
                break
            except Exception as e:
                log.warning("Failed to get status: %s", e)
                n_retries -= 1
        self._last_status_time = time.time()
        return self._status

    def set_track(self, track: bool) -> bool:
        """Enables tracking."""
        cmd = {"Command": "TRACK", "ENABLE": track}
        return self.send_command(cmd)

    def set_trackrate(self, rate_ra: float, rate_dec: float, base_rate: float) -> bool:
        """
        Sets the RA and Dec differential or the sidereal tracking rate.
        Parameters: "RA", "DEC" (float expressed arcsec/s),
        "BASERATE" (int, expressed in millirpm)
        """
        cmd1 = {"Command": "TRACKRATE", "RA": rate_ra}
        cmd2 = {"Command": "TRACKRATE", "DEC": rate_dec}
        cmd3 = {"Command": "TRACKRATE", "BASERATE": base_rate}
        return (
            self.send_command(cmd1)
            and self.send_command(cmd2)
            and self.send_command(cmd3)
        )

    def set_cset(self) -> bool:
        """Performs the Cset command."""
        cmd = {"Command": "CSET"}
        return self.send_command(cmd)

    def set_resetcset(self) -> bool:
        """Resets the offsets made by CSET."""
        cmd = {"Command": "RESETCSET"}
        return self.send_command(cmd)

    def set_zeropoint(self, ha: float, dec: float) -> bool:
        """Modifies the zeropoint of the pointing model."""
        cmd_ha = {"Command": "ZEROPOINT", "SETHA": ha}
        cmd_dec = {"Command": "ZEROPOINT", "SETDEC": dec}
        return self.send_command(cmd_ha) and self.send_command(cmd_dec)

    def set_offset(self, ha: float, dec: float) -> bool:
        """Perform a pointing offset of the telescope."""
        cmd = {"Command": "OFFSET", "HA": ha, "Dec": dec}
        return self.send_command(cmd)

    def set_tpoint(self, enable: bool) -> bool:
        """Enables the pointing model."""
        cmd = {"Command": "TPOINT", "ENABLE": enable}
        return self.send_command(cmd)

    def set_wave(self, wave: int) -> bool:
        """The wavelength to use for refraction corrections. Requires the parameter "WAVELENGTH" as an integer between 200nm and 10000nm."""
        cmd = {"Command": "WAVE", "WAVELENGTH": wave}
        return self.send_command(cmd)

    def set_keypad(self, enable: bool) -> bool:
        """Enables the telescope keypad."""
        cmd = {"Command": "KEYPAD", "ENABLE": enable}
        return self.send_command(cmd)

    def ping(self) -> bool:
        """Responds with "ok"."""
        cmd = {"Command": "PING"}
        return self.send_command(cmd)

    def set_domelight(self, enable: bool) -> bool:
        """Controls dome lights."""
        cmd = {"Command": "DOMELIGHT", "ENABLE": enable}
        return self.send_command(cmd)

    def get_domelight(self) -> bool:
        """Reports dome light status."""
        return self.get_status()["DomeLights"]

    def set_dome_auto(self, auto: bool) -> bool:
        """Controls dome azimuth."""
        cmd = {"Command": "DOME", "SET": "AUTO" if auto else "STOP"}
        return self.send_command(cmd)

    def set_dome_shutter(self, shutter: SwopeDomeShutter) -> bool:
        """Controls dome shutter. OPEN, CLOSE, STOP"""
        cmd = {
            "Command": "SHUTTER",
            "SET": (
                "OPEN"
                if shutter == SwopeDomeShutter.OPEN
                else "CLOSE"
                if shutter == SwopeDomeShutter.CLOSE
                else "STOP"
            ),
        }
        return self.send_command(cmd)

    def get_dome_shutter(self) -> SwopeDomeShutter:
        """Reports dome shutter status."""
        return (
            SwopeDomeShutter.OPEN
            if self.get_status()["Dome_shutter_is_open"]
            else SwopeDomeShutter.CLOSE
        )

    def is_dome_in_sync(self) -> bool:
        """Reports if dome is in sync with telescope."""
        return self.get_status()["Dome_is_in_sync_with_tel"]

    def is_dome_moving(self) -> bool:
        """Reports if dome is moving."""
        return self.get_status()["Dome_is_slewing"]

    def is_focuser_moving(self) -> bool:
        """Reports if focuser is moving."""
        return self.get_status()["FocusMoving"]

    # def set_dome_azimuth(self, azimuth: float) -> bool:
    #     """Sets dome azimuth."""
    #     cmd = {"Command": "DOME", "SET": "MANUAL", "AZIMUTH": azimuth}
    #     return self.send_command(cmd)

    def set_screenpos(self, pos: SwopeScreenPos) -> bool:
        """Controls windscreen position."""
        cmd = {"Command": "SCREENPOS", "GO": pos.value}
        return self.send_command(cmd)

    def set_poweron(self, enable: bool) -> bool:
        """Enables motor drivers."""
        cmd = {"Command": "POWER_ON", "ENABLE": enable}
        return self.send_command(cmd)

    def get_poweron(self) -> bool:
        return self.get_status()["Init_done"]

    def get_screenpos(self) -> float:
        """Reports windscreen position."""
        cmd = {"Command": "SCREENPOS"}
        status = self.send_command(cmd)
        return float(status["ScreenPos"])

    def get_screenopen(self) -> bool:
        """Reports if windscreen is fully open."""
        cmd = {"Command": "SCREENPOS"}
        status = self.send_command(cmd)
        return bool(status["ScreenLimitSwitch"])

    def get_temp(self):
        """Reports temperatures from sensors."""
        self.get_status()
        t = [self._status["Temperature1"], self._status["Temperature2"]]
        return t

    def set_guide(self, enable: bool) -> bool:
        """Enables guide commands."""
        cmd = {"Command": "GUIDE", "ENABLE": enable}
        return self.send_command(cmd)

    def set_focus_tempcoef(self, a: float, b: float, c: float, d: float) -> bool:
        """Sets coefficients for temperature-based focus compensation."""
        cmd = {"Command": "FOCUS_TEMPCOEF", "A": a, "B": b, "C": c, "D": d}
        return self.send_command(cmd)

    def set_focus(self, pos: int | SwopeFocuser) -> bool:
        """Sets focus position."""
        cmd = {
            "Command": "FOCUSER",
            "SET": (
                pos
                if isinstance(pos, int)
                else "AUTO"
                if pos == SwopeFocuser.AUTO
                else "MANUAL"
                if pos == SwopeFocuser.MANUAL
                else "STOP"
            ),
        }
        return self.send_command(cmd)

    def get_focus(self) -> int:
        """Reports focus position."""
        return self.get_status()["FocusPos"]

    def get_version(self) -> str:
        """Reports TCS software version."""
        cmd = {"Command": "VER"}
        return self.send_command(cmd)["info"]

    def set_exit(self):
        """Terminates software on the Raspberry Pi."""
        cmd = {"Command": "EXIT"}
        return self.send_command(cmd)

    def set_clutch1(self, enable: bool) -> bool:
        """Engage/disengage HA clutch, to be used only for testing."""
        cmd = {"Command": "CLUTCH1", "ENABLE": enable}
        return self.send_command(cmd)

    def set_clutch2(self, enable: bool) -> bool:
        """Engage/disengage Dec clutch, to be used only for testing."""
        cmd = {"Command": "CLUTCH2", "ENABLE": enable}
        return self.send_command(cmd)

    def get_clutchstatus(self):
        """Reports clutch status."""
        cmd = {"Command": "CLUTCHSTATUS"}
        return self.send_command(cmd)

    def get_localcontrol(self) -> bool:
        """Reports local or remote console mode."""
        return self.get_status()["LocalControl"]

    def get_platformdown(self) -> bool:
        return self.get_status()["Platformdown"]

    def get_limits(self):
        """
        Read hard limits status which are bitmapped as follows: 1st (LSB) = Inclination Limit engaged
        2nd = Positive HA Limit engaged
        3rd = Negative HA Limit engaged
        4th = Positive Dec Limit engaged
        5th = Negative Dec Limit engaged
        6th = HA Holder not engaged
        7th = Dec Holder not engaged
        8th = Dome Emergency Stop engaged
        9th = Control Room Emergency Stop engaged
        """
        cmd = {"Command": "LIMITS"}
        return self.send_command(cmd)  # todo bit-mapping

    def read_24v(self):
        """Reads 24V power supply voltage."""
        cmd = {"Command": "READ24V"}
        return self.send_command(cmd)

    def read_pressure(self):
        """Reads air pressure from Beckhoff module."""
        cmd = {"Command": "READPRESSURE"}
        return self.send_command(cmd)

    def read_analog(self, channel: int):
        """Reads analog input from Beckhoff module."""
        cmd = {"Command": "READANALOG", "CH": channel}
        return self.send_command(cmd)

    def read_analog4_20(self, channel: int):
        """Reads analog input from Beckhoff module."""
        cmd = {"Command": "READANALOG4_20", "CH": channel}
        return self.send_command(cmd)

    def set_focuser_ramp(self, ramp: int):
        """Modifies focuser acceleration ramp."""
        cmd = {"Command": "FOCUSER", "RAMP": ramp}
        return self.send_command(cmd)

    def set_focuser_delay(self, delay: int):
        """Modifies focuser movement speed."""
        cmd = {"Command": "FOCUSER", "DELAY": delay}
        return self.send_command(cmd)

    def set_focuser_setpoint(self, setpoint: int):
        """Set the actual position of the focuser motor, to be used only for testing."""
        cmd = {"Command": "FOCUSER", "SET": setpoint}
        return self.send_command(cmd)

    def get_focuser_status(self):
        """Reports focuser motor internal control variables status."""
        cmd = {"Command": "FOCUSERSTATUS"}
        return self.send_command(cmd)

    def set_accel(self, motor: int, accel: int):
        """Sets motor acceleration."""
        cmd = {"Command": "SETACCEL", "MOTOR": motor, "VAL": accel}
        return self.send_command(cmd)

    def set_decel(self, motor: int, decel: int):
        """Sets motor deceleration."""
        cmd = {"Command": "SETDECEL", "MOTOR": motor, "VAL": decel}
        return self.send_command(cmd)

    def get_encstat(self):
        """Reports statistics on encoders operation."""
        cmd = {"Command": "ENCSTAT"}
        return self.send_command(cmd)

    def set_tubefans(self, enable: bool) -> bool:
        """Controls tube fans."""
        cmd = {"Command": "TUBEFANS", "ENABLE": enable}
        return self.send_command(cmd)
