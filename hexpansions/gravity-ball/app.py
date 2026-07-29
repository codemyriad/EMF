import app
import imu
import math

from events.input import BUTTON_TYPES, Buttons
from system.eventbus import eventbus
from system.scheduler.events import RequestForegroundPushEvent


TAU = math.pi * 2.0
ROOT3_OVER_2 = 0.8660254

BALL_RADIUS = 9.0
ARENA_RADIUS = 104.0
ARENA_APOTHEM = ARENA_RADIUS * ROOT3_OVER_2
BALL_LIMIT = ARENA_APOTHEM - BALL_RADIUS - 1.5

FILTER_TAU = 0.08
DEADZONE = 0.15
MAX_GRAVITY = 9.81
ACCEL_GAIN = 55.0
DRAG = 0.9
MAX_SPEED = 260.0
RESTITUTION = 0.52
SETTLE_SPEED = 18.0

# Pointy-top hexagon and its six outward-facing edge normals, clockwise from
# the right edge.  This is the same edge order used by the compass app.
HEX = (
    (0.0, -104.0),
    (90.07, -52.0),
    (90.07, 52.0),
    (0.0, 104.0),
    (-90.07, 52.0),
    (-90.07, -52.0),
)
NORMALS = (
    (1.0, 0.0),
    (0.5, ROOT3_OVER_2),
    (-0.5, ROOT3_OVER_2),
    (-1.0, 0.0),
    (-0.5, -ROOT3_OVER_2),
    (0.5, -ROOT3_OVER_2),
)


