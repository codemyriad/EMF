# Thermal camera viewer for an MLX90640 on the Qwiic bus.
#
# Three display modes, cycled with CONFIRM (UP/DOWN also cycle):
#   VIDEO  live 32x24 ironbow heatmap, upscaled to the round screen
#   MAX    hottest calibrated pixel, big
#   MIN    coldest calibrated pixel, big
#
# Speed comes from doing each job exactly once:
#   * the sensor's factory calibration is decoded ONCE at startup into flat
#     per-pixel float arrays (offset, Kta, Kv, alpha) instead of re-unpacking
#     EEPROM bitfields for every pixel of every frame;
#   * the camera runs at 4 Hz chess mode and each subpage is fetched in two
#     416-word I2C chunks (the 133 kHz bus needs ~115 ms per subpage - that is
#     the hard floor, so everything else must not add to it);
#   * the per-pixel Melexis compensation and the video run-length encoding run
#     as @micropython.native calls (compiled to machine code on the badge,
#     plain functions on a PC/simulator);
#   * video mode draws horizontal same-shade RUNS as plain rectangles: the
#     obvious fast path, ctx.texture(), hard-crashes current badge firmware
#     (verified on hardware - every format/size/buffer resets the chip), and
#     run-merging keeps the ctx call count to a few hundred per frame.

from array import array
from math import sqrt

import app

from events.input import BUTTON_TYPES, Buttons
from system.eventbus import eventbus
from system.scheduler.events import RequestForegroundPushEvent

# @micropython.native is recognised by the MicroPython COMPILER on the badge
# (it is not a runtime attribute of the module - never try to import it).
# CPython needs a stand-in object so the decorator lines still evaluate.
try:
    import micropython
except ImportError:  # CPython simulator
    class micropython:
        @staticmethod
        def native(f):
            return f

# --dev-begin-- (timing instrumentation; stripped from the EEPROM build)
try:
    from time import ticks_ms
except ImportError:
    import time

    def ticks_ms():
        return int(time.monotonic() * 1000)
# --dev-end--

DEBUG = True                # dev-only: print timing over USB serial  # --dev-line--

CAMERA = 0x33               # MLX90640 default I2C address
STATUS_REG = 0x8000
CONTROL_REG = 0x800D
WORDS = 832
CHUNK = 416                 # words per I2C transfer (~62 ms each at 133 kHz)
EMISSIVITY = 0.95
RETRY_MS = 1000


def word(buf, index):
    """Big-endian unsigned 16-bit word `index` of a raw sensor buffer."""
    index *= 2
    return buf[index] << 8 | buf[index + 1]


def signed(value, bits=16):
    """Reinterpret `bits` low bits of `value` as two's complement."""
    return value - (1 << bits) if value >> (bits - 1) else value


def nibble(cal, base, index):
    """Signed 4-bit field `index` from the four-per-word packed table at `base`."""
    return signed((word(cal, base + (index >> 2)) >> (4 * (index & 3))) & 15, 4)


