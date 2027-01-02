# The development firmware. Frozen into it: MicroPython's defaults, and manifest_app.py:
# Keith's two shims that extend hashlib/hmac with the native SHA-512 primitives, embit,
# and -- when staged -- the SeedSigner app. Mirrors the P4 boards' manifest in
# seedsigner-micropython-builder.
#
# Frozen rather than copied to the filesystem so the bytecode lives in flash and
# costs no RAM: the configuration a signing firmware ships, and the one memory
# measurements need to reflect.
include("$(PORT_DIR)/boards/manifest.py")
include("manifest_app.py")

# Starts the app at power-on.
module("main.py", base_path=".")
