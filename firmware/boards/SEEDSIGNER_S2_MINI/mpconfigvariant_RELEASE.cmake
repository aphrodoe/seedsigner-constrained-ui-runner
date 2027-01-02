# The firmware for real use: no console over USB or serial, and nothing printed when it
# crashes. See docs/constrained_build_guide.md, "Release firmware".
list(APPEND SDKCONFIG_DEFAULTS ${MICROPY_BOARD_DIR}/../../release/sdkconfig.release)
list(APPEND MICROPY_DEF_BOARD SEEDSIGNER_RELEASE=1)
