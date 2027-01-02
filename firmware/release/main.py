# After an error the board restarts, which also clears the seeds in memory. Without this
# MicroPython would wait at its prompt for input that can't come.
import machine

try:
    import mpy_launcher
    mpy_launcher.main()
finally:
    machine.reset()
