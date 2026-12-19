"""P4 support: chip detection, button pins, and the headless serial renderer.

The emu/hardware path is covered separately (firmware build + esp-emu); these
pin the pure-Python pieces so a later edit can't silently move a P4 button onto
an SD/UART pin or break the serial screen framing.
"""
import sys

import pytest

import src.constrained_text_screens as cts
from src.display_manager import DisplayManager
from src.input.serial_input import SerialInput
from src.renderers.serial_renderer import SerialRenderer
from src.screen_state import ScreenState, ScreenType


@pytest.mark.parametrize("uname_machine,expected", [
    ("Generic ESP32P4 with ESP32-P4", "P4"),
    ("SeedSigner constrained, ESP32-P4 devkit with ESP32P4", "P4"),
    ("SeedSigner constrained, ESP32-S3 N16R8 with ESP32S3", "S3"),
    ("LOLIN S2 Mini with ESP32-S2FN4R2", "S2"),
    ("ESP32-C3 SuperMini with ESP32-C3FH4", "C3"),
])
def test_chip_detection(uname_machine, expected):
    assert cts._chip(uname_machine) == expected


def test_p4_buttons_use_distinct_header_pins():
    # Waveshare 40-pin header, excluding I2C (7/8), USB (24/25) and UART0
    # (37/38). SDMMC (39-44) and GPIO9-13 aren't broken out.
    available = {0, 1, 2, 3, 4, 5, 6, 20, 21, 22, 23, 26, 27, 32, 33,
                 36, 45, 46, 47, 48, 53, 54}
    pins = [pin for _, pin in cts._BUTTON_PINS["P4"]]
    assert len(set(pins)) == len(pins) == 8
    assert set(pins) <= available


@pytest.mark.parametrize("mcu,sda,scl", [("ESP32P4", 7, 8), ("ESP32S3", 8, 9)])
def test_mpy_i2c_display_pins(monkeypatch, tmp_path, mcu, sda, scl):
    import types

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("os.uname", lambda: types.SimpleNamespace(machine=mcu))
    calls = []

    class Bus:
        def __init__(self, bus, **kwargs):
            calls.append((bus, kwargs["sda"], kwargs["scl"]))

    monkeypatch.setattr(cts, "machine", types.SimpleNamespace(Pin=int, I2C=Bus), raising=False)
    monkeypatch.setitem(sys.modules, "ssd1306", types.SimpleNamespace(
        SSD1306_I2C=lambda *args, **kwargs: object()))
    if mcu == "ESP32P4":
        assert cts._mpy_display().is_serial
        assert not calls
    (tmp_path / "config.json").write_text('{"display":{"type":"oled_128x64"}}')
    cts._mpy_display()
    assert calls == [(0, sda, scl)]


def test_serial_hardware_input_ignores_gpio_buttons(monkeypatch):
    # Floating pins on the P4 DevKit sent every screen back to the main menu.
    # Without a button profile, a serial display must leave GPIO untouched.
    import sys
    import types

    created = []

    class FakePin:
        IN = 0
        PULL_UP = 1

        def __init__(self, n, *args, **kwargs):
            created.append(n)

        def value(self):
            return 1

    monkeypatch.setattr(cts, "machine", types.SimpleNamespace(Pin=FakePin), raising=False)
    monkeypatch.setattr(cts, "IS_MICROPYTHON", True)
    monkeypatch.setattr("src.input.serial_input.SerialInput", object)

    serial_input = cts.HardwareInput(serial=True)
    assert serial_input.pins == [] and created == []

    button_input = cts.HardwareInput(serial=False)
    assert button_input.pins and created


def test_pico_buttons_replace_serial_keyboard(monkeypatch, tmp_path):
    import types

    held = set()

    class Pin:
        IN, PULL_UP = 0, 1

        def __init__(self, n, mode, pull):
            assert (mode, pull) == (self.IN, self.PULL_UP)
            self.n = n

        def value(self):
            return int(self.n not in held)

    monkeypatch.setattr(cts, "IS_MICROPYTHON", True)
    monkeypatch.setattr(cts, "machine", types.SimpleNamespace(Pin=Pin), raising=False)
    monkeypatch.setattr("os.uname", lambda: types.SimpleNamespace(machine="Pico with ESP32P4"))
    monkeypatch.setattr(cts.time, "ticks_ms", lambda: 100, raising=False)
    monkeypatch.setattr(cts.time, "ticks_diff", lambda a, b: a - b, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.json").write_text(
        '{"display":{"type":"serial"},"button_profile":"P4_PICO"}')
    monkeypatch.setattr(cts, "_initialized", False)
    monkeypatch.setattr(cts, "_renderer", None)
    monkeypatch.setattr(cts, "_hardware_input", None)
    cts.init()
    assert isinstance(cts._renderer, SerialRenderer)
    inp = cts._hardware_input
    assert inp._serial is None
    assert inp.read() is None
    assert len(inp.pins) == 6
    for n, name in [(16, "KEY1"), (6, "LEFT"), (15, "ENTER"),
                    (14, "RIGHT"), (4, "UP"), (5, "DOWN")]:
        held.add(n)
        assert inp.read() == name
        assert inp.read() is None
        held.clear()
        assert inp.read() is None
    monkeypatch.setattr("os.uname", lambda: types.SimpleNamespace(machine="ESP32S3"))
    with pytest.raises(ValueError):
        cts.HardwareInput(serial=True, button_profile="P4_PICO")


