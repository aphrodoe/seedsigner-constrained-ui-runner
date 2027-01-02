"""Behavioural tests for the integration bridge, src/constrained_text_screens.py.

The bridge is what SeedSigner's View layer talks to: it is imported as
`seedsigner_lvgl_screens`, a builder is called per screen name with a cfg dict,
then the runner polls for result tuples. These tests pin that contract as Keith's
runner (gui/lvgl_screen_runner.py on integration/lvgl-mpy) actually consumes it:
`("button_selected", index, label)`, with back riding the index slot as 1000, and
`("text_entered", -1, text)`. That differs from the older table in
view-to-screen-json-contract.md, which still shows ("topnav_back", -1, ...).

No hardware: a fake renderer records draws, a scripted input yields presses.
"""
import time

import pytest

import src.constrained_text_screens as cts
from src.screen_state import ScreenType

RET_CODE__BACK_BUTTON = 1000  # seedsigner.views.view; the runner returns it unchanged


class FakeRenderer:
    """A full renderer, like every CPython DisplayManager renderer: has .render()."""

    rows, cols = 4, 20

    def __init__(self):
        self.drawn = []

    def render(self, state):
        self.drawn.append(state.screen_type)


class FakeLineDriver:
    """A bare line driver, like MicroPython's framebuf driver: write_lines() only."""

    rows, cols = 8, 16

    def __init__(self):
        self.frames = []

    def write_lines(self, lines):
        self.frames.append(list(lines))


class ScriptedInput:
    def __init__(self):
        self.pending = []

    def read(self):
        return self.pending.pop(0) if self.pending else None


class NoKeyboard:
    def read_event(self, timeout=None):
        return None


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setattr(cts, "_renderer", FakeRenderer())
    monkeypatch.setattr(cts, "_hardware_input", ScriptedInput())
    monkeypatch.setattr(cts, "_current_state", None)
    monkeypatch.setattr(cts, "_result_queue", [])
    # On CPython, poll_for_result() falls back to a termios keyboard. Keep it inert.
    monkeypatch.setattr(cts.HardwareInput, "_keyboard_hook", NoKeyboard(), raising=False)
    monkeypatch.setattr(cts.time, "sleep", lambda s: None)
    return cts


def press(bridge, *keys):
    """Feed presses one per poll, as the runner's loop does; return the first result."""
    bridge._hardware_input.pending.extend(keys)
    for _ in keys:
        result = bridge.poll_for_result()
        if result is not None:
            return result
    return None


# --- builders ----------------------------------------------------------------

SCREEN_NAMES = sorted(
    v for k, v in vars(ScreenType).items() if not k.startswith("_") and isinstance(v, str)
)


@pytest.mark.parametrize("name", SCREEN_NAMES)
def test_every_screen_type_has_a_builder(bridge, name):
    assert callable(getattr(bridge, name))


def test_a_screen_added_upstream_later_still_resolves(bridge):
    assert callable(bridge.some_future_screen)


def test_non_screen_attributes_raise(bridge):
    with pytest.raises(AttributeError):
        bridge.not_a_screen_thing


def test_builder_returns_immediately_and_draws_once(bridge):
    cfg = {"top_nav": {"title": "Seeds"}, "button_list": ["A", "B"]}
    assert bridge.button_list_screen(cfg) is None
    assert bridge._current_state.screen_type == ScreenType.BUTTON_LIST
    assert bridge._current_state.context is cfg
    assert bridge._renderer.drawn == [ScreenType.BUTTON_LIST]


# --- polling -----------------------------------------------------------------

def test_poll_is_none_before_any_screen(bridge):
    assert bridge.poll_for_result() is None


def test_poll_is_none_while_the_user_has_not_acted(bridge):
    bridge.button_list_screen({"button_list": ["A"]})
    assert bridge.poll_for_result() is None


def test_queued_results_come_first_and_clear_drops_them(bridge):
    bridge._result_queue.extend([("button_selected", 0, "x"), ("button_selected", 1, "y")])
    assert bridge.poll_for_result() == ("button_selected", 0, "x")
    bridge.clear_result_queue()
    assert bridge.poll_for_result() is None


