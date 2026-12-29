# SD card security tests

Behind [`docs/sd_card_security.md`](../../../docs/sd_card_security.md). Output is in `results.txt`.

**On the board**, with a card you can write to: `mpremote run device_bad_files.py`, and the same for the other `device_*.py`. They remove their own files. `device_largest_psbt.py` needs `psbt_10in.psbt` on the board.

**On a computer**, with MicroPython's unix port built with memory checks, in `ports/unix`:

```sh
F="-fsanitize=address --param asan-use-after-return=0"    # or: -fsanitize=undefined
make CFLAGS_EXTRA="$F" LDFLAGS_EXTRA="$F"
```

From this folder, with a FAT image (`dd` + `mkfs.fat`) and a PSBT copied here as `a.psbt`:

- `fill_image.py base.img` puts some files on the image.
- `fuzz_fat.py base.img SEED SECONDS FAT_OFFSET ROOT_OFFSET` mounts, lists, reads and writes randomly damaged copies. The offsets are in bytes.
- `fat32_overflow.py` tries CVE-2026-6682 on a FAT32 image, `b32.img`.
- `accented_name.py ../../../src/hardware/microsd_mpy.py` lists a card that has an accented file name.
