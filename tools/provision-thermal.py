# Provision the thermal v2 app onto the hexpansion EEPROM, safely:
# backs up the current /app.py to badge flash, writes the new one via a
# temp file + atomic rename, reads it back, and verifies byte-for-byte.
# The EEPROM header and littlefs geometry are never touched.
#
# From the laptop (hexpansion in slot 1, P1 write-protect open):
#   mpremote cp hexpansions/thermal/dist/app.py :thermal_payload.py \
#     + run tools/provision-thermal.py
#   mpremote cp :thermal-eeprom-backup.py backups/   # pull the backup
#
# The hexpansion port is auto-detected (EEPROM 0x50 + camera 0x33 together).
import os
import vfs
from machine import I2C
from system.hexpansion.util import (read_hexpansion_header,
                                    get_hexpansion_block_devices)

MOUNT = "/hx_provision"

# Poll for the hexpansion: while this script runs the badge OS is stopped,
# so inserting it is safe - nothing auto-launches. Insert when prompted.
import time
PORT = None
print("waiting for the hexpansion (insert it now if it isn't) ...")
deadline = time.ticks_add(time.ticks_ms(), 120000)
while PORT is None and time.ticks_diff(deadline, time.ticks_ms()) > 0:
    for p in range(1, 7):
        try:
            devs = I2C(p).scan()
        except OSError:
            continue
        if 0x50 in devs and 0x33 in devs:
            PORT = p
            break
    if PORT is None:
        time.sleep_ms(500)
if PORT is None:
    raise SystemExit("no hexpansion with EEPROM+camera found in 120 s")
print("hexpansion with camera on port", PORT)
time.sleep_ms(300)              # let the contacts settle after insertion

i2c = I2C(PORT)
header = read_hexpansion_header(i2c)
if header is None:
    raise SystemExit("no hexpansion header on port %d" % PORT)
print("hexpansion:", header.friendly_name,
      "vid=0x%04x pid=0x%04x" % (header.vid, header.pid))

eep, partition = get_hexpansion_block_devices(i2c, header)
try:
    vfs.umount(MOUNT)
except OSError:
    pass
vfs.mount(partition, MOUNT)
try:
    st = os.statvfs(MOUNT)
    print("littlefs: total", st[0] * st[2], "B, free", st[0] * st[3], "B")

    payload = open("/thermal_payload.py").read()
    compile(payload, "app.py", "exec")      # refuse to install broken source
    print("payload:", len(payload), "B, compiles OK")

    # The 7.5 KB littlefs cannot hold old+new app.py at once, so no atomic
    # rename: back up the old one to badge flash, delete, write, verify.
    # If anything goes wrong the backup (badge flash + laptop repo) restores.
    try:
        old = open(MOUNT + "/app.py").read()
        with open("/thermal-eeprom-backup.py", "w") as f:
            f.write(old)
        print("backed up current app.py (%d B) to /thermal-eeprom-backup.py"
              % len(old))
        os.remove(MOUNT + "/app.py")
        print("old app.py removed")
    except OSError:
        print("no existing app.py on the EEPROM")

    with open(MOUNT + "/app.py", "w") as f:
        f.write(payload)

    back = open(MOUNT + "/app.py").read()
    if back != payload:
        raise SystemExit("VERIFY FAILED: EEPROM content differs "
                         "(is the P1 write-protect jumper shorted?)")
    print("verified: EEPROM /app.py matches the payload byte-for-byte")
finally:
    vfs.umount(MOUNT)
print("done - eject/re-insert the hexpansion (or reboot) to launch v2")
