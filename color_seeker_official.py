import socket
import time
import threading
import cv2
import numpy as np
import requests

# ============================================================
# CONFIGURATION
# ============================================================

# Arduino IP from the Arduino Serial Monitor
ARDUINO_IP = "192.168.4.1"
CMD_PORT = 5001

# iPhone SimpleIPCamera stream URL from Exercise B
PHONE_URL = "http://192.168.12.129:8080/stream.mjpg"

# Motor speeds (PWM: 0-255)
# Start slowly for safer testing.
SCAN_SPEED = 80
FORWARD_SPEED = 255
TURN_GAIN = 255

# Reduce forward movement when the target is near the edge.
FORWARD_FALLOFF = 0.5

# Detection and stopping thresholds
MIN_AREA = 800
STOP_AREA = 45000
LOST_GRACE = 8

# ============================================================
# PHONE CAMERA STREAM
# ============================================================

class MobileVideoStream:
    """Read MJPEG frames from the phone in a background thread."""

    def __init__(self, url):
        self.url = url
        self.frame = None
        self.running = True
        self.lock = threading.Lock()

        self.thread = threading.Thread(
            target=self._run,
            daemon=True
        )
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                with requests.get(
                    self.url,
                    stream=True,
                    timeout=10
                ) as response:

                    response.raise_for_status()
                    buffer = b""

                    for chunk in response.iter_content(4096):
                        if not self.running:
                            break

                        if not chunk:
                            continue

                        buffer += chunk

                        while True:
                            start = buffer.find(b"\xff\xd8")

                            if start == -1:
                                buffer = buffer[-1:]
                                break

                            end = buffer.find(
                                b"\xff\xd9",
                                start + 2
                            )

                            if end == -1:
                                buffer = buffer[start:]
                                break

                            jpg = buffer[start:end + 2]
                            buffer = buffer[end + 2:]

                            image = cv2.imdecode(
                                np.frombuffer(jpg, np.uint8),
                                cv2.IMREAD_COLOR
                            )

                            if image is not None:
                                with self.lock:
                                    self.frame = image

            except Exception as error:
                if self.running:
                    print(
                        f"Phone stream reconnecting: {error}"
                    )
                    time.sleep(1)

    def read(self):
        with self.lock:
            if self.frame is None:
                return None
            return self.frame.copy()

    def stop(self):
        self.running = False


# ============================================================
# WIRELESS ROBOT CONTROL
# ============================================================

cmd_sock = socket.socket(
    socket.AF_INET,
    socket.SOCK_DGRAM
)


def send_motors(left, right):
    """Send left and right motor speeds to the Arduino."""

    left = int(np.clip(left, -255, 255))
    right = int(np.clip(right, -255, 255))

    message = f"MOTOR,{left},{right}"

    cmd_sock.sendto(
        message.encode(),
        (ARDUINO_IP, CMD_PORT)
    )


def stop_motors():
    """Immediately request that the Arduino stop the motors."""

    try:
        cmd_sock.sendto(
            b"STOP",
            (ARDUINO_IP, CMD_PORT)
        )
    except OSError:
        pass


# ============================================================
# WINDOWS AND HSV COLOR SLIDERS
# ============================================================

def noop(_):
    pass


cv2.namedWindow("Controls", cv2.WINDOW_NORMAL)
cv2.resizeWindow("Controls", 330, 360)
cv2.moveWindow("Controls", 0, 0)

cv2.namedWindow("Robot View", cv2.WINDOW_NORMAL)
cv2.resizeWindow("Robot View", 520, 390)
cv2.moveWindow("Robot View", 350, 0)

cv2.namedWindow("Mask", cv2.WINDOW_NORMAL)
cv2.resizeWindow("Mask", 520, 390)
cv2.moveWindow("Mask", 350, 420)

cv2.createTrackbar("H min", "Controls", 20, 179, noop)
cv2.createTrackbar("H max", "Controls", 35, 179, noop)

cv2.createTrackbar("S min", "Controls", 100, 255, noop)
cv2.createTrackbar("S max", "Controls", 255, 255, noop)

