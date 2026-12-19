"""
SerialInput: keyboard input over the UART console.

The headless P4 devkit has no keypad, but its UART is always attached. This
reads single keypresses from ``sys.stdin`` without blocking, so the same UART
that carries the rendered screen can drive it:

    w / a / s / d   up / left / down / right
    Enter / Space   select
    q               back (KEY1)

Arrow-key escape sequences (ESC [ A ...) are understood too; a bare ESC does
nothing because a lone ESC is indistinguishable from the start of a sequence.
Pure MicroPython: ``select.poll`` on stdin, no termios, no fileno, no tty.
"""


_CHAR_EVENTS = {
    "w": "UP", "W": "UP", "k": "UP",
    "s": "DOWN", "S": "DOWN", "j": "DOWN",
    "a": "LEFT", "A": "LEFT", "h": "LEFT",
    "d": "RIGHT", "D": "RIGHT", "l": "RIGHT",
    "\r": "ENTER", "\n": "ENTER", " ": "ENTER",
    "q": "KEY1", "Q": "KEY1", "b": "KEY1", "B": "KEY1",
}

_ARROW_EVENTS = {
    "A": "UP",
    "B": "DOWN",
    "C": "RIGHT",
    "D": "LEFT",
}


class SerialInput:
    """Non-blocking key reader for a text stream (stdin by default)."""

    def __init__(self, stream=None):
        import sys

        self.stream = stream if stream is not None else sys.stdin
        self._poll = None
        self._select = None
        self._escape = 0
        self._last_cr = False
        try:
            try:
                import uselect as select
            except ImportError:
                import select
            self._select = select
            self._poll = select.poll()
            self._poll.register(self.stream, select.POLLIN)
        except Exception:
            # Fall back to select.select; if neither works, reads stay no-ops.
            self._poll = None
            try:
                import select
                self._select = select
            except ImportError:
                self._select = None

    def _readable(self):
        try:
            if self._poll is not None:
                return bool(self._poll.poll(0))
            if self._select is not None:
                return bool(self._select.select([self.stream], [], [], 0)[0])
        except Exception:
            return False
        return False

    def _read_char(self):
        if not self._readable():
            return None
        try:
            ch = self.stream.read(1)
        except Exception:
            return None
        if not ch:
            return None
        if isinstance(ch, bytes):
            ch = ch.decode()
        return ch

    def read(self):
        """Return the next mapped event, or None when nothing is waiting."""
        ch = self._read_char()
        if ch is None:
            return None

        # ESC [ A / ESC O A ...: consume the sequence across calls.
        if self._escape == 1:
            self._escape = 2 if ch in ("[", "O") else 0
            return None
        if self._escape == 2:
            self._escape = 0
            return _ARROW_EVENTS.get(ch)

        if ch == "\x1b":
            self._escape = 1
            return None

        # A terminal's Enter is CR LF; the LF must not select twice.
        if ch == "\n" and self._last_cr:
            self._last_cr = False
            return None
        self._last_cr = ch == "\r"
        return _CHAR_EVENTS.get(ch)
