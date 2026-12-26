# Pin map

Which GPIO does what on each ESP32 board. The S2 Mini map is the carrier board's:
the schematic is drawn from it. The button maps are in the bridge
(`_BUTTON_PINS` in `src/constrained_text_screens.py`), which picks one by the chip it
runs on. Buttons are active-low with internal pull-ups: one side to the GPIO, the
other to GND.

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
| ENTER (d-pad centre) | 10 | | SPI MISO | 37 |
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

**Buttons.** UP/DOWN/LEFT/RIGHT/ENTER are a d-pad of five SMD tactiles: ENTER in the
centre and the four directions around it, 10 mm apart. Two switches are under test, one
per board: the 5.1 mm XKB TS-1187A (a JLCPCB Basic part) in `hardware/carrier/` and the
6×6 mm XKB TS-1102S (an Extended part) in `hardware/carrier-6x6/`. The GPIOs are the same
on both. SeedSigner's LCD HAT uses a 5-way joystick instead. Under an enclosure's button
topper, the joystick often registers a direction along with a centre press, and separate
buttons avoid that. KEY1–3 use the same switch as the d-pad on each board. Each switch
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

## Status

- **Buttons:** done in the bridge for all three chips. Checked on an S2 Mini
  (KEY1 and ENTER); not yet on the S3 or C3.
- **MicroSD on the S2 Mini:** done (`src/hardware/microsd_mpy.py`), over SPI with
  `machine.SDCard(slot=2, sck=36, mosi=35, miso=37, cs=34)`. The S2 has no SDMMC host,
  so SPI is the only option. Checked with a plug-in SD module on these pins, not yet
  with the carrier's socket. The S3 and C3 have no card pins assigned.
- **SPI display on the ESP32:** pins assigned, no code yet.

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

**EN (reset) filter.** A 10 kΩ pull-up to 3V3 and 1 µF to GND on the S2 Mini's EN
pin, against spurious resets reported on some S2 Mini clones. The S2 Mini's RST button
still works through it.

**Power.** The S2 Mini's 3V3 and VBUS pins feed the carrier, so the carrier has no
regulator.

## To check before ordering

- The TF-01A footprint, and the TS-1102S footprint for the 6×6 board, on a 1:1 print
  against the real parts.
- Which way round the S2 Mini sits on J1/J2, on the same print.