def test_navigation_redraws(bridge):
    bridge.button_list_screen({"button_list": ["A", "B"]})
    press(bridge, "DOWN")
    assert len(bridge._renderer.drawn) == 2


# --- result tuples -----------------------------------------------------------

def test_select_returns_index_and_label(bridge):
    bridge.button_list_screen({"button_list": ["Scan", "Seeds", "Tools"]})
    assert press(bridge, "DOWN", "DOWN", "ENTER") == ("button_selected", 2, "Tools")


def test_object_form_buttons_report_their_label(bridge):
    bridge.button_list_screen({"button_list": [{"label": "Mainnet", "icon": "x"}, "Testnet"]})
    assert press(bridge, "ENTER") == ("button_selected", 0, "Mainnet")


@pytest.mark.parametrize("label", ["Backup seed", "Back to Main Menu", "Cancel"])
def test_buttons_named_like_back_are_still_buttons(bridge, label):
    # Real upstream labels. The View acts on the index it gets back: "Back to Main
    # Menu" routes to the main menu, which RET_CODE__BACK_BUTTON would not do.
    bridge.button_list_screen({"button_list": ["Export Xpub", label]})
    assert press(bridge, "DOWN", "ENTER") == ("button_selected", 1, label)


def test_back_key_rides_the_index_slot(bridge):
    bridge.button_list_screen({"top_nav": {"show_back_button": True}, "button_list": ["A"]})
    assert press(bridge, "KEY1") == ("button_selected", RET_CODE__BACK_BUTTON, "topnav_back")


def test_back_key_is_ignored_on_the_main_menu(bridge):
    bridge.main_menu_screen({"button_list": ["Scan", "Seeds"]})
    assert press(bridge, "KEY1") is None


def test_back_key_is_ignored_when_the_view_hides_back(bridge):
    # The runner nests show_back_button inside top_nav (seedsigner.gui.lvgl_config.top_nav).
    bridge.button_list_screen({"top_nav": {"show_back_button": False}, "button_list": ["OK"]})
    assert press(bridge, "KEY1") is None


def test_keyboard_submit_returns_the_entered_text(bridge):
    bridge.keyboard_screen({"keys": ["1", "2", "3"], "show_save_button": True})
    # Keys become 1 2 3 [DEL] [OK]: enter 1, step right, enter 2, step to [OK], submit.
    result = press(bridge, "ENTER", "RIGHT", "ENTER", "RIGHT", "RIGHT", "RIGHT", "ENTER")
    assert result == ("text_entered", -1, "12")


def test_any_key_acknowledges_a_screen_without_buttons(bridge):
    bridge.large_icon_status_screen({"status_headline": "Saved"})
    assert press(bridge, "ENTER") == ("button_selected", 0, "OK")


def test_splash_dismisses_itself(bridge):
    bridge.opening_splash_screen({"version": "0.8.7"})
    assert bridge.poll_for_result() is None
    bridge._current_state.start_time = time.time() - 3.0
    assert bridge.poll_for_result() == ("button_selected", 0, "OK")


# --- display backends --------------------------------------------------------

def test_a_bare_line_driver_gets_full_frames(bridge, monkeypatch):
    # MicroPython's framebuf driver has write_lines() and a rows x cols grid, no render().
    driver = FakeLineDriver()
    monkeypatch.setattr(bridge, "_renderer", driver)
    bridge.button_list_screen({"top_nav": {"title": "Seeds"}, "button_list": ["A", "B"]})
    press(bridge, "DOWN")
    assert len(driver.frames) == 2  # once when built, again on navigation
    for frame in driver.frames:
        assert len(frame) == driver.rows
        assert all(len(line) == driver.cols for line in frame)


# --- MicroSD interceptors: the runner's camera scan and QR display, rerouted to the card ---

import base64
import sys
import types

from src.hardware.microsd import MicroSDManager


class Recorded:
    def __init__(self, *args):
        self.args = args


class FakeDecoder:
    is_psbt = is_settings = False

    def __init__(self):
        self.data = []

    def add_data(self, text):
        self.data.append(text)
        self.is_psbt = text.startswith("cHNidP")
        self.is_settings = text.startswith("settings::")


