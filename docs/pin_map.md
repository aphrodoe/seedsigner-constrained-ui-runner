# Pin map

The bridge (`_BUTTON_PINS` in `src/constrained_text_screens.py`) selects a
default button map by chip. On the ESP32-P4, set `button_profile` to `P4_PICO`
to use the Pico wiring. Buttons are active-low with internal pull-ups: connect
one side to the GPIO and the other to GND. The carrier schematic uses the S2
Mini map.

## ESP32-S2 Mini (the carrier)

The LOLIN S2 Mini breaks out 27 GPIOs: 1–18, 21 and 33–40. GPIO 15 also drives the
on-board LED, so it's left unused. GPIO 0 (BOOT button) and 19/20 (native USB) aren't
on the headers.

| Function | GPIO | | Function | GPIO |
|---|---|---|---|---|
| UP | 4 | | I2C SDA | 8 |
| DOWN | 5 | | I2C SCL | 9 |
| LEFT | 6 | | SPI SCK | 36 |
| RIGHT | 7 | | SPI MOSI | 35 |
| ENTER (joystick press) | 10 | | SPI MISO | 37 |
| KEY1 (back) | 1 | | MicroSD CS | 34 |
| KEY2 (back) | 2 | | Display CS | 38 |
| KEY3 (not used yet) | 3 | | Display DC | 39 |
| | | | Display RST | 40 |
| | | | Display BUSY (e-paper) | 33 |

Spare: 11, 12, 13, 14, 16, 17, 18, 21.

The same pins by header position, USB-C at the bottom, viewed from the top:

| Left outer | Left inner | | Right inner | Right outer |
|---|---|---|---|---|
| EN | 1 KEY1 | | 40 Disp RST | 39 Disp DC |
| 3 KEY3 | 2 KEY2 | | 38 Disp CS | 37 MISO |
| 5 DOWN | 4 UP | | 36 SCK | 35 MOSI |
| 7 RIGHT | 6 LEFT | | 34 SD CS | 33 Disp BUSY |
| 9 SCL | 8 SDA | | 21 | 18 |
| 11 | 10 ENTER | | 17 | 16 |
| 12 | 13 | | GND | GND |
| 3V3 | 14 | | 15 (LED) | VBUS (5 V) |

So the left header carries the buttons and I2C, and the right header carries the SPI
bus. Each group's traces leave the module on its own side.

**Buttons, built either way.** The carrier has a footprint for a 5-way navigation
switch (UP/DOWN/LEFT/RIGHT/ENTER; HRO K1-1506SN-01, SMD 10×10 mm), like the joystick
on SeedSigner's LCD HAT. It also has five 6×6 mm through-hole tactile footprints wired in parallel to the same five nets, so a
builder fits whichever they have. KEY1–3 are always 6×6 tactiles. Each switch
connects its GPIO to GND, and the firmware turns on the pull-ups, so there are no
resistors.

Why these pins:
- **UP/DOWN/LEFT/RIGHT on 4–7, as on the S3 and C3**, so a breadboard wired for one
  chip works on the others.
- **I2C on 8/9**, as in all three firmware board files. LOLIN's own default (33/35)
  is overridden in `firmware/boards/SEEDSIGNER_S2_MINI/mpconfigboard.h`.
- **SPI on 34–37**, the S2's FSPI IO-MUX pins: 34 FSPICS0, 35 FSPID (MOSI),
  36 FSPICLK, 37 FSPIQ (MISO) (ESP32-S2 datasheet v1.9, Table 2-3). They run SPI at
  full speed without going through the GPIO matrix. They're 3.3 V on both the
  S2FN4R2 and the S2FH4 (VDD_SPI is 3.3 V on both), and quad-SPI parts don't use
  them for flash or PSRAM.
- **No strapping pins.** The S2's are 0, 45 and 46, and none are on the headers.
- **39 and 40 are JTAG pins** (MTCK, MTDO) until the firmware sets them as GPIO.
  Display DC and RST are outputs, so a glitch on them during boot is harmless.

