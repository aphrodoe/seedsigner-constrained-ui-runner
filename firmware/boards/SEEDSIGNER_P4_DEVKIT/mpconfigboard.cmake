# Constrained SeedSigner on a Waveshare ESP32-P4-WIFI6-DEV-KIT: 16 MB flash,
# 32 MB PSRAM, CH343 USB-UART bridge on UART0, native USB FS + HS. The P4 has no
# radio of its own (a companion C5/C6 would be a separate chip and is unused).
#
# Same shape as the S3 board: stock MicroPython sources, this out-of-tree board
# dir, the crypto user modules from firmware/crypto.cmake, and the frozen
# manifest. The 16MiB partition table leaves 12 MB for the frozen app and the
# rest of flash for MicroPython's VFS.
set(IDF_TARGET esp32p4)

# Board startup hook: powers the microSD rail (P4 on-chip LDO4) before
# MicroPython starts. See board_init.c.
set(MICROPY_SOURCE_BOARD
    ${MICROPY_BOARD_DIR}/board_init.c
)

# ESP-IDF resolves a custom partition CSV against the project dir (ports/esp32),
# where this out-of-tree board's CSV doesn't live, but passes absolute paths
# through. Generate the one line that needs one, so nothing absolute is committed.
set(_ss_partitions ${CMAKE_BINARY_DIR}/sdkconfig.partitions)
file(WRITE ${_ss_partitions}
    "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME=\"${MICROPY_BOARD_DIR}/partitions-16MiB.csv\"\n")

set(SDKCONFIG_DEFAULTS
    boards/sdkconfig.base
    boards/sdkconfig.p4
    ${MICROPY_BOARD_DIR}/sdkconfig.board
    ${_ss_partitions}
)
