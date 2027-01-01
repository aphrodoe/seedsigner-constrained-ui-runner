"""The ESP32's OLED must show exactly what the Pi's does, pixel for pixel."""
import importlib
import pathlib
import sys
import types

import pytest
from PIL import Image, ImageDraw, ImageFont

from src.screen_state import ScreenState
from src.renderers.text_renderer import TextRenderer
from src.utils.graphics import compute_text_grid, draw_text_line
from src.utils.json_parser import JSONParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONT = ImageFont.truetype(str(ROOT / "src/utils/fonts/DejaVuSansMono.ttf"), size=10)


class FrameBuffer:
    """The part of MicroPython's framebuf.FrameBuffer the driver uses."""
    def __init__(self, buf, w, h, fmt=None):
        self.w, self.h = w, h
        self.px = [[bool(buf[y] & (0x80 >> x)) if buf else False for x in range(w)] for y in range(h)]

    def fill(self, c):
        self.px = [[bool(c)] * self.w for _ in range(self.h)]

    def blit(self, src, x0, y0, key=-1):
        for y in range(src.h):
            for x in range(src.w):
                if 0 <= x0 + x < self.w and 0 <= y0 + y < self.h and int(src.px[y][x]) != key:
                    self.px[y0 + y][x0 + x] = src.px[y][x]

    def show(self): pass


@pytest.fixture
def driver(monkeypatch):
    monkeypatch.setitem(sys.modules, "framebuf", types.SimpleNamespace(FrameBuffer=FrameBuffer, MONO_HLSB=3))
    sys.modules.pop("src.drivers.framebuf_mpy", None)
    yield importlib.import_module("src.drivers.framebuf_mpy").MicroPythonFramebufRenderer
    sys.modules.pop("src.drivers.framebuf_mpy", None)


def pi_pixels(lines, width, height):
    """What OledHardwareRenderer + OledSSD1306.write_lines put on the panel."""
    image = Image.new("1", (width, height))
    draw = ImageDraw.Draw(image)
    line_height = compute_text_grid(width, height, FONT)[2]
    for i, line in enumerate(lines):
        for a, b in {"⎇": "*", "₿": "B", "ℹ": "i", "…": "..."}.items():
            line = line.replace(a, b)
        if (i + 1) * line_height <= height:
            draw_text_line(draw, image, line, i * line_height, FONT, width, fill="white")
    return [[bool(image.getpixel((x, y))) for x in range(width)] for y in range(height)]


# The language picker shows each language in its own script. The ESP32 firmware has only
# English, and its font only ASCII and our symbols.
SCENARIOS = sorted(set(JSONParser(str(ROOT / "scenarios/scenarios.json")).scenarios)
                   - {"settings_locale_picker_screen"})


@pytest.mark.parametrize("name", SCENARIOS)
def test_every_screen_matches_the_pi(driver, name):
    context = JSONParser(str(ROOT / "scenarios/scenarios.json")).get_scenario_context(name, None)
    display = FrameBuffer(None, 128, 32)
    oled = driver(display, width=128, height=32)
    assert (oled.cols, oled.rows) == (21, 3)
    lines = TextRenderer(3, 21).render(ScreenState(name, context, visible_rows=2))
    oled.write_lines(lines)
    assert display.px == pi_pixels(lines, 128, 32)


@pytest.mark.parametrize("line", [
    "".join(map(chr, range(32, 53))), "".join(map(chr, range(53, 74))), "".join(map(chr, range(74, 95))),
    "".join(map(chr, range(95, 116))), "".join(map(chr, range(116, 127))), "▦⚿⚒⚙✓✗✕✎✍🖉⌨⚠‼●·•", "⎇₿ℹ…—–‘’“”←→↑↓■□×",
    "Settings          3/4", " Settings         3/4", "a/b  x/2", "12/34", "",
])
def test_every_character_matches_the_pi(driver, line):
    display = FrameBuffer(None, 128, 32)
    lines = [line, "gjpqy" + line, line]
    driver(display, width=128, height=32).write_lines(lines)
    assert display.px == pi_pixels(lines, 128, 32)


@pytest.mark.parametrize("icon", "▦⚿⚒⚙✓✗⚠⌨✎")
def test_icons_line_up_with_the_letters(driver, icon):
    def middle(text):
        display = FrameBuffer(None, 128, 32)
        driver(display, width=128, height=32).write_lines(["", text, ""])
        lit = [y for y, row in enumerate(display.px) if any(row)]
        assert 10 <= lit[0] and lit[-1] < 20, "runs into the next line"
        return (lit[0] + lit[-1]) / 2
    assert abs(middle(icon) - middle("S")) <= 1


def test_the_font_file_is_up_to_date():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        from make_oled_font import generate
    finally:
        sys.path.pop(0)
    assert (ROOT / "src/drivers/oled_font_mpy.py").read_text(encoding="utf-8") == generate()
