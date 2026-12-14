"""
SerialRenderer: renders the text UI to a UART / serial console.

This is the "display" for headless boards: the real SeedSigner app runs, every
screen is laid out by TextRenderer exactly as it would be for a character LCD,
and the framed result is printed to stdout (the UART the board is attached to).
Used by `display.type == "serial"` and as the ESP32-P4 default when no
config.json is present: a P4 devkit has no panel attached, but its UART is
always there.

Pure Python and MicroPython-safe: no Pillow, no I2C, no framebuf.
"""

from src.renderers.base_renderer import BaseRenderer
from src.renderers.text_renderer import TextRenderer


class SerialRenderer(BaseRenderer):
    """Frames TextRenderer output on stdout, one screen at a time.

    `rows`/`cols` are the logical text grid, not the terminal's. A 25x16 grid
    (25 columns, 16 rows) matches the 800x480 P4 console and shows a full menu
    without pagination; 20x4 and 16x2 are supported for parity with the LCDs.
    """

    is_serial = True

    def __init__(self, rows: int = 16, cols: int = 25):
        super().__init__(rows, cols)
        self.text_renderer = TextRenderer(rows, cols)
        # ScreenState.tick() reports "needs render" every poll to drive marquee
        # animation, so a static screen would otherwise reprint ~50x/sec and
        # saturate the UART. Only emit a frame when its content actually changed.
        self._last_frame = None

    def render(self, state):
        lines = self.text_renderer.render(state)
        frame = (state.screen_type, tuple(lines))
        if frame == self._last_frame:
            return
        self._last_frame = frame
        # The screen name also goes to the log: on a headless device this line is
        # the only way to see which View is up when the UART is a log, not a TTY.
        print("")  # flush any partial line before the frame
        print("[SS] screen: %s" % state.screen_type)
        border = "+" + "-" * self.cols + "+"
        print(border)
        for line in lines:
            print("|" + line + "|")
        print(border)

    def clear(self):
        self._last_frame = None
        # ANSI home + clear. Harmless when stdout is a captured log.
        print("\033[H\033[J", end="")
