"""
MicroSD for MicroPython / ESP32: a block-device mount, no subprocesses.

The CPython manager (src/hardware/microsd.py) mounts through the kernel with
sudo/mount/fsck. On MicroPython there is no kernel: the card is a
``machine.SDCard`` block device mounted with ``vfs.VfsFat``. This class exposes
the same small API the bridge uses (list_files/read_file/write_file) plus the
liveness/hotplug hooks SeedSigner's MicroSD facade calls on ESP32.

P4 devkit wiring: SDMMC slot 0 (IOMUX) -- CLK 43, CMD 44, D0-D3 39-42 -- the
same pins the secure loader uses. The card's VDD is the P4 on-chip LDO channel
4. The board startup hook (firmware/boards/SEEDSIGNER_P4_DEVKIT/board_init.c)
acquires it at 3.3 V before MicroPython starts; under the stateless loader the
same acquire is a no-op reference count. Stock MicroPython 1.27 exposes no
esp32.LDO binding, so this cannot be done from Python.

One ``machine.SDCard`` object for the device's lifetime: deinit() frees the
global SDMMC transaction mutex and a later re-init can fault on a NULL mutex.
Remounts reuse the object; ``reinit_slot()`` (a builder patch) re-enumerates a
physically reinserted card. On stock MicroPython, a hot-swapped card may need a
reboot; the boot card is untouched, and every operation mounts on demand.
"""


class MicroSDManagerMPY:
    MOUNT_POINT = "/sd"
    POLL_INTERVAL_MS = 1000

    _sd = None
    _ready = False
    _probed_once = False
    _scratch = None
    _last_poll = None

    # -- mounting ---------------------------------------------------------

    @classmethod
    def _device(cls):
        if cls._sd is None:
            import machine
            cls._sd = machine.SDCard(slot=0, width=4)  # slot 0 = IOMUX
        return cls._sd

    @classmethod
    def ensure_mounted(cls):
        """Mount /sd if needed; True when the card is usable. Fail-soft."""
        if cls._ready:
            return True
        try:
            import os
            os.stat(cls.MOUNT_POINT)  # already mounted?
            cls._ready = True
            return True
        except OSError:
            pass
        try:
            import vfs
            dev = cls._device()
            if cls._probed_once:
                # Reused object after a removal: re-init the SDMMC *slot* so a
                # freshly powered card re-enumerates. No-op if the patch isn't
                # present (stock MicroPython); the mount below then fails soft.
                reinit = getattr(dev, "reinit_slot", None)
                if reinit is not None:
                    try:
                        reinit()
                    except Exception:
                        pass
            vfs.mount(vfs.VfsFat(dev), cls.MOUNT_POINT)
            cls._probed_once = True
            cls._ready = True
        except Exception:
            cls._ready = False
        return cls._ready

    @classmethod
    def unmount(cls):
        try:
            import vfs
            vfs.umount(cls.MOUNT_POINT)
        except Exception:
            pass
        cls._ready = False

    # -- liveness / hotplug -------------------------------------------------

    @classmethod
    def is_live(cls):
        """Probe the card itself, not the mount registration (which lingers)."""
        if not cls._ready:
            return False
        dev = cls._sd
        if dev is None:
            return False
        if cls._scratch is None:
            cls._scratch = bytearray(512)
        try:
            return bool(dev.readblocks(0, cls._scratch))
        except Exception:
            return False

    @classmethod
    def poll(cls):
        """Throttled hotplug tick: "removed" / "inserted" / None."""
        import time
        now = time.ticks_ms()
        if cls._last_poll is not None and \
                time.ticks_diff(now, cls._last_poll) < cls.POLL_INTERVAL_MS:
            return None
        cls._last_poll = now
        if cls._ready:
            if cls.is_live():
                return None
            cls.unmount()
            if cls._sd is not None:
                try:
                    cls._sd.ioctl(2, 0)  # clear the cached card-init flag only
                except Exception:
                    pass
            return "removed"
        if cls.ensure_mounted():
            return "inserted"
        return None

    # -- data API (mirrors the CPython MicroSDManager) ----------------------

    @classmethod
    def _path(cls, filename):
        # No os.path on MicroPython; the mount point is a fixed absolute path.
        return cls.MOUNT_POINT + "/" + filename.lstrip("/")

    @classmethod
    def list_files(cls, extensions=(".psbt", ".json", ".txt")):
        import os
        if not cls.ensure_mounted():
            return []
        try:
            return sorted(name for name in os.listdir(cls.MOUNT_POINT)
                          if not name.startswith(".") and name.lower().endswith(tuple(extensions)))
        except OSError:
            return []

    @classmethod
    def read_file(cls, filename):
        if not cls.ensure_mounted():
            raise OSError("MicroSD card is not mounted")
        with open(cls._path(filename), "rb") as f:
            return f.read()

    @classmethod
    def write_file(cls, filename, data, binary=True):
        import os
        if not cls.ensure_mounted():
            raise OSError("MicroSD card is not mounted")
        path = cls._path(filename)
        tmp = path + ".tmp"
        with open(tmp, "wb" if binary else "w") as f:
            f.write(data)
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)
