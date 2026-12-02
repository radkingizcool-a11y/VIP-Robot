import socket
import time

# CONFIGURATION - fill in your own values.
ARDUINO_IP = "192.168.12.124"  # IP printed by Arduino on Serial Monitor
CMD_PORT = 5001            # must match Arduino sketch
TELEM_PORT = 5002          # must match Arduino sketch

# Create UDP socket for sending commands.
cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Create UDP socket for receiving telemetry.
telem_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
telem_sock.bind(("", TELEM_PORT))
telem_sock.settimeout(0.1)

def send_command(left, right):
    msg = f"MOTOR,{int(left)},{int(right)}"
    cmd_sock.sendto(msg.encode(), (ARDUINO_IP, CMD_PORT))

def send_stop():
    cmd_sock.sendto(b"STOP", (ARDUINO_IP, CMD_PORT))

def read_telemetry():
    try:
        data, _ = telem_sock.recvfrom(128)
        parts = data.decode().strip().split(",")
        if parts[0] == "ENC" and len(parts) == 3:
            return int(parts[1]), int(parts[2])
    except socket.timeout:
        pass
    return None, None

print(f"Connecting to Arduino at {ARDUINO_IP}")
print("Sending test sequence: forward 2 seconds, stop, backward 2 seconds.")

try:
    print("Forward...")
    start = time.time()
    while time.time() - start < 2.0:
        send_command(150, 150)
        left_ticks, right_ticks = read_telemetry()
        if left_ticks is not None:
            print(f"  Ticks - L: {left_ticks:+6d}  R: {right_ticks:+6d}")
        time.sleep(0.05)

    send_stop()
    print("Stopped.")
    time.sleep(0.5)

    print("Backward...")
    start = time.time()
    while time.time() - start < 2.0:
        send_command(-150, -150)
        left_ticks, right_ticks = read_telemetry()
        if left_ticks is not None:
            print(f"  Ticks - L: {left_ticks:+6d}  R: {right_ticks:+6d}")
        time.sleep(0.05)

    send_stop()
    print("Done.")

except KeyboardInterrupt:
    send_stop()
    print("Interrupted - motors stopped.")

finally:
    cmd_sock.close()
    telem_sock.close()