import socket
import time


class Henrietta:
    def __init__(self, ip_address: str = "127.0.0.1", port: int = 52801):
        self.ip_address = ip_address
        self.port = port
        self.socket = None
        self._connected = False
        self.wheels = ["grism", "diffuser", "filter", "slit", "slide", "moving"]
        self.move_timeout = 40  # seconds

    def open(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.connect((self.ip_address, self.port))
        self._connected = True

    def close(self):
        if self.socket:
            self.socket.close()
            self.socket = None
        self._connected = False

    def get_status(self):
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        # Send a request to get the status of the instrument
        self.socket.sendall(b"status\n")
        response = self.socket.recv(1024)
        return response.decode().strip().split(" ")

    # Wheel control methods
    @property
    def is_moving(self):
        return self.get_status()[1] == "1"

    def get_wheels(self, parse_str: str | None = None):
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        if parse_str is None:
            # Send a request to get wheel information
            self.socket.sendall(b"get_wheels\n")
            response = self.socket.recv(1024)
            response = response.decode().strip().split(",")
        else:
            # Parse the provided string
            response = parse_str.strip().split(",")
        if "-Efailed" in response[0]:
            raise RuntimeError(
                "Failed to get wheels information. State may be invalid."
            )
        ret = dict(zip(self.wheels, response))
        ret["moving"] = ret["moving"] == "1"  # Convert moving to boolean
        return ret

    def move_wheel(self, wheel: str, position: int):
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        if wheel not in self.wheels:
            raise ValueError(f"Invalid wheel: {wheel}. Valid wheels are: {self.wheels}")
        # Send a command to set the wheel position
        command = f"move_{wheel} {position}\n".encode()
        self.socket.sendall(command)
        self.socket.recv(1024)
        t = time.time()
        while self.is_moving:  # Wait until the wheel stops moving
            if time.time() - t > self.move_timeout:
                raise TimeoutError(
                    f"Timeout while moving {wheel} wheel to position {position}."
                )
            time.sleep(0.1)
        return self.get_wheels()

    def move_grism(self, position: int):
        return self.move_wheel("grism", position)

    def move_diffuser(self, position: int):
        return self.move_wheel("diffuser", position)

    def move_filter(self, position: int):
        return self.move_wheel("filter", position)

    def move_slit(self, position: int):
        return self.move_wheel("slit", position)

    def move_slide(self, position: int):
        return self.move_wheel("slide", position)

    # Exposure control methods
    @property
    def is_exposing(self) -> bool:
        return self.get_status()[0] == "1"

    def exposure_time(self, seconds: float | None = None) -> float:
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        # Send a command to set the exposure time
        if seconds is None:
            command = b"exptime\n"
        else:
            command = f"exptime {seconds}\n".encode()
        self.socket.sendall(command)
        response = self.socket.recv(1024)
        return float(response.decode().strip())

    def start_exposure(self) -> str:
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        self.socket.sendall(b"start\n")
        response = self.socket.recv(1024).decode().strip()
        if response.startswith("-E"):
            raise RuntimeError(f"Failed to start exposure: {response}")
        return response

    def set_object_name(self, object_name: str) -> bool:
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        # Send a command to start the exposure
        self.socket.sendall(f"object {object_name}\n".encode())
        response = self.socket.recv(1024)
        return response.decode().strip() == "ok"

    def expose(
        self, seconds: float | None = None, object_name: str | None = None
    ) -> str:
        if object_name is not None:
            self.set_object_name(object_name)
        if seconds is not None:
            self.last_exptime = self.exposure_time(seconds)
        path = self.start_exposure()
        if not self.is_exposing:
            raise RuntimeError("Failed to start exposure.")
        while self.is_exposing:
            time.sleep(0.1)
        return path

    def set_exposure_type(self, type: str) -> bool:
        if type == "zero":
            type = "bias"
        if type == "skyflat":
            type = "flat"
        if type not in [
            "BIAS",
            "DARK",
            "FLAT",
            "OBJECT",
            "bias",
            "dark",
            "flat",
            "object",
        ]:
            raise ValueError(
                f"Invalid exposure type: {type}. Must be one of BIAS, DARK, FLAT, OBJECT."
            )
        if not self._connected:
            raise ConnectionError("Henrietta is not connected.")
        # Send a command to set the exposure type
        command = f"imagetype {type.lower()}\n".encode()
        self.socket.sendall(command)
        response = self.socket.recv(1024)
        return response.decode().strip() == type.lower()  # FIXME: fix for swope CCD