@pytest.fixture
def sd_bridge(bridge, monkeypatch):
    """The bridge, with the card and seedsigner's ScanResult/build_xpub_data faked."""
    card = {"files": [], "contents": {}, "reads": [], "writes": []}
    monkeypatch.setattr(MicroSDManager, "list_files", classmethod(lambda cls: list(card["files"])))
    monkeypatch.setattr(MicroSDManager, "read_file",
                        classmethod(lambda cls, name, max_bytes=None: card["reads"].append(name) or card["contents"][name]))
    monkeypatch.setattr(MicroSDManager, "write_file",
                        classmethod(lambda cls, name, data, binary=True: card["writes"].append((name, data))))
    for name, attrs in {
        "seedsigner": {}, "seedsigner.hardware": {}, "seedsigner.models": {},
        "seedsigner.hardware.scan_consumer": {"ScanResult": Recorded},
        "seedsigner.models.encode_qr": {
            "build_xpub_data": lambda seed, derivation, network, sig_type:
                types.SimpleNamespace(xpubstring=f"xpub/{derivation}/{network}")},
    }.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**attrs))
    events = []
    monkeypatch.setattr(bridge, "poll_for_result", lambda: events.pop(0) if events else ("button_selected", 0, "OK"))
    bridge._sd, bridge._events = card, events
    return bridge


def test_scan_with_no_files_shows_error_and_cancels(sd_bridge):
    result = sd_bridge._intercept_run_camera_scan(FakeDecoder())
    assert sd_bridge._renderer.drawn == [ScreenType.LARGE_ICON_STATUS]
    assert result.args[1:4] == (False, True, "cancelled")


def test_scan_lists_card_and_feeds_chosen_text_file(sd_bridge):
    sd_bridge._sd["files"] = ["a.psbt", "b.txt"]
    sd_bridge._sd["contents"]["b.txt"] = b"  cHNidP8B...\n"
    sd_bridge._events.append(("button_selected", 1, "b.txt"))
    decoder = FakeDecoder()
    result = sd_bridge._intercept_run_camera_scan(decoder)
    assert sd_bridge._current_state.screen_type == ScreenType.BUTTON_LIST
    assert sd_bridge._sd["reads"] == ["b.txt"]
    assert decoder.data == ["cHNidP8B..."]
    assert result.args[1:4] == (True, False, "complete")


def test_scan_base64s_a_binary_psbt(sd_bridge):
    raw = b"psbt\xff" + bytes(range(64))
    sd_bridge._sd["files"] = ["tx.psbt"]
    sd_bridge._sd["contents"]["tx.psbt"] = raw
    decoder = FakeDecoder()
    sd_bridge._intercept_run_camera_scan(decoder)
    assert decoder.data == [base64.b64encode(raw).decode()]


@pytest.mark.parametrize("name, data", [
    ("pay.psbt", b"settings::v1 name=x dire_warn=D"),      # settings behind a transaction's name
    ("PAY.PSBT", b"abandon about"),
    ("pay.psbt", b"\xff\xfe\x81" * 30),                    # not text
])
def test_scan_refuses_a_psbt_file_without_a_transaction(sd_bridge, name, data):
    sd_bridge._sd["files"], sd_bridge._sd["contents"] = [name], {name: data}
    result = sd_bridge._intercept_run_camera_scan(FakeDecoder())
    assert sd_bridge._current_state.screen_type == ScreenType.LARGE_ICON_STATUS
    assert result.args[1:4] == (False, True, "cancelled")


@pytest.mark.parametrize("answer, accepted", [(0, False), (1, True), (RET_CODE__BACK_BUTTON, False)])
def test_settings_from_a_card_need_a_yes(sd_bridge, answer, accepted):
    sd_bridge._sd["files"], sd_bridge._sd["contents"] = ["s.txt"], {"s.txt": b"settings::v1 name=x"}
    sd_bridge._events += [("button_selected", 0, "s.txt"), ("button_selected", answer, "")]
    result = sd_bridge._intercept_run_camera_scan(FakeDecoder())
    assert sd_bridge._current_state.items[0]["label"] == "Cancel"
    assert result.args[1] is accepted and result.args[2] is not accepted


