# On-badge microbenchmark for the thermal camera pipeline.
# Run from the laptop:   mpremote run tools/thermal-bench.py
# It finds the MLX90640 on any hexpansion port, then times each stage of the
# v2 app's pipeline: chunked I2C reads, calibration decode, the native
# compensation pass, and the palette mapping. Purely diagnostic - it changes
# camera refresh to 4 Hz chess mode like the app does, nothing else.
import time
from array import array
from machine import I2C

CAMERA = 0x33
WORDS = 832

print("== thermal bench ==")

i2c = None
for port in range(1, 7):
    try:
        devs = I2C(port).scan()
    except OSError:
        continue
    if devs:
        print("port", port, "devices:", [hex(d) for d in devs])
    if CAMERA in devs:
        i2c = I2C(port)
        print("-> camera on port", port)
if i2c is None:
    raise SystemExit("no MLX90640 found on any port")


def reg(a):
    b = i2c.readfrom_mem(CAMERA, a, 2, addrsize=16)
    return b[0] << 8 | b[1]


def wreg(a, v):
    i2c.writeto_mem(CAMERA, a, bytes((v >> 8, v & 255)), addrsize=16)


buf = bytearray(WORDS * 2)
mv = memoryview(buf)

# --- raw I2C throughput at several chunk sizes
for chunk in (192, 416, 832):
    t0 = time.ticks_ms()
    n = 0
    while n < WORDS:
        c = min(chunk, WORDS - n)
        i2c.readfrom_mem_into(CAMERA, 0x0400 + n, mv[n * 2:(n + c) * 2],
                              addrsize=16)
        n += c
    dt = time.ticks_diff(time.ticks_ms(), t0)
    print("read 832 words, %3d-word chunks: %3d ms" % (chunk, dt))

# --- camera to 4 Hz chess, like the app
ctrl = reg(0x800D)
wreg(0x800D, (ctrl & ~0x380) | (3 << 7) | 0x1000)
print("control: 0x%04x -> 0x%04x" % (ctrl, reg(0x800D)))

# --- subpage cadence: time between data-ready flags
wreg(0x8000, 0x30)
marks = []
t0 = time.ticks_ms()
while len(marks) < 6 and time.ticks_diff(time.ticks_ms(), t0) < 4000:
    s = reg(0x8000)
    if s & 8:
        marks.append((time.ticks_diff(time.ticks_ms(), t0), s & 1))
        wreg(0x8000, 0x30)
print("data-ready marks (ms, subpage):", marks)

# --- full app pipeline timing using the real app code, headless.
# The app imports badge UI modules that cannot load outside the scheduler
# (events.input -> system.eventbus), so stub them before exec'ing it.
import sys


class _NS:
    pass


def _stub(name, **attrs):
    mod = _NS()
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


class _App:
    def minimise(self):
        pass


class _Buttons:
    def __init__(self, a):
        pass

    def get(self, b):
        return False

    def clear(self):
        pass


class _Bus:
    def emit(self, e):
        pass


_stub("app", App=_App)
ev = _stub("events")
ev.input = _stub("events.input", Buttons=_Buttons,
                 BUTTON_TYPES={k: k for k in
                               ("UP", "DOWN", "LEFT", "RIGHT", "CONFIRM", "CANCEL")})
sy = _stub("system")
sy.eventbus = _stub("system.eventbus", eventbus=_Bus())
sched = _stub("system.scheduler")
sched.events = _stub("system.scheduler.events",
                     RequestForegroundPushEvent=lambda a: None)

try:
    src = open("/apps/thermal/app.py").read()
    have_app = True
except OSError:
    print("(no /apps/thermal/app.py installed; skipping pipeline timing)")
    have_app = False
if have_app:
    t0 = time.ticks_ms()
    exec(src, globals())
    print("app compile+exec (native emit included): %d ms"
          % time.ticks_diff(time.ticks_ms(), t0))

if have_app:
    class _Cfg:
        pass
    cfg = _Cfg()
    cfg.i2c = i2c
    a = ThermalCam(config=cfg)  # noqa: F821  (defined by the exec above)

    t0 = time.ticks_ms()
    n = 0
    while a.st == 0 and n < 200:
        a.step()
        n += 1
    print("calibration read+decode: %d ms (%d steps)"
          % (time.ticks_diff(time.ticks_ms(), t0), n))

    for _ in range(6):
        # wait for data ready (guard: 4 s worst case at 0.5 Hz leftovers)
        n = 0
        while a.st == 1 and n < 800:
            a.step()
            time.sleep_ms(5)
            n += 1
        if a.st == 1:
            print("no data-ready within 4 s; aborting pipeline bench")
            break
        t0 = time.ticks_ms()
        while a.st == 2:
            a.step()
        t_read = time.ticks_diff(time.ticks_ms(), t0)
        halves = []
        while a.st in (3, 4):
            t0 = time.ticks_ms()
            a.step()
            halves.append(time.ticks_diff(time.ticks_ms(), t0))
        print("subpage: read %3d ms, integrate %s ms, hot=%s cold=%s"
              % (t_read, halves, a.hot, a.cold))

    if a.hot is not None:
        t0 = time.ticks_us()
        shade(a.to_, a.pix, a.lut, a.cold, 255.0 / max(1e-6, a.hot - a.cold))  # noqa: F821
        print("shade 768 px: %d us" % time.ticks_diff(time.ticks_us(), t0))
print("== bench done ==")
