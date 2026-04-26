import pytest

from chimera_swope.util.swope.tcs.swope_tcs import (
    SwopeDomeShutter,
    SwopeFocuser,
    SwopeScreenPos,
    SwopeSlewCoarse,
    SwopeTCS,
)

pytestmark = pytest.mark.hardware


@pytest.fixture(scope="module")
def swope_tcs():
    yield SwopeTCS()


def test_get_status(swope_tcs):
    status = swope_tcs.get_status()
    assert "Airmass" in status
    assert "Azi" in status
    assert "Alt" in status
    assert "Dec" in status
    # todo: add more checks


def test_set_nextobj(swope_tcs):
    assert swope_tcs.set_nextobj(1.023, -29.087, 2000, "Orion", 180) is True


def test_set_slew(swope_tcs):
    assert swope_tcs.get_poweron() is False  # should start powered off

    # can't power on and slew in simulator currently
    with pytest.raises(Exception):
        swope_tcs.set_slew()
    with pytest.raises(Exception):
        swope_tcs.set_slew(coarse=SwopeSlewCoarse.COARSE_TRACK)


def test_set_offset(swope_tcs):
    # tracking off:
    swope_tcs.set_track(False)
    with pytest.raises(Exception) as execinfo:
        swope_tcs.set_offset(10.5, -5.25)
        assert "Telescope isn't tracking" in str(execinfo.value)
    # tracking on, fast gear
    swope_tcs.set_track(True)
    with pytest.raises(Exception) as execinfo:
        swope_tcs.set_offset(10.5, -5.25)
        assert "Telescope isn't on slow gear" in str(execinfo.value)
    # tracking on, slow gear
    # todo: can't power on and slew in simulator currently


def test_set_slew_stop(swope_tcs):
    assert swope_tcs.set_slew_stop() is True


def test_set_track_true(swope_tcs):
    assert swope_tcs.set_track(True) is True


def test_set_track_false(swope_tcs):
    assert swope_tcs.set_track(False) is True


def test_set_trackrate(swope_tcs):
    assert swope_tcs.set_trackrate(1.5, -2, 225450) is True


def test_set_resetcset(swope_tcs):
    assert swope_tcs.set_resetcset() is True


def test_set_zeropoint(swope_tcs):
    assert swope_tcs.set_zeropoint(200.456, -100.879) is True


def test_set_tpoint_true(swope_tcs):
    assert swope_tcs.set_tpoint(True) is True


def test_set_tpoint_false(swope_tcs):
    assert swope_tcs.set_tpoint(False) is True


def test_set_keypad_true(swope_tcs):
    assert swope_tcs.set_keypad(True) is True


def test_set_keypad_false(swope_tcs):
    assert swope_tcs.set_keypad(False) is True


def test_ping(swope_tcs):
    assert swope_tcs.ping() is True


def test_set_domelight_true(swope_tcs):
    assert swope_tcs.set_domelight(True) is True


def test_set_domelight_false(swope_tcs):
    assert swope_tcs.set_domelight(False) is True


def test_set_dome_auto_true(swope_tcs):
    assert swope_tcs.set_dome_auto(True) is True


def test_set_dome_auto_false(swope_tcs):
    assert swope_tcs.set_dome_auto(False) is True


def test_set_dome_shutter_open(swope_tcs):
    assert swope_tcs.set_dome_shutter(SwopeDomeShutter.OPEN) is True


def test_set_dome_shutter_close(swope_tcs):
    assert swope_tcs.set_dome_shutter(SwopeDomeShutter.CLOSE) is True


def test_set_dome_shutter_stop(swope_tcs):
    assert swope_tcs.set_dome_shutter(SwopeDomeShutter.STOP) is True


# def test_set_dome_azimuth(swope_tcs):
#     assert swope_tcs.set_dome_azimuth(180) is True


def test_get_dome_shutter(swope_tcs):
    status = swope_tcs.get_dome_shutter()
    assert status in [SwopeDomeShutter.OPEN, SwopeDomeShutter.CLOSE]


def test_is_dome_in_sync(swope_tcs):
    assert swope_tcs.is_dome_in_sync() is False  # should start out of sync


def test_is_dome_moving(swope_tcs):
    assert swope_tcs.is_dome_moving() is False  # should start not moving


def test_get_domelight(swope_tcs):
    assert swope_tcs.get_domelight() is False  # should start off


def test_set_screenpos_up(swope_tcs):
    assert swope_tcs.set_screenpos(SwopeScreenPos.UP) is True


def test_set_screenpos_down(swope_tcs):
    assert swope_tcs.set_screenpos(SwopeScreenPos.DOWN) is True


def test_set_screenpos_stop(swope_tcs):
    assert swope_tcs.set_screenpos(SwopeScreenPos.STOP) is True


