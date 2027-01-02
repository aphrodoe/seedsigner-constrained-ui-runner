"""The release firmware has no console, so a mistake in its settings can't be fixed on the
device: they have to be right when it's built, and be the ones it uses."""
import importlib.util
import json
import pathlib
import sys
import types

import pytest

from src import constrained_text_screens as cts

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("freeze_config", ROOT / "firmware/release/freeze_config.py")
freeze_config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze_config)


def test_the_built_in_config_is_the_file():
    config = {"display": {"type": "oled_128x32", "i2c_address": "0x3D"}, "input": {"buttons": 3}}
    module = {}
    exec(freeze_config.freeze(json.dumps(config)), module)
    assert module["CONFIG"] == config


@pytest.mark.parametrize("text", ["{}", '{"display": {"type": "oled_128x23"}}', "not json"])
def test_a_build_without_a_known_display_fails(text):
    with pytest.raises(ValueError):
        freeze_config.freeze(text)


def test_every_display_it_accepts_has_a_driver(monkeypatch):
    for kind in freeze_config.DISPLAYS:
        monkeypatch.setitem(sys.modules, "seedsigner_release", types.SimpleNamespace(
            CONFIG={"display": {"type": kind}}))
        made = []
        fake = lambda *args, **kwargs: made.append(args) or "display"
        monkeypatch.setattr(cts, "machine", types.SimpleNamespace(I2C=fake, Pin=int), raising=False)
        monkeypatch.setitem(sys.modules, "ssd1306", types.SimpleNamespace(SSD1306_I2C=fake))
        monkeypatch.setitem(sys.modules, "src.drivers.framebuf_mpy", types.SimpleNamespace(MicroPythonFramebufRenderer=fake))
        monkeypatch.setitem(sys.modules, "src.drivers.lcd_i2c_mpy", types.SimpleNamespace(LCDI2CMPY=fake))
        assert cts._mpy_display() == "display"


def test_the_built_in_config_wins_over_a_file_on_the_device(tmp_path, monkeypatch):
    (tmp_path / "config.json").write_text('{"display": {"type": "lcd_16x2"}}')
    monkeypatch.chdir(tmp_path)
    assert cts._mpy_config() == {"display": {"type": "lcd_16x2"}}
    monkeypatch.setitem(sys.modules, "seedsigner_release", types.SimpleNamespace(CONFIG={"display": {"type": "oled_128x64"}}))
    assert cts._mpy_config() == {"display": {"type": "oled_128x64"}}


spec = importlib.util.spec_from_file_location("check", ROOT / "firmware/release/check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
FROZEN = ["_boot.py", "main.py", "mpy_launcher.py", "seedsigner_release.py", "machine.py"]


def test_the_release_check_finds_what_must_not_be_there():
    assert check.problems(["mp_init", "uart_hal_init", "console_open"], FROZEN) == []
    for symbol in ("tud_task_ext", "usb_serial_jtag_init", "uart_stdout_tx_strn", "esp_wifi_init"):
        assert check.problems([symbol], FROZEN), symbol
    assert check.problems([], FROZEN + ["boot.py"])
    assert check.problems([], [f for f in FROZEN if f != "_boot.py"])
