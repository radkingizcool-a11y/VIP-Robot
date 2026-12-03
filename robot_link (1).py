"""Fast, reliable UDP link to the robot (Arduino UNO R4 WiFi on a phone hotspot).

The robot's IP address can change every time it joins the hotspot, so this
finds it automatically: it tries the last IP that worked, then asks every
address on the laptop's network "PING?" and uses whichever answers "PONG".

Usage:
    from robot_link import RobotLink

    with RobotLink() as robot:
        robot.connect()            # finds the robot and waits until it answers
        robot.drive(150, 150)
        left, right = robot.read_telemetry()
"""
import socket
import time
from pathlib import Path

# Leave as None to find the robot automatically. Or put the IP from the
# Arduino Serial Monitor here (e.g. "172.20.10.3") to skip the search.
ROBOT_IP = None

CMD_PORT = 5001
TELEM_PORT = 5002

# Remembers the last IP that worked, so reconnecting is instant.
_CACHE_FILE = Path(__file__).with_name(".robot_ip")


def _ignore_windows_udp_reset(sock):
    # On Windows, a UDP packet sent to an address that isn't listening makes
    # the NEXT receive raise ConnectionResetError. Turn that behaviour off.
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        sock.ioctl(socket.SIO_UDP_CONNRESET, False)


def _local_ipv4s():
    """The laptop's own IPv4 addresses (e.g. 172.20.10.2 on an iPhone hotspot)."""
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # sends nothing; just picks the WiFi adapter
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return [ip for ip in ips if not ip.startswith(("127.", "169.254."))]


def _load_cached_ip():
    try:
        return _CACHE_FILE.read_text().strip() or None
    except OSError:
        return None


def _save_cached_ip(ip):
    try:
        _CACHE_FILE.write_text(ip)
    except OSError:
        pass


class RobotLink:
    def __init__(self, ip=ROBOT_IP, cmd_port=CMD_PORT, telem_port=TELEM_PORT):
        self.fixed_ip = ip
        self.cmd_port = cmd_port
        self.addr = (ip, cmd_port) if ip else None

        self.cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.cmd_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        _ignore_windows_udp_reset(self.cmd_sock)

        self.telem_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _ignore_windows_udp_reset(self.telem_sock)
        self.telem_sock.bind(("", telem_port))
        self.telem_sock.setblocking(False)  # never wait for telemetry

        self.ticks = (None, None)  # latest (left, right) encoder ticks

    # ---------------- finding / connecting ----------------
    def _candidates(self):
        """Addresses to PING, most likely first."""
        if self.fixed_ip:
            return [self.fixed_ip]
        out = []
        cached = _load_cached_ip()
        if cached:
            out.append(cached)
        out.append("255.255.255.255")
        for own in _local_ipv4s():
            prefix = own.rsplit(".", 1)[0]
            out += [f"{prefix}.{n}" for n in range(1, 256) if f"{prefix}.{n}" != own]
        return out

    def connect(self, timeout=60.0):
        """Find the robot and wait until it answers. Returns ping time in ms."""
        if self.fixed_ip:
            print(f"Looking for robot at {self.fixed_ip}...")
        else:
            print("Searching for the robot on this network "
                  "(laptop must be on the same phone hotspot)...")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            round_start = time.monotonic()
            found = None
            # Never block while sending: an address with no device behind it
            # can stall a send, which would make us miss the robot's answer.
            self.cmd_sock.setblocking(False)
            for i, ip in enumerate(self._candidates()):
                try:
                    self.cmd_sock.sendto(b"PING", (ip, self.cmd_port))
                except OSError:
                    pass  # e.g. not on a network yet, or send buffer full
                if i % 32 == 31:  # check for an answer between batches
                    found = self._wait_for_pong(0.01)
                    if found:
                        break
            if not found:
                found = self._wait_for_pong(0.5)
            if found:
                self.addr = (found, self.cmd_port)
                _save_cached_ip(found)
                rtt = self.ping() or (time.monotonic() - round_start) * 1000
                print(f"Robot found at {found}. Ping: {rtt:.0f} ms")
                return rtt
            time.sleep(max(0.0, 1.0 - (time.monotonic() - round_start)))
        raise TimeoutError(
            f"No answer from the robot after {timeout:.0f} s. Check: hotspot ON "
            f"(2.4 GHz), robot Serial Monitor says 'Connected to hotspot', and "
            f"laptop is on the SAME hotspot. If Windows asked about the network, "
            f"allow Python through the firewall."
        )

    def _wait_for_pong(self, wait):
        """Listen up to `wait` seconds for a PONG. Returns the sender's IP or None."""
        end = time.monotonic() + wait
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                return None
            self.cmd_sock.settimeout(remaining)
            try:
                data, sender = self.cmd_sock.recvfrom(64)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError:
                return None
            if data.startswith(b"PONG"):
                return sender[0]

    def ping(self, timeout=0.2):
        """Send one PING to the robot. Returns round-trip time in ms, or None."""
        if self.addr is None:
            return None
        try:
            self.cmd_sock.sendto(b"PING", self.addr)
        except OSError:
            time.sleep(timeout)
            return None
        start = time.monotonic()
        self.cmd_sock.settimeout(timeout)
        try:
            while True:
                data, _ = self.cmd_sock.recvfrom(64)
                if data.startswith(b"PONG"):
                    return (time.monotonic() - start) * 1000
        except (socket.timeout, OSError):
            return None

    # ---------------- driving ----------------
    def _send(self, msg):
        if self.addr is None:
            return False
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
            except OSError:  # nothing waiting (BlockingIOError) or reset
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


def find_robot_ip(timeout=60.0):
    """Find the robot and return its IP address (for scripts that send
    their own UDP packets, like the color seekers)."""
    link = RobotLink()
    try:
        link.connect(timeout)
        return link.addr[0]
    finally:
        link.cmd_sock.close()
        link.telem_sock.close()


if __name__ == "__main__":
    # Quick connection test: python robot_link.py
    with RobotLink() as robot:
        robot.connect()
        for _ in range(5):
            rtt = robot.ping()
            print("ping:", "lost" if rtt is None else f"{rtt:.0f} ms")
            time.sleep(0.2)
