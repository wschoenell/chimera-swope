import socket
import json
import enum
from rich import print


class SwopeDomeShutter(enum.Enum):
    OPEN = enum.auto()
    CLOSE = enum.auto()
    STOP = enum.auto()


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

    def __init__(self, host="localhost") -> None:
        self._connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._connection.connect((host, 50000))

    def send_command(self, cmd):
        self._connection.send(json.dumps(cmd).encode())
        ret = json.loads(self._connection.recv(64*1024)) # 64kB buffer (max size of a TCP packet)
        status = ret.pop("ok", True)
        if not status:
            raise Exception(f"Command failed: {cmd} -> {json.dumps(ret)}")
        return ret if len(ret) > 0 else True

    def set_nextobj(self, ra: float, dec: float, equinox: float, objname: str, dome_az: float) -> bool:
        """Set the coordinates of a new target"""
        cmd = {"Command": "NEXTOBJ", "RA": ra, "Dec": dec, "Equinox": equinox, "Object": objname, "DOME_AZI": dome_az}
        return self.send_command(cmd)

    def set_slew(self, coarse: SwopeSlewCoarse | None = None) -> bool:
        """Go to coordinates loaded by NEXTOBJ."""
        if coarse is None:
            cmd = {"Command": "SLEW"}
        else:
            cmd = {"Command": "SLEW", "Coarse": coarse}
        return self.send_command(cmd)

    def set_slew_stop(self) -> bool:
        """Stop movements."""
        cmd = {"Command": "SLEWSTOP"}
        return self.send_command(cmd)

    def get_status(self):
        """Responds with system variables."""
        cmd = {"Command": "STATUS"}
        return self.send_command(cmd)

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
        return self.send_command(cmd1) and self.send_command(cmd2) and self.send_command(cmd3)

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

    def set_dome_auto(self, auto: bool) -> bool:
        """Controls dome azimuth."""
        cmd = {"Command": "DOME", "SET": "AUTO" if auto else "STOP"}
        return self.send_command(cmd)

    def set_dome_shutter(self, shutter: SwopeDomeShutter) -> bool:
        """Controls dome shutter. OPEN, CLOSE, STOP"""
        cmd = {
            "Command": "SHUTTER",
            "SET": (
                "OPEN" if shutter == SwopeDomeShutter.OPEN else "CLOSE" if shutter == SwopeDomeShutter.CLOSE else "STOP"
            ),
        }
        return self.send_command(cmd)

    def set_screenpos(self, pos: SwopeScreenPos) -> bool:
        """Controls windscreen position."""
        cmd = {"Command": "SCREENPOS", "GO": pos.value}
        return self.send_command(cmd)

    def set_poweron(self, enable: bool) -> bool:
        """Enables motor drivers."""
        cmd = {"Command": "POWER_ON", "ENABLE": enable}
        return self.send_command(cmd)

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
                else "AUTO" if pos == SwopeFocuser.AUTO else "MANUAL" if pos == SwopeFocuser.MANUAL else "STOP"
            ),
        }
        return self.send_command(cmd)

    def get_focus(self) -> int:
        """Reports focus position."""
        cmd = {"Command": "FOCUSER"}
        return self.send_command(cmd)["FocusPos"]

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
        cmd = {"Command": "LOCALCONTROL"}
        return self.send_command(cmd)["LocalControl"]

    def get_platformdown(self) -> bool:
        """Reports if the platform is completely down."""
        cmd = {"Command": "PLATFORMDOWN"}
        return self.send_command(cmd)["Platform_is_down"]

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


