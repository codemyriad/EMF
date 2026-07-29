import imu
import math
import sys
import time

ALPHA = 0.15       # Try 0.08 for smoother, 0.30 for faster
UPDATE_MS = 100

HOME = "\x1b[H"
CLEAR = "\x1b[2J"
CLEAR_DOWN = "\x1b[J"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
CYAN = "\x1b[36m"
YELLOW = "\x1b[33m"
MAGENTA = "\x1b[35m"

OUTER = "+" + "-" * 62 + "+"
GRID = "+" + "-" * 18 + ("+" + "-" * 10) * 4 + "+"


def smooth(old, new):
    return (
        old[0] + ALPHA * (new[0] - old[0]),
        old[1] + ALPHA * (new[1] - old[1]),
        old[2] + ALPHA * (new[2] - old[2]),
    )


def magnitude(values):
    x, y, z = values
    return math.sqrt(x * x + y * y + z * z)


def sensor_row(label, values, colour):
    return colour + (
        "| {:<16} | {:>8.2f} | {:>8.2f} | {:>8.2f} | {:>8.2f} |"
    ).format(
        label,
        values[0],
        values[1],
        values[2],
        magnitude(values),
    ) + RESET


def tilt_description(acc):
    x, y, _ = acc

    # Use a circular dead zone, then divide the pointy-top hexagon into six
    # 60-degree sectors.  The sensor axes are rotated relative to the screen:
    # +x points down and +y points right.
    if x * x + y * y < 4:
        return "flat"

    angle = (math.atan2(x, y) * 180 / math.pi + 360) % 360
    sector = int((angle + 30) / 60) % 6
    return (
        "right",
        "lower right",
        "lower left",
        "left",
        "upper left",
        "upper right",
    )[sector]


acc = imu.acc_read()
gyro = imu.gyro_read()
mag = imu.mag_read()

sys.stdout.write(CLEAR + HOME + HIDE_CURSOR)

try:
    while True:
        acc = smooth(acc, imu.acc_read())
        gyro = smooth(gyro, imu.gyro_read())
        mag = smooth(mag, imu.mag_read())

        status = "Tilt: {:<12}  EMA: {:.2f}  Rate: {} Hz  Ctrl-C: stop".format(
            tilt_description(acc),
            ALPHA,
            1000 // UPDATE_MS,
        )

        frame = "\n".join((
            DIM + OUTER + RESET,
            BOLD + CYAN + "|{:^62}|".format(
                "SPACEAGON MOTION MONITOR"
            ) + RESET,
            DIM + GRID + RESET,
            "| {:<16} | {:>8} | {:>8} | {:>8} | {:>8} |".format(
                "Sensor", "X", "Y", "Z", "|v|"
            ),
            DIM + GRID + RESET,
            sensor_row("Accel (m/s^2)", acc, CYAN),
            sensor_row("Gyro (deg/s)", gyro, YELLOW),
            sensor_row("Mag (gauss)", mag, MAGENTA),
            DIM + GRID + RESET,
            "| {:<60} |".format(status),
            DIM + OUTER + RESET,
        ))

        sys.stdout.write(HOME + frame + CLEAR_DOWN)
        time.sleep_ms(UPDATE_MS)

except KeyboardInterrupt:
    pass

finally:
    sys.stdout.write(RESET + SHOW_CURSOR + "\n")