cv2.createTrackbar("V min", "Controls", 100, 255, noop)
cv2.createTrackbar("V max", "Controls", 255, 255, noop)

cv2.createTrackbar("Lock", "Controls", 0, 1, noop)


def hsv_bounds():
    """Read the HSV slider values."""

    get_value = lambda name: cv2.getTrackbarPos(
        name,
        "Controls"
    )

    lower = np.array([
        get_value("H min"),
        get_value("S min"),
        get_value("V min")
    ])

    upper = np.array([
        get_value("H max"),
        get_value("S max"),
        get_value("V max")
    ])

    return lower, upper


# ============================================================
# FIND THE COLORED OBJECT
# ============================================================

def find_object(frame, lower, upper):
    """
    Find the largest matching colored object.

    Returns:
        cx: horizontal center of object
        area: object contour area
        box: bounding rectangle
        mask: black-and-white detection image
    """

    hsv = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2HSV
    )

    mask = cv2.inRange(
        hsv,
        lower,
        upper
    )

    # Remove small noise and clean up the detected regions.
    mask = cv2.erode(
        mask,
        None,
        iterations=2
    )

    mask = cv2.dilate(
        mask,
        None,
        iterations=2
    )

    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    if not contours:
        return None, 0, None, mask

    biggest = max(
        contours,
        key=cv2.contourArea
    )

    area = cv2.contourArea(biggest)

    if area < MIN_AREA:
        return None, 0, None, mask

    x, y, box_width, box_height = cv2.boundingRect(
        biggest
    )

    center_x = x + box_width // 2

    box = (
        x,
        y,
        box_width,
        box_height
    )

    return center_x, area, box, mask


# ============================================================
# APPROACH AND STOP LOGIC
# ============================================================

def reached(area, box, frame_width, frame_height):
    """Determine whether the robot has reached the target."""

    if area >= STOP_AREA:
        return True

    if box is not None:
        x, y, box_width, box_height = box
        margin = 5

        # Stop if the object fills the image horizontally
        # or vertically.
        fills_height = (
            y <= margin
            and y + box_height >= frame_height - margin
        )

        fills_width = (
            x <= margin
            and x + box_width >= frame_width - margin
        )

        if fills_height or fills_width:
            return True

    return False


def decide(center_x, area, box, frame_width, frame_height):
    """
    Choose motor speeds based on the detected object.

    SEARCH: rotate to look for the object.
    PURSUE: drive toward the object while steering.
    ARRIVED: stop because the object is close enough.
    """

    # Object is not visible: rotate to search.
    if center_x is None:
        return -SCAN_SPEED, SCAN_SPEED, "SEARCH"

    # Object is close enough.
    if reached(
        area,
        box,
        frame_width,
        frame_height
    ):
        return 0, 0, "ARRIVED"

    # Normalize horizontal position from -1 to +1.
    error = (
        (center_x - frame_width / 2)
        / (frame_width / 2)
    )

    # Move more slowly when the object is near an edge.
    forward = FORWARD_SPEED * (
        1 - FORWARD_FALLOFF * min(abs(error), 1.0)
    )

    # Positive error means the object is to the right.
    turn = TURN_GAIN * error

    left_speed = int(forward + turn)
    right_speed = int(forward - turn)

    # Clamp speeds so they stay within the PWM range.
    left_speed = int(np.clip(left_speed, -255, 255))
    right_speed = int(np.clip(right_speed, -255, 255))

    return left_speed, right_speed, "PURSUE"


# ============================================================
# MAIN PROGRAM
# ============================================================

video = None

locked = False
locked_lower = None
locked_upper = None

arrived = False
lost = 0
last_area = 0