# The Melexis per-pixel compensation over pixels [p0, p1). All bitfield
# decoding already happened in decode_calibration(); this is pure float math
# over flat arrays, which is exactly what the native emitter is good at.
# The app calls it twice per subpage (two half-frames) so a single update()
# tick stays under the scheduler's ~50 ms budget - measured ~38 ms per half
# on the badge. `sqrt` is a default arg: native code still resolves globals
# through a dict lookup, and the loop calls it up to 4x per pixel.
# Returns (mn, mx) over the fresh pixels, or None for an empty span.
@micropython.native
def compensate(frame, sub, p0, p1, off, kta, kv, alc, ilc, out,
               gain, dt, dv, tgccp, kstadt, tatr, ks4, ar4, ct4, sqrt=sqrt):
    mn = 1e9
    mx = -1e9
    ct2 = ct4[2]
    ct3 = ct4[3]
    ks1 = ks4[1]
    ks1c = 1.0 - ks1 * 273.15
    for p in range(p0, p1):
        if (p >> 5 ^ p) & 1 != sub:      # chess pattern: other subpage
            continue
        ac = alc[p]
        if ac == 0.0:                    # broken/outlier pixel
            continue
        i = p * 2
        raw = frame[i] << 8 | frame[i + 1]
        if raw & 0x8000:
            raw -= 65536
        if raw == 0x7FFF:                # torn read sentinel
            continue
        ir = (raw * gain
              - off[p] * (1.0 + kta[p] * dt) * (1.0 + kv[p] * dv)
              + ilc[p] - tgccp)
        ac = ac * kstadt
        z = ac * ac * ac * (ir + ac * tatr)
        if z <= 0.0:
            continue
        z = ir / (ac * ks1c + sqrt(sqrt(z)) * ks1) + tatr
        if z <= 0.0:
            continue
        to = sqrt(sqrt(z)) - 273.15
        q = 0 if to < 0.0 else (1 if to < ct2 else (2 if to < ct3 else 3))
        z = ir / (ac * ar4[q] * (1.0 + ks4[q] * (to - ct4[q]))) + tatr
        if z <= 0.0:
            continue
        to = sqrt(sqrt(z)) - 273.15
        out[p] = to
        if to < mn:
            mn = to
        if to > mx:
            mx = to
    if mx < -1e8:
        return None
    return mn, mx


# RLE the 32x24 temperature field into horizontal same-shade runs.
# ctx.texture() hard-crashes current badge firmware (verified on hardware:
# every format, size and buffer type resets the chip), so video mode draws
# merged runs as plain rectangles instead - the one path proven safe.
# Fills buf with (pos, length, shade) triples, pos = row<<5 | col, shade a
# 0..31 palette index; returns the number of words written.
@micropython.native
def runs(to, buf, lo, k, int=int):
    n = 0
    i = 0
    for y in range(24):
        prev = -1
        x0 = 0
        for x in range(32):
            v = int((to[i] - lo) * k)
            if v < 0:
                v = 0
            elif v > 31:
                v = 31
            if v != prev:
                if prev >= 0:
                    buf[n] = y << 5 | x0
                    buf[n + 1] = x - x0
                    buf[n + 2] = prev
                    n += 3
                x0 = x
                prev = v
            i += 1
        buf[n] = y << 5 | x0
        buf[n + 1] = 32 - x0
        buf[n + 2] = prev
        n += 3
    return n


def ironbow():
    """32-entry ironbow palette, (r, g, b) floats for ctx.rgb()."""
    anchors = ((0, 0, 0), (32, 0, 64), (128, 0, 128), (208, 40, 16),
               (255, 120, 0), (255, 208, 40), (255, 255, 255))
    pal = []
    for i in range(32):
        f = i * 6 / 31          # i=31 lands exactly on the white anchor
        a = min(int(f), 5)
        t = f - a
        pal.append(tuple(
            (anchors[a][c] + (anchors[a + 1][c] - anchors[a][c]) * t) / 255
            for c in range(3)))
    return pal


