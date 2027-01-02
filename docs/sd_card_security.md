# What a MicroSD card exposes that a camera doesn't

SeedSigner normally reads transactions with a camera and shows the signed ones as QR codes. This project uses a MicroSD card instead. The card never connects the device to a computer, but it brings risks that a camera doesn't. This page lists them, with what was tested and what is still open.

It assumes someone can choose everything on the card: malware on the computer that writes it, or a card that was swapped.

**What doesn't change:** a transaction isn't trusted because of how it arrived. With a camera or a card, check the addresses and amounts on the device's own screen before approving.

## Summary

| Risk | With a camera | With a card | Status |
|---|---|---|---|
| Broken filesystem attacks the code that reads it | No filesystem | Yes | A known flaw is present. No harmful effect found in tests |
| File that isn't what its name says | You scan what you see | Yes | **Fixed:** a `.psbt` file could change settings |
| File too large for memory | A QR code limits the size | Yes | **Fixed:** refused above 100 KB. It froze for 7–11 s |
| Unreadable contents or file names | Rarely gets through | Yes | **Fixed:** one accented name could hide every file |
| Old files stay on the card | Nothing is stored | Yes | Can't be fixed on the device |
| A way out for a compromised device | Visible on the screen | Hidden | Reduced, not solved |

## 1. Broken filesystems

To list a card, the device has to read its FAT filesystem, and that code runs before any file is chosen. MicroPython uses a version of FatFs, R0.13c. The Pi uses the Linux kernel's FAT driver, which these tests don't cover.

In July 2026, runZero published [seven flaws in FatFs](https://www.runzero.com/blog/fatfs-bugs/). How they apply here:

| CVE | Applies? |
|---|---|
| 2026-6682, FAT32 size overflow when mounting | **Yes**, the code is the same |
| 2026-6683 and 2026-6687, exFAT | No, exFAT isn't built in |
| 2026-6684, GPT partitions | No, this version doesn't read GPT |
| 2026-6685, cache handling | Rejected by NVD |
| 2026-6686, old data exposed when a file is extended | No, nothing here extends files |
| 2026-6688, long names copied into short buffers | No such copy in MicroPython's FAT module |

**Tested:** cards built to trigger CVE-2026-6682 mounted when they should have been refused. They then gave empty listings, or errors on reading or writing. In the same MicroPython version on a computer, with memory checks on, about 400,000 randomly damaged FAT16 and FAT32 images caused no memory error and no hang.

That is good evidence, not proof. The real fix is a corrected FatFs in MicroPython.

## 2. Files that aren't what they claim

SeedSigner recognises a scan by its contents, so the card inherits that. A file's name plays no part.

**Found on an S2 Mini:** a file named `zz_payment.psbt` that held SeedSigner settings turned off the "dire warnings", the most serious ones. The device didn't ask first. It only said "Settings updated". The change lasted until a restart. A settings QR code works the same way, but its user knows what they're scanning.

**Now:** a `.psbt` file that doesn't hold a transaction is refused. Settings from any other file are applied only after choosing "Apply settings", and "Cancel" comes first. Tested through the app on the same board.

A text file with seed words also loads as a seed. **Don't store seeds this way:** the words are readable by any computer, and they stay on the card (section 4).

## 3. Files the device can't handle

Tested on an S2 Mini with 2 MB of PSRAM:

- **Damaged transactions** were rejected or still parsed: an empty file, half a file, impossible lengths, and 150 random changes to a real one. Nothing crashed. A changed transaction that still parses is shown for review like any other.
- **Large files** froze the device for 7–11 s and then ran out of memory, from 200 KB up. **Now** anything above 100 KB is refused in half a second, without being read. A 100 KB transaction loads in 1.5 s, and one with 10 inputs is about 1.5 KB.
- **Contents that aren't text** ended in a "System Error" screen. **Now** there's a clear message.
- **File names with accented letters:** a single one stopped the whole card from being listed, found with the same MicroPython version on a computer. **Now** that file is skipped and the others are shown.

The card was always unmounted afterwards.

## 4. What stays on the card

**Tested on an S2 Mini:** a file was overwritten, then deleted. Both versions could still be read from the raw card. Deleting on FAT only marks the space as free, and flash cards keep old copies that no software can reach.

The device writes only the signed transaction and, when asked, the xpub. Neither can spend funds. But both reveal amounts, addresses or the wallet's whole history to anyone who gets the card.

- Use a card only for this.
- Don't throw it away or lend it. Destroy it if that matters to you.

## 5. A way out

A compromised device could hide secrets in what it hands back. With QR codes, everything leaves through the screen. A card has room for data that nobody sees: extra files, or sectors outside any file.

What limits this now: the card is mounted read-only except while a file is saved, and only for that moment. That protects against accidents and bugs. **It can't stop malicious firmware**, which would ignore it. Only trusted firmware can.

## What the design already does

- Mounts the card for one operation at a time, read-only unless saving. Creating, deleting and renaming were refused on a read-only mount.
- Never saves settings to the card on the ESP32.
- Writes a new file completely before replacing the old one.
- Reports a failed save instead of claiming success.
- Checks a file's size and contents before the app acts on it (sections 2 and 3). The Pi uses the same checks, but they haven't been tried on one yet.

## Development builds and USB

A development build keeps MicroPython's console open over USB, for testing and for choosing the display. That also gives a connected computer access to the device's memory, including a loaded seed. With a development build, use test seeds, or power the device from a charger or a battery.

The [release build](constrained_build_guide.md#release-firmware) for the S2 Mini closes that:

- There is no USB device. The port only supplies power.
- There is no serial console, and a crash prints nothing. It restarts the board, which clears the seeds in memory.
- Files on the board's own storage are ignored. A development build lets a computer put some there, and MicroPython would run them before the app.
- There is no Wi-Fi code in it, as in the development build. The chip has Wi-Fi hardware, but no Bluetooth.

Each release build is checked for these before it's finished. What it doesn't stop is someone replacing the firmware: hold **0**, tap **RST**, and the chip accepts a new one. Only the chip's Secure Boot could prevent that, and it's permanent.

The release build hasn't run on a board yet.

## To do

- [ ] Try the new checks on a Pi.
- [x] Report CVE-2026-6682 to MicroPython: [micropython#20240](https://github.com/micropython/micropython/issues/20240).
- [x] Build release firmware without the USB console, with the display chosen when it's built.
- [ ] Try the release build on a board.

The scripts and raw output are in [`research/microsd/security/`](../research/microsd/security/).