## ESP32-C3 SuperMini

It breaks out 0–10, 20 and 21. GPIO 15 doesn't exist, so ENTER is on 10. GPIO 2, 8
and 9 are strapping pins. 8 and 9 still carry I2C, because the bus pull-ups hold them
high at boot. 2 is left unused, since a button held down at boot would stop the chip
from starting.

| UP | DOWN | LEFT | RIGHT | ENTER | KEY1 | SDA | SCL |
|---|---|---|---|---|---|---|---|
| 4 | 5 | 6 | 7 | 10 | 1 | 8 | 9 |

It has I2C only: there aren't enough pins left for the SPI display header.

## ESP32-S3 devkit

The pins of the S3 devkit wiring used during development, plus KEY1. GPIO 35–37 belong to the
octal PSRAM on the N16R8.

| UP | DOWN | LEFT | RIGHT | ENTER | KEY1 | SDA | SCL |
|---|---|---|---|---|---|---|---|
| 4 | 5 | 6 | 7 | 15 | 16 | 8 | 9 |

## ESP32-P4 devkit (headless)

The Waveshare ESP32-P4-WIFI6-DEV-KIT has no panel and no camera. Its default display
is the 25×16 text console on UART0, the CH343P USB bridge, so no display wiring is
needed. The P4 itself has no radio; the devkit's C6 companion is left unused.

