# TexProbe: bisect which ctx.texture() variant hard-crashes the badge.
#
# Install to /apps/texprobe/ and launch from the menu. Each step renders one
# variant for ~8 frames, journaling "try N" to /texprobe.log BEFORE the
# attempt and "ok N" after surviving. If the badge crashes, relaunch TexProbe:
# it resumes AFTER the step that killed it (marked "skip N"). Repeat until the
# screen says DONE, then read /texprobe.log.
import app
from array import array

from events.input import BUTTON_TYPES, Buttons

try:
    import ctx as uctx
    FMT565 = uctx.RGB565
    FMTRGBA = uctx.RGBA8
except ImportError:
    FMT565 = FMTRGBA = 0

LOGF = "/texprobe.log"
STEPS = (
    "rectfill-only",        # 0: sanity, no texture
    "565-8x8-plain",        # 1: tiny RGB565, no transform, no smoothing
    "565-32x24-plain",      # 2: full-size RGB565, no transform
    "565-32x24-scaled",     # 3: + translate/scale 10x
    "565-32x24-smooth",     # 4: + image_smoothing = 1  (v2's exact combo)
    "rgba8-32x24-smooth",   # 5: RGBA8 buffer, scaled + smoothed
    "565-bytearray",        # 6: RGB565 from a bytearray instead of array('H')
    "shade-native-only",    # 7: v2's native shade() but NO texture draw
)


class TexProbe(app.App):
    def __init__(self, config=None):
        self.b = Buttons(self)
        self.frames = 0
        # green RGB565 in an array('H'), like v2 uses
        self.h565 = array("H", (0x07E0 for _ in range(32 * 24)))
        self.small = array("H", (0xF800 for _ in range(64)))          # red 8x8
        self.ba565 = bytearray(32 * 24 * 2)                           # blue
        for i in range(0, len(self.ba565), 2):
            self.ba565[i] = 0x00
            self.ba565[i + 1] = 0x1F
        self.rgba = bytearray(32 * 24 * 4)                            # red
        for i in range(0, len(self.rgba), 4):
            self.rgba[i] = 255
            self.rgba[i + 3] = 255
        self.step = self._resume()

    # ------------------------------------------------------------- journal
    def _mark(self, text):
        print("[texprobe]", text)
        with open(LOGF, "a") as f:
            f.write(text + "\n")

    def _resume(self):
        nxt = 0
        try:
            for line in open(LOGF):
                parts = line.split()
                if len(parts) != 2:
                    continue
                tag, n = parts[0], int(parts[1])
                if tag == "ok" or tag == "skip":
                    nxt = n + 1
                elif tag == "try":
                    nxt = n            # crashed here unless an ok follows
        except (OSError, ValueError):
            return 0
        # a dangling "try N" means step N crashed the badge: skip it
        last = None
        try:
            lines = [l.split() for l in open(LOGF) if len(l.split()) == 2]
            last = lines[-1]
        except (OSError, IndexError):
            pass
        if last and last[0] == "try":
            self_n = int(last[1])
            self._mark("skip %d" % self_n)
            nxt = self_n + 1
        self._mark("resume-at %d" % nxt)
        return nxt

    # ------------------------------------------------------------ badge app
    def update(self, delta):
        if self.b.get(BUTTON_TYPES["CANCEL"]):
            self.b.clear()
            self.minimise()
        return True

    def draw(self, ctx):
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        s = self.step
        if s >= len(STEPS):
            ctx.text_align = ctx.CENTER
            ctx.rgb(0.3, 1, 0.4)
            ctx.font_size = 24
            ctx.move_to(0, 0).text("DONE - all steps ran")
            return
        if self.frames == 0:
            self._mark("try %d" % s)
        self._render(ctx, s)
        ctx.text_align = ctx.CENTER
        ctx.rgb(1, 1, 1)
        ctx.font_size = 16
        ctx.move_to(0, 100).text("%d %s" % (s, STEPS[s]))
        self.frames += 1
        if self.frames >= 8:
            self._mark("ok %d" % s)
            self.step += 1
            self.frames = 0

    def _render(self, ctx, s):
        if s == 0:
            ctx.rgb(0.2, 0.2, 0.8).rectangle(-40, -40, 80, 80).fill()
        elif s == 1:
            ctx.texture(self.small, FMT565, 8, 8, 16)
            ctx.rectangle(0, 0, 8, 8).fill()
        elif s == 2:
            ctx.texture(self.h565, FMT565, 32, 24, 64)
            ctx.rectangle(0, 0, 32, 24).fill()
        elif s == 3 or s == 4:
            ctx.save()
            ctx.translate(-160, -120)
            ctx.scale(10.0, 10.0)
            if s == 4:
                ctx.image_smoothing = 1
            ctx.texture(self.h565, FMT565, 32, 24, 64)
            ctx.rectangle(0, 0, 32, 24).fill()
            ctx.restore()
        elif s == 5:
            ctx.save()
            ctx.translate(-160, -120)
            ctx.scale(10.0, 10.0)
            ctx.image_smoothing = 1
            ctx.texture(self.rgba, FMTRGBA, 32, 24, 128)
            ctx.rectangle(0, 0, 32, 24).fill()
            ctx.restore()
        elif s == 6:
            ctx.texture(self.ba565, FMT565, 32, 24, 64)
            ctx.rectangle(0, 0, 32, 24).fill()
        elif s == 7:
            shade(self.to_probe(), self.h565, self.lut_probe(), 0.0, 25.5)
            ctx.rgb(0.8, 0.5, 0.1).rectangle(-40, -40, 80, 80).fill()

    # minimal copies of v2's native pieces for step 7
    def to_probe(self):
        if not hasattr(self, "_to"):
            self._to = array("f", (float(i % 10) for i in range(768)))
        return self._to

    def lut_probe(self):
        if not hasattr(self, "_lut"):
            self._lut = array("H", (i for i in range(256)))
        return self._lut


try:
    import micropython
except ImportError:
    class micropython:
        @staticmethod
        def native(f):
            return f


@micropython.native
def shade(out, pix, lut, lo, k, int=int):
    for i in range(768):
        v = (out[i] - lo) * k
        if v < 0.0:
            v = 0.0
        elif v > 255.0:
            v = 255.0
        pix[i] = lut[int(v)]


__app_export__ = TexProbe