def test_get_screenpos(swope_tcs):
    pos = swope_tcs.get_screenpos()
    assert type(pos) == float


def test_get_screenopen(swope_tcs):
    assert swope_tcs.get_screenopen() is True  # should start open


def test_get_temp(swope_tcs):
    temp = swope_tcs.get_temp()
    print("Temperature readings:", temp)
    assert len(temp) == 2  # should return two temperature readings


def test_set_poweron_true(swope_tcs):
    assert swope_tcs.set_poweron(True) is True


def test_set_poweron_false(swope_tcs):
    assert swope_tcs.set_poweron(False) is True


def test_set_guide_false(swope_tcs):
    assert swope_tcs.set_guide(False) is True


def test_set_focus(swope_tcs):
    assert swope_tcs.set_focus(20042) is True


def test_set_focuser_setpoint(swope_tcs):
    assert swope_tcs.set_focuser_setpoint(20042) is True


def test_get_focus(swope_tcs):
    assert swope_tcs.get_focus() == 20042


def test_set_focus_auto(swope_tcs):
    assert swope_tcs.set_focus(SwopeFocuser.AUTO) is True


def test_set_focus_manual(swope_tcs):
    assert swope_tcs.set_focus(SwopeFocuser.MANUAL) is True


def test_set_focus_stop(swope_tcs):
    assert swope_tcs.set_focus(SwopeFocuser.STOP) is True


def test_get_version(swope_tcs):
    version = swope_tcs.get_version()
    assert version == "Swope-TCS version 1.1.11 Simulator"


def test_set_clutch1_true(swope_tcs):
    assert swope_tcs.set_clutch1(True) is True


def test_set_clutch1_false(swope_tcs):
    assert swope_tcs.set_clutch1(False) is True


def test_set_clutch2_true(swope_tcs):
    assert swope_tcs.set_clutch2(True) is True


def test_set_clutch2_false(swope_tcs):
    assert swope_tcs.set_clutch2(False) is True


def test_get_clutchstatus(swope_tcs):
    assert swope_tcs.get_clutchstatus() is True


def test_get_localcontrol(swope_tcs):
    assert swope_tcs.get_localcontrol() is False  # should start with no local control


def test_get_platformdown(swope_tcs):
    assert swope_tcs.get_platformdown() is False  # should start with platform up


def test_get_limits(swope_tcs):
    limits = swope_tcs.get_limits()
    assert "HardLimits" in limits


def test_read_24v(swope_tcs):
    volts = swope_tcs.read_24v()
    assert "SysADC" in volts
    assert "SysVolt" in volts


def test_read_pressure(swope_tcs):
    pressure = swope_tcs.read_pressure()
    assert "mBar" in pressure


@pytest.mark.parametrize("channel", [0, 1, 2, 3])
def test_read_analog(swope_tcs, channel):
    analog = swope_tcs.read_analog(channel)
    assert "Volt" in analog


@pytest.mark.parametrize("channel", [0, 1, 2, 3])
def test_read_analog4_20(swope_tcs, channel):
    assert "mA" in swope_tcs.read_analog4_20(channel)


def test_set_focuser_ramp(swope_tcs):
    assert swope_tcs.set_focuser_ramp(50) is True


def test_set_focuser_delay(swope_tcs):
    assert swope_tcs.set_focuser_delay(28) is True


def test_get_focuser_status(swope_tcs):
    status = swope_tcs.get_focuser_status()
    assert isinstance(status, dict)


@pytest.mark.parametrize("motor_num", [2, 3, 4, 5])
def test_set_accel(swope_tcs, motor_num):
    assert swope_tcs.set_accel(motor_num, 500) is True


@pytest.mark.parametrize("motor_num", [2, 3, 4, 5])
def test_set_decel(swope_tcs, motor_num):
    assert swope_tcs.set_decel(motor_num, 600) is True


def test_get_encstat(swope_tcs):
    encstat = swope_tcs.get_encstat()
    assert isinstance(encstat, dict)


def test_tubefans(swope_tcs):
    assert swope_tcs.set_tubefans(True) is True
    assert swope_tcs.set_tubefans(False) is True


def test_set_focus_tempcoef(swope_tcs):
    assert swope_tcs.set_focus_tempcoef(0.5, 0.3, 0.2, 0.1) is True


def test_set_cset(swope_tcs):
    assert swope_tcs.set_cset() is True


def test_wave(swope_tcs):
    assert swope_tcs.set_wave(500) is True


# def test_set_exit(swope_tcs):
#     assert swope_tcs.set_exit() is True
#     time.sleep(1)
#     with pytest.raises(ConnectionRefusedError):
#         SwopeTCS()