try:
    print("Starting color-seeking robot...")
    print("Connecting to phone camera...")

    video = MobileVideoStream(PHONE_URL)

    # Wait for the first valid camera frame.
    while video.read() is None:
        time.sleep(0.1)

    print("Phone camera connected.")
    print()
    print("1. Adjust HSV sliders until your object is white")
    print("   in the Mask window and the background is black.")
    print("2. Set Lock to 1 or press L to begin seeking.")
    print("3. Press L again to unlock and tune another color.")
    print("4. Press Q to quit.")
    print()
    print("Motors remain stopped until the color is locked.")

    while True:

        frame = video.read()

        if frame is None:
            stop_motors()
            continue

        frame_height, frame_width = frame.shape[:2]

        # Check whether the user has locked the color.
        lock_on = (
            cv2.getTrackbarPos("Lock", "Controls") == 1
        )

        if lock_on and not locked:
            locked_lower, locked_upper = hsv_bounds()
            locked = True

            arrived = False
            lost = 0
            last_area = 0

            print("Color locked. Autonomous seeking enabled.")

        elif not lock_on and locked:
            locked = False

            arrived = False
            lost = 0
            last_area = 0

            stop_motors()

            print("Color unlocked. Motors stopped.")

        # Use the saved HSV range when locked.
        if locked:
            lower = locked_lower
            upper = locked_upper
        else:
            lower, upper = hsv_bounds()

        center_x, area, box, mask = find_object(
            frame,
            lower,
            upper
        )

        # Default state while tuning.
        state = "TUNING"

        if not locked:
            stop_motors()

        else:
            # Update missing-object counter.
            if center_x is not None:
                lost = 0
                last_area = area
            else:
                lost += 1

            left_speed, right_speed, state = decide(
                center_x,
                area,
                box,
                frame_width,
                frame_height
            )

            # If the object disappears just after becoming
            # large, assume the camera is very close to it.
            if (
                state == "SEARCH"
                and lost <= LOST_GRACE
                and last_area >= STOP_AREA * 0.5
            ):
                left_speed = 0
                right_speed = 0
                state = "ARRIVED"

            # Keep stopped after arrival until the target
            # clearly becomes smaller.
            if arrived and not (
                center_x is not None
                and area < STOP_AREA * 0.6
            ):
                left_speed = 0
                right_speed = 0
                state = "ARRIVED"

            arrived = (state == "ARRIVED")

            if state == "ARRIVED":
                stop_motors()
            else:
                send_motors(
                    left_speed,
                    right_speed
                )

        # ----------------------------------------------------
        # DISPLAY DETECTION INFORMATION
        # ----------------------------------------------------

        if box is not None:
            x, y, box_width, box_height = box

            box_color = (
                (0, 255, 0)
                if locked
                else (170, 170, 170)
            )

            cv2.rectangle(
                frame,
                (x, y),
                (x + box_width, y + box_height),
                box_color,
                2
            )

            cv2.circle(
                frame,
                (
                    center_x,
                    y + box_height // 2
                ),
                5,
                (0, 0, 255),
                -1
            )

        # Draw a vertical center line.
        cv2.line(
            frame,
            (frame_width // 2, 0),
            (frame_width // 2, frame_height),
            (255, 255, 255),
            1
        )

        # Show current mode and detected object area.
        banner = (
            f"{'LOCKED' if locked else 'TUNING'}"
            f" | {state} | area={int(area)}"
        )

        cv2.putText(
            frame,
            banner,
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 255),
            2
        )

        if not locked:
            cv2.putText(
                frame,
                "Set Lock to 1 or press L to start",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 200, 255),
                2
            )

        cv2.imshow("Robot View", frame)
        cv2.imshow("Mask", mask)

        # Keyboard controls.
        key = cv2.waitKey(1) & 0xFF

        if key == ord("q"):
            break

        elif key == ord("l"):
            current_lock = cv2.getTrackbarPos(
                "Lock",
                "Controls"
            )

            cv2.setTrackbarPos(
                "Lock",
                "Controls",
                0 if current_lock == 1 else 1
            )

except KeyboardInterrupt:
    print("\nProgram interrupted.")

except Exception as error:
    print(f"\nError: {error}")

finally:
    # Always attempt to stop the robot before exiting.
    stop_motors()

    if video is not None:
        video.stop()

    cmd_sock.close()
    cv2.destroyAllWindows()

    print("Stopped. Check that the robot's motors have stopped.")
