import time
import pygame
from robot_link import RobotLink

SPEED = 180
TURN = 150

robot = RobotLink()
robot.connect()  # waits until the robot answers before opening the window

pygame.init()
screen = pygame.display.set_mode((420, 220))  # click this window, then use WASD
pygame.display.set_caption("Robot Control - click here, then use WASD")
font = pygame.font.SysFont(None, 28)
clock = pygame.time.Clock()

print("Robot keyboard control")
print("  CLICK the 'Robot Control' window first, then:")
print("  W = forward    S = backward")
print("  A = turn left  D = turn right")
print("  ESC = quit")
print()

running = True
last_ping_check = time.time()
link_ok = True

try:
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        keys = pygame.key.get_pressed()
        if keys[pygame.K_ESCAPE]:
            running = False

        left = 0
        right = 0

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

        sent = robot.drive(left, right)

        # Check the link once a second while idle (pinging is quick).
        if left == 0 and right == 0 and time.time() - last_ping_check > 1.0:
            link_ok = robot.ping(timeout=0.1) is not None
            last_ping_check = time.time()
        if not sent:
            link_ok = False

        l, r = robot.read_telemetry()
        ticks = "no encoder data (firewall?)" if l is None else f"Ticks L: {l:+6d} R: {r:+6d}"
        focus = pygame.key.get_focused()

        # Terminal status line (always printed, even without telemetry)
        print(
            f"{'ROBOT OK ' if link_ok else 'NO ROBOT!'} | "
            f"{'window active' if focus else 'CLICK THE WINDOW'} | "
            f"L: {left:+4d} R: {right:+4d} | {ticks}      ",
            end="\r",
        )

        # Window status
        screen.fill((20, 20, 20))
        lines = [
            ("Robot: CONNECTED" if link_ok else "Robot: NOT RESPONDING - check WiFi",
             (0, 220, 0) if link_ok else (255, 60, 60)),
            ("Hold W A S D to drive, ESC to quit" if focus else "CLICK THIS WINDOW FIRST",
             (230, 230, 230) if focus else (255, 200, 0)),
            (f"Left motor: {left:+4d}   Right motor: {right:+4d}", (230, 230, 230)),
            (ticks, (160, 160, 160)),
        ]
        for i, (text, color) in enumerate(lines):
            screen.blit(font.render(text, True, color), (15, 20 + i * 45))
        pygame.display.flip()

        clock.tick(30)  # ~33 ms per loop; don't flood the Arduino

except KeyboardInterrupt:
    pass  # Ctrl+C in the terminal also stops the robot cleanly

finally:
    robot.close()  # sends STOP
    pygame.quit()
    print("\nStopped.")