By default, a serial display uses keyboard input over UART. For a wired display
and buttons, these are the connections on the Waveshare
[WIFI6-DEV-KIT](https://www.waveshare.com/w/upload/f/f8/ESP32-P4-WIFI6-DEV-KIT-details-inter.jpg)
and [Module-DEV-KIT](https://www.waveshare.com/img/devkit/ESP32-P4-Module-DEV-KIT/ESP32-P4-Module-DEV-KIT-details-intro.jpg).
Connect each normally open button between its GPIO and GND.

| | UP | DOWN | LEFT | RIGHT | ENTER | KEY1 (Back) | KEY2 | KEY3 | SDA | SCL |
|---|---|---|---|---|---|---|---|---|---|---|
| GPIO | 4 | 5 | 6 | 20 | 21 | 22 | 23 | 26 | 7 | 8 |
| Header pin | 18 | 16 | 15 | 13 | 11 | 12 | 7 | 31 | 3 | 5 |

The microSD slot uses SDMMC slot 0 (IOMUX): CLK 43, CMD 44, D0–D3 39–42. Its VDD is
the P4's on-chip LDO4; `firmware/boards/SEEDSIGNER_P4_DEVKIT/board_init.c` powers it
at 3.3 V before MicroPython starts, because `machine.SDCard` has no API for that
rail. UART0 is on 37/38 and native USB on 24/25, so the button map stays clear of
both.

The same W/A/S/D + Enter + Q keys work over the serial terminal. Verified in
esp-emu and on the physical devkit: boot, card mount, PSBT + SeedQR load, review,
sign, and save. The DevKit button and I²C wiring still needs a hardware test.

## Waveshare ESP32-P4-Pico-M (standalone flash)

Use the `SEEDSIGNER_P4_DEVKIT` firmware. The Pico's two-leg switches connect
each GPIO to a shared GND. The inputs use internal pull-ups. In breadboard
order, starting closest to the Pico:

| BACK (KEY1) | LEFT | ENTER | RIGHT | UP | DOWN |
|---|---|---|---|---|---|
| 16 | 6 | 15 | 14 | 4 | 5 |

On the **MicroPython filesystem**, set `/config.json` to:

```json
{"display":{"type":"serial"},"button_profile":"P4_PICO"}
```

Run `import mpy_launcher; mpy_launcher.main()` at the REPL or put that line
in `/main.py` for startup. The controller runs on the Pico. UART0 at 115200
shows the 25×16 UI; navigation comes from the switches. Omit `button_profile`
to restore keyboard input on a serial-only devkit. The SD card remains on
SDMMC slot 0.

For the 128×64 SSD1306 with its header below the screen, use this instead:

```json
{"display":{"type":"oled_128x64","i2c_address":"0x3C","rotation":180},"button_profile":"P4_PICO"}
```

Connect GND to GND, VDD to 3V3, SCK to GPIO8 and SDA to GPIO7.
The Pico profile uses 100 kHz I²C. Omit `rotation` for a top-mounted header.

## Status

- **Buttons:** all six GPIO buttons were tested on the P4 Pico. KEY1 and ENTER
  were tested on the S2 Mini. The P4 DevKit was tested with serial keyboard
  input. Its GPIO buttons and those on the S3 and C3 still need hardware tests.
- **SPI display and MicroSD on the ESP32:** the P4's SDMMC slot-0 card mounts at
  `/sd` through `src/hardware/microsd_mpy.py`. The S2 still needs its SPI-mode path:
  `machine.SDCard(slot=2, sck=36, mosi=35, miso=37, cs=34)`, since it has no SDMMC
  host. SPI display wiring remains to be implemented.

## Carrier circuit

**I2C display header.**
- **Pin order.** OLED modules ship as both GND-VCC-SCL-SDA and VCC-GND-SCL-SDA, and
  powering one backwards can destroy it. So the carrier has two 4-pin footprints side
  by side, one for each order. The builder fits the socket in the one that matches
  their module. There are no jumpers to bridge, so there's no wrong setting to make.
- **Display power.** A 3-pin header with a jumper cap picks 3V3 or VBUS (5 V). A cap
  can only sit in one position, so it can't connect 3.3 V to 5 V. The board ships
  without a cap, so the builder chooses before the display gets power.
  - **3.3 V:** OLEDs, 3.3 V LCDs, and many 5 V 20×4 LCDs with the contrast turned
    well down.
  - **5 V:** HD44780 LCDs whose text is too faint at 3.3 V.
- **Level shifter, always fitted.** At 5 V the backpack's PCF8574 needs at least 3.5 V
  to read a logic high, more than the S2 drives, and its pull-ups would put 5 V on
  GPIO 8/9. A 2-channel BSS138 shifter sits between the S2 and the display. It works
  just as well at 3.3 V, so there's no bypass to set wrong.
- **I2C pull-ups:** 4.7 kΩ on each side of the shifter (to 3V3 and to display power),
  for the firmware's 400 kHz bus.
- PCF8574 LCD backpacks are usually GND VCC **SDA SCL**. They connect with jumper
  wires, so cross SDA and SCL.

Full schematic connection list: [`hardware/carrier/connections.md`](../hardware/carrier/connections.md).

**SPI display header (1×8)** in Waveshare's e-paper order: VCC GND DIN CLK CS DC RST
BUSY, at 3.3 V. Display CS has a 10 kΩ pull-up, so the display stays deselected while
the S2 boots and while the SD card is in use.

**MicroSD.**
- A TF-01A push-push socket on the shared SPI bus, at 3.3 V.
- 10 kΩ pull-ups on CS, MOSI, MISO and the unused DAT1/DAT2.
- 100 nF + 10 µF decoupling.
- An optional 1×6 header (GND VCC MISO MOSI SCK CS) for the plug-in SD module. Its
  VCC is 5 V: the common module has its own 3.3 V regulator. Fit the socket or the
  module, not both, because they share CS and MISO.

**EN (reset) filter.** A 10 kΩ pull-up to 3V3 and 1 µF to GND on the S2 Mini's EN
pin, against spurious resets reported on some S2 Mini clones. The S2 Mini's RST button
still works through it.

**Power.** The S2 Mini's 3V3 and VBUS pins feed the carrier, so the carrier has no
regulator.

## To check before ordering

- The K1-1506SN-01 and TF-01A footprints, on a 1:1 print against the real parts.
- Which way round the S2 Mini sits on J1/J2, on the same print.
