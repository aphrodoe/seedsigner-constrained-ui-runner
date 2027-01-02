#!/usr/bin/env bash
# Build the constrained SeedSigner firmware, in Keith's ESP-IDF image or, with an
# ESP-IDF v5.5 already activated in this shell (IDF_PATH set), directly.
#
#   firmware/build.sh [BOARD] [VARIANT]   -> firmware/build/<BOARD>[-<VARIANT>]/
#   firmware/build.sh SEEDSIGNER_S2_MINI RELEASE config.json
#
# The release firmware has no USB console, so its config.json (the same file as on a
# development board) is built in.
#
# Stock MicroPython (the pinned checkout inside seedsigner-micropython-builder,
# left unpatched) + this repo's out-of-tree board + crypto-only user modules.
# The workspace is mounted at the same absolute path inside the container, so
# every path below means the same thing on both sides.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$HERE/../.." && pwd)"
BUILDER="$WORKSPACE/seedsigner-micropython-builder"
MP="$BUILDER/deps/micropython/upstream"
BOARD="${1:-SEEDSIGNER_S3_DEVKIT}"
VARIANT="${2:-}"
OUT="$HERE/build/$BOARD${VARIANT:+-$VARIANT}"
IMAGE="${IMAGE:-ghcr.io/kdmukai-bot/seedsigner-micropython-builder-base:idf-v5.5.5}"

# ESP-IDF's component manager rewrites MicroPython's tracked
# ports/esp32/lockfiles/dependencies.lock.esp32s3 on every build (Keith's image
# ships IDF 5.5.5; MicroPython 1.27's lockfile was recorded against an earlier
# 5.5). That dirties the shared checkout, and seedsigner-micropython-builder
# refuses to build on a dirty MicroPython tree. Put it back on the way out, the
# same restore-on-exit pattern Keith's own scripts use.
# ponytail: firmware built here reports "v1.27.0-dirty" for the same reason. A
# MicroPython checkout of our own, with our own lockfile, fixes both properly.
trap 'git -C "$MP" checkout -- ports/esp32/lockfiles/ 2>/dev/null || true' EXIT

mkdir -p "$OUT"
MANIFEST="$HERE/manifest.py"
if [ "$VARIANT" = RELEASE ]; then
    python3 "$HERE/release/freeze_config.py" "${3:?a release build needs a config.json}" "$OUT/seedsigner_release.py"
    MANIFEST="$OUT/manifest.py"
    # ponytail: the S2's nm; take the chip from the board when another gets a RELEASE variant.
    CHECK="python3 '$HERE/release/check.py' xtensa-esp32s2-elf-nm '$OUT'"
    printf 'include("%s")\nmodule("seedsigner_release.py", base_path="%s")\n' "$HERE/manifest_release.py" "$OUT" > "$MANIFEST"
fi
BUILD="
    set -e
    make -C '$MP/mpy-cross' USER_C_MODULES= -j\$(nproc)
    cd '$MP/ports/esp32'
    idf.py -B '$OUT' \
        -D MICROPY_BOARD='$BOARD' \
        -D MICROPY_BOARD_DIR='$HERE/boards/$BOARD' \
        ${VARIANT:+-D MICROPY_BOARD_VARIANT='$VARIANT'} \
        -D USER_C_MODULES='$HERE/crypto.cmake' \
        -D MICROPY_FROZEN_MANIFEST='$MANIFEST' \
        -D EXTRA_COMPONENT_DIRS='$BUILDER/deps/esp-secp256k1;$BUILDER/deps/esp-hashlib-ext' \
        build
    ${CHECK:-}
"
if [ -n "${IDF_PATH:-}" ]; then
    bash -c "$BUILD"
else
    mkdir -p "$HOME/.cache"
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        -e HOME=/tmp/home \
        --tmpfs "/tmp/home:uid=$(id -u),gid=$(id -g)" \
        -v "$HOME/.cache:/tmp/home/.cache" \
        -v "$WORKSPACE:$WORKSPACE" \
        "$IMAGE" bash -lc "
            export IDF_PATH=/opt/toolchains/esp-idf
            source \$IDF_PATH/export.sh >/dev/null
            $BUILD"
fi

echo "built: $OUT"
ls -la "$OUT"/micropython.bin "$OUT"/flash_args
