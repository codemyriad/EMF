#!/usr/bin/env python3
"""Run the thermal Hexpansion app on a host PC, no badge needed.

It fakes the badge modules and the I2C bus, replays a real MLX90640
calibration/frame capture, drives update()/draw() and checks the text the app
produces plus the expected 42.0 C captured maximum.

    python3 run_sim.py                  # readable source, hexpansions/thermal/app.py
    python3 run_sim.py --dist           # the minified EEPROM artifact instead
    python3 run_sim.py --no-camera      # exercise retry/error handling
    python3 run_sim.py --steps 1000     # a longer run, more frames

This validates LOGIC only: real timing, colours and badge quirks need the badge.
"""
import argparse
import os
import struct
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAPTURE = os.path.join(HERE, "mlx90640_capture.txt")
sys.path.insert(0, HERE)
import fakehw  # noqa: E402


# ---------------------------------------------------------------- badge fakes
class FakeAppBase:
    def minimise(self):
        self.minimised = True


class FakeButtons:
    pressed = set()          # scripted by the runner, cleared by the app

    def __init__(self, app):
        pass

    def get(self, name):
        return name in FakeButtons.pressed

    def clear(self):
        FakeButtons.pressed.clear()


class FakeEventBus:
    def __init__(self):
        self.emitted = []

    def emit(self, event):
        self.emitted.append(event)


class RequestForegroundPushEvent:
    def __init__(self, app):
        self.app = app


class FakeCtx:
    """Records draw calls and rasterizes rectangle fills into a 240x240 RGB
    framebuffer (the badge's round screen, origin at the center)."""
    CENTER = "center"
    LEFT = "left"
    RIGHT = "right"

    def __init__(self):
        self.fb = bytearray(240 * 240 * 3)
        self.font_size = 10
        self.text_align = None
        self.image_smoothing = 0
        self._color = (0, 0, 0)
        self._rect = None
        self.rect_fills = 0
        self.texts = []          # (x, y, string)
        self.fills = []          # (x, y, w, h, (r, g, b))
        self.textures = []       # (bytes, fmt, w, h, stride)
        self._tex = None
        self._tx = self._ty = 0.0
        self._sx = self._sy = 1.0

    def save(self):
        return self

    def restore(self):
        return self

    def translate(self, x, y):
        self._tx, self._ty = x, y
        return self

    def scale(self, sx, sy):
        self._sx, self._sy = sx, sy
        return self

    def texture(self, buf, fmt, w, h, stride):
        """Mirror the firmware contract: buf becomes the paint source for the
        next fill. Enforce the stride*h size rule like the sim fake does."""
        data = bytes(buf)
        if len(data) < stride * h:
            raise ValueError("ctx.texture(): buf has %d bytes but needs %d"
                             % (len(data), stride * h))
        self._tex = (data, fmt, w, h, stride)
        self.textures.append(self._tex)
        return self

    def rgb(self, r, g, b):
        for v in (r, g, b):
            assert -0.001 <= v <= 1.001, "ctx.rgb wants 0..1 floats, got %r" % v
        self._color = (r, g, b)
        return self

    def rectangle(self, x, y, w, h):
        self._rect = (x, y, w, h)
        return self

    def fill(self):
        if self._tex is not None:
            # Texture paint: the rect is in pre-transform units; just record.
            self._tex = None
            self.rect_fills += 1
            return self
        x, y, w, h = self._rect
        # Video cells are full-bleed 320 wide (the disc crops them), so x may
        # legitimately reach -160..160; anything beyond that is a bug.
        assert -160.001 <= x and x + w <= 160.001, "rect x off-screen: %r" % (self._rect,)
        assert -120.001 <= y and y + h <= 120.001, "rect y off-screen: %r" % (self._rect,)
        r, g, b = [max(0, min(255, int(v * 255))) for v in self._color]
        self.fills.append((x, y, w, h, self._color))
        for py in range(max(0, int(y) + 120), min(240, int(y + h) + 120)):
            row = py * 240 * 3
            for px in range(max(0, int(x) + 120), min(240, int(x + w) + 120)):
                o = row + px * 3
                self.fb[o] = r
                self.fb[o + 1] = g
                self.fb[o + 2] = b
        self.rect_fills += 1
        return self

    def move_to(self, x, y):
        self._pos = (x, y)
        return self

    def text(self, s):
        self.texts.append((self._pos[0], self._pos[1], s))
        return self