if __name__ == "__main__":
    s = SwopeTCS()
    print("get_status", s.get_status())
    print("set_nextobj", s.set_nextobj(1.023, -29.087, 2000, "Orion", 180))
    print("set_slew_stop", s.set_slew_stop())
    print("set_track True", s.set_track(True))
    print("set_track False", s.set_track(False))
    print("set_trackrate", s.set_trackrate(1.5, -2, 225450))
    print("set_resetcset", s.set_resetcset())
    print("set_zeropoint", s.set_zeropoint(200.456, -100.879))
    print("set_tpoint true", s.set_tpoint(True))
    print("set_tpoint false", s.set_tpoint(False))
    print("set_keypad True", s.set_keypad(True))
    print("set_keypad False", s.set_keypad(False))
    print("ping", s.ping())
    print("set_domelight True", s.set_domelight(True))
    print("set_domelight False", s.set_domelight(False))
    print("set_dome_auto True/AUTO", s.set_dome_auto(True))
    print("set_dome_auto False/Manual", s.set_dome_auto(False))
    print("set_dome_shutter OPEN", s.set_dome_shutter(SwopeDomeShutter.OPEN))
    print("set_dome_shutter CLOSE", s.set_dome_shutter(SwopeDomeShutter.CLOSE))
    print("set_dome_shutter STOP", s.set_dome_shutter(SwopeDomeShutter.STOP))
    print("set_screenpos", s.set_screenpos(SwopeScreenPos.UP))
    print("set_screenpos", s.set_screenpos(SwopeScreenPos.DOWN))
    print("set_screenpos", s.set_screenpos(SwopeScreenPos.STOP))
    print("set_poweron True", s.set_poweron(True))
    print("set_poweron False", s.set_poweron(False))
    # print("set_guide True", s.set_guide(True))
    print("set_guide False", s.set_guide(False))
    print("set_focus_tempcoef", s.set_focus_tempcoef(0.5, 0.3, 0.2, 0.1))
    print("set_focus 0.5", s.set_focus(0.5))
    print("get_focus", s.get_focus())
    print("set_focus SwopeFocuser.AUTO", s.set_focus(SwopeFocuser.AUTO))
    print("set_focus SwopeFocuser.MANUAL", s.set_focus(SwopeFocuser.MANUAL))
    print("set_focus SwopeFocuser.STOP", s.set_focus(SwopeFocuser.STOP))
    print("get_version", version := s.get_version())
    assert version == "Swope-TCS version 1.1.8 Simulator"
    print("set_clutch1 True", s.set_clutch1(True))
    print("set_clutch1 False", s.set_clutch1(False))
    print("set_clutch2 True", s.set_clutch2(True))
    print("set_clutch2 False", s.set_clutch2(False))
    print("get_clutchstatus", s.get_clutchstatus())
    print("get_localcontrol", s.get_localcontrol())
    print("get_platformdown", s.get_platformdown())
    print("get_limits", s.get_limits())
    print("read_24v", s.read_24v())
    print("read_pressure", s.read_pressure())
    print("read_analog 0", s.read_analog(0))
    print("read_analog 1", s.read_analog(1))
    print("read_analog 2", s.read_analog(2))
    print("read_analog 3", s.read_analog(3))
    print("read_analog4_20 0", s.read_analog4_20(0))
    print("read_analog4_20 1", s.read_analog4_20(1))
    print("read_analog4_20 2", s.read_analog4_20(2))
    print("read_analog4_20 3", s.read_analog4_20(3))
    print("set_focuser_ramp 50", s.set_focuser_ramp(50))
    print("set_focuser_delay 28", s.set_focuser_delay(28))
    print("get_focuser_status", s.get_focuser_status())
    for i in [2, 3, 4, 5]:
        """
        Motor number correspondence: 2: HA SLOW
        3: HA FAST
        4: DEC SLOW
        5: DEC FAST
        """
        print(f"set_accel {i} 50", s.set_accel(i, 500))
        print(f"set_decel {i} 50", s.set_decel(i, 600))
    print("get_encstat", s.get_encstat())
    print("set_tubefans True", s.set_tubefans(True))
    print("set_tubefans False", s.set_tubefans(False))
    print("set_cset", s.set_cset())
    # print("set_exit", s.set_exit())
    # print("set_slew", s.set_slew())
    # print("set_slew COARSE_NORMAL", s.set_slew(SwopeSlewCoarse.NORMAL))
    # print("set_slew COARSE_STOP", s.set_slew(SwopeSlewCoarse.COARSE_STOP))
    # print("set_slew COARSE_TRACK", s.set_slew(SwopeSlewCoarse.COARSE_TRACK))
    print("set_wave", s.set_wave(500))

