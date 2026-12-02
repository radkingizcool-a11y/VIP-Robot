import pygame
from robot_link import RobotLink

SPEED = 180
TURN = 150

robot = RobotLink()
robot.connect()  # waits until the robot answers before opening the window

pygame.init()
screen = pygame.display.set_mode((300, 200))  # required to capture input
pygame.display.set_caption("Robot Control")
clock = pygame.time.Clock()

print("Robot keyboard control (pygame)")
print("  W = forward    S = backward")
print("  A = turn left  D = turn right")
print("  ESC = quit")
print()

running = True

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

        robot.drive(left, right)

        # Non-blocking: never slows down the control loop.
        l, r = robot.read_telemetry()
        if l is not None:
            print(
                f"L: {left:+4d} R: {right:+4d} | "
                f"Ticks L: {l:+6d} R: {r:+6d}",
                end="\r",
            )

        clock.tick(30)  # ~33 ms per loop; don't flood the Arduino

finally:
    robot.close()  # sends STOP
    pygame.quit()
    print("\nStopped.")
