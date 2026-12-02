import socket
import time
import pygame

ARDUINO_IP = "192.168.4.1"
CMD_PORT = 5001
TELEM_PORT = 5002

# UDP sockets
cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
telem_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
telem_sock.bind(("", TELEM_PORT))
telem_sock.settimeout(0.05)


def send_command(left, right):
    msg = f"MOTOR,{int(left)},{int(right)}"
    cmd_sock.sendto(msg.encode(), (ARDUINO_IP, CMD_PORT))


def send_stop():
    cmd_sock.sendto(b"STOP", (ARDUINO_IP, CMD_PORT))


# ---------------- PYGAME INIT ----------------
pygame.init()
screen = pygame.display.set_mode((300, 200))  # required to capture input
pygame.display.set_caption("Robot Control")

clock = pygame.time.Clock()

print("Robot keyboard control (pygame)")
print("  W = forward    S = backward")
print("  A = turn left  D = turn right")
print("  ESC = quit")
print()

SPEED = 180
TURN = 150

running = True

try:
    while running:
        pygame.event.pump()
        keys = pygame.key.get_pressed()

        left = 0
        right = 0

        # movement logic
        if keys[pygame.K_w]:
            left, right = SPEED, SPEED
        elif keys[pygame.K_s]:
            left, right = -SPEED, -SPEED

        if keys[pygame.K_a]:
            left -= TURN
            right += TURN

        if keys[pygame.K_d]:
            left += TURN
            right -= TURN

        send_command(left, right)

        # handle quit
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        if keys[pygame.K_ESCAPE]:
            running = False

        # telemetry receive
        try:
            data, _ = telem_sock.recvfrom(128)
            parts = data.decode().strip().split(",")

            if parts[0] == "ENC" and len(parts) == 3:
                l, r = int(parts[1]), int(parts[2])
                print(
                    f"Keys: W:{keys[pygame.K_w]} A:{keys[pygame.K_a]} "
                    f"S:{keys[pygame.K_s]} D:{keys[pygame.K_d]} | "
                    f"L: {left:+4d} R: {right:+4d} | "
                    f"Ticks L: {l:+6d} R: {r:+6d}",
                    end="\r",
                )

        except socket.timeout:
            pass

        time.sleep(0.03)
        clock.tick(60)

finally:
    send_stop()
    cmd_sock.close()
    telem_sock.close()
    pygame.quit()
    print("\nStopped.")