def test_serial_renderer_frames_a_full_grid(capsys):
    renderer = SerialRenderer(rows=16, cols=25)
    state = ScreenState(ScreenType.MAIN_MENU, {
        "top_nav": {"title": "Home", "show_back_button": False},
        "button_list": ["Scan", "Seeds", "Tools", "Settings"],
    }, visible_rows=15)

    renderer.render(state)
    out = capsys.readouterr().out

    assert "[SS] screen: main_menu_screen" in out
    assert "+" + "-" * 25 + "+" in out
    assert "Scan" in out and "Settings" in out
    frame_lines = [line for line in out.splitlines() if line.startswith("|")]
    assert len(frame_lines) == 16
    assert all(len(line) == 27 for line in frame_lines)


@pytest.mark.parametrize("display_type,expected", [
    ("serial", (16, 25)),
    ("serial_20x4", (4, 20)),
    ("serial_16x2", (2, 16)),
])
def test_display_manager_builds_serial_renderers(display_type, expected):
    dm = DisplayManager("config.json")
    dm.config = {"display": {"type": display_type}}
    renderer = dm.create_renderer()

    rows, cols = expected
    assert isinstance(renderer, SerialRenderer)
    assert (renderer.rows, renderer.cols) == (rows, cols)
    assert renderer.text_renderer.rows == rows
    assert renderer.text_renderer.cols == cols


def test_serial_renderer_skips_identical_frames(capsys):
    renderer = SerialRenderer(rows=4, cols=20)
    state = ScreenState(ScreenType.BUTTON_LIST, {
        "top_nav": {"title": "Tools", "show_back_button": True},
        "button_list": ["Sign PSBT", "Address Explorer"],
    }, visible_rows=3)

    renderer.render(state)
    renderer.render(state)
    assert capsys.readouterr().out.count("[SS] screen:") == 1

    state.move_down()
    renderer.render(state)
    out = capsys.readouterr().out
    assert out.count("[SS] screen:") == 1
    assert "> Address Explorer" in out


class FakeTTY:
    def __init__(self, tty=True):
        self.chunks = []
        self._tty = tty

    def write(self, text):
        self.chunks.append(text)
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return self._tty

    def getvalue(self):
        return "".join(self.chunks)


def _menu_state():
    return ScreenState(ScreenType.MAIN_MENU, {
        "top_nav": {"title": "Home", "show_back_button": False},
        "button_list": ["Scan", "Seeds", "Tools", "Settings"],
    }, visible_rows=3)


def test_serial_renderer_redraws_in_place_on_a_tty(monkeypatch):
    tty = FakeTTY(tty=True)
    monkeypatch.setattr(sys, "stdout", tty)
    renderer = SerialRenderer(rows=4, cols=20)
    state = _menu_state()

    renderer.render(state)
    first = tty.getvalue()
    assert "\x1b[" not in first  # first frame just draws

    tty.chunks.clear()
    state.move_down()
    renderer.render(state)
    second = tty.getvalue()
    # 4 rows + header + 2 borders = 7 lines to rewind, then clear and redraw.
    assert "\x1b[7A\x1b[J" in second
    assert second.count("[SS] screen:") == 1

    # Identical frame again: nothing emitted.
    tty.chunks.clear()
    renderer.render(state)
    assert tty.getvalue() == ""


def test_serial_renderer_scrolls_when_not_a_tty(monkeypatch):
    tty = FakeTTY(tty=False)
    monkeypatch.setattr(sys, "stdout", tty)
    renderer = SerialRenderer(rows=4, cols=20)
    state = _menu_state()

    renderer.render(state)
    state.move_down()
    renderer.render(state)
    out = tty.getvalue()
    assert "\x1b[" not in out
    assert out.count("[SS] screen:") == 2


class FakeStream:
    def __init__(self, text):
        self.chars = list(text)

    def read(self, n):
        return self.chars.pop(0) if self.chars else ""


def _serial_input(monkeypatch, text):
    stream = FakeStream(text)
    si = SerialInput(stream=stream)
    monkeypatch.setattr(si, "_readable", lambda: bool(stream.chars))
    return si, stream


def _drain(si, stream):
    events = []
    while stream.chars:
        event = si.read()
        if event is not None:
            events.append(event)
    return events


def test_serial_input_maps_letters_enter_and_crlf(monkeypatch):
    si, stream = _serial_input(monkeypatch, "wasd\r\nq")
    assert _drain(si, stream) == ["UP", "LEFT", "DOWN", "RIGHT", "ENTER", "KEY1"]


def test_serial_input_maps_arrow_escape_sequences(monkeypatch):
    si, stream = _serial_input(monkeypatch, "\x1b[A\x1b[B\x1b[C\x1b[D")
    assert _drain(si, stream) == ["UP", "DOWN", "RIGHT", "LEFT"]


@pytest.mark.parametrize("instructions,title", [
    ("< back  |  Scan Transaction", "Load Transaction"),
    ("< back  |  Scan SeedQR", "Load SeedQR"),
    ("< back  |  Scan descriptor", "Load Descriptor"),
    ("< back  |  Scan address QR", "Load Address"),
    ("< back  |  Scan a QR code", "Load from SD Card"),
    (None, "Load from SD Card"),
])
def test_sd_picker_title_names_the_scan_step(instructions, title):
    assert cts._sd_picker_title(instructions) == title


def test_micropython_sd_paths_do_not_need_os_path():
    from src.hardware.microsd_mpy import MicroSDManagerMPY

    assert MicroSDManagerMPY._path("tx.psbt") == "/sd/tx.psbt"
    assert MicroSDManagerMPY._path("/tx.psbt") == "/sd/tx.psbt"