def install_fakes(clock, faults, no_camera):
    buses = {}
    capture = {}
    with open(CAPTURE) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            key, value = line.strip().split("=", 1)
            capture[key] = value
    calibration = bytes.fromhex(capture["EE"])
    frames = [struct.unpack(">832H", bytes.fromhex(capture["F%d" % sub]))
              for sub in (0, 1)]

    def get_bus(port):
        if port not in buses:
            buses[port] = fakehw.FakeI2C(port, clock, faults)
            mlx = buses[port].mlx
            mlx.cal = calibration

            def captured_frame(subpage):
                source = frames[subpage]
                for pixel in range(768):
                    if ((pixel >> 5) & 1) ^ (pixel & 1) == subpage:
                        mlx.words[pixel] = source[pixel]
                mlx.words[768:] = source[768:]
                mlx.ram = struct.pack(">832H", *mlx.words)

            mlx._gen_frame = captured_frame
            captured_frame(0)
            captured_frame(1)
            if no_camera:
                original_dev = buses[port]._dev

                def missing_camera(addr):
                    if addr == fakehw.MLX_ADDR:
                        raise OSError(fakehw.ENODEV, "no camera")
                    return original_dev(addr)

                buses[port]._dev = missing_camera
        return buses[port]

    machine = types.ModuleType("machine")
    machine.I2C = get_bus
    sys.modules["machine"] = machine

    # Pixel-format constants mirroring badge-2024-software/sim/fakes/ctx.py:
    # the official fake deliberately has NO plain RGB565 (only the byteswapped
    # variant), which is exactly what the app must survive.
    ctxmod = types.ModuleType("ctx")
    ctxmod.RGBA8 = 4
    ctxmod.BGRA8 = 5
    ctxmod.RGB565_BYTESWAPPED = 7
    sys.modules["ctx"] = ctxmod

    appmod = types.ModuleType("app")
    appmod.App = FakeAppBase
    sys.modules["app"] = appmod

    events = types.ModuleType("events")
    events_input = types.ModuleType("events.input")
    events_input.Buttons = FakeButtons
    events_input.BUTTON_TYPES = {k: k for k in
                                 ("UP", "DOWN", "LEFT", "RIGHT", "CONFIRM", "CANCEL")}
    events.input = events_input
    sys.modules["events"] = events
    sys.modules["events.input"] = events_input

    bus = FakeEventBus()
    system = types.ModuleType("system")
    eventbus_mod = types.ModuleType("system.eventbus")
    eventbus_mod.eventbus = bus
    sched = types.ModuleType("system.scheduler")
    sched_events = types.ModuleType("system.scheduler.events")
    sched_events.RequestForegroundPushEvent = RequestForegroundPushEvent
    for name, mod in (("system", system), ("system.eventbus", eventbus_mod),
                      ("system.scheduler", sched), ("system.scheduler.events", sched_events)):
        sys.modules[name] = mod
    return bus, get_bus


