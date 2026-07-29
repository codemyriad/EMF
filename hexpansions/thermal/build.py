#!/usr/bin/env python3
"""Build dist/app.py (the EEPROM artifact) from app.py.

Strips the dev-only instrumentation first (lines tagged `# --dev-line--` and
regions between `# --dev-begin--` / `# --dev-end--`), rewrites `if DEBUG:`
guards away by dropping the DEBUG constant entirely, then minifies with
python-minifier exactly like the other hexpansions:

    python3 build.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def strip_dev(text):
    out = []
    in_dev = False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if "# --dev-begin--" in stripped:
            in_dev = True
            continue
        if "# --dev-end--" in stripped:
            in_dev = False
            continue
        if in_dev or "# --dev-line--" in line:
            continue
        out.append(line)
    if in_dev:
        raise SystemExit("unterminated --dev-begin-- region")
    return "".join(out)


def main():
    src = open(os.path.join(HERE, "app.py")).read()
    lean = strip_dev(src)
    # The stripped source must not reference stripped names.
    for name in ("DEBUG", "ticks_ms", "t_read", "find_i2c", "auto_i2c"):
        if name in lean:
            raise SystemExit("dev-only name %r survived the strip" % name)
    compile(lean, "app-lean.py", "exec")

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(lean)
        tmp = f.name
    try:
        dist = os.path.join(HERE, "dist", "app.py")
        subprocess.run(
            ["uvx", "--from", "python-minifier", "pyminify",
             "--remove-literal-statements", "--rename-globals",
             # the literal dotted name @micropython.native is how the badge
             # compiler recognises native functions - it must survive
             "--preserve-globals", "micropython",
             "--output", dist, tmp],
            check=True)
        text = open(dist).read()
        # The badge compiler recognises native functions purely by the literal
        # dotted decorator; if the minifier ever renames it the artifact
        # silently loses native speed (or crashes at import). Hard-fail here.
        if "@micropython.native" not in text:
            raise SystemExit("FATAL: @micropython.native lost in minification")
        if "import micropython" not in text:
            raise SystemExit("FATAL: micropython import lost in minification")
        size = len(text)
        # Static gate: 6543 B is EMPIRICALLY proven to fit this Protogon's
        # littlefs (provisioned and byte-verified 2026-07-29).
        # tools/provision-thermal.py checks the real filesystem at install
        # time either way.
        print("dist/app.py: %d bytes%s" % (
            size, "" if size <= 6543 else "  ** OVER the proven 6543 B fit **"))
        return 0 if size <= 6543 else 1
    finally:
        os.unlink(tmp)


if __name__ == "__main__":
    sys.exit(main())
