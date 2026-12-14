#ifndef MICROPY_HW_BOARD_NAME
// Can be set by a variant (see mpconfigvariant_*.cmake).
#define MICROPY_HW_BOARD_NAME               "SeedSigner constrained, ESP32-P4 devkit"
#endif
#define MICROPY_HW_MCU_NAME                 "ESP32P4"

// board_init.c: stock startup plus powering the microSD VDD rail (LDO4).
void seedsigner_p4_board_startup(void);
#define MICROPY_BOARD_STARTUP               seedsigner_p4_board_startup

// The devkit's CH343P bridge sits on UART0; keep the REPL there.
#define MICROPY_HW_ENABLE_UART_REPL         (1)

// Same I2C pins as the S3/S2/C3 boards, so the bridge's display setup needs no
// per-chip branch. (GPIO 8/9 are free on the devkit headers; the devkit's own
// carrier pinout for an OLED/LCD is documented in docs/pin_map.md.)
#define MICROPY_HW_I2C0_SCL                 (9)
#define MICROPY_HW_I2C0_SDA                 (8)

// machine.SDCard on SDMMC slot 0 (IOMUX): CLK 43, CMD 44, D0-D3 39-42, matching
// the loader's pins. The card's VDD is the on-chip LDO channel 4; board_init.c
// acquires it at 3.3 V before MicroPython starts.
#define MICROPY_HW_ENABLE_SDCARD            (1)

// No radios at the MicroPython level. The P4 has no Wi-Fi/Bluetooth hardware;
// boards that pair it with an external C5/C6 companion are not supported here.
#define MICROPY_PY_NETWORK                  (0)
#define MICROPY_PY_NETWORK_WLAN             (0)
#define MICROPY_PY_NETWORK_LAN              (0)
#define MICROPY_PY_NETWORK_PPP_LWIP         (0)
#define MICROPY_PY_SOCKET                   (0)
#define MICROPY_PY_BLUETOOTH                (0)
#define MICROPY_BLUETOOTH_NIMBLE            (0)
#define MICROPY_PY_ESPNOW                   (0)
