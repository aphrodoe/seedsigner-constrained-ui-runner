"""The MicroPython card manager, against a fake SD card, vfs and filesystem."""
import builtins
import importlib
import io
import os
import sys
import time
import types

import pytest


class Card:
    """What's in the slot. `id` changes on a swap: a device made for another card is stale."""
    def __init__(self):
        self.id, self.files, self.mounts, self.open_devices = 1, {}, [], 0
        self.mounted = None


@pytest.fixture
def sd(monkeypatch):
    card = Card()

    class SDCard:
        def __init__(self, **pins):
            assert card.open_devices == 0, "slot still in use"
            self.pins, self.id = pins, card.id
            card.open_devices += 1

        def readblocks(self, n, buf):
            if card.id is None or self.id != card.id:
                raise OSError(5)

        def deinit(self):
            card.open_devices -= 1

    def mount(dev, path, readonly=False):
        assert card.mounted is None
        card.mounted = "ro" if readonly else "rw"
        card.mounts.append(card.mounted)

    def umount(path):
        card.mounted = None

    class Writer(io.BytesIO):
        def __init__(self, name):
            super().__init__()
            self.name_ = name

        def close(self):
            if not self.closed:
                card.files[self.name_] = self.getvalue()
            super().close()

    real_open = builtins.open

    def fake_open(path, mode="r", *a, **k):
        if not str(path).startswith("/sd/"):
            return real_open(path, mode, *a, **k)
        name = path[4:]
        if "w" in mode:
            if card.mounted != "rw":
                raise OSError(30)
            return Writer(name)
        if card.mounted is None or name not in card.files:
            raise OSError(2)
        return io.BytesIO(card.files[name])

    def rename(a, b):
        assert card.mounted == "rw"
        card.files[b[4:]] = card.files.pop(a[4:])

    monkeypatch.setitem(sys.modules, "machine", types.SimpleNamespace(SDCard=SDCard))
    monkeypatch.setitem(sys.modules, "vfs", types.SimpleNamespace(mount=mount, umount=umount))
    monkeypatch.setattr(os, "uname", lambda: types.SimpleNamespace(machine="Board with ESP32-S2FN4R2"))
    class Entries:
        """Like MicroPython's: raises on a name that isn't UTF-8, then carries on."""
        def __init__(self): self.left = list(card.files.items())
        def __iter__(self): return self
        def __next__(self):
            if not self.left: raise StopIteration
            name, data = self.left.pop(0)
            if name == "DAMAGED": raise UnicodeError
            return (name, 0x4000 if data is None else 0x8000, 0, 0)

    monkeypatch.setattr(os, "ilistdir", lambda path: Entries(), raising=False)
    real_stat = os.stat
    monkeypatch.setattr(os, "stat", lambda p, *a, **k: (0,) * 6 + (len(card.files[p[4:]]),)
                        if str(p).startswith("/sd/") else real_stat(p, *a, **k))
    monkeypatch.setattr(os, "rename", rename)
    monkeypatch.setattr(builtins, "open", fake_open)
    clock = [0]
    monkeypatch.setattr(time, "ticks_ms", lambda: clock[0], raising=False)
    monkeypatch.setattr(time, "ticks_diff", lambda a, b: a - b, raising=False)
    sys.modules.pop("src.hardware.microsd_mpy", None)
    mod = importlib.import_module("src.hardware.microsd_mpy")
    mod._card_, mod._clock = card, clock
    yield mod
    sys.modules.pop("src.hardware.microsd_mpy", None)


def test_list_filters_sorts_and_is_read_only(sd):
    sd._card_.files = {"b.PSBT": b"", "a.txt": b"", ".x.psbt": b"", "n.doc": b"", "dir.psbt": None}
    assert sd.MicroSDManager.list_files() == ["a.txt", "b.PSBT"]
    assert sd._card_.mounts == ["ro"] and sd._card_.mounted is None


def test_read_is_read_only(sd):
    sd._card_.files = {"a.psbt": b"psbt\xff"}
    assert sd.MicroSDManager.read_file("a.psbt") == b"psbt\xff"
    assert sd._card_.mounts == ["ro"] and sd._card_.mounted is None


def test_a_damaged_name_does_not_hide_the_other_files(sd):
    sd._card_.files = {"a.psbt": b"", "DAMAGED": b"", "b.psbt": b""}
    assert sd.MicroSDManager.list_files() == ["a.psbt", "b.psbt"]


def test_a_file_over_the_limit_is_not_read(sd):
    sd._card_.files = {"a.psbt": b"12345"}
    assert sd.MicroSDManager.read_file("a.psbt", max_bytes=5) == b"12345"
    with pytest.raises(ValueError):
        sd.MicroSDManager.read_file("a.psbt", max_bytes=4)
    assert sd._card_.mounted is None


def test_unmounted_even_when_read_fails(sd):
    with pytest.raises(OSError):
        sd.MicroSDManager.read_file("missing.psbt")
    assert sd._card_.mounted is None


def test_write_replaces_and_leaves_no_temp_file(sd):
    sd._card_.files = {"signed_tx.psbt": b"old"}
    sd.MicroSDManager.write_file("signed_tx.psbt", b"new")
    assert sd._card_.files == {"signed_tx.psbt": b"new"}
    assert sd._card_.mounts == ["rw"] and sd._card_.mounted is None


def test_no_card(sd):
    sd._card_.id = None
    assert sd.MicroSDManager.list_files() == []
    assert sd.sd_live() is False
    with pytest.raises(OSError):
        sd.MicroSDManager.write_file("a", b"")
    assert sd._card_.open_devices == 0


def test_chip_without_card_pins_has_no_card(sd, monkeypatch):
    monkeypatch.setattr(os, "uname", lambda: types.SimpleNamespace(machine="Board with ESP32-C3FH4"))
    assert sd.sd_live() is False


def test_swapped_card_is_picked_up(sd):
    assert sd.MicroSDManager.list_files() == []
    sd._card_.id, sd._card_.files = 2, {"new.psbt": b""}
    assert sd.MicroSDManager.list_files() == ["new.psbt"]
    assert sd._card_.open_devices == 1


def test_poll_reports_changes_once_and_is_throttled(sd):
    assert sd.sd_poll() is None            # first look: present, not a change
    sd._card_.id = None
    assert sd.sd_poll() is None            # under a second later: not asked
    sd._clock[0] = 1000
    assert sd.sd_poll() == "removed"
    sd._clock[0] = 2000
    assert sd.sd_poll() is None
    sd._card_.id = 3
    sd._clock[0] = 3000
    assert sd.sd_poll() == "inserted"