class GravityBall(app.App):
    def __init__(self, config=None):
        super().__init__()
        self.config = config
        self.buttons = Buttons(self)
        self.foreground = False

        ax, ay, _ = imu.acc_read()
        # Accelerometer +x is screen-down and +y is screen-right.
        self.gravity_x = ay
        self.gravity_y = ax
        self.reset_ball()

    def reset_ball(self):
        self.x = 0.0
        self.y = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.trail = [(0.0, 0.0)]
        self.hit_edge = None
        self.hit_x = 0.0
        self.hit_y = 0.0
        self.hit_flash = 0.0
        self.hint_ms = 2200

    def _filtered_gravity(self, elapsed):
        ax, ay, _ = imu.acc_read()
        blend = elapsed / (FILTER_TAU + elapsed) if elapsed > 0 else 0
        self.gravity_x += blend * (ay - self.gravity_x)
        self.gravity_y += blend * (ax - self.gravity_y)

        magnitude = math.sqrt(
            self.gravity_x * self.gravity_x + self.gravity_y * self.gravity_y
        )
        if magnitude <= DEADZONE:
            return 0.0, 0.0

        strength = min(magnitude, MAX_GRAVITY) - DEADZONE
        scale = ACCEL_GAIN * strength / magnitude
        return self.gravity_x * scale, self.gravity_y * scale

    def _physics_step(self, gx, gy, elapsed):
        self.vx += gx * elapsed
        self.vy += gy * elapsed

        drag = 1.0 / (1.0 + DRAG * elapsed)
        self.vx *= drag
        self.vy *= drag

        speed = math.sqrt(self.vx * self.vx + self.vy * self.vy)
        if speed > MAX_SPEED:
            scale = MAX_SPEED / speed
            self.vx *= scale
            self.vy *= scale

        self.x += self.vx * elapsed
        self.y += self.vy * elapsed

        # Project against every inset hex side.  Two passes also resolve the
        # case where a large step reaches a corner and crosses two sides.
        for _ in range(2):
            for edge, normal in enumerate(NORMALS):
                nx, ny = normal
                penetration = self.x * nx + self.y * ny - BALL_LIMIT
                if penetration <= 0:
                    continue

                self.x -= penetration * nx
                self.y -= penetration * ny
                outward_speed = self.vx * nx + self.vy * ny
                if outward_speed <= 0:
                    continue

                if outward_speed < SETTLE_SPEED:
                    reflected = 0.0
                else:
                    reflected = -outward_speed * RESTITUTION
                    self.hit_edge = edge
                    self.hit_x = self.x + nx * (BALL_RADIUS + 1.5)
                    self.hit_y = self.y + ny * (BALL_RADIUS + 1.5)
                    self.hit_flash = min(
                        1.0, 0.25 + (outward_speed - SETTLE_SPEED) / 150.0
                    )

                change = reflected - outward_speed
                self.vx += change * nx
                self.vy += change * ny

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
            self.reset_ball()

        elapsed = min(max(delta, 0), 100) / 1000.0
        gx, gy = self._filtered_gravity(elapsed)
        remaining = elapsed
        while remaining > 0.000001:
            step = min(remaining, 0.025)
            self._physics_step(gx, gy, step)
            remaining -= step

        speed_sq = self.vx * self.vx + self.vy * self.vy
        if gx == 0 and gy == 0 and speed_sq < 4.0:
            self.vx = self.vy = 0.0

        if speed_sq > 9.0:
            self.trail.append((self.x, self.y))
            if len(self.trail) > 7:
                self.trail.pop(0)
            self.hint_ms = 0
        elif len(self.trail) > 1:
            self.trail.pop(0)

        self.hit_flash = max(0.0, self.hit_flash - elapsed * 4.5)
        self.hint_ms = max(0, self.hint_ms - delta)
        return True

    def _hex_path(self, ctx, scale=1.0):
        ctx.begin_path()
        ctx.move_to(HEX[0][0] * scale, HEX[0][1] * scale)
        for x, y in HEX[1:]:
            ctx.line_to(x * scale, y * scale)
        ctx.close_path()

    def _draw_arena(self, ctx):
        ctx.rgb(0.012, 0.025, 0.045).rectangle(-120, -120, 240, 240).fill()

        self._hex_path(ctx)
        ctx.rgb(0.025, 0.070, 0.085).fill()

        for scale, alpha in ((0.34, 0.08), (0.67, 0.13)):
            self._hex_path(ctx, scale)
            ctx.line_width = 1
            ctx.rgba(0.18, 0.68, 0.85, alpha).stroke()

        self._hex_path(ctx)
        ctx.line_width = 2.5
        ctx.rgb(0.18, 0.55, 0.68).stroke()

    def _draw_impact(self, ctx):
        if self.hit_edge is None or self.hit_flash <= 0:
            return

        start = (self.hit_edge + 1) % 6
        a = HEX[start]
        b = HEX[(start + 1) % 6]
        ctx.line_width = 9
        ctx.rgba(1.0, 0.34, 0.12, 0.20 * self.hit_flash)
        ctx.move_to(*a).line_to(*b).stroke()
        ctx.line_width = 3
        ctx.rgba(1.0, 0.82, 0.20, 0.85 * self.hit_flash)
        ctx.move_to(*a).line_to(*b).stroke()

        radius = 5.0 + 17.0 * (1.0 - self.hit_flash)
        ctx.line_width = 1.0 + 2.0 * self.hit_flash
        ctx.rgba(1.0, 0.75, 0.15, self.hit_flash)
        ctx.arc(self.hit_x, self.hit_y, radius, 0, TAU, False).stroke()

    def _draw_ball(self, ctx):
        count = len(self.trail)
        for index, position in enumerate(self.trail):
            fraction = (index + 1) / count
            ctx.rgba(1.0, 0.48, 0.05, 0.04 + 0.16 * fraction)
            ctx.arc(position[0], position[1], 2.0 + 3.0 * fraction, 0, TAU, False).fill()

        ctx.rgba(0.0, 0.0, 0.0, 0.35)
        ctx.arc(self.x + 2, self.y + 3, 10, 0, TAU, False).fill()
        ctx.rgba(1.0, 0.65, 0.04, 0.10)
        ctx.arc(self.x, self.y, 14, 0, TAU, False).fill()

        ctx.radial_gradient(
            self.x - 3, self.y - 4, 0, self.x, self.y, BALL_RADIUS + 1
        )
        ctx.add_stop(0.0, (1.0, 1.0, 0.86), 1.0)
        ctx.add_stop(0.45, (0.98, 0.88, 0.0), 1.0)
        ctx.add_stop(1.0, (0.96, 0.35, 0.02), 1.0)
        ctx.begin_path()
        ctx.arc(self.x, self.y, BALL_RADIUS, 0, TAU, False).fill()
        ctx.rgb(1.0, 1.0, 0.92)
        ctx.arc(self.x - 3, self.y - 3, 1.8, 0, TAU, False).fill()

    def draw(self, ctx):
        ctx.save()
        self._draw_arena(ctx)

        if self.hint_ms > 0:
            ctx.font_size = 11
            ctx.text_align = ctx.CENTER
            ctx.text_baseline = ctx.MIDDLE
            ctx.rgba(0.40, 0.76, 0.84, self.hint_ms / 2200.0)
            ctx.move_to(0, 82).text("TILT TO ROLL")

        self._draw_impact(ctx)
        self._draw_ball(ctx)
        ctx.restore()


__app_export__ = GravityBall
