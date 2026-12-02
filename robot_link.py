"""Fast, reliable UDP link to the robot (Arduino UNO R4 WiFi access point).

Usage:
    from robot_link import RobotLink

    with RobotLink() as robot:
        robot.connect()            # waits until the robot answers
        robot.drive(150, 150)
        left, right = robot.read_telemetry()
"""
import socket
import time

ROBOT_IP = "192.168.4.1"  # fixed in wifi_helper.h (AP_IP)
ROBOT_WIFI = "Robot_AP"   # AP_SSID in wifi_helper.h
CMD_PORT = 5001
TELEM_PORT = 5002


def _ignore_windows_udp_reset(sock):
    # On Windows, a UDP packet sent before the robot is listening makes the
    # NEXT receive raise ConnectionResetError. Turn that behaviour off.
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        sock.ioctl(socket.SIO_UDP_CONNRESET, False)


class RobotLink:
    def __init__(self, ip=ROBOT_IP, cmd_port=CMD_PORT, telem_port=TELEM_PORT):
        self.addr = (ip, cmd_port)

        self.cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _ignore_windows_udp_reset(self.cmd_sock)

        self.telem_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _ignore_windows_udp_reset(self.telem_sock)
        self.telem_sock.bind(("", telem_port))
        self.telem_sock.setblocking(False)  # never wait for telemetry

        self.ticks = (None, None)  # latest (left, right) encoder ticks

    # ---------------- connecting ----------------
    def ping(self, timeout=0.2):
        """Send one PING. Returns round-trip time in ms, or None."""
        try:
            self.cmd_sock.sendto(b"PING", self.addr)
        except OSError:
            # e.g. "network is unreachable": laptop not on the robot WiFi yet
            time.sleep(timeout)
            return None

        start = time.monotonic()
        self.cmd_sock.settimeout(timeout)
        try:
            while True:
                data, _ = self.cmd_sock.recvfrom(64)
                if data.startswith(b"PONG"):
                    return (time.monotonic() - start) * 1000
        except (socket.timeout, ConnectionResetError):
            return None
        except OSError:
            return None

    def connect(self, timeout=30.0):
        """Ping every 0.2 s until the robot answers. Returns ping time in ms."""
        print(f"Looking for robot at {self.addr[0]} "
              f"(laptop must be on WiFi '{ROBOT_WIFI}')...")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rtt = self.ping()
            if rtt is not None:
                print(f"Robot connected. Ping: {rtt:.0f} ms")
                return rtt
        raise TimeoutError(
            f"No answer from robot at {self.addr[0]} after {timeout:.0f} s. "
            f"Check: robot powered on, laptop joined '{ROBOT_WIFI}', "
            f"and robot_udp.ino with PING support is uploaded."
        )

    # ---------------- driving ----------------
    def _send(self, msg):
        try:
            self.cmd_sock.sendto(msg, self.addr)
            return True
        except OSError:
            return False  # WiFi dropped; the robot stops itself after 500 ms

    def drive(self, left, right):
        """Set wheel speeds, -255..255. Send at least every 0.3 s or the
        robot's safety timeout stops it."""
        left = max(-255, min(255, int(left)))
        right = max(-255, min(255, int(right)))
        return self._send(f"MOTOR,{left},{right}".encode())

    def stop(self):
        # Sent 3 times because a single UDP packet can get lost.
        for _ in range(3):
            self._send(b"STOP")

    # ---------------- telemetry ----------------
    def read_telemetry(self):
        """Return the NEWEST (left, right) encoder ticks without waiting.
        Returns (None, None) until the first packet arrives."""
        while True:
            try:
                data, _ = self.telem_sock.recvfrom(128)
            except (BlockingIOError, ConnectionResetError):
                break
            except OSError:
                break
            parts = data.decode(errors="ignore").strip().split(",")
            if parts[0] == "ENC" and len(parts) == 3:
                try:
                    self.ticks = (int(parts[1]), int(parts[2]))
                except ValueError:
                    pass
        return self.ticks

    # ---------------- cleanup ----------------
    def close(self):
        self.stop()
        self.cmd_sock.close()
        self.telem_sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    # Quick connection test: python robot_link.py
    with RobotLink() as robot:
        robot.connect()
        for _ in range(5):
            rtt = robot.ping()
            print("ping:", "lost" if rtt is None else f"{rtt:.0f} ms")
            time.sleep(0.2)