def main():
    ap = argparse.ArgumentParser(description="Run the thermal app on fake hardware.")
    ap.add_argument("--dist", action="store_true",
                    help="run dist/app.py (the minified EEPROM artifact)")
    ap.add_argument("--steps", type=int, default=400,
                    help="update() calls to simulate (50 virtual ms each)")
    ap.add_argument("--port", type=int, default=1,
                    help="Hexpansion port exposed through the fake config")
    ap.add_argument("--no-camera", action="store_true",
                    help="simulate a missing camera to see the help screen")
    ap.add_argument("--unplug-at", type=int, default=0, metavar="STEP",
                    help="unplug the camera at STEP for 60 steps, then check "
                         "the app recovers to a fresh reading")
    ap.add_argument("--max-frames", type=int, default=4, help="readings to print")
    args = ap.parse_args()

    source = os.path.join(ROOT, "dist", "app.py") if args.dist \
        else os.path.join(ROOT, "app.py")

    clock = fakehw.VClock()
    faults = fakehw.Faults()
    bus, get_bus = install_fakes(clock, faults, args.no_camera)

    ns = {"__name__": "thermal_app_sim"}
    exec(compile(open(source).read(), source, "exec"), ns)
    config = types.SimpleNamespace(port=args.port, i2c=get_bus(args.port))
    app = ns["__app_export__"](config=config)
    assert app.pal[0] == (0.0, 0.0, 0.0) and app.pal[31] == (1.0, 1.0, 1.0), \
        "ironbow endpoints wrong: %r / %r" % (app.pal[0], app.pal[31])

    print("### APP SIMULATION -- fake badge + fake camera, virtual clock ###")
    print("source: %s\n" % os.path.relpath(source, os.path.dirname(ROOT)))
    draws = 0
    thermal_draws = 0
    frames_shown = 0
    last_ctx = None
    saw_unplugged = False
    orig_dev = config.i2c._dev
    for step in range(args.steps):
        if args.unplug_at:
            if step == args.unplug_at:
                def missing(addr, _o=orig_dev):
                    if addr == fakehw.MLX_ADDR:
                        raise OSError(fakehw.ENODEV, "unplugged")
                    return _o(addr)
                config.i2c._dev = missing
                print("step %4d: camera unplugged" % step)
            elif step == args.unplug_at + 60:
                config.i2c._dev = orig_dev
                print("step %4d: camera replugged" % step)
            if step > args.unplug_at and app.hot is None:
                saw_unplugged = True
        redraw = app.update(50)
        clock.advance(50)
        if not redraw:
            continue
        draws += 1
        ctx = FakeCtx()
        app.draw(ctx)
        last_ctx = ctx
        if app.hot is not None:
            thermal_draws += 1
            if frames_shown < args.max_frames:
                print("step %4d: range %.1f .. %.1f C, texts=%r, textures=%d"
                      % (step, app.cold, app.hot,
                         [text for _, _, text in ctx.texts], len(ctx.textures)))
                frames_shown += 1
        else:
            print("step %4d: message screen: %r" %
                  (step, [text for _, _, text in ctx.texts]))

    if not args.no_camera:
        # -------- video mode: the last draw must be made of same-shade runs
        # (plain rectangles - ctx.texture() crashes real firmware) covering
        # all 24 rows with real contrast.
        assert last_ctx is not None, "nothing drawn"
        cells = [f for f in last_ctx.fills if f[3] == 10 and f[1] >= -120]
        assert not last_ctx.textures, "video mode must not call ctx.texture()"
        assert len(cells) >= 24, "too few video runs: %d" % len(cells)
        rows = {f[1] for f in cells}
        assert len(rows) == 24, "video rows missing: %d of 24" % len(rows)
        covered = sum(f[2] for f in cells)
        assert covered == 24 * 320, "runs do not tile the field: %d px" % covered
        distinct = len({f[4] for f in cells})
        assert distinct > 8, "flat video (%d distinct colours)" % distinct

        # -------- mode cycling: CONFIRM forward, UP backward
        def texts_after(button):
            FakeButtons.pressed.add(button)
            app.update(50)
            c = FakeCtx()
            app.draw(c)
            return [t for _, _, t in c.texts]

        assert any("HIGHEST" in t for t in texts_after("CONFIRM")), "mode 1 not MAX"
        assert any("LOWEST" in t for t in texts_after("CONFIRM")), "mode 2 not MIN"
        assert any("HIGHEST" in t for t in texts_after("UP")), "UP did not go back"
        FakeButtons.pressed.clear()

    # scripted CANCEL press: the app must clear the press and minimise
    FakeButtons.pressed.add("CANCEL")
    app.update(50)
    assert getattr(app, "minimised", False), "CANCEL did not minimise the app"
    assert not FakeButtons.pressed, "the app must clear button state on minimise"

    fg = [e for e in bus.emitted if isinstance(e, RequestForegroundPushEvent)]
    assert len(fg) == 1, "expected exactly one RequestForegroundPushEvent, got %d" % len(fg)

    print("\n%d update() calls -> %d redraws (the app skips redundant redraws)"
          % (args.steps, draws))
    if args.no_camera:
        assert app.hot is None
        print("no-camera path OK: app keeps retrying without a stale reading")
    else:
        assert thermal_draws > 0, "no thermal frame was ever drawn"
        assert 41.9 < app.hot < 42.1, "captured-frame maximum drifted: %r" % app.hot
        assert 15.0 < app.cold < app.hot - 5.0, \
            "captured-frame minimum implausible: %r" % app.cold
        if args.unplug_at:
            assert saw_unplugged, "app never dropped its reading while unplugged"
            print("unplug/recovery OK: reading dropped, then returned to %.1f C"
                  % app.hot)
        print("thermal path OK: foregrounded once, CANCEL minimises, "
              "%d reading draws, video + MAX + MIN modes verified" % thermal_draws)
    print("\n### END APP SIMULATION -- logic only, not badge timing/colors ###")


if __name__ == "__main__":
    main()
