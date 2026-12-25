# Carrier board: bill of materials

Everything needed to build one S2 Mini carrier. The pin assignments and circuit are in
[`pin_map.md`](pin_map.md). Indian prices include 18% GST. All prices were checked in
November 2026 and will drift.

## Always fitted

| Part | Qty | India | International (LCSC) | ≈ ₹ / board |
|---|---|---|---|---|
| Female header, 2.54 mm, 2×8 (holds the S2 Mini) | 2 | Cut from a 2×40 female strip (Robocraze ₹16) | C30734 | 8 |
| Female header, 2.54 mm, 1×4 (I2C display, in whichever of the two footprints matches the module's pin order) | 1 | Cut from a 1×40 female strip (Robocraze ₹12) | C2718488 | 2 |
| Male header, 2.54 mm, 1×3, plus a jumper cap (display voltage) | 1 | Cut from a 1×40 male strip; any 2.54 mm jumper cap | any | 2 |
| Female header, 2.54 mm, 1×8 (SPI display) | 1 | from the same strip | C27438 | 2 |
| Tactile switch for the d-pad and KEY1–3, one of two (see below): 5.1 mm SMD, XKB TS-1187A-B-A-B (`hardware/carrier/`) | 8 | Fitted by JLCPCB (see below) | C318884 | 15 |
| or 6×6 mm SMD, XKB TS-1102S-B-A-B (`hardware/carrier-6x6/`) | 8 | Fitted by JLCPCB (see below) | C480269 | 32 |
| MicroSD socket, push-push, HRO TF-01A | 1 | Generic 9-pin push type (Quartz ₹9); check it against the TF-01A drawing | C91145 | 9 |
| BSS138 MOSFET, SOT-23 (I2C level shifter) | 2 | Robu or Evelta | any BSS138 | 10–20 |
| Resistor 10 kΩ 0805: MicroSD pull-ups (CS, MOSI, MISO, DAT1, DAT2), display CS pull-up, EN pull-up | 7 | Robu or Evelta | C17414 | 7 |
| Resistor 4.7 kΩ 0805: I2C pull-ups, both sides of the level shifter | 4 | Robu or Evelta | C17673 | 4 |
| Capacitor 100 nF 0805 (MicroSD and display decoupling) | 2 | Robu or Evelta | C49678 | 4 |
| Capacitor 10 µF 0805 (MicroSD decoupling) | 1 | Robu or Evelta | C15850 | 2 |
| Capacitor 1 µF 0805 (EN filter) | 1 | Robu or Evelta | any 1 µF X7R/X5R 0805 | 1 |
| **Total** | | | **≈ $1.50 with the TS-1187A, $1.70 with the TS-1102S** | **≈ ₹65–75 or ₹85–95** |

The two switches are alternatives under test. Each has its own board folder. The two
boards have the same circuit and differ only in the switch footprints and their layout.
A small run of each will show which switch works better under a printed button topper.

There are no solder jumpers to set. The display's pin order is chosen by which footprint
gets the socket, and its voltage by the jumper cap.

## The board

2-layer FR-4, 1.6 mm, HASL. Gerbers are in [`hardware/carrier/fab/`](../hardware/carrier/fab/) for
the TS-1187A board and [`hardware/carrier-6x6/fab/`](../hardware/carrier-6x6/fab/) for the TS-1102S board.
Any PCB maker works. For reference, bare boards in November 2026:

| Maker | 5 boards, delivered to India | Lead time |
|---|---|---|
| JLCPCB (UPS) | $13.54 + import duty | ~1 week |
| IndiPCB | ₹1,272 incl. GST | 5 working days |
| LionCircuits | ₹1,204 + GST | 5–6 working days |

**With the SMD parts already soldered:** JLCPCB quoted **$27.49 for 5 boards** (≈ $5.50 each)
in December 2026, before shipping and import duty. That quote covered the boards
(lead-free HASL), 19 SMD parts, and the assembly. One of those parts was a 5-way switch.
Eight SMD tactile switches have since replaced it (the d-pad and KEY1–3), so the board now
has 26 SMD parts and a new quote will differ slightly. The TS-1187A is a JLCPCB Basic
part, so the 5-way switch's extended-part fee drops out. The TS-1102S is an Extended part
like the 5-way switch, so the fees stay the same. Only the headers still need soldering by
hand.

Upload `carrier_gerbers.zip`, `carrier_bom.csv` and `carrier_cpl.csv` from the board's
`fab/` folder, and check the part rotations in the preview. In the CPL, Q1 and Q2 are set
to 0° by hand, because KiCad exports 180° and JLCPCB's preview then shows them backwards.
Redo that after any re-export.

Boards imported into India by courier pay about **31% duty and IGST** on the order value
including shipping. The courier asks for KYC (PAN or Aadhaar) before clearance.

## Modules you plug in

**Microcontroller: LOLIN S2 Mini or a clone with ESP32-S2FN4R2** (4 MB flash, 2 MB
PSRAM). India: Amazon.in ₹524–701. International: AliExpress, ~$2–4.

> **Check for PSRAM.** Since November 2026, LOLIN's own S2 Mini uses the ESP32-S2FH4,
> which has no PSRAM, and clones are sold both ways. Without PSRAM the firmware still
> runs, but signing slows from ~0.8 s to ~3 s for a 10-input transaction. Buy listings
> that name the S2FN4R2. On arrival, run `esptool chip-id` with the board in download
> mode (hold 0, tap RST) and look for "Embedded PSRAM 2MB".

**Display: 0.96″ SSD1306 128×64 I2C OLED, 4-pin.** India: ₹144–169 (Quartz,
Hubtronics, Robu). International: ~$1.50.

> **Check the pin order** printed on the module (GND-VCC or VCC-GND) and solder the
> socket into the matching footprint. Reversed power can destroy the module.

Also supported:
- 1.3″ SH1106 OLED (same socket).
- 20×4 or 16×2 HD44780 LCD with a PCF8574 I2C backpack. Use 5 V and the level shifter
  if the text is faint at 3.3 V.
- 1.54″ Waveshare e-paper on the SPI header.

**MicroSD card.** Any small card, FAT32.

## Where to buy

- **In India:** Robu stocks every always-fitted part. Quartz and Evelta are useful for
  the socket and passives.
- **International:** LCSC has every part above. Small LCSC orders into India pay the
  same courier duty as the boards, so it's only worth it combined with other parts.

## Cost of a device

| | ≈ ₹ |
|---|---|
| Carrier parts | 70 with the TS-1187A, 90 with the TS-1102S |
| Board (1 of 5, JLCPCB, with duty) | 340 |
| S2 Mini | 524 |
| 0.96″ OLED | 144 |
| **Total** | **≈ 1,080 (≈ $11.50) or 1,100 (≈ $11.70)** |

For comparison, a standard SeedSigner (Pi Zero, camera, LCD HAT) costs about $50.
