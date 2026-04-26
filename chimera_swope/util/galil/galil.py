import logging
import math
import socket
import time
from datetime import datetime
from math import pi

log = logging.getLogger(__name__)


class Galil:
    ip_address: str
    port: int
    axis: str = "A"
    brushless_init_voltage: int = 3
    acceleration: int = 256000
    deceleration: int = 256000
    limit_deceleration: int = 9999999999
    speed: int = 125000
    jog_speed: int = 20
    min_abs_move_main: int = 370  # main encoder counts
    # encoder calibration
    ring_length: float = 2992.36701058  # mm
    max_error_rad: float = 0.12 / 1000  # radians (0.12 mrad)
    max_error_mm: float = max_error_rad * ring_length / (2 * pi)  # mm
    encoder_ratio: float = -25.4  # aux to main encoder ratio
    aux_counts_per_mm: float = 100_000  # aux encoder counts per mm
    soft_limits: tuple[int, int] = (
        4000000,
        290000000,
    )  # aux encoder counts # 3875069/3880188/3918323, 294349046/295437003/294409804
    zero_deg_position: float = 747.27256  # mm - measured during commissioning

    def __init__(
        self, ip_address: str, port: int = 23, auto_connect: bool = True
    ) -> None:
        self.ip_address = ip_address
        self.port = port
        self._socket = None
        self.connected = False
        self._brushless_zero_initialized = False
        if auto_connect:
            self.connect()

    def connect(self) -> bool:
        self.close()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.connect((self.ip_address, self.port))
        self.connected = True
        return self.connected

    def reset(self) -> bool:
        return self.send_command_check("RS")

    def _close_socket(self) -> None:
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
        self._socket = None
        self.connected = False

    def close(self):
        if self._socket:
            try:
                self.motor_off()
            except Exception:
                pass
            # self.reset()
            self._close_socket()

    def _send_recv(self, command: str) -> str:
        # flush any existing data
        try:
            self._socket.recv(1024, socket.MSG_DONTWAIT)
        except BlockingIOError:
            pass
        self._socket.send(command.encode("utf-8") + b"\r")
        return self._socket.recv(1024).decode("utf-8")

    def send_command(self, command: str) -> str:
        if not self.connected and not self.connect():
            raise Exception("Not connected to Galil controller")
        try:
            output = self._send_recv(command)
        except (
            BrokenPipeError,
            ConnectionResetError,
            ConnectionAbortedError,
            OSError,
        ) as e:
            log.warning("Galil connection lost (%s); reconnecting and retrying once", e)
            self._close_socket()
            self.connect()
            output = self._send_recv(command)
        if output.startswith("?"):
            raise Exception(f"Error command '{command}': {output.strip()}")
        return output

    def send_command_check(self, command: str) -> str:
        return self.send_command(command).endswith(":")

    def brushless_zero_init(self) -> bool:
        if not self._brushless_zero_initialized:
            self._brushless_zero_initialized = self.send_command_check(
                f"BZ{self.axis}={self.brushless_init_voltage}"
            )
        return self._brushless_zero_initialized

    def get_error(self) -> bool:
        while n_tries := 3 > 0:
            n_tries -= 1
            ret = self.send_command(f"MG_SS{self.axis}").split("\r")[0].strip()
            if ":" not in ret:
                return int(float(ret)) != 0
            time.sleep(0.1)
        raise Exception(f"Error getting error bits: {ret}")

    def motor_off(self) -> bool:
        return self.send_command_check(f"MO{self.axis}")

    def motor_on(self) -> bool:
        if self.brushless_zero_init():
            return self.send_command_check(f"SH{self.axis}")
        return False

    def set_speed(self) -> bool:
        return self.send_command_check(f"SP{self.axis}={self.speed:d}")

    def set_acceleration(self) -> bool:
        return self.send_command_check(f"AC{self.axis}={self.acceleration:d}")

    def set_deceleration(self) -> bool:
        return self.send_command_check(f"DC{self.axis}={self.deceleration:d}")

    def set_limit_deceleration(self) -> bool:
        return self.send_command_check(f"SD{self.axis}={self.limit_deceleration:d}")

    def set_position(self, position: int) -> bool:
        return self.send_command_check(f"DP{self.axis}={position}")

    def init_absolute_distance(self, distance: int) -> bool:
        ret = True
        ret &= self.set_acceleration()
        ret &= self.set_deceleration()
        ret &= self.set_limit_deceleration()
        ret &= self.set_speed()
        ret &= self.set_position(0)
        ret &= self.send_command_check(f"PA{self.axis}={distance}")
        ret &= self.motor_on()
        return ret

    def is_moving(self) -> bool:
        # this method is not working
        # cmd = self.send_command(f"MG_BG{self.axis}")
        # return float(cmd.split("\r")[0].strip()) > 0
        p0 = self.get_position_aux()
        time.sleep(0.2)
        p1 = self.get_position_aux()
        return p1 != p0

    def begin(self) -> bool:
        return self.send_command_check(f"BG{self.axis}")

    def move_absolute_distance(self, distance: int) -> bool:
        # todo: check limits
        if not self.init_absolute_distance(distance):
            return False
        ret = self.begin()
        while self.is_moving():
            pass
        ret &= self.motor_off()
        return ret

    def get_position_aux(self) -> int:
        while n_tries := 3 > 0:
            n_tries -= 1
            ret = self.send_command(f"TD{self.axis}").split("\r")[0].strip()
            if ":" not in ret:
                return int(ret)
            time.sleep(0.1)
        raise Exception(f"Error getting position: {ret}")

    def get_position_angular(self) -> float:
        return self.position_to_angle(self.get_position_aux() / self.aux_counts_per_mm)

    def get_torque(self) -> float:
        ret = self.send_command("TT").split("\r")[0].strip()
        if ":" in ret:
            raise Exception(f"Error getting torque: {ret}")
        return float(ret)

    def get_analog(self, input: int) -> float:
        ret = self.send_command(f"MG @AN[{input}]").split("\r")[0].strip()
        if ":" in ret:
            raise Exception(f"Error getting analog input {input}: {ret}")
        return float(ret)

    def check_limits(self) -> bool:
        pos = self.get_position_aux()
        if pos < self.soft_limits[0]:
            print(f"Position {pos} below soft limit {self.soft_limits[0]}")
            self.stop()
            return False
        if pos > self.soft_limits[1]:
            print(f"Position {pos} above soft limit {self.soft_limits[1]}")
            self.stop()
            return False
        return True

    def get_position_main(self) -> int:
        return int(self.send_command(f"TP{self.axis}").split("\r")[0].strip())

    def jog(self, velocity: int) -> bool:
        ret = self.motor_on()
        ret &= self.send_command_check(f"JG{self.axis}={velocity}")
        ret &= self.begin()
        return ret

    def jog_distance_aux(self, velocity: int, distance: int) -> bool:
        t0 = time.time()
        start_pos = self.get_position_aux()
        self.set_position(0)
        self.jog(velocity)
        print(
            f"Starting aux position: {start_pos}, Target distance: {distance}, Velocity: {velocity}"
        )
        while abs(x := (self.get_position_aux() - start_pos)) < abs(distance):
            print(
                f"Diff: {x}, Aux Position: {self.get_position_aux()}, Main position: {self.get_position_main()}, Target: {distance}, Torque: {self.get_torque()}"
            )
            if not self.check_limits():
                return False
            time.sleep(0.01)
        print(
            f"Diff: {x}, Aux Position: {self.get_position_aux()}, Main position: {self.get_position_main()}, Target: {distance}, Torque: {self.get_torque()}"
        )
        print(f"Time taken to jog distance: {time.time() - t0:.2f} seconds")
        ret = self.stop()
        time.sleep(1)
        return ret & self.motor_off()

    def stop(self) -> bool:
        return self.send_command_check(f"ST{self.axis}")

    def _calibrate_position(self, step_size: int = -50000) -> bool:
        # NEG limit = 295043072
        #             250000000
        # POS limit = 2818048
        # 3500000
        #   50000
        fp = open(
            f"calibration_{step_size}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt",
            "w",
        )
        while 2_500_000 < (aux_before := self.get_position_aux()) < 290_000_000:
            self.move_absolute_distance(step_size)
            main = self.get_position_main()
            aux_after = self.get_position_aux()
            torque = self.get_torque()
            print(f"{main}, {aux_before}, {aux_after}, {torque}")
            fp.write(f"{main}, {aux_before}, {aux_after}, {torque}\n")
            fp.flush()
        fp.close()
        return True

    def move_to_position(self, position: float, high_precision: bool = True) -> bool:
        """
        Move the motor to the specified position in mm on the aux encoder.
        Args:
            position (float): The target position in mm.
        """
        # check limits
        if position * self.aux_counts_per_mm < self.soft_limits[0]:
            self.stop()
            self.motor_off()
            return False
        if position * self.aux_counts_per_mm > self.soft_limits[1]:
            self.stop()
            self.motor_off()
            return False

        # move
        t0 = time.time()
        n_tries = 5
        while n_tries > 0:
            n_tries -= 1
            current_position = self.get_position_aux()
            current_position_mm = current_position / self.aux_counts_per_mm
            # Check if the position is already reached
            if abs(position - current_position_mm) < self.max_error_mm:
                return True
            # Calculate the distance to move
            distance_aux = position * self.aux_counts_per_mm - current_position
            distance_main = distance_aux / self.encoder_ratio
            # Move the motor - absolute
            if abs(distance_main) > self.min_abs_move_main and n_tries > 0:
                self.move_absolute_distance(int(distance_main))
            else:
                # Move the motor - jog if distance is too short to be accurate or on the last try
                if high_precision:
                    self.jog_distance_aux(
                        math.copysign(self.jog_speed, distance_main), int(distance_aux)
                    )
            position_error = abs(
                self.get_position_aux() / self.aux_counts_per_mm - position
            )
            print(
                f"{position}, {n_tries}, {position_error}, {position_error * self.aux_counts_per_mm / self.encoder_ratio}, {distance_aux}, {distance_main}, {time.time() - t0:.2f},{position_error <= self.max_error_mm}"
            )
            # Check if the position is reached within the acceptable error
            if position_error <= self.max_error_mm:
                return True
        return position_error <= self.max_error_mm

    def angle_to_position(self, angle: float) -> float:
        """
        Convert an angle in degrees to the corresponding position on the aux encoder.
        Args:
            angle (float): The angle in degrees.
        Returns:
            float: The corresponding position on the aux encoder in mm.
        """
        position = self.zero_deg_position + self.ring_length * angle / 360.0
        if abs(position) > self.soft_limits[1] / self.aux_counts_per_mm:
            raise Exception(
                f"Distance {position} exceeds soft limit {self.soft_limits[1] / self.aux_counts_per_mm}."
            )
        if abs(position) < self.soft_limits[0] / self.aux_counts_per_mm:
            raise Exception(
                f"Distance {position} is below soft limit {self.soft_limits[0] / self.aux_counts_per_mm}."
            )
        return position

    def position_to_angle(self, position: float) -> float:
        """
        Convert a position on the aux encoder in mm to the corresponding angle in degrees.
        Args:
            position (float): The position on the aux encoder in mm.
        Returns:
            float: The corresponding angle in degrees.
        """
        angle = (position - self.zero_deg_position) * 360.0 / self.ring_length
        return angle

    def move_to_angle(self, angle: float, high_precision: bool = True) -> bool:
        """
        Move the motor to the specified angle in degrees.
        Args:
            angle (float): The target angle in degrees.
        """
        position = self.angle_to_position(angle)
        return self.move_to_position(position, high_precision)

    def move_to_angle_with_limit(self, angle: float, limit: float = 180.0) -> bool:
        """
        Move the motor to the specified angle in degrees with a limit check.
        Args:
            angle (float): The target angle in degrees.
            limit (float): The limit in degrees to check against.
        """
        if abs(angle) > limit:
            print(f"Angle {angle} exceeds limit {limit}.")
            return False
        return self.move_to_angle(angle)

    def _test_move_angles(self):
        for i in list(range(-8, 0)) + list(range(0, 7)):
            t0 = time.time()
            angle = i * 22.5
            success = self.move_to_angle(angle)
            if not success:
                print(f"Failed to move to angle: {angle}")
            else:
                elapsed_time = time.time() - t0
                print(
                    f"Time taken to move to angle {angle}: {elapsed_time:.2f} seconds"
                )
            time.sleep(1)

    def _test_torque(self):
        fp = open(
            f"torque_test_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt",
            "w",
        )
        fp.write("timestamp, direction, aux_position, main_position, angle, torque\n")
        margin = 100_000
        low = self.soft_limits[0] + margin
        high = self.soft_limits[1] - margin
        self.move_to_angle(
            self.position_to_angle(low / self.aux_counts_per_mm), high_precision=False
        )
        # encoder_ratio is negative: negative main velocity -> increasing aux (CCW)
        for direction, velocity, reached in (
            ("ccw", -self.speed, lambda p: p >= high),
            ("cw", self.speed, lambda p: p <= low),
        ):
            if reached(self.get_position_aux()):
                continue
            self.jog(velocity)
            while not reached(pos := self.get_position_aux()):
                torque = self.get_torque()
                main = self.get_position_main()
                angle = self.position_to_angle(pos / self.aux_counts_per_mm)
                ts = datetime.now().isoformat()
                line = f"{ts}, {direction}, {pos}, {main}, {angle:.4f}, {torque}"
                print(line)
                fp.write(line + "\n")
                fp.flush()
            self.stop()
            while self.is_moving():
                pass
            self.motor_off()
        fp.close()
        return True

    def _test_precision(self):
        test_angles = [
            0,
            22.5,
            45,
            67.5,
            90,
            112.5,
            135,
            -22.5,
            -45,
            -67.5,
            -90,
            -112.5,
            -135,
        ]
        # test_angles = list(range(-20, 0)) + list(range(0, 20))
        # angle_range = -5, 5
        # angle_step = 0.007 * 2  # 0.12 mrad x 2 (in degrees)
        # test_angles = np.arange(angle_range[0], angle_range[1], angle_step).tolist()

        # min_angle = self.position_to_angle(self.soft_limits[0] / self.aux_counts_per_mm) + 1
        # max_angle = self.position_to_angle(self.soft_limits[1] / self.aux_counts_per_mm) - 1
        # test_angles = np.random.random(1000) * (max_angle - min_angle) + min_angle
        # test_angles = test_angles.tolist()
        for angle in test_angles:
            print(f"Moving to angle: {angle}")
            success = self.move_to_angle(angle)
            if not success:
                print(f"Failed to move to angle: {angle}")
                # continue
            actual_position_mm = self.get_position_aux() / self.aux_counts_per_mm
            expected_position_mm = self.angle_to_position(angle)
            error_mm = abs(actual_position_mm - expected_position_mm)
            error_rad = (error_mm * 2 * pi) / self.ring_length
            print(
                f"Angle: {angle} degrees, Expected Position: {expected_position_mm:.4f} mm, Actual Position: {actual_position_mm:.4f} mm, Error: {error_mm:.4f} mm ({error_rad * 1000:.4f} mrad)"
            )
