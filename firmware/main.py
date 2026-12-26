# Frozen, so MicroPython runs it at power-on: a flashed board starts SeedSigner with no
# files copied to it. Ctrl-C over USB stops the app and gives the REPL.
import mpy_launcher

mpy_launcher.main()