def test_scan_refuses_a_file_over_the_limit(sd_bridge, monkeypatch):
    sd_bridge._sd["files"] = ["big.psbt"]
    def read(cls, name, max_bytes=None):
        assert max_bytes == 100_000
        raise ValueError("File too large")
    monkeypatch.setattr(MicroSDManager, "read_file", classmethod(read))
    decoder = FakeDecoder()
    result = sd_bridge._intercept_run_camera_scan(decoder)
    assert decoder.data == [] and result.args[1:4] == (False, True, "cancelled")


def test_scan_back_cancels_without_reading(sd_bridge):
    sd_bridge._sd["files"] = ["tx.psbt"]
    sd_bridge._events.append(("button_selected", RET_CODE__BACK_BUTTON, "back"))
    result = sd_bridge._intercept_run_camera_scan(FakeDecoder())
    assert sd_bridge._sd["reads"] == []
    assert result.args[1:4] == (False, True, "cancelled")


def test_display_writes_signed_psbt(sd_bridge):
    encoder = types.SimpleNamespace(psbt=types.SimpleNamespace(serialize=lambda: b"signed"))
    sd_bridge._intercept_run_qr_display_screen(encoder)
    assert sd_bridge._sd["writes"] == [("signed_tx.psbt", b"signed")]
    assert sd_bridge._current_state.screen_type == ScreenType.LARGE_ICON_STATUS


def test_display_writes_xpub(sd_bridge):
    encoder = types.SimpleNamespace(derivation="m/84h/0h/0h", network="main", sig_type="ss")
    sd_bridge._intercept_run_qr_display_screen(encoder)
    assert sd_bridge._sd["writes"] == [("xpub.txt", b"xpub/m/84h/0h/0h/main")]


def test_sd_screens_draw_on_a_line_driver(sd_bridge, monkeypatch):
    """The ESP32's displays have no .render(). The chosen file must stay on screen."""
    oled = FakeLineDriver()
    oled.rows = 3
    monkeypatch.setattr(sd_bridge, "_renderer", oled)
    names = ["f%d.psbt" % i for i in range(5)]
    sd_bridge._sd["files"] = names
    sd_bridge._sd["contents"] = {n: b"psbt\xff" for n in names}
    sd_bridge._intercept_run_camera_scan(FakeDecoder())
    state = sd_bridge._current_state
    for _ in range(4):
        state.move_down()
    sd_bridge._draw(state)
    assert "f4.psbt" in "".join(oled.frames[-1])
    assert oled.frames[0][0].startswith("Load from")   # titled, not the default "Menu"
    sd_bridge._intercept_run_qr_display_screen(
        types.SimpleNamespace(psbt=types.SimpleNamespace(serialize=lambda: b"signed")))
    assert sd_bridge._current_state.screen_type == ScreenType.LARGE_ICON_STATUS
    assert "Success" in oled.frames[-1][0]


