import framebuf

from src.drivers import oled_font_mpy as font


class MicroPythonFramebufRenderer:
    """
    Draws text lines on a pixel display (OLED) through MicroPython's framebuf, with the
    same font, icons and spacing as the Pi's OLED (src/utils/graphics.py).
    """
    # The Pi's OLED renderer replaces the same characters.
    FALLBACK = {"⎇": "*", "₿": "B", "ℹ": "i", "…": "..."}

    def __init__(self, display, width=128, height=64):
        self.display = display  # a framebuf.FrameBuffer with .show()
        self.width = width
        self.height = height
        self.cols = width // font.ADVANCE
        self.rows = height // font.LINE_HEIGHT

    def _draw_chars(self, text, x, y):
        for char in text:
            if char in font.ICONS:
                icon = framebuf.FrameBuffer(bytearray(font.ICONS[char]), 8, 8, framebuf.MONO_HLSB)
                self.display.blit(icon, x, y + font.LINE_HEIGHT - 8)  # on the baseline
                x += 8
                continue
            code = ord(char)
            if 32 <= code < 127:
                start = (code - 32) * font.HEIGHT
                bits = font.ASCII[start:start + font.HEIGHT]
            else:
                bits = font.EXTRA.get(char) or font.ASCII[31 * font.HEIGHT:32 * font.HEIGHT]  # "?"
            glyph = framebuf.FrameBuffer(bytearray(bits), 8, font.HEIGHT, framebuf.MONO_HLSB)
            self.display.blit(glyph, x, y, 0)
            x += font.ADVANCE

    def write_lines(self, lines):
        """Write multiple lines of text to the frame buffer and flush to screen."""
        self.display.fill(0)
        for i, line in enumerate(lines[:self.rows]):
            for char, plain in self.FALLBACK.items():
                line = line.replace(char, plain)
            y = i * font.LINE_HEIGHT
            left, page = _split_page(line) if i == 0 else (line, "")
            self._draw_chars(left, 0, y)
            if page:
                self._draw_chars(page, self.width - len(page) * font.ADVANCE, y)
        self.display.show()

    def clear(self):
        self.display.fill(0)
        self.display.show()


def _split_page(line):
    """("Settings", "3/4") from "Settings      3/4", so the page number can go flush
    right; (line, "") without one."""
    text = line.rstrip()
    gap = text.rfind("  ")
    page = text[gap + 2:]
    parts = page.split("/")
    if gap > 0 and line[0] != " " and len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return text[:gap].rstrip(), page
    return line, ""
