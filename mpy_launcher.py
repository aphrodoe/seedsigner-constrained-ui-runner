"""
MicroPython launcher for the constrained text backend.

The ESP32 analogue of run_seedsigner.py: install the bridge as the screen
module, initialise the display/input, then hand over to the unmodified
SeedSigner Controller. Frozen into the firmware by firmware/manifest.py, so a
device can start it from the REPL:

    import mpy_launcher; mpy_launcher.main()

Copy the body to /main.py to auto-start at boot (MicroPython runs /main.py).
"""

import sys


def install_bridge():
    """Substitute the bridge for the LVGL screen module before the app first
    imports it (seedsigner.gui.lvgl_screen_runner does so lazily, behind the
    background import thread)."""
    import src.constrained_text_screens as bridge
    sys.modules["seedsigner_lvgl_screens"] = bridge
    sys.modules["seedsigner_lvgl"] = bridge
    bridge.init()
    return bridge


def main():
    install_bridge()
    from seedsigner.controller import Controller
    Controller.get_instance().start()


if __name__ == "__main__":
    main()