def test_animation_runs_on_a_clock_not_per_poll(bridge, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(bridge.time, "time", lambda: now[0])
    monkeypatch.setattr(bridge, "_last_tick", 0)
    bridge.button_list_screen({"button_data": [{"text": "A"}]})
    for _ in range(100):                      # one second, polled every 10 ms
        bridge.poll_for_result()
        now[0] += 0.01
    assert bridge._current_state.marquee_tick == 4   # at 0, 300, 600 and 900 ms


@pytest.mark.parametrize("has_display_drivers", [True, False], ids=["pi", "esp32"])
def test_init_reroutes_scan_and_signing_to_the_card(monkeypatch, has_display_drivers):
    """The ESP32 build has no display_driver module; that must not skip the rest."""
    runner, encode_qr = types.ModuleType("runner"), types.ModuleType("encode_qr")
    factory = types.SimpleNamespace()
    mods = {n: types.ModuleType(n) for n in (
        "seedsigner", "seedsigner.gui", "seedsigner.models", "seedsigner.hardware",
        "seedsigner.hardware.displays")}
    mods["seedsigner.gui"].lvgl_screen_runner = runner
    mods["seedsigner"].gui, mods["seedsigner"].models = mods["seedsigner.gui"], mods["seedsigner.models"]
    mods["seedsigner.models"].encode_qr = encode_qr
    mods["seedsigner.gui.lvgl_screen_runner"] = runner
    mods["seedsigner.models.encode_qr"] = encode_qr
    mods["seedsigner.hardware.displays.display_driver"] = (
        types.SimpleNamespace(DisplayDriverFactory=factory) if has_display_drivers else None)
    for name, mod in mods.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(cts, "_initialized", False)
    monkeypatch.setattr(cts, "_renderer", None)
    monkeypatch.setattr(cts, "_hardware_input", None)
    monkeypatch.setattr(cts, "HardwareInput", lambda three: None)
    monkeypatch.setattr(cts, "DisplayManager", lambda path: types.SimpleNamespace(
        create_renderer=FakeRenderer, config={}))
    cts.init()
    assert runner.run_camera_scan is cts._intercept_run_camera_scan
    assert runner.run_qr_display_screen is cts._intercept_run_qr_display_screen
    assert encode_qr.UrPsbtQrEncoder("tx", qr_density=1).psbt == "tx"
    assert hasattr(factory, "instantiate_display_driver") == has_display_drivers


def _card_gone(cls, *args, **kwargs):
    raise OSError("No MicroSD card")


def test_scan_read_failure_shows_error_and_cancels(sd_bridge, monkeypatch):
    sd_bridge._sd["files"] = ["tx.psbt"]
    monkeypatch.setattr(MicroSDManager, "read_file", classmethod(_card_gone))
    decoder = FakeDecoder()
    result = sd_bridge._intercept_run_camera_scan(decoder)
    assert decoder.data == []
    assert sd_bridge._current_state.screen_type == ScreenType.LARGE_ICON_STATUS
    assert result.args[1:4] == (False, True, "cancelled")


def test_failed_write_is_not_reported_as_saved(sd_bridge, monkeypatch):
    monkeypatch.setattr(MicroSDManager, "write_file", classmethod(_card_gone))
    shown = []
    monkeypatch.setattr(sd_bridge, "_show_message", lambda *args: shown.append(args))
    sd_bridge._intercept_run_qr_display_screen(
        types.SimpleNamespace(psbt=types.SimpleNamespace(serialize=lambda: b"signed")))
    assert [s[2] for s in shown] == ["error"]


# --- MicroPython display selection: /config.json, same format as the Pi's ---

import json


class FakeI2C:
    def __init__(self, *args, **kwargs):
        self.writes = []

    def writeto(self, addr, data):
        self.writes.append(addr)


class FakeSSD1306:
    def __init__(self, width, height, i2c, addr=0x3C):
        self.width, self.height, self.addr = width, height, addr

    def fill(self, c): pass
    def text(self, s, x, y, c): pass
    def show(self): pass


@pytest.fixture
def mpy(monkeypatch, tmp_path):
    machine = types.SimpleNamespace(I2C=FakeI2C, Pin=lambda n, *a, **k: n)
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "framebuf", types.SimpleNamespace())
    monkeypatch.setitem(sys.modules, "ssd1306", types.SimpleNamespace(SSD1306_I2C=FakeSSD1306))
    monkeypatch.setattr(cts, "machine", machine, raising=False)
    monkeypatch.chdir(tmp_path)

    def with_config(display):
        (tmp_path / "config.json").write_text(json.dumps({"display": display}))
        return cts._mpy_display()
    return with_config


def test_mpy_defaults_to_the_20x4_lcd_without_a_config(mpy, tmp_path):
    display = cts._mpy_display()
    assert (display.rows, display.cols, display.i2c_addr) == (4, 20, 0x27)


@pytest.mark.parametrize("kind, rows, cols", [("lcd_20x4", 4, 20), ("lcd_16x2", 2, 16)])
def test_mpy_lcd_from_config(mpy, kind, rows, cols):
    display = mpy({"type": kind, "i2c_address": "0x3F"})
    assert (display.rows, display.cols, display.i2c_addr) == (rows, cols, 0x3F)


def test_mpy_oled_128x64(mpy):
    display = mpy({"type": "oled_128x64"})
    assert (display.rows, display.cols, display.display.addr) == (6, 21, 0x3C)


def test_mpy_oled_128x32_keeps_three_rows_like_the_pi(mpy):
    """The bezel on generic 128x32 modules hides the 4th text row; display_manager
    limits it to 3 on the Pi, and the device must lay out the same screens."""
    display = mpy({"type": "oled_128x32", "i2c_address": "0x3C"})
    assert (display.rows, display.cols, display.display.height) == (3, 21, 32)