class ThermalCam(app.App):
    def __init__(self, config=None):
        self.i = config.i2c if config else None   # None: badge-app install
        self.auto_i2c = config is None  # --dev-line--
        self.b = Buttons(self)
        self.cal = bytearray(WORDS * 2)
        self.f = bytearray(WORDS * 2)
        self.to_ = array("f", bytes(3072))    # 768 zero floats
        self.rbuf = array("H", bytes(4608))   # worst-case run triples
        self.pal = ironbow()
        self.mm = [None, None]     # per-subpage (min, max)
        self.hot = None
        self.cold = None
        self.vl = self.vh = None       # smoothed video range
        self.md = 0
        self.st = 0             # state machine, see step()
        self.nw = 0
        self.ms = 0
        self.rt = 0
        self.fg = False
        self.dy = True
        self.dn = False

    # ------------------------------------------------------------ sensor I/O
    # --dev-begin-- (badge /apps installs only; the EEPROM app always gets
    # config.i2c, so the port probe is stripped from the EEPROM build)
    def find_i2c(self):
        """Badge-app fallback: probe ONE hexpansion port per retry second.

        A full six-port scan takes 150-400 ms in a single update tick; the
        round-robin keeps each tick short at the cost of finding the camera
        up to six retry-seconds later."""
        from machine import I2C
        self.probe = getattr(self, "probe", 0) % 6 + 1
        try:
            if CAMERA in I2C(self.probe).scan():
                return I2C(self.probe)
        except OSError:
            pass
        return None
    # --dev-end--

    def rr(self, addr):
        b = self.i.readfrom_mem(CAMERA, addr, 2, addrsize=16)
        return b[0] << 8 | b[1]

    def wr(self, addr, value):
        self.i.writeto_mem(CAMERA, addr, bytes((value >> 8, value & 255)),
                             addrsize=16)

    def rb(self, buf, base):
        """One CHUNK of a WORDS-long block per call. True once complete."""
        count = min(CHUNK, WORDS - self.nw)
        self.i.readfrom_mem_into(
            CAMERA, base + self.nw,
            memoryview(buf)[self.nw * 2:(self.nw + count) * 2],
            addrsize=16)
        self.nw += count
        return self.nw == WORDS

    # ------------------------------------------------- calibration, run once
    def decode(self):
        cal, w, s = self.cal, word, signed
        t0 = ticks_ms()  # --dev-line--

        x = w(cal, 51)
        kvdd = s(x >> 8, 8) * 32
        vdd25 = ((x & 255) - 256) * 32 - 8192
        res_cal = (w(cal, 56) >> 12) & 3
        x = w(cal, 50)
        kv_ptat = s(x >> 10, 6) / 4096
        kt_ptat = s(x & 1023, 10) / 8
        alpha_ptat = (w(cal, 16) >> 12) / 4 + 8
        vptat25 = w(cal, 49)
        gain_cal = s(w(cal, 48))
        tgc = s(w(cal, 60) & 255, 8) / 32
        ks_ta = s(w(cal, 60) >> 8, 8) / 8192

        x = w(cal, 57)
        cp_alpha0 = s(x & 1023, 10) / (1 << ((w(cal, 32) >> 12) + 27))
        cp_alpha1 = (1 + s(x >> 10, 6) / 128) * cp_alpha0
        x = w(cal, 58)
        cp_off0 = s(x & 1023, 10)
        cp_off1 = cp_off0 + s(x >> 10, 6)
        x = w(cal, 56)
        kta_rem_scale = x & 15
        kta_scale = ((x >> 4) & 15) + 8
        kv_scale = (x >> 8) & 15
        cp_kta = s(w(cal, 59) & 255, 8) / (1 << kta_scale)
        cp_kv = s(w(cal, 59) >> 8, 8) / (1 << kv_scale)

        cal_chess = not (w(cal, 10) & 0x800)
        il_cp = 0.0                      # chess-vs-calibration extra CP offset
        x = w(cal, 53)
        il_offset = s(x & 63, 6) / 16
        il_pattern = s((x >> 6) & 31, 5) / 2
        il_chess = s(x >> 11, 5) / 8
        if not cal_chess:                # we always run chess mode
            il_cp = il_offset

        x = w(cal, 63)
        step = ((x >> 12) & 3) * 10
        ct2 = ((x >> 4) & 15) * step
        ct3 = ct2 + ((x >> 8) & 15) * step
        scale = 1 << ((x & 15) + 8)
        ks4 = (s(w(cal, 61) & 255, 8) / scale, s(w(cal, 61) >> 8, 8) / scale,
               s(w(cal, 62) & 255, 8) / scale, s(w(cal, 62) >> 8, 8) / scale)
        ar4 = (1 / (1 + ks4[0] * 40), 1.0, 1 + ks4[1] * ct2,
               (1 + ks4[1] * ct2) * (1 + ks4[2] * (ct3 - ct2)))
        ct4 = (-40.0, 0.0, float(ct2), float(ct3))
        # Everything integrate() needs per frame, one tuple: attribute names
        # survive minification, so long-lived state is packed instead.
        self.sc = (res_cal, kvdd, vdd25, alpha_ptat, kv_ptat, vptat25, kt_ptat,
                   gain_cal, cp_off0, cp_off1, il_cp, cp_kta, cp_kv, tgc, ks_ta,
                   ks4, ar4, ct4)

        occ = w(cal, 16)
        acc = w(cal, 32)
        x = w(cal, 54)
        y = w(cal, 55)
        kta_rc = (s(x >> 8, 8), s(y >> 8, 8), s(x & 255, 8), s(y & 255, 8))
        x = w(cal, 52)
        kv_rc = (s(x >> 12, 4) / (1 << kv_scale), s((x >> 4) & 15, 4) / (1 << kv_scale),
                 s((x >> 8) & 15, 4) / (1 << kv_scale), s(x & 15, 4) / (1 << kv_scale))
        off_avg = s(w(cal, 17))
        alpha_avg = w(cal, 33)
        alpha_cp_term = tgc * (cp_alpha0 + cp_alpha1) / 2
        inv_em = 1.0 / EMISSIVITY

        # Flat per-pixel tables. `alc` doubles as the valid-pixel mask
        # (0.0 = skip). `off` and `ilc` are pre-divided by the emissivity so
        # the hot loop never touches it.
        zeros = bytes(768 * 4)
        off = array("f", zeros)
        kta = array("f", zeros)
        kv = array("f", zeros)
        alc = array("f", zeros)
        ilc = array("f", zeros)
        dead = []                        # broken/outlier pixels, for infill
        for p in range(768):
            pw = w(cal, 64 + p)
            if pw == 0 or pw & 1:
                dead.append(p)
                continue
            row = p >> 5
            col = p & 31
            odd_row = row & 1
            off[p] = (off_avg
                      + nibble(cal, 18, row) * (1 << ((occ >> 8) & 15))
                      + nibble(cal, 24, col) * (1 << ((occ >> 4) & 15))
                      + s(pw >> 10, 6) * (1 << (occ & 15))) * inv_em
            quadrant = 2 * odd_row + (col & 1)
            kta[p] = (kta_rc[quadrant] + s((pw >> 1) & 7, 3) * (1 << kta_rem_scale)) \
                / (1 << kta_scale)
            kv[p] = kv_rc[quadrant]
            alc[p] = (alpha_avg
                      + nibble(cal, 34, row) * (1 << ((acc >> 8) & 15))
                      + nibble(cal, 40, col) * (1 << ((acc >> 4) & 15))
                      + s((pw >> 4) & 63, 6) * (1 << (acc & 15))) \
                / (1 << ((acc >> 12) + 30)) - alpha_cp_term
            if not cal_chess:
                ilc[p] = (il_chess * (2 * odd_row - 1)
                          - il_pattern * ((p & 2) - 1) * (p & 1)
                          * (1 - 2 * odd_row)) * inv_em
        self.off, self.kta, self.kv, self.alc, self.ilc = off, kta, kv, alc, ilc
        self.dd = dead
        # --dev-begin--
        if DEBUG:
            print("[thermal] calibration decoded in", ticks_ms() - t0, "ms")
        # --dev-end--

    # ----------------------------------------------------- frame state machine
    # States: 0 read calibration, 5 decode it (own tick), 1 wait for a frame,
    # 2 read pixels, 3 compute first half, 4 compute second half.
    def step(self):
        if self.ms < self.rt:
            return
        if self.i is None:  # --dev-line--
            self.i = self.find_i2c()  # --dev-line--
        if self.i is None:
            self.rt = self.ms + RETRY_MS
            return
        if self.st == 0:
            if self.rb(self.cal, 0x2400):   # sensor EEPROM: calibration
                self.st = 5
        elif self.st == 5:
            # decode gets its own tick: the last calibration chunk already
            # costs ~62 ms of bus time, the decode another ~170 ms (once)
            self.decode()
            control = self.rr(CONTROL_REG)
            self.wr(CONTROL_REG,
                    (control & ~0x380) | (3 << 7) | 0x1000)   # 4 Hz, chess
            self.st = 1
        elif self.st == 1:
            status = self.rr(STATUS_REG)
            if status & 8:                        # a new subpage is ready
                self.sp = status & 1
                self.wr(STATUS_REG, 0x30)  # clear flag, allow overwrite
                self.nw = 0
                self.t_read = ticks_ms()  # --dev-line--
                self.st = 2
                return self.step()        # start chunk 1 in this same tick
        elif self.st == 2:
            if self.rb(self.f, 0x0400):     # sensor RAM: pixels + aux
                self.cr = self.rr(CONTROL_REG)
                if self.rr(STATUS_REG) & 8:
                    self.st = 1                # overwritten mid-read: drop
                else:
                    self.st = 3
        elif self.st == 3:
            self.integrate()                      # scalars + pixels 0..384
        else:
            self.finish()                         # pixels 384..768 + merge

    def integrate(self):
        """Per-frame scalars, then the first half-frame native pass."""
        f, w, s = self.f, word, signed
        sub = self.sp
        if any(w(f, x) == 0x7FFF for x in (768, 776, 778, 800, 808, 810)):
            self.st = 1
            return                                # torn auxiliary data: drop
        self.t0 = ticks_ms()  # --dev-line--

        (res_cal, kvdd, vdd25, alpha_ptat, kv_ptat, vptat25, kt_ptat, gain_cal,
         cp_off0, cp_off1, il_cp, cp_kta, cp_kv, tgc, ks_ta,
         ks4, ar4, ct4) = self.sc
        res_reg = (self.cr >> 10) & 3
        vdd = ((1 << res_cal) / (1 << res_reg) * s(w(f, 810))
               - vdd25) / kvdd + 3.3
        ptat = s(w(f, 800))
        ptat_art = ptat / (ptat * alpha_ptat + s(w(f, 768))) * (1 << 18)
        ta = (ptat_art / (1 + kv_ptat * (vdd - 3.3)) - vptat25) / kt_ptat + 25
        dt = ta - 25
        dv = vdd - 3.3
        gain = gain_cal / s(w(f, 778))
        cp = s(w(f, 776 + 32 * sub)) * gain
        cp_off = cp_off0 if sub == 0 else cp_off1 + il_cp
        cp -= cp_off * (1 + cp_kta * dt) * (1 + cp_kv * dv)
        ta4 = (ta + 273.15) ** 4
        tr4 = (ta - 8 + 273.15) ** 4
        tatr = tr4 - (tr4 - ta4) / EMISSIVITY

        self.pa = (gain / EMISSIVITY, dt, dv, tgc * cp / EMISSIVITY,
                      1 + ks_ta * dt, tatr, ks4, ar4, ct4)
        self.ph = compensate(self.f, sub, 0, 384, self.off, self.kta,
                               self.kv, self.alc, self.ilc, self.to_,
                               *self.pa)
        self.st = 4

    def finish(self):
        """Second half-frame pass, then merge the two subpage extremes."""
        sub = self.sp
        self.st = 1
        res = compensate(self.f, sub, 384, 768, self.off, self.kta,
                         self.kv, self.alc, self.ilc, self.to_, *self.pa)
        part = self.ph
        if part is not None and res is not None:
            res = (min(part[0], res[0]), max(part[1], res[1]))
        else:
            res = res or part
        if res is None:
            return
        self.mm[sub] = res
        other = self.mm[1 - sub]
        if other is not None:
            self.cold = min(res[0], other[0])
            self.hot = max(res[1], other[1])
            self.dy = True
        # --dev-begin--
        if DEBUG:
            print("[thermal] sub", sub, "read", self.t0 - self.t_read,
                  "ms, compute", ticks_ms() - self.t0, "ms (2 ticks)")
        # --dev-end--

    # ------------------------------------------------------------- badge app
    def update(self, delta):
        if not self.fg:
            eventbus.emit(RequestForegroundPushEvent(self))
            self.fg = True
        b = self.b
        if b.get(BUTTON_TYPES["CANCEL"]):
            b.clear()
            self.minimise()
        elif b.get(BUTTON_TYPES["CONFIRM"]) or b.get(BUTTON_TYPES["DOWN"]):
            b.clear()
            self.md = (self.md + 1) % 3  # modes: 0 video, 1 max, 2 min
            self.dy = True
        elif b.get(BUTTON_TYPES["UP"]):
            b.clear()
            self.md = (self.md - 1) % 3
            self.dy = True
        self.ms += delta
        try:
            self.step()
        except (OSError, ZeroDivisionError):
            # Camera unplugged, bus glitch, or pathological sensor data (an
            # all-zero gain/PTAT word divides by zero): full restart (a
            # different camera could be plugged in next, so recalibrate too).
            self.st = 0
            self.nw = 0
            self.mm = [None, None]
            self.hot = self.cold = None
            self.vl = self.vh = None
            # --dev-begin--
            if self.auto_i2c:
                self.i = None          # re-probe the ports next time
            # --dev-end--
            self.rt = self.ms + RETRY_MS
            self.dy = True
        dirty = self.dy
        self.dy = False
        # keep asking for redraws until the first draw() actually ran, so the
        # splash cannot be lost to the foreground-push race at launch
        return dirty or not self.dn

    def draw(self, ctx):
        self.dn = True
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        ctx.text_align = ctx.CENTER
        if self.hot is None:
            ctx.rgb(1, 0.6, 0.1)
            ctx.font_size = 18
            ctx.move_to(0, -10).text("Reading camera...")
            return
        if self.md == 0:
            self.vid(ctx)
        else:
            hot = self.md == 1
            ctx.rgb(0.7, 0.7, 0.7)
            ctx.font_size = 18
            ctx.move_to(0, -50).text("HIGHEST" if hot else "LOWEST")
            ctx.rgb(1, 0.35, 0.05) if hot else ctx.rgb(0.3, 0.6, 1)
            ctx.font_size = 52
            ctx.move_to(0, 20).text("%.1f °C" % (self.hot if hot else self.cold))

    def vid(self, ctx):
        # In-fill dead pixels from a horizontal neighbour so they don't show
        # as permanent black specks (their to_ entry is never written).
        for p in self.dd:
            self.to_[p] = self.to_[p - 1 if p & 31 else p + 1]
        # Smoothed auto-range so the palette doesn't flicker, minimum 4 C span.
        if self.vl is None:
            self.vl, self.vh = self.cold, self.hot
        else:
            self.vl += 0.25 * (self.cold - self.vl)
            self.vh += 0.25 * (self.hot - self.vh)
        lo, hi = self.vl, self.vh
        if hi - lo < 4.0:
            mid = (hi + lo) / 2
            lo, hi = mid - 2.0, mid + 2.0
        # 10x10 screen px per cell, 320x240 full-bleed cropped by the disc.
        # Direct screen coordinates: no transforms, no textures (see runs()).
        n = runs(self.to_, self.rbuf, lo, 31.0 / (hi - lo))
        b = self.rbuf
        pal = self.pal
        j = 0
        while j < n:
            pos = b[j]
            c = pal[b[j + 2]]
            ctx.rgb(c[0], c[1], c[2]).rectangle(
                (pos & 31) * 10 - 160, (pos >> 5) * 10 - 120,
                b[j + 1] * 10, 10).fill()
            j += 3

        ctx.font_size = 16
        ctx.rgb(1, 1, 1)
        ctx.move_to(0, -96).text("%.1f" % self.hot)
        ctx.move_to(0, 104).text("%.1f" % self.cold)


__app_export__ = ThermalCam
