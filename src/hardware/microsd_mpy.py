"""The MicroSD card on MicroPython: the same MicroSDManager interface as the Pi's
microsd.py, plus the sd_ensure / sd_live / sd_poll calls SeedSigner makes on the ESP32.

Same rule as on the Pi: the card is mounted only for the length of one operation,
read-only to list or read, read-write only to write.
"""
import os
import time

import machine
import vfs

# Only the S2 Mini has card pins (docs/pin_map.md). The S2 has no SDMMC host, so this
# is SPI, on the bus the SPI display header shares.
_PINS = {"S2": {"slot": 2, "sck": 36, "mosi": 35, "miso": 37, "cs": 34}}

_POLL_INTERVAL_MS = 1000

_dev = None
_sector = bytearray(512)
_present = None    # what sd_poll last reported; None before the first look
_last_poll = None


def _answers(dev):
    try:
        return dev.readblocks(0, _sector) is not False
    except OSError:
        return False


def _card():
    """The card's block device, or None without a card. A card swapped since the last
    call doesn't answer on the old device, so that one is dropped and a new one made."""
    global _dev
    if _dev is not None:
        if _answers(_dev):
            return _dev
        _dev.deinit()
        _dev = None
    mcu = os.uname().machine.rsplit(" with ", 1)[-1].replace("-", "").upper()
    for chip, pins in _PINS.items():
        if mcu.startswith("ESP32" + chip):
            dev = machine.SDCard(**pins)
            if _answers(dev):
                _dev = dev
                return dev
            dev.deinit()
    return None


class _Mounted:
    def __init__(self, writable=False):
        self.writable = writable

    def __enter__(self):
        dev = _card()
        if dev is None:
            raise OSError("No MicroSD card")
        vfs.mount(dev, MicroSDManager.MOUNT_POINT, readonly=not self.writable)

    def __exit__(self, *exc):
        vfs.umount(MicroSDManager.MOUNT_POINT)


class MicroSDManager:
    MOUNT_POINT = "/sd"

    @classmethod
    def list_files(cls, extensions=(".psbt", ".json", ".txt")):
        files = []
        try:
            with _Mounted():
                entries = os.ilistdir(cls.MOUNT_POINT)
                while True:
                    try:
                        entry = next(entries)
                    except StopIteration:
                        break
                    except UnicodeError:  # one damaged name mustn't hide the others
                        continue
                    name = entry[0]
                    if (entry[1] == 0x8000 and not name.startswith(".")
                            and any(name.lower().endswith(e) for e in extensions)):
                        files.append(name)
        except OSError:  # no card, or not a FAT one
            return []
        return sorted(files)

    @classmethod
    def read_file(cls, filename, max_bytes=None):
        """Raises ValueError, without reading it, for a file over max_bytes."""
        path = cls.MOUNT_POINT + "/" + filename
        with _Mounted():
            if max_bytes is not None and os.stat(path)[6] > max_bytes:
                raise ValueError("File too large")
            with open(path, "rb") as f:
                return f.read()

    @classmethod
    def write_file(cls, filename, data):
        path = cls.MOUNT_POINT + "/" + filename
        with _Mounted(writable=True):
            # The old file survives until the new one is completely on the card.
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.rename(path + ".tmp", path)


def sd_live():
    """Is there a readable card in the slot right now?"""
    return _card() is not None


def sd_ensure():
    """The app calls this to have the card mounted for good, to keep settings.json on it.
    Nothing here stays mounted, so this only reports the card, and settings aren't
    saved to it."""
    return sd_live()


def sd_poll():
    """"inserted" or "removed" when that changed since the last look, else None. The app
    calls it every ~20 ms; the card is asked at most once a second."""
    global _present, _last_poll
    now = time.ticks_ms()
    if _last_poll is not None and time.ticks_diff(now, _last_poll) < _POLL_INTERVAL_MS:
        return None
    _last_poll = now
    before, _present = _present, sd_live()
    if before is None or before == _present:
        return None
    return "inserted" if _present else "removed"
