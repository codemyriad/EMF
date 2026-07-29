import app
import imu
import math
import settings

from events.input import BUTTON_TYPES, Buttons
from system.eventbus import eventbus
from system.patterndisplay.events import PatternDisable, PatternEnable
from system.scheduler.events import RequestForegroundPushEvent
from tildagonos import tildagonos


TAU = math.pi * 2.0
CYCLE = 1.45
TAIL = 0.38
SPEEDS = (0.35, 0.55, 0.80, 1.15, 1.60, 2.20)

# Unit screen positions for tildagonos.leds[1:13].  LED 1 is just clockwise
# from the top; the remaining LEDs continue clockwise in 30-degree steps.
LED_POSITIONS = (
    (0.258819, -0.965926),
    (0.707107, -0.707107),
    (0.965926, -0.258819),
    (0.965926, 0.258819),
    (0.707107, 0.707107),
    (0.258819, 0.965926),
    (-0.258819, 0.965926),
    (-0.707107, 0.707107),
    (-0.965926, 0.258819),
    (-0.965926, -0.258819),
    (-0.707107, -0.707107),
    (-0.258819, -0.965926),
)
HEX = (
    (0.0, -109.0),
    (94.4, -54.5),
    (94.4, 54.5),
    (0.0, 109.0),
    (-94.4, 54.5),
    (-94.4, -54.5),
)


