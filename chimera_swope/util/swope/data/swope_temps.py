import socket
import time


class SwopeTemps:
    def __init__(self, host: str = "10.8.80.55", port: int = 10001):
        self._connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._connection.connect((host, port))
        self._last_status_time = 0
        self._status = {}
        self.labels = ["Tcell", "Tmirror", "Tin", "Tout", "Thvac"]

    def get_temperatures(self) -> dict:
        current_time = time.time()
        if current_time - self._last_status_time >= 5:  # refresh every 5 seconds
            self._connection.sendall(b"T\n")
            data = self._connection.recv(4096).decode("utf-8")
            lines = data.strip().split("\n")
            temps = {}
            for line in lines:
                for i, label in enumerate(line.split(";")):
                    temps[self.labels[i]] = float(label)
            self._status = temps
            self._last_status_time = current_time
        return self._status

    def close(self):
        self._connection.close()


if __name__ == "__main__":
    swope_temps = SwopeTemps()
    while True:
        try:
            temps = swope_temps.get_temperatures()
            print(temps)
            time.sleep(5)
        except KeyboardInterrupt:
            swope_temps.close()
            break
