# Replaces MicroPython's _boot.py, which mounts the board's own flash storage. Files
# there (boot.py, or a module with the name of a frozen one) would run instead of this
# firmware's code, and a development build lets a computer put them there over USB.
