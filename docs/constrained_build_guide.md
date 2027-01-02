# Constrained UI Build Guide

This guide covers how to run the constrained text UI for SeedSigner on physical hardware. The architecture supports two distinct platforms: the **Raspberry Pi Zero** (running Linux/CPython) and the **ESP32** (running MicroPython 1.27).

---

## 1. Raspberry Pi Zero (Recommended)

The Pi Zero is the standard SeedSigner target. We run the text UI engine directly in CPython using standard Linux I2C/SPI interfaces.

### 1.1 Requirements
- Raspberry Pi Zero (v1.3 or W)
- MicroSD card (4 GB or more) with Raspberry Pi OS Lite, 32-bit (Trixie), or the prebuilt image (see 1.3)
- SSH Access enabled
- Connected Display (16x2 LCD, SSD1306 OLED, or Waveshare E-Paper)
- Passive Buzzer (optional, for audio feedback)
- 6x Tactile Push Buttons (for directional navigation)
- MicroSD card reader module (for PSBT workflows)

### 1.2 Wiring Schematic & Pinout

Wire your components to the Pi Zero exactly as shown in the diagrams below.

<details open>
<summary><b>1. OLED (SSD1306) Wiring</b></summary>
<br>

![Pi Zero OLED Schematic](pi_zero_oled.png)

</details>

<details>
<summary><b>2. Character LCD Wiring</b></summary>
<br>

![Pi Zero LCD Schematic](pi_zero_lcd.png)

</details>

<details>
<summary><b>3. Waveshare E-Paper Wiring</b></summary>
<br>

![Pi Zero E-Paper Schematic](pi_zero_epaper.png)

</details>

### Complete Pin Mapping Summary

| Component | Physical Pin (1-40) | GPIO (BCM) | Notes |
| :--- | :--- | :--- | :--- |
| **SPI MicroSD** | VCC: `17`, GND: `25`, MOSI: `19`, MISO: `21`, SCK: `23`, CS: `24` | CS: `8` (CE0) | **CS** must be CE0 for `mmc-spi` compatibility. |
| **I2C Displays (OLED/LCD)** | VCC: `1` or `2`, GND: `6`, SDA: `3`, SCL: `5` | SDA: `2`, SCL: `3` | Use Pin 1 (3.3V) for OLED, Pin 2 (5V) for LCD. |
| **SPI E-Paper** | VCC: `1`, GND: `6`, MOSI: `19`, SCK: `23`, CS: `26`, DC: `18`, RST: `22`, BUSY: `16` | CS: `7` (CE1) | Shares `MOSI`/`SCK` with MicroSD. **CS** must be CE1! |
| **Push Buttons** | UP: `31`, DOWN: `35`, L: `29`, R: `37`, ENT: `33`, BACK: `40`, GND: `9` | UP: `6`, DN: `19`, L: `5`, R: `26`, ENT: `13`, BCK: `21` | All buttons share the same GND rail. |

### 1.3 Software Setup

**Quickest:** flash the prebuilt Pi Zero image, which does all of 1.3 and 1.4 for
you and starts SeedSigner at boot. See [`pi-image/`](../pi-image/README.md).

To set it up by hand on Raspberry Pi OS Lite:

0. Install the system libraries Pillow's prebuilt wheel links against (it fails
   to import without them):
   ```bash
   sudo apt install git libavif16 libfreetype6 liblcms2-2 libopenjp2-7 libwebpdemux2 libwebpmux3
   ```
