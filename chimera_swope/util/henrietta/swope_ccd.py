from henrietta.henrietta import Henrietta


class SwopeCCD(Henrietta):

    def __init__(self, host: str = "127.0.0.1", port: int = 51911):
        super().__init__(ip_address=host, port=port)
        self.wheels = ["filter", "moving"]  # SwopeCCD only has a filter wheel