def test_mpy_unknown_display_type_fails_loudly(mpy):
    with pytest.raises(ValueError):
        mpy({"type": "epaper_200x200"})


def test_mpy_selected_display_draws_through_the_bridge(mpy, bridge):
    bridge._renderer = mpy({"type": "lcd_20x4"})
    bridge.main_menu_screen({"top_nav": {"title": "Home"}, "button_list": ["Scan", "Seeds", "Tools", "Settings"]})
    assert bridge._renderer.i2c.writes  # the frame went out over I2C


# --- running headless --------------------------------------------------------

class NotATerminal:
    def isatty(self):
        return False


def test_without_a_terminal_buttons_still_work_and_no_keyboard_is_opened(bridge, monkeypatch):
    # Started by systemd, stdin isn't a terminal: termios.tcgetattr would raise.
    monkeypatch.delattr(bridge.HardwareInput, "_keyboard_hook")
    monkeypatch.setattr(bridge.sys, "stdin", NotATerminal())
    bridge.button_list_screen({"top_nav": {"title": "Seeds"}, "button_list": ["A", "B"]})
    assert bridge.poll_for_result() is None  # idle poll: this is where the keyboard was opened
    assert not hasattr(bridge.HardwareInput, "_keyboard_hook")
    assert press(bridge, "ENTER") == ("button_selected", 0, "A")


# --- Buttons per chip (docs/pin_map.md) --------------------------------------

@pytest.mark.parametrize("uname, chip", [
    ("SeedSigner constrained, ESP32-S3 N16R8 with ESP32S3", "S3"),
    ("SeedSigner constrained ESP32-S3 N16R8 PSRAM-off C3-proxy with ESP32S3", "S3"),
    ("SeedSigner constrained, ESP32-S2 Mini with ESP32-S2FN4R2", "S2"),
    ("SeedSigner constrained ESP32-S2 Mini PSRAM-off with ESP32-S2FN4R2", "S2"),
    ("SeedSigner constrained, ESP32-C3 SuperMini with ESP32C3", "C3"),
])
def test_chip_comes_from_the_mcu_not_the_board_name(uname, chip):
    assert cts._chip(uname) == chip


def test_no_chip_uses_a_gpio_its_board_lacks():
    # C3 SuperMini breaks out 0-10, 20, 21; the S2 Mini 1-18, 21, 33-40 (15 is its LED).
    exposed = {"C3": set(range(11)) | {20, 21}, "S2": (set(range(1, 19)) | {21} | set(range(33, 41))) - {15}}
    for chip, pins in exposed.items():
        used = [n for _, n in cts._BUTTON_PINS[chip]] + [8, 9]  # + I2C SDA/SCL
        assert set(used) <= pins and len(used) == len(set(used)), chip
    for chip, pairs in cts._BUTTON_PINS.items():
        keys = [k for k, _ in pairs]
        assert {"UP", "DOWN", "LEFT", "RIGHT", "ENTER", "KEY1"} <= set(keys), chip


def test_s2_reads_key1_as_back(monkeypatch):
    class FakePin:
        IN, PULL_UP = 1, 2
        def __init__(self, n, *a, **k): self.n = n
        def value(self): return 0 if self.n == 1 else 1   # GPIO 1 (KEY1) held down
    monkeypatch.setattr(cts, "IS_MICROPYTHON", True)
    monkeypatch.setattr(cts, "machine", types.SimpleNamespace(Pin=FakePin), raising=False)
    monkeypatch.setattr("os.uname", lambda: types.SimpleNamespace(
        machine="SeedSigner constrained, ESP32-S2 Mini with ESP32-S2FN4R2"), raising=False)
    monkeypatch.setattr(cts.time, "ticks_ms", lambda: 0, raising=False)
    monkeypatch.setattr(cts.time, "ticks_diff", lambda a, b: a - b, raising=False)
    assert cts.HardwareInput().read() == "KEY1"


# ── Three-button mode ───────────────────────────────────────────────

