from henrietta.henrietta import Henrietta


class SwopeCCD(Henrietta):

    def __init__(self, host: str = "127.0.0.1", port: int = 51911):
        super().__init__(ip_address=host, port=port)
        self.wheels = ["filter", "moving"]  # SwopeCCD only has a filter wheel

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
        return response.decode().strip() == "ok"