1. Clone this repository onto your Pi using a shallow recursive clone. This pulls the upstream SeedSigner repository (the `integration/lvgl-mpy` branch of the [LVGL/MicroPython port](https://github.com/kdmukAI-bot/seedsigner/tree/integration/lvgl-mpy)) as a submodule:
   ```bash
   git clone --recursive --shallow-submodules --depth 1 https://github.com/aphrodoe/seedsigner-constrained-ui-runner.git
   cd seedsigner-constrained-ui-runner
   ```
   *(If you already cloned it without the flag, just run `./setup.sh` anyway, it will pull the submodule for you!)*

2. Run the automated setup script to build the virtual environment and install all dependencies:
   ```bash
   ./setup.sh
   ```
3. Enable I2C and SPI via `sudo raspi-config` (Interfacing Options).

### 1.4 Hardware Configuration & Sudoers

To enable stable SPI communication for the MicroSD card (without kernel timeout errors) and to allow the Python script to hot-swap cards without a root password, you must configure the Pi OS kernel and permissions.

1. **Kernel Overlay (`/boot/firmware/config.txt`)**
   The card reader uses the `spi-sd` overlay in
   [`pi-image/files/spi-sd.dts`](../pi-image/files/spi-sd.dts): the MMC-over-SPI
   driver on CE0 at 5 MHz, leaving CE1 free for the e-paper. Compile it from
   the repo root:
   ```bash
   sudo dtc -@ -I dts -O dtb -o /boot/firmware/overlays/spi-sd.dtbo pi-image/files/spi-sd.dts
   ```
   Then append these lines:
   ```text
   dtparam=spi=on
   dtoverlay=spi-sd
   ```
   *(Reboot required after changes.)* The card then appears as `/dev/mmcblk2p1`,
   which the sudoers rules below expect.

2. **Sudoers I/O Permissions**
   Create `/etc/sudoers.d/010_seedsigner-sd` with the following content to allow seamless mounting and kernel binding. sudo matches the whole command, so the mount options must be exactly these: read-only for loading a PSBT, read-write (after the `fsck.fat` repair) only for saving one:
   ```bash
   pi ALL=(root) NOPASSWD: /usr/bin/mount -t vfat -o ro\,uid=1000\,gid=1000 /dev/mmcblk2p1 /mnt/sd
   pi ALL=(root) NOPASSWD: /usr/bin/mount -t vfat -o rw\,uid=1000\,gid=1000 /dev/mmcblk2p1 /mnt/sd
   pi ALL=(root) NOPASSWD: /usr/sbin/fsck.fat -a -w /dev/mmcblk2p1
   pi ALL=(root) NOPASSWD: /usr/bin/umount /mnt/sd
   pi ALL=(root) NOPASSWD: /usr/bin/tee /mnt/sd/*
   pi ALL=(root) NOPASSWD: /usr/bin/mkdir -p /mnt/sd
   pi ALL=(root) NOPASSWD: /usr/bin/mv /mnt/sd/* /mnt/sd/*
   pi ALL=(root) NOPASSWD: /usr/bin/tee /sys/bus/spi/drivers/mmc_spi/unbind
   pi ALL=(root) NOPASSWD: /usr/bin/tee /sys/bus/spi/drivers/mmc_spi/bind
   ```

### 1.5 Hardware Testing
You can interact with the engine immediately using the hardware tester tool. This script dynamically pulls the exact dimensions of your display (e.g., 20x4 or 128x32) and starts a navigable UI session.

```bash
# Test on 128x32 OLED (SSD1306)
./tools/interactive_hardware_test.py --display oled

# Test on 16x2 Character LCD
./tools/interactive_hardware_test.py --display lcd16x2
```
### 1.6 Running the Full SeedSigner codebase
The repository comes with a bootstrap script (`run_seedsigner.py`) that securely imports the upstream SeedSigner code and automatically applies the Constrained UI monkey-patches at runtime, against the same [screen contract](https://github.com/kdmukAI-bot/seedsigner/blob/integration/lvgl-mpy/docs/architecture/view-to-screen-json-contract.md) the LVGL backend uses.

```bash
# Ensure your virtual environment is active
source venv/bin/activate

# Run the OS
python3 run_seedsigner.py
```

This replaces the standard LVGL graphical display with the constrained hardware outputs, providing a 1-to-1 functional mapping of the entire UI flow.

## 2. ESP32

The same app and screens on MicroPython 1.27. Stock MicroPython can't run it: it has no secp256k1, SHA-512 or HMAC. `firmware/build.sh` builds a MicroPython with those added and with SeedSigner and this repo inside, so a flashed board starts SeedSigner by itself.

| Board | `BOARD` | What works |
|---|---|---|
| ESP32-S2 Mini (S2FN4R2, 2 MB PSRAM) | `SEEDSIGNER_S2_MINI` | Everything: seeds, loading a PSBT from the MicroSD card, signing, saving it back |
| ESP32-S3 devkit (N16R8) | `SEEDSIGNER_S3_DEVKIT` | Screens and signing, no MicroSD yet |
| ESP32-C3 SuperMini | `SEEDSIGNER_C3_SUPERMINI` | Screens and signing, no MicroSD yet |

The steps below are for the S2 Mini. The other two differ in the board name, the chip name and the pins.

### 2.1 Requirements
- The board. For the S2 Mini, check that the listing says **S2FN4R2**: some have no PSRAM.
- An I2C display: 128×32 or 128×64 SSD1306 OLED, or a 16×2 or 20×4 LCD with an I2C backpack.
- Six push buttons, a SPI MicroSD module, and a small FAT32 card.
- A Linux computer with `git`, `make`, `gcc` and Python 3.

### 2.2 Wiring
Wire it with USB unplugged. The numbers are the GPIO labels printed on the board. [`pin_map.md`](pin_map.md) has the header positions and the S3 and C3 pins.

| Part | Pin | S2 Mini |
|---|---|---|
| **Display** | SDA / SCL (or SCK) | 8 / 9 |
| | VCC / GND | 3V3 / GND |
| **Buttons** (other leg to GND) | UP / DOWN / LEFT / RIGHT | 4 / 5 / 6 / 7 |
| | ENTER | 10 |
| | KEY1 (back) | 1 |
| **MicroSD module** | SCK / MOSI / MISO / CS | 36 / 35 / 37 / 34 |
| | VCC / GND | See below / GND |

- **Display order:** OLED modules come with VCC and GND in either order. Follow the labels, since reversed power can destroy the module.
- **MicroSD power:** a module with its own regulator (often marked `1117`) takes **VBUS**, 5 V. One without takes **3V3**.
- **Buttons:** on a four-legged button, use two legs that are diagonally opposite. No resistors are needed.

### 2.3 Getting the sources
The build uses Keith Mukai's [`seedsigner-micropython-builder`](https://gitlab.com/kdmukAI-bot/seedsigner-micropython-builder), which has to sit next to this repo:

```bash
mkdir seedsigner && cd seedsigner
git clone https://github.com/aphrodoe/seedsigner-constrained-ui-runner
git clone https://gitlab.com/kdmukAI-bot/seedsigner-micropython-builder

cd seedsigner-micropython-builder
git checkout a9f865c    # the version this was tested with
git submodule update --init deps/micropython/upstream deps/seedsigner deps/embit
git submodule update --init --recursive deps/esp-secp256k1
git -C deps/micropython/upstream submodule update --init lib/micropython-lib lib/berkeley-db-1.xx

# Put the SeedSigner app where the build picks it up
SS_APP_DIR=$PWD/deps/seedsigner SS_EMBIT_DIR=$PWD/deps/embit \
    python3 tools/stage_frozen_app.py --board SEEDSIGNER_S2_MINI
cd ..
```

### 2.4 Building
Install ESP-IDF once (about 5 GB on disk):

```bash
git clone --depth 1 -b v5.5.5 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git
esp-idf/install.sh esp32s2    # or esp32s3, esp32c3
```

Then, in each new terminal:

```bash
source esp-idf/export.sh
seedsigner-constrained-ui-runner/firmware/build.sh SEEDSIGNER_S2_MINI
```

The firmware ends up in `firmware/build/SEEDSIGNER_S2_MINI/`.

### 2.5 Flashing
Put the S2 Mini in download mode: hold **0**, tap **RST**, let go of **0**. It has to be done for every flash. Then:

```bash
pip install esptool mpremote    # in a virtual environment, or after sourcing export.sh
cd seedsigner-constrained-ui-runner/firmware/build/SEEDSIGNER_S2_MINI
python3 -m esptool --chip esp32s2 --port /dev/ttyACM0 --before no_reset --after no_reset \
    write_flash @flash_args
```

Tap **RST** once when it's done.

### 2.6 Choosing the display
Without any settings, the firmware looks for a 20×4 LCD at `0x27`. For another display, put a `config.json` on the board:

```bash
echo '{"display": {"type": "oled_128x32"}}' > config.json
mpremote fs cp config.json :config.json
```

Tap **RST** again, and SeedSigner starts. [Section 3](#3-configuration-configjson) lists the display types.

### Release firmware
The firmware above is for development: a computer on the USB port can talk to it. For real use, build the release version for the S2 Mini. It has no USB or serial console, so the display is chosen when it's built, with the same `config.json`:

```bash
echo '{"display": {"type": "oled_128x32"}}' > config.json
seedsigner-constrained-ui-runner/firmware/build.sh SEEDSIGNER_S2_MINI RELEASE config.json
```

It ends up in `firmware/build/SEEDSIGNER_S2_MINI-RELEASE/`. Flash it as in 2.5. To change the display, or to go back to the development firmware, flash again.

- The board doesn't show up on a computer any more. That's intended.
- A `boot.py` or `config.json` on the board is ignored, so set everything up with the development firmware first.

[What it protects, and what it doesn't](sd_card_security.md#development-builds-and-usb).

### 2.7 Trying it out
Copy [`research/silicon/psbt_1in.psbt`](../research/silicon/psbt_1in.psbt) onto the card. It belongs to a public test seed, so **never use that seed for real funds**.

1. **Seeds**, enter a 12-word seed: `abandon` 11 times, then `about`. The fingerprint is `73c5da0a`.
2. Back on the main menu, **Scan**: it lists the files on the card. Pick `psbt_1in.psbt`.
3. Go through the review and approve.
4. "Signed PSBT saved to SD Card!" means `signed_tx.psbt` is on the card.

### 2.8 If something's wrong
To see the log, run `mpremote repl`, press **Ctrl-C** to stop the app and **Ctrl-D** to start it again. **Ctrl-X** leaves.

- **Blank screen:** check the display type in `config.json`, then the wiring. This lists what's on the I2C bus: `mpremote exec "import machine; print([hex(a) for a in machine.I2C(0, scl=machine.Pin(9), sda=machine.Pin(8)).scan()])"`
- **LCD lit but no text:** turn the contrast screw on its backpack.
- **"No SD Card":** the card has to be FAT32, and the module's VCC on the right pin.

---

## 3. Configuration (`config.json`)

The display is chosen in `config.json`: in the root of the runner directory on the Pi, in the root of the board's filesystem on the ESP32. When running the main SeedSigner OS flow, this file must accurately reflect your hardware setup.

```json
{
  "display": {
    "type": "oled_128x32"
  }
}
```

### 3.1 Display Settings
* **`type`**: The specific hardware display being used. Supported types include:
  * `"oled_128x32"` - SSD1306 128x32 pixel OLED (I2C)
  * `"oled_128x64"` - SSD1306 128x64 pixel OLED (I2C)
  * `"lcd_16x2"` - Standard 16x2 character LCD with I2C backpack
  * `"lcd_20x4"` - Standard 20x4 character LCD with I2C backpack
  * `"epaper_200x200"` - Waveshare 1.54" E-Paper display (SPI, Pi only)
* **`i2c_address`** (ESP32 only): The I2C address of your display, if it isn't the usual one: `"0x3C"` for OLEDs, `"0x27"` for LCD backpacks. The Pi always uses those two, on I2C bus 1.

Buttons need no setting: their pins are fixed for the Pi and for each ESP32 chip. On the Pi, the keyboard also works when SeedSigner is started from a terminal.
