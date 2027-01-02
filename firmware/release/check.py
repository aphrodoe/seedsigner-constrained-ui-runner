#!/usr/bin/env python3
"""Fail a release build that still has a console, a radio, or access to the board's storage.

    check.py NM BUILD_DIR

Looks at what was linked and frozen, not at the settings that should have removed it.
"""
import pathlib
import re
import subprocess
import sys

FORBIDDEN = {
    "a USB device": r"tud_|tusb_|mp_usbd_|usb_phy_init|usb_new_phy",
    "a USB serial console": r"usb_serial_jtag_(init|tx|poll)|esp_usb_console",
    "a serial console": r"uart_stdout_|panic_print_char_uart|uart_console",
    "Wi-Fi or Bluetooth": r"esp_wifi_(init|start)|ieee80211_|esp_phy_enable|nimble_|tcpip_thread",
}


def problems(symbols, frozen):
    found = ["%s (%s)" % (what, hit[0]) for what, pattern in FORBIDDEN.items()
             for hit in [[s for s in symbols if re.match(r"_*(%s)" % pattern, s)]] if hit]
    for name in ("inisetup.py", "flashbdev.py", "boot.py"):
        if name in frozen:
            found.append("MicroPython's %s, which uses the board's storage" % name)
    for name in ("_boot.py", "main.py", "mpy_launcher.py", "seedsigner_release.py"):
        if name not in frozen:
            found.append("no %s" % name)
    return found


if __name__ == "__main__":
    nm, build = sys.argv[1], pathlib.Path(sys.argv[2])
    out = subprocess.run([nm, build / "micropython.elf"], capture_output=True, text=True, check=True).stdout
    symbols = [line.split()[-1] for line in out.splitlines() if line.strip()]
    content = (build / "frozen_content.c").read_text(errors="replace")
    frozen = re.findall(r"frozen bytecode for file ([^\s,]+)", content)
    if not symbols or not frozen:
        sys.exit("release check: found nothing to check in %s" % build)
    bad = problems(symbols, frozen)
    if bad:
        sys.exit("release check FAILED, the firmware has: " + "; ".join(bad))
    print("release check: no console, no radio, and the board's own storage isn't used")