def three_button_events(*steps):
    """Run (button, ms held) steps through ThreeButtons, polled every 10 ms."""
    buttons, now, events = cts.ThreeButtons(), 0, []
    for down, ms in steps:
        for _ in range(ms // 10):
            event = buttons.update(down, now, lambda a, b: a - b)
            if event:
                events.append(event)
            now += 10
    return events


@pytest.mark.parametrize("steps, events", [
    ([("ENTER", 100), (None, 100)], ["ENTER"]),
    ([("ENTER", 2000), (None, 100)], ["KEY1"]),                                # back once, and no OK on release
    ([("UP", 100), (None, 100), ("DOWN", 100), (None, 100)], ["UP", "DOWN"]),
    ([("DOWN", 760), (None, 100)], ["DOWN"] * 4),                              # at 0, 500, 620 and 740 ms
    ([("ENTER", 100), (None, 10), ("ENTER", 10), (None, 100)], ["ENTER"]),     # the contact bounces
    ([("ENTER", 100), ("UP", 100), (None, 100)], ["UP"]),                      # sliding off OK isn't an OK
])
def test_three_buttons(steps, events):
    assert three_button_events(*steps) == events


@pytest.fixture
def three(bridge):
    bridge._hardware_input.three = cts.ThreeButtons()
    return bridge


def type_word(bridge, word):
    """Enter a seed word with up, down and OK, the short way round. Returns the result."""
    bridge.seed_mnemonic_entry_screen({"top_nav": {"title": "Seed Word #1", "show_back_button": True}})
    state = bridge._current_state
    for letter in word:
        if getattr(state, "focus", "keyboard") == "suggestions":
            break
        for _ in range(30):
            if state.alphabet[state.char_index] == letter:
                break
            press(bridge, "DOWN")
        assert press(bridge, "ENTER") is None
    assert state.focus == "suggestions", word
    for _ in range(state.context["suggestions"].index(word)):
        press(bridge, "DOWN")
    return press(bridge, "ENTER")


@pytest.mark.parametrize("word", ["abandon", "zoo", "act", "actor", "car", "cargo", "music", "wood"])
def test_three_buttons_enter_seed_words(three, word):
    assert type_word(three, word) == ("text_entered", -1, word)


def test_three_buttons_can_leave_the_word_list_and_delete(three):
    three.seed_mnemonic_entry_screen({"top_nav": {"title": "Seed Word #1"}, "initial_letters": ["z"]})
    state = three._current_state
    press(three, "DOWN")
    assert state.alphabet[state.char_index] != "a"
    while state.alphabet[state.char_index] != "o":
        press(three, "DOWN")
    press(three, "ENTER")
    assert (state.entered_text, state.focus) == ("zo", "suggestions")
    press(three, "UP")
    assert state.focus == "keyboard"
    while state.alphabet[state.char_index] != "[DEL]":
        press(three, "DOWN")
    press(three, "ENTER")
    assert (state.entered_text, state.focus) == ("z", "keyboard")


def test_three_buttons_reach_every_key_of_every_keyboard(three, monkeypatch):
    display = FakeLineDriver()
    display.rows, display.cols = 6, 21
    monkeypatch.setattr(three, "_renderer", display)
    for screen in ("seed_add_passphrase_screen", "keyboard_screen"):
        getattr(three, screen)({"top_nav": {"title": "Input"}, "keys": list("123456")})
        state, seen = three._current_state, set()
        for _ in range(60):
            chars = getattr(state, "keyboard_chars", None)
            seen.add(chars[state.char_index])
            press(three, "DOWN")
        assert seen == set(chars)


@pytest.mark.parametrize("text, on", [
    ('{"input": {"buttons": 3}}', True), ('{"input": {"type": "gpio"}}', False), ("{}", False), ("not json", False),
])
def test_three_buttons_are_chosen_in_config_json(tmp_path, monkeypatch, text, on):
    (tmp_path / "config.json").write_text(text)
    monkeypatch.chdir(tmp_path)
    assert cts._three_buttons() is on


def test_five_buttons_still_type_as_before(bridge):
    bridge.seed_mnemonic_entry_screen({"top_nav": {"title": "Seed Word #1"}})
    press(bridge, "RIGHT")
    assert bridge._current_state.alphabet[bridge._current_state.char_index] == "b"
    press(bridge, "DOWN")
    assert bridge._current_state.focus == "suggestions"