class LedFall(app.App):
    def __init__(self, config=None):
        super().__init__()
        self.config = config
        self.buttons = Buttons(self)
        self.opened = False
        self.active = True
        self.cleaned = False
        self.restore_pattern = settings.get("pattern_generator_enabled", True)

        ax, ay, _ = imu.acc_read()
        magnitude = math.sqrt(ax * ax + ay * ay)
        self.directed = magnitude > 1.8
        if self.directed:
            self.down_x = ay / magnitude
            self.down_y = ax / magnitude
        else:
            self.down_x = 0.0
            self.down_y = 1.0

        self.phase = 0.0
        self.idle_phase = 0.0
        self.speed_index = 2
        self.levels = [0.0] * 12
        self.colors = [(0, 0, 0)] * 12
        self.was_focused = False
        tildagonos.set_led_power(True)
        eventbus.emit(PatternDisable())

    def _update_down(self, elapsed):
        ax, ay, _ = imu.acc_read()
        magnitude = math.sqrt(ax * ax + ay * ay)
        if self.directed:
            if magnitude < 1.0:
                self.directed = False
                return
        elif magnitude > 1.8:
            self.directed = True
            self.phase = 0.0
        else:
            return

        target_x = ay / magnitude
        target_y = ax / magnitude
        blend = elapsed / (0.12 + elapsed) if elapsed > 0 else 0
        self.down_x += blend * (target_x - self.down_x)
        self.down_y += blend * (target_y - self.down_y)
        length = math.sqrt(self.down_x * self.down_x + self.down_y * self.down_y)
        if length > 0.000001:
            self.down_x /= length
            self.down_y /= length

    def _brightness(self, level):
        head = self.phase * self.phase if self.phase < 1.0 else self.phase
        behind = head - level
        if behind < -0.08 or behind > TAIL:
            return 0.0
        if behind < 0:
            value = 1.0 + behind / 0.08
        else:
            value = 1.0 - behind / TAIL
        return value * value

    def _colour(self, brightness):
        bright = brightness * brightness
        return (
            int(255 * brightness),
            int(25 * brightness + 185 * bright),
            int(4 * brightness + 55 * bright),
        )

    def _write_leds(self):
        if not self.directed:
            glow = 0.10 + 0.03 * math.sin(self.idle_phase * TAU)
            color = (int(10 * glow), int(30 * glow), int(100 * glow))
            for index in range(12):
                self.levels[index] = glow
                self.colors[index] = color
                tildagonos.leds[index + 1] = color
            tildagonos.leds.write()
            return

        for index, position in enumerate(LED_POSITIONS):
            height = position[0] * self.down_x + position[1] * self.down_y
            level = (height + 1.0) * 0.5
            brightness = self._brightness(level)
            self.levels[index] = brightness
            color = self._colour(brightness)
            self.colors[index] = color
            tildagonos.leds[index + 1] = color
        tildagonos.leds.write()

    def background_update(self, delta):
        if not self.active:
            return
        elapsed = min(max(delta, 0), 100) / 1000.0
        self._update_down(elapsed)
        if self.directed:
            self.phase = (self.phase + SPEEDS[self.speed_index] * elapsed) % CYCLE
        else:
            self.idle_phase = (self.idle_phase + elapsed * 0.35) % 1.0
        self._write_leds()

        focused = getattr(self, "_focused", False)
        if self.was_focused and not focused:
            self.buttons.clear()
        self.was_focused = focused

    async def background_task(self):
        try:
            await super().background_task()
        finally:
            self._cleanup()

    def update(self, delta):
        if not self.opened:
            eventbus.emit(RequestForegroundPushEvent(self))
            self.opened = True

        if not getattr(self, "_focused", False):
            return True
        if self.buttons.get(BUTTON_TYPES["CANCEL"]):
            self.buttons.clear()
            self.minimise()
            return True
        if self.buttons.get(BUTTON_TYPES["UP"]):
            self.buttons.clear()
            self.speed_index = min(len(SPEEDS) - 1, self.speed_index + 1)
        if self.buttons.get(BUTTON_TYPES["DOWN"]):
            self.buttons.clear()
            self.speed_index = max(0, self.speed_index - 1)
        return True

    def _cleanup(self):
        if self.cleaned:
            return
        self.cleaned = True
        self.active = False
        for led in range(1, 13):
            tildagonos.leds[led] = (0, 0, 0)
        tildagonos.leds.write()
        if self.restore_pattern:
            eventbus.emit(PatternEnable())

    def deinit(self):
        self._cleanup()

    def _hex_path(self, ctx):
        ctx.begin_path()
        ctx.move_to(*HEX[0])
        for point in HEX[1:]:
            ctx.line_to(*point)
        ctx.close_path()

    def draw(self, ctx):
        ctx.save()
        ctx.rgb(0.008, 0.020, 0.040).rectangle(-120, -120, 240, 240).fill()
        self._hex_path(ctx)
        ctx.line_width = 2
        ctx.rgb(0.10, 0.36, 0.48).stroke()

        for index, position in enumerate(LED_POSITIONS):
            x = position[0] * 92
            y = position[1] * 92
            red, green, blue = self.colors[index]
            ctx.rgb(0.035, 0.070, 0.090)
            ctx.arc(x, y, 7, 0, TAU, False).fill()
            ctx.rgba(red / 255, green / 255, blue / 255, 0.20)
            ctx.arc(x, y, 9, 0, TAU, False).fill()
            ctx.rgb(red / 255, green / 255, blue / 255)
            ctx.arc(x, y, 4, 0, TAU, False).fill()

        if self.directed:
            tip_x = self.down_x * 35
            tip_y = self.down_y * 35
            base_x = self.down_x * 19
            base_y = self.down_y * 19
            side_x = -self.down_y * 6
            side_y = self.down_x * 6
            ctx.line_width = 4
            ctx.rgb(0.30, 0.78, 0.92).move_to(0, 0).line_to(tip_x, tip_y).stroke()
            ctx.begin_path()
            ctx.move_to(tip_x, tip_y)
            ctx.line_to(base_x + side_x, base_y + side_y)
            ctx.line_to(base_x - side_x, base_y - side_y)
            ctx.close_path().fill()
        else:
            ctx.font_size = 13
            ctx.text_align = ctx.CENTER
            ctx.text_baseline = ctx.MIDDLE
            ctx.rgb(0.30, 0.65, 0.78).move_to(0, 0).text("FLAT")

        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 15
        ctx.rgb(0.58, 0.84, 0.88).move_to(0, -54).text("LED FALL")
        ctx.font_size = 17
        ctx.rgb(0.92, 0.96, 0.90).move_to(0, 54).text(
            "SPEED %d / %d" % (self.speed_index + 1, len(SPEEDS))
        )
        ctx.font_size = 10
        ctx.rgb(0.38, 0.62, 0.68).move_to(0, 72).text("UP / DOWN")
        ctx.move_to(0, 104).text("CANCEL = BACKGROUND")
        ctx.restore()


__app_export__ = LedFall
