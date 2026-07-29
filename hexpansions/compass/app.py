import app
import imu
import math

from events.input import BUTTON_TYPES, Buttons
from system.eventbus import eventbus
from system.scheduler.events import RequestForegroundPushEvent


TAU = math.pi * 2.0
ACC_ALPHA = 0.18
MAG_ALPHA = 0.12
POSE_SETTLE_MS = 220
EDGE_SETTLE_MS = 180
CAL_SPAN = 0.35

# Pointy-top Spaceagon, clockwise from the top vertex.
HEX = (
    (0.0, -108.0),
    (93.5, -54.0),
    (93.5, 54.0),
    (0.0, 108.0),
    (-93.5, 54.0),
    (-93.5, -54.0),
)

# Acceleration sectors, clockwise from the right-hand edge.
EDGE_LINES = (
    ("RIGHT", ""),
    ("LOWER", "RIGHT"),
    ("LOWER", "LEFT"),
    ("LEFT", ""),
    ("UPPER", "LEFT"),
    ("UPPER", "RIGHT"),
)
EDGE_PORTS = (2, 3, 4, 5, 6, 1)


def ema(old, new, alpha):
    return tuple(old[i] + alpha * (new[i] - old[i]) for i in range(3))


class SpaceagonCompass(app.App):
    def __init__(self, config=None):
        super().__init__()
        self.config = config
        self.buttons = Buttons(self)
        self.foreground = False

        self.acc = imu.acc_read()
        self.pose = "tilt"
        self.pose_candidate = self.pose
        self.pose_ms = 0
        self.edge = None
        self.edge_candidate = None
        self.edge_ms = 0
        self.tilt = 45.0
        self.moving = False

        self.compass_x = None
        self.compass_y = None
        self.reset_calibration()

    def reset_calibration(self):
        self.min_x = self.max_x = None
        self.min_y = self.max_y = None
        self.calibrated = False
        self.compass_x = self.compass_y = None

    def _settle_pose(self, wanted, delta):
        if wanted == self.pose:
            self.pose_candidate = wanted
            self.pose_ms = 0
        elif wanted != self.pose_candidate:
            self.pose_candidate = wanted
            self.pose_ms = 0
        else:
            self.pose_ms += delta
            if self.pose_ms >= POSE_SETTLE_MS:
                self.pose = wanted
                self.pose_ms = 0

    def _settle_edge(self, wanted, delta):
        if self.edge is None:
            self.edge = wanted
        elif wanted == self.edge:
            self.edge_candidate = wanted
            self.edge_ms = 0
        elif wanted != self.edge_candidate:
            self.edge_candidate = wanted
            self.edge_ms = 0
        else:
            self.edge_ms += delta
            if self.edge_ms >= EDGE_SETTLE_MS:
                self.edge = wanted
                self.edge_ms = 0

    def _update_calibration(self, mx, my):
        if self.min_x is None:
            self.min_x = self.max_x = mx
            self.min_y = self.max_y = my
        else:
            self.min_x = min(self.min_x, mx)
            self.max_x = max(self.max_x, mx)
            self.min_y = min(self.min_y, my)
            self.max_y = max(self.max_y, my)

        span_x = self.max_x - self.min_x
        span_y = self.max_y - self.min_y
        if span_x >= CAL_SPAN and span_y >= CAL_SPAN:
            self.calibrated = True

        if self.calibrated:
            mx = (mx - (self.min_x + self.max_x) * 0.5) / (span_x * 0.5)
            my = (my - (self.min_y + self.max_y) * 0.5) / (span_y * 0.5)
        return mx, my

    def _update_compass(self):
        try:
            mx, my, _ = imu.mag_read()
        except Exception:
            return
        if mx * mx + my * my < 0.000001:
            return

        mx, my = self._update_calibration(mx, my)
        if self.compass_x is None:
            self.compass_x, self.compass_y = mx, my
        else:
            self.compass_x += MAG_ALPHA * (mx - self.compass_x)
            self.compass_y += MAG_ALPHA * (my - self.compass_y)

    def update(self, delta):
        if not self.foreground:
            eventbus.emit(RequestForegroundPushEvent(self))
            self.foreground = True

        if self.buttons.get(BUTTON_TYPES["CANCEL"]):
            self.buttons.clear()
            self.minimise()
            return False
        if self.buttons.get(BUTTON_TYPES["CONFIRM"]):
            self.buttons.clear()
            self.reset_calibration()

        delta = min(max(delta, 0), 100)
        sample = imu.acc_read()
        self.acc = ema(self.acc, sample, ACC_ALPHA)
        ax, ay, az = self.acc
        rx, ry, rz = sample
        horizontal = math.sqrt(ax * ax + ay * ay)
        raw_gravity = math.sqrt(rx * rx + ry * ry + rz * rz)
        self.tilt = math.atan2(horizontal, abs(az)) * 180.0 / math.pi
        self.moving = raw_gravity < 6.0 or raw_gravity > 14.0

        if self.pose == "flat":
            wanted = "flat" if self.tilt < 28 else ("edge" if self.tilt > 70 else "tilt")
        elif self.pose == "edge":
            wanted = "edge" if self.tilt > 60 else ("flat" if self.tilt < 20 else "tilt")
        else:
            wanted = "flat" if self.tilt < 20 else ("edge" if self.tilt > 70 else "tilt")

        if self.moving:
            self.pose_ms = self.edge_ms = 0
        else:
            self._settle_pose(wanted, delta)
            if self.tilt > 50:
                angle = (math.atan2(ax, ay) + TAU) % TAU
                self._settle_edge(int((angle + math.pi / 6) / (math.pi / 3)) % 6, delta)

        if self.tilt < 30 and not self.moving:
            self._update_compass()
        return True

    def _hex_path(self, ctx):
        ctx.begin_path()
        ctx.move_to(*HEX[0])
        for point in HEX[1:]:
            ctx.line_to(*point)
        ctx.close_path()

    def _draw_frame(self, ctx):
        ctx.rgb(0.015, 0.025, 0.055).rectangle(-120, -120, 240, 240).fill()
        self._hex_path(ctx)
        ctx.line_width = 2
        ctx.rgb(0.10, 0.25, 0.32).stroke()

    def _draw_compass(self, ctx):
        ctx.line_width = 2
        ctx.rgb(0.16, 0.43, 0.50).arc(0, 0, 92, 0, TAU, False).stroke()
        for i in range(12):
            a = i * TAU / 12 - math.pi / 2
            inner = 82 if i % 3 == 0 else 87
            ctx.line_width = 3 if i % 3 == 0 else 1
            ctx.rgb(0.55, 0.82, 0.84)
            ctx.move_to(math.cos(a) * inner, math.sin(a) * inner)
            ctx.line_to(math.cos(a) * 91, math.sin(a) * 91).stroke()

        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 15
        for label, x, y in (("N", 0, -72), ("E", 72, 0), ("S", 0, 72), ("W", -72, 0)):
            ctx.rgb(1.0, 0.36, 0.28) if label == "N" else ctx.rgb(0.58, 0.72, 0.76)
            ctx.move_to(x, y).text(label)

        length = 0 if self.compass_x is None else math.sqrt(
            self.compass_x * self.compass_x + self.compass_y * self.compass_y
        )
        if length < 0.000001:
            ctx.font_size = 18
            ctx.rgb(1.0, 0.55, 0.25).move_to(0, 0).text("NO MAG DATA")
            return
        nx = -self.compass_y / length
        ny = -self.compass_x / length
        ctx.line_width = 5
        ctx.rgb(0.18, 0.65, 0.72).move_to(-nx * 31, -ny * 31).line_to(0, 0).stroke()
        ctx.rgb(1.0, 0.25, 0.20).move_to(0, 0).line_to(nx * 53, ny * 53).stroke()
        bx, by = nx * 39, ny * 39
        px, py = -ny * 8, nx * 8
        ctx.begin_path()
        ctx.move_to(nx * 59, ny * 59).line_to(bx + px, by + py).line_to(bx - px, by - py).close_path()
        ctx.rgb(1.0, 0.25, 0.20).fill()
        ctx.rgb(0.93, 0.98, 0.96).arc(0, 0, 5, 0, TAU, False).fill()

        heading = (math.atan2(self.compass_y, self.compass_x) * 180.0 / math.pi) % 360
        ctx.font_size = 18
        ctx.rgb(0.88, 0.98, 0.94).move_to(0, 101).text("%03d deg" % (int(heading + 0.5) % 360))
        ctx.font_size = 10
        if self.calibrated:
            note = "MAGNETIC NORTH  |  OK: RECAL"
        else:
            note = "ROTATE FLAT TO CALIBRATE"
        ctx.rgb(0.38, 0.64, 0.66).move_to(0, -101).text(note)

    def _draw_edge(self, ctx):
        edge = self.edge if self.edge is not None else 0
        start = (edge + 1) % 6
        a, b = HEX[start], HEX[(start + 1) % 6]
        ctx.line_width = 12
        ctx.rgb(1.0, 0.46, 0.16).move_to(*a).line_to(*b).stroke()
        ctx.rgb(1.0, 0.70, 0.24).arc((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 7, 0, TAU, False).fill()

        first, second = EDGE_LINES[edge]
        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 13
        ctx.rgb(0.50, 0.67, 0.70).move_to(0, -49).text("EDGE DOWN")
        ctx.font_size = 27
        ctx.rgb(1.0, 0.88, 0.65)
        if second:
            ctx.move_to(0, -11).text(first)
            ctx.move_to(0, 20).text(second)
        else:
            ctx.move_to(0, 4).text(first)
        ctx.font_size = 16
        ctx.rgb(1.0, 0.47, 0.18).move_to(0, 59).text("PORT %d" % EDGE_PORTS[edge])

    def _draw_tilt(self, ctx):
        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 14
        ctx.rgb(0.45, 0.65, 0.68).move_to(0, -44).text("BETWEEN POSES")
        ctx.font_size = 28
        ctx.rgb(0.90, 0.96, 0.90).move_to(0, -5).text("%d deg" % int(self.tilt + 0.5))
        ctx.font_size = 13
        ctx.rgb(0.48, 0.72, 0.72).move_to(0, 38).text("LAY FLAT OR USE AN EDGE")

    def draw(self, ctx):
        ctx.save()
        self._draw_frame(ctx)
        if self.pose == "flat":
            self._draw_compass(ctx)
        elif self.pose == "edge":
            self._draw_edge(ctx)
        else:
            self._draw_tilt(ctx)
        if self.moving:
            ctx.text_align = ctx.CENTER
            ctx.text_baseline = ctx.MIDDLE
            ctx.font_size = 11
            ctx.rgb(1.0, 0.55, 0.20).move_to(0, 84).text("HOLD STEADY")
        ctx.restore()


__app_export__ = SpaceagonCompass
