
import cv2
import numpy as np
import requests
import socket

# Phone camera stream
STREAM_URL = "http://192.168.12.129:8080/stream.mjpg"

# Arduino wireless connection
ARDUINO_IP = "192.168.4.1"
ARDUINO_PORT = 5001

# Red color detection settings (HSV)
LOWER_RED_1 = np.array([0, 100, 100])
UPPER_RED_1 = np.array([10, 255, 255])

LOWER_RED_2 = np.array([160, 100, 100])
UPPER_RED_2 = np.array([179, 255, 255])

# Target detection settings
MIN_TARGET_AREA = 500
CENTER_TOLERANCE = 50

# Motor speeds
FORWARD_SPEED = 560
TURN_SPEED = 540


def open_camera_stream(url):
    print("Connecting to phone camera...")

    response = requests.get(url, stream=True, timeout=10)

    if response.status_code != 200:
        raise ConnectionError(
            f"Could not connect to camera: {response.status_code}"
        )

    print("Camera connected!")
    return response


def read_frame(stream):
    buffer = b""

    for chunk in stream.iter_content(chunk_size=4096):
        if not chunk:
            continue

        buffer += chunk

        start = buffer.find(b"\xff\xd8")

        if start == -1:
            buffer = buffer[-1:]
            continue

        end = buffer.find(b"\xff\xd9", start + 2)

        if end == -1:
            buffer = buffer[start:]
            continue

        jpg = buffer[start:end + 2]
        buffer = buffer[end + 2:]

        frame = cv2.imdecode(
            np.frombuffer(jpg, dtype=np.uint8),
            cv2.IMREAD_COLOR
        )

        if frame is not None:
            return frame

    return None


def send_motor_command(udp_socket, left_speed, right_speed):
    message = f"MOTOR,{left_speed},{right_speed}"

    udp_socket.sendto(
        message.encode(),
        (ARDUINO_IP, ARDUINO_PORT)
    )


def stop_robot(udp_socket):
    udp_socket.sendto(
        b"STOP",
        (ARDUINO_IP, ARDUINO_PORT)
    )


def main():
    udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    stream = None

    try:
        stream = open_camera_stream(STREAM_URL)

        print("Red color-seeking mode started.")
        print("Press Q to quit.")
        print("Keep the robot in an open area while testing.")

        last_direction = None

        while True:
            frame = read_frame(stream)

            if frame is None:
                stop_robot(udp_socket)
                continue

            # Convert image from BGR to HSV
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

            # Detect red using two HSV ranges
            mask1 = cv2.inRange(
                hsv,
                LOWER_RED_1,
                UPPER_RED_1
            )

            mask2 = cv2.inRange(
                hsv,
                LOWER_RED_2,
                UPPER_RED_2
            )

            # Combine both red masks
            mask = cv2.bitwise_or(mask1, mask2)

            # Find red objects
            contours, _ = cv2.findContours(
                mask,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )

            # Ignore small red regions
            valid_contours = [
                contour for contour in contours
                if cv2.contourArea(contour) > MIN_TARGET_AREA
            ]

            direction = "NO TARGET"

            if valid_contours:
                # Select the largest red object
                largest = max(
                    valid_contours,
                    key=cv2.contourArea
                )

                # Find the bounding box
                x, y, w, h = cv2.boundingRect(largest)

                # Calculate the object's center
                center_x = x + w // 2
                center_y = y + h // 2

                # Find the center of the camera image
                frame_center = frame.shape[1] // 2

                # Determine the target's direction
                if center_x < frame_center - CENTER_TOLERANCE:
                    direction = "LEFT"

                elif center_x > frame_center + CENTER_TOLERANCE:
                    direction = "RIGHT"

                else:
                    direction = "CENTER"

                # Draw a box around the target
                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    (0, 255, 0),
                    2
                )

                # Mark the target's center
                cv2.circle(
                    frame,
                    (center_x, center_y),
                    5,
                    (0, 0, 255),
                    -1
                )

                # Show target position
                cv2.putText(
                    frame,
                    f"{direction}: ({center_x}, {center_y})",
                    (x, max(y - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2
                )

            # Send motor commands based on target direction
            if direction == "LEFT":
                send_motor_command(
                    udp_socket,
                    -TURN_SPEED,
                    TURN_SPEED
                )

            elif direction == "RIGHT":
                send_motor_command(
                    udp_socket,
                    TURN_SPEED,
                    -TURN_SPEED
                )

            elif direction == "CENTER":
                send_motor_command(
                    udp_socket,
                    FORWARD_SPEED,
                    FORWARD_SPEED
                )

            else:
                stop_robot(udp_socket)

            # Print only when the direction changes
            if direction != last_direction:
                print(f"Target direction: {direction}")
                last_direction = direction

            # Display current direction
            cv2.putText(
                frame,
                f"Direction: {direction}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2
            )

            # Display camera and red mask
            cv2.imshow("Red Color-Seeking Robot", frame)
            cv2.imshow("Red Color Mask", mask)

            # Press Q to exit
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    except KeyboardInterrupt:
        print("\nStopping robot...")

    finally:
        # Stop the motors when the program exits
        try:
            stop_robot(udp_socket)
        except OSError:
            pass

        if stream is not None:
            stream.close()

        udp_socket.close()
        cv2.destroyAllWindows()

        print("Program stopped.")


if __name__ == "__main__":
    main()
