from chimera.instruments.rotator import RotatorBase

from chimera_swope.util.galil.galil import Galil


class SwopeRotator(RotatorBase):
    __config__ = {"galil_host": "127.0.0.1", "galil_port": 2001}
    __config__["device"] = __config__["galil_host"]
    __config__["focuser_model"] = "Henrietta Swope Rotator"

    def __init__(self):
        RotatorBase.__init__(self)

    def __start__(self):
        print("@@>", self["galil_host"], self["galil_port"])
        self.galil: Galil = Galil(self["galil_host"], self["galil_port"])
        self.galil.connect()

        pass

    def get_position(self):
        return -self.galil.get_position_angular()

    def move_to(self, angle):
        self.move_begin()
        self.galil.move_to_angle(-angle)
        self.move_complete()

    def move_by(self, offset):
        self.move_begin()
        self.move_to(
            self.get_position() + offset
        )  # todo: wrap around 360, make sure within limits, use actual hardware
        self.move_complete()
