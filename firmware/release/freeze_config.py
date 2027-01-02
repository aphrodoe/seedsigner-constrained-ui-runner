#!/usr/bin/env python3
"""Turn a config.json into the module the release firmware reads it from.

    freeze_config.py config.json seedsigner_release.py
"""
import json
import sys

DISPLAYS = ("lcd_20x4", "lcd_16x2", "oled_128x64", "oled_128x32")


def freeze(text):
    config = json.loads(text)
    kind = config.get("display", {}).get("type")
    if kind not in DISPLAYS:  # with no console, a wrong one would only be a blank screen
        raise ValueError("display type %r isn't one of %s" % (kind, ", ".join(DISPLAYS)))
    return "CONFIG = %r\n" % config


if __name__ == "__main__":
    try:
        with open(sys.argv[1]) as f:
            module = freeze(f.read())
    except (OSError, ValueError) as e:
        sys.exit("%s: %s" % (sys.argv[1], e))
    with open(sys.argv[2], "w") as f:
        f.write(module)
