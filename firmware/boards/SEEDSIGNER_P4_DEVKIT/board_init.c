/*
 * Board startup for the Waveshare ESP32-P4-WIFI6-DEV-KIT.
 *
 * The microSD card's VDD rail is the P4's on-chip LDO4 (LDO_VO4). The stateless
 * loader powers it before its own mount, but a standalone MicroPython boot does
 * not, and MicroPython's machine.SDCard has no API to attach a power-control
 * handle. Without this rail the slot is dead: the card never answers CMD1
 * (sdmmc_init_ocr -> 0x107) and vfs.mount fails with EBUSY.
 *
 * Acquire LDO4 once at 3.3 V and hold the handle for the device's lifetime.
 * The IDF regulator counts references, so re-acquiring the same channel at the
 * same voltage (e.g. when the loader already powered it) is safe.
 */

#include "py/mpconfig.h"

#include "esp_err.h"
#include "esp_ldo_regulator.h"
#include "esp_log.h"

static const char *TAG = "board_p4";

void boardctrl_startup(void);

void seedsigner_p4_board_startup(void) {
    // NVS init + flash-size detection, the stock MicroPython startup.
    boardctrl_startup();

    static esp_ldo_channel_handle_t sd_ldo = NULL;
    if (sd_ldo != NULL) {
        return;
    }
    esp_ldo_channel_config_t cfg = {
        .chan_id = 4,       // LDO_VO4 -> SDMMC slot 0 IO
        .voltage_mv = 3300,
    };
    esp_err_t err = esp_ldo_acquire_channel(&cfg, &sd_ldo);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "microSD VDD powered via on-chip LDO4 @ 3.3V");
    } else {
        // Not fatal: a carrier that powers the card externally still works.
        ESP_LOGE(TAG, "microSD LDO4 power-on failed: %s", esp_err_to_name(err));
    }
}
