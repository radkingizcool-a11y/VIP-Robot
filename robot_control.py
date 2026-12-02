import time
from robot_link import RobotLink


def drive_for(robot, left, right, seconds):
    start = time.time()
    while time.time() - start < seconds:
        robot.drive(left, right)
        l, r = robot.read_telemetry()
        if l is not None:
            print(f"  Ticks - L: {l:+6d}  R: {r:+6d}")
        time.sleep(0.05)


print("Test sequence: forward 2 seconds, stop, backward 2 seconds.")

with RobotLink() as robot:  # stops the robot on exit, even after Ctrl+C
    robot.connect()
    try:
        print("Forward...")
        drive_for(robot, 150, 150, 2.0)

        robot.stop()
        print("Stopped.")
        time.sleep(0.5)

        print("Backward...")
        drive_for(robot, -150, -150, 2.0)
        print("Done.")
    except KeyboardInterrupt:
        print("Interrupted - motors stopped.")
