"""
Bridging module that satisfies the seedsigner_lvgl_screens API contract
as defined in view-to-screen-json-contract.md.

This allows the unmodified SeedSigner Views to run our text renderer.
"""
import time
import sys

from src.screen_state import ScreenState, ScreenType
from src.renderers.text_renderer import TextRenderer
from src.display_manager import DisplayManager

try:
    import machine
    IS_MICROPYTHON = True
except ImportError:
    IS_MICROPYTHON = False

if IS_MICROPYTHON:
    # sd_* are part of the API: the app calls them on this module.
    from src.hardware.microsd_mpy import MicroSDManager, sd_ensure, sd_live, sd_poll
else:
    from src.hardware.microsd import MicroSDManager

# Global state
_current_state = None
_renderer = None
_hardware_input = None
_result_queue = []
_initialized = False
_last_tick = 0
# The S2 Mini loads a 100 KB PSBT in 1.5 s and runs out of memory somewhere above that,
# after freezing for ten. A 10-input transaction is about 1.5 KB.
_MAX_FILE_BYTES = 100_000
_TICK_MS = 300    # one animation step, as in src/main.py: a scrolling line moves one character

# Sentinel values for BACK and POWER from the contract
RET_CODE__BACK_BUTTON = 1000
RET_CODE__POWER_BUTTON = 1001

# Buttons per chip, active-low with internal pull-ups. A list of pairs, not a dict:
# the first pressed pin wins, so the order must be fixed. The S2 map is the carrier
# board's (docs/pin_map.md). The C3 SuperMini has no GPIO 15, so ENTER is on 10.
_BUTTON_PINS = {
    "S3": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 15), ("KEY1", 16)],
    "S2": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 10),
           ("KEY1", 1), ("KEY2", 2), ("KEY3", 3)],
    "C3": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 10), ("KEY1", 1)],
}


def _chip(uname_machine):
    """The chip from os.uname().machine, "<board name> with <MCU name>". Keyed on the
    MCU, not the board name: the PSRAM-off S3 build is called "C3-proxy"."""
    mcu = uname_machine.rsplit(" with ", 1)[-1].replace("-", "").upper()
    for chip in ("S2", "C3"):
        if mcu.startswith("ESP32" + chip):
            return chip
    return "S3"


class ThreeButtons:
    """Turns up, down and OK into key events, from which button is down and the time.
    OK counts when it's released; held, it is KEY1 (back) instead. Up and down count when
    pressed, and repeat while held."""
    HOLD_MS = 700
    REPEAT_AFTER_MS = 500
    REPEAT_MS = 120
    BOUNCE_MS = 30

    def __init__(self):
        self.down = None
        self.since = 0
        self.changed = None
        self.next_repeat = 0
        self.held = False

    def update(self, down, now, diff):
        """`down` is "UP", "DOWN", "ENTER" or None; `diff(a, b)` is a - b in ms."""
        if down != self.down:
            if self.changed is not None and diff(now, self.changed) < self.BOUNCE_MS:
                return None
            released, held = self.down, self.held
            self.down, self.since, self.changed, self.held = down, now, now, False
            self.next_repeat = self.REPEAT_AFTER_MS
            if down in ("UP", "DOWN"):
                return down
            return "ENTER" if released == "ENTER" and down is None and not held else None
        elapsed = diff(now, self.since)
        if down == "ENTER" and not self.held and elapsed >= self.HOLD_MS:
            self.held = True
            return "KEY1"
        if down in ("UP", "DOWN") and elapsed >= self.next_repeat:
            self.next_repeat = elapsed + self.REPEAT_MS
            return down
        return None


def _three_buttons():
    """True if config.json has "input": {"buttons": 3}."""
    import json
    try:
        with open("config.json") as f:
            return json.load(f).get("input", {}).get("buttons") == 3
    except (OSError, ValueError):
        return False


class HardwareInput:
    def __init__(self, three_buttons=False):
        self.three = ThreeButtons() if three_buttons else None
        self.last_pressed = None
        self.last_press_time = 0
        
        if IS_MICROPYTHON:
            import os
            self.pins = [(key, machine.Pin(n, machine.Pin.IN, machine.Pin.PULL_UP))
                         for key, n in _BUTTON_PINS[_chip(os.uname().machine)]]
            self.GPIO = None
        else:
            try:
                from gpiozero import Button
                # Standard SeedSigner / Waveshare HAT GPIO pins
                self.buttons = {
                    "UP": Button(6, pull_up=True, bounce_time=0.05),
                    "DOWN": Button(19, pull_up=True, bounce_time=0.05),
                    "LEFT": Button(5, pull_up=True, bounce_time=0.05),
                    "RIGHT": Button(26, pull_up=True, bounce_time=0.05),
                    "ENTER": Button(13, pull_up=True, bounce_time=0.05),
                    "KEY1": Button(21, pull_up=True, bounce_time=0.05)
                }
                self.event_queue = []
                
                # Bind hardware interrupts
                def make_callback(key):
                    return lambda: self.event_queue.append(key)
                    
                for key, btn in self.buttons.items():
                    btn.when_pressed = make_callback(key)
                    
            except Exception as e:
                print(f"WARNING: gpiozero failed to init: {e}. Running without physical buttons.")
                self.buttons = None

    def _read_three(self):
        if IS_MICROPYTHON:
            pressed = [key for key, pin in self.pins if pin.value() == 0]
            now, diff = time.ticks_ms(), time.ticks_diff
        else:
            self.event_queue = []  # the callbacks see presses, not holds
            pressed = [key for key, btn in self.buttons.items() if btn.is_pressed]
            now, diff = int(time.time() * 1000), lambda a, b: a - b
        down = next((key for key in pressed if key in ("UP", "DOWN", "ENTER")), None)
        event = self.three.update(down, now, diff)
        if event and IS_MICROPYTHON:
            self.last_press_time = now
        return event

    def read(self):
        if self.three and (IS_MICROPYTHON or getattr(self, "buttons", None) is not None):
            return self._read_three()
        if IS_MICROPYTHON:
            event = None
            for key, pin in self.pins:
                if pin.value() == 0:
                    event = key
                    break
            
            # Manual debounce for MicroPython polling
            now = time.ticks_ms()
            diff = time.ticks_diff(now, self.last_press_time)
            
            if event:
                if event != self.last_pressed or diff > 300:
                    self.last_pressed = event
                    self.last_press_time = now
                    return event
            else:
                self.last_pressed = None
                
            return None
        elif getattr(self, 'buttons', None) is not None:
            # CPython hardware interrupts
            if self.event_queue:
                return self.event_queue.pop(0)
            return None
        
        return None

def _mpy_display():
    """The device's display, from the "display" block of config.json on its
    filesystem -- the same format and type names as the Pi's. Without one, a 20x4
    LCD at 0x27. I2C0 on SCL 9 / SDA 8."""
    import json
    try:
        with open("config.json") as f:
            cfg = json.load(f).get("display", {})
    except (OSError, ValueError):
        cfg = {}
    kind = cfg.get("type", "lcd_20x4")
    addr = cfg.get("i2c_address")
    if isinstance(addr, str):
        addr = int(addr, 16)
    i2c = machine.I2C(0, scl=machine.Pin(9), sda=machine.Pin(8), freq=400000)
    if kind in ("lcd_20x4", "lcd_16x2"):
        from src.drivers.lcd_i2c_mpy import LCDI2CMPY
        cols, rows = (int(n) for n in kind[4:].split("x"))
        return LCDI2CMPY(i2c, addr or 0x27, rows=rows, cols=cols)
    if kind in ("oled_128x64", "oled_128x32"):
        import ssd1306
        from src.drivers.framebuf_mpy import MicroPythonFramebufRenderer
        width, height = (int(n) for n in kind[5:].split("x"))
        return MicroPythonFramebufRenderer(ssd1306.SSD1306_I2C(width, height, i2c, addr=addr or 0x3C),
                                           width=width, height=height)
    raise ValueError("Unknown display type: " + kind)


def init():
    global _renderer, _hardware_input, _initialized
    
    if _initialized:
        return
        
    print("constrained_text_screens: init() called by SeedSigner View layer.")
    
    if IS_MICROPYTHON:
        try:
            _renderer = _mpy_display()
            print("constrained_text_screens: %dx%d display initialized." % (_renderer.cols, _renderer.rows))
        except Exception as e:
            print("constrained_text_screens: Failed to init display on MPY", e)
    else:
        manager = DisplayManager("config.json")
        _renderer = manager.create_renderer()
        print(f"constrained_text_screens: CPython display initialized ({manager.config.get('display', {}).get('type')})")
        
    _hardware_input = HardwareInput(_three_buttons())
    _initialized = True

    # Monkey-patch lvgl_screen_runner to intercept optical flows
    try:
        import seedsigner.gui.lvgl_screen_runner as runner
        import seedsigner.models.encode_qr
    except ImportError:
        return
    runner.run_camera_scan = _intercept_run_camera_scan
    runner.run_camera_entropy = _intercept_run_camera_entropy
    runner.run_qr_display_screen = _intercept_run_qr_display_screen

    # The real UR encoders need the native cUR module; these only carry the data to
    # _intercept_run_qr_display_screen, which saves it to the card.
    class DummyPsbtEncoder:
        def __init__(self, psbt, **kwargs):
            self.psbt = psbt
    seedsigner.models.encode_qr.UrPsbtQrEncoder = DummyPsbtEncoder

    class DummyXpubEncoder:
        def __init__(self, seed, derivation, network, sig_type, **kwargs):
            self.seed = seed
            self.derivation = derivation
            self.network = network
            self.sig_type = sig_type
    seedsigner.models.encode_qr.UrXpubQrEncoder = DummyXpubEncoder

    # Prevent upstream Renderer from trying to claim SPI0 for ST7789. The ESP32 build
    # of the app doesn't include these drivers.
    try:
        from seedsigner.hardware.displays.display_driver import DisplayDriverFactory
        class DummyDisplay:
            width = 240
            height = 240
            def show_image(self, *args, **kwargs): pass
            def clear(self, *args, **kwargs): pass
            def show(self, *args, **kwargs): pass
        DisplayDriverFactory.instantiate_display_driver = lambda *args, **kwargs: DummyDisplay()
    except ImportError:
        pass

    print("constrained_text_screens: monkey-patched lvgl_screen_runner and upstream display.")

# --- LVGL Stubs for unmodified upstream SeedSigner ---
def native_display_init(width=0, height=0):
    # Upstream Pi Zero initialization calls this instead of init()
    init()

def lvgl_init(hor_res=0, ver_res=0):
    pass

def set_camera_rotation(degrees):
    pass

def set_screensaver_timeout(ms):
    pass

# --- Optical Flow Interception ---
def _show_message(title, text, status_type):
    """Draw a one-button message and wait until it's dismissed."""
    _make_screen_builder(ScreenType.LARGE_ICON_STATUS)({
        "top_nav": {"title": title},
        "text": text,
        "status_type": status_type,
        "button_data": [{"text": "OK"}]
    })

    # Flush pending inputs to avoid auto-dismissal
    clear_result_queue()
    if hasattr(HardwareInput, '_keyboard_hook'):
        while HardwareInput._keyboard_hook.read_event(timeout=0): pass

    time.sleep(0.5) # Network debounce for SSH keyboard emulator
    while True:
        event = poll_for_result()
        if event is not None and event[0] == "button_selected":
            break
        time.sleep(0.05)

def _intercept_run_camera_entropy(*, seed_hash=None):
    # Fallback to Dice for constrained displays
    _show_message("Camera Offline",
                  "Image Entropy is not supported on this hardware. Please use Dice Rolls.",
                  "warning")
    return None # Upstream treats None as Cancelled and returns gracefully

def _choose(title, labels):
    """Draw a list and return the index picked, or None for back."""
    _make_screen_builder(ScreenType.BUTTON_LIST)({
        "top_nav": {"title": title},
        "button_data": [{"text": label} for label in labels]
    })
    time.sleep(0.5) # Network debounce
    while True:
        event = poll_for_result()
        if event is not None and event[0] == "button_selected":
            return None if event[1] == RET_CODE__BACK_BUTTON else event[1]
        time.sleep(0.05)

def _intercept_run_camera_scan(decoder, *, instructions_text=None):
    from seedsigner.hardware.scan_consumer import ScanResult
    
    cancelled = ScanResult(decoder, False, True, "cancelled", 0, 0)

    files = MicroSDManager.list_files()
    if not files:
        _show_message("No SD Card", "Please insert an SD card with .psbt or .json files.", "error")
        return cancelled

    selected_index = _choose("Load from SD Card", files)
    if selected_index is None:
        return cancelled

    filename = files[selected_index]
    try:
        file_bytes = MicroSDManager.read_file(filename, max_bytes=_MAX_FILE_BYTES)
        # If the file is a raw binary PSBT, convert it to base64 so the QR decoder can parse it
        if file_bytes.startswith(b"psbt\xff"):
            import binascii
            file_text = binascii.b2a_base64(file_bytes).decode('utf-8').strip()
        else:
            file_text = file_bytes.decode('utf-8').strip()
    except OSError:
        _show_message("SD Card Error", "Couldn't read the file. Is the card still in?", "error")
        return cancelled
    except UnicodeError:  # a ValueError, so it has to come first
        _show_message("Can't Use File", "This file isn't text or a transaction.", "error")
        return cancelled
    except ValueError:
        _show_message("File Too Large", "The limit is %d KB." % (_MAX_FILE_BYTES // 1000), "error")
        return cancelled

    # Feed it into the decoder as if it was scanned from a camera frame
    decoder.add_data(file_text)

    # The decoder goes by content alone. A scanned code is what the user sees; a file is
    # only what its name claims, so a .psbt must hold a transaction, and settings, which
    # the app applies without asking, need a yes.
    if filename.lower().endswith(".psbt") and not decoder.is_psbt:
        _show_message("Not a Transaction", "This .psbt file doesn't hold a valid transaction.", "error")
        return cancelled
    if decoder.is_settings and _choose("Change settings?", ["Cancel", "Apply settings"]) != 1:
        return cancelled

    return ScanResult(decoder, True, False, "complete", 1, 0)

def _intercept_run_qr_display_screen(encoder, *, allow_screensaver=False):
    status_text = "Data written to SD Card."
    
    try:
        if hasattr(encoder, "psbt"):
            psbt_bytes = encoder.psbt.serialize()
            MicroSDManager.write_file("signed_tx.psbt", psbt_bytes)
            status_text = "Signed PSBT saved to SD Card!"
        elif hasattr(encoder, "xpub_data") or hasattr(encoder, "derivation"):
            from seedsigner.models.encode_qr import build_xpub_data
            xd = build_xpub_data(getattr(encoder, "seed", None), 
                                 getattr(encoder, "derivation", ""), 
                                 getattr(encoder, "network", "main"), 
                                 getattr(encoder, "sig_type", ""))
            MicroSDManager.write_file("xpub.txt", xd.xpubstring.encode())
            status_text = "XPUB saved to SD Card!"
    except OSError:
        _show_message("SD Card Error", "Not saved. Check the SD card and try again.", "error")
        return

    _show_message("Success", status_text, "success")

def get_inactive_time_ms():
    global _hardware_input
    if getattr(_hardware_input, 'last_press_time', 0):
        now = time.time() if not IS_MICROPYTHON else time.ticks_ms()
        diff = (now - _hardware_input.last_press_time) * 1000 if not IS_MICROPYTHON else time.ticks_diff(now, _hardware_input.last_press_time)
        return int(diff)
    return 0

def _draw(state):
    """Draw `state` on whatever display init() installed: a full renderer with
    .render(), as every CPython DisplayManager renderer is, or a bare line driver
    with .write_lines() and a rows x cols grid, as MicroPython's framebuf driver is."""
    if hasattr(_renderer, "render"):
        _renderer.render(state)
    elif _renderer is not None:
        _renderer.write_lines(TextRenderer(_renderer.rows, _renderer.cols).render(state))

def clear_result_queue():
    global _result_queue
    _result_queue.clear()

def poll_for_result():
    global _current_state, _renderer, _hardware_input, _result_queue, _last_tick
    
    if _result_queue:
        return _result_queue.pop(0)
        
    if not _current_state or not _hardware_input or not _renderer:
        return None
        
    # Read from Pi GPIO buttons (if wired)
    event = _hardware_input.read()
    
    # Also read from SSH Terminal Keyboard for easy testing! Only from a terminal:
    # started by systemd, stdin isn't one, and termios raises.
    if not event and not IS_MICROPYTHON and sys.stdin.isatty():
        from src.input.keyboard_input import KeyboardInput
        if not hasattr(HardwareInput, '_keyboard_hook'):
            HardwareInput._keyboard_hook = KeyboardInput()
            HardwareInput._keyboard_hook.__enter__()
        
        kbd_event = HardwareInput._keyboard_hook.read_event(timeout=0.01)
        if kbd_event:
            # Map KeyboardInput string constants directly
            if kbd_event == "BACK":
                event = "KEY1"
            else:
                event = kbd_event

    needs_render = False
    result_tuple = None
    
    if event:
        if event == "KEY1" or event == "KEY2" or event == "ESC":
            # Map physical hardware buttons to standard topnav actions
            # The runner nests show_back_button inside top_nav (seedsigner.gui.lvgl_config.top_nav).
            top_nav = _current_state.context.get("top_nav") or {}
            if _current_state.screen_type == "main_menu_screen" or not top_nav.get("show_back_button", True):
                # Main menu has no back button, ignore
                needs_render = True
            else:
                return ("button_selected", 1000, "topnav_back")
            
        if ScreenType.is_keyboard(_current_state.screen_type):
            three = getattr(_hardware_input, "three", None)
            if three:
                event = _current_state.three_button_key(event)
            if event == "UP":
                needs_render = _current_state.move_up()
            elif event == "DOWN":
                needs_render = _current_state.move_down()
            elif event == "LEFT":
                needs_render = _current_state.move_left()
            elif event == "RIGHT":
                needs_render = _current_state.move_right()
            elif event == "ENTER":
                action = _current_state.three_button_enter() if three else _current_state.on_enter()
                if action == "UPDATE":
                    needs_render = True
                elif action == "SUBMIT":
                    result_tuple = ("text_entered", -1, _current_state.entered_text)
        elif getattr(_current_state, "items", None):
            # Button list selection
            if event == "UP":
                needs_render = _current_state.move_up()
            elif event == "DOWN":
                needs_render = _current_state.move_down()
            elif event == "ENTER":
                if _current_state.selected_index < len(_current_state.items):
                    label = _current_state.items[_current_state.selected_index].get("label", "")
                    # Always the index. The View decides what its own button means:
                    # "Back to Main Menu" routes to the main menu and "Cancel" has its
                    # own handling, neither of which RET_CODE__BACK_BUTTON would do.
                    result_tuple = ("button_selected", _current_state.selected_index, label)
        else:
            # Static screen without items (like Splash Screen or Status Screen)
            # ANY button press dismisses it.
            result_tuple = ("button_selected", 0, "OK")
            
    # Auto-timeout for Splash Screen (SeedSigner expects the view driver to self-dismiss)
    if _current_state.screen_type == "opening_splash_screen" and result_tuple is None:
        now = time.time() if not IS_MICROPYTHON else time.ticks_ms()
        diff = (now - _current_state.start_time) if not IS_MICROPYTHON else (time.ticks_diff(now, _current_state.start_time) / 1000.0)
        if diff > 2.5:
            result_tuple = ("button_selected", 0, "OK")

    # Animations step on a clock, not on every poll, which would scroll text faster
    # than it can be read. It also spares a slow display a redraw per poll.
    now = time.ticks_ms() if IS_MICROPYTHON else int(time.time() * 1000)
    elapsed = time.ticks_diff(now, _last_tick) if IS_MICROPYTHON else now - _last_tick
    if not 0 <= elapsed < _TICK_MS:
        _last_tick = now
        if _current_state.tick():
            needs_render = True
        
    if needs_render:
        _draw(_current_state)
    # Polling should not block heavily, but a small sleep prevents thrashing
    if not IS_MICROPYTHON:
        time.sleep(0.01)
        
    return result_tuple

# Generate dynamic builder functions for all ScreenTypes.
# e.g., button_list_screen(cfg), large_icon_status_screen(cfg)
def _make_screen_builder(screen_name):
    def builder(cfg=None):
        global _current_state, _renderer
        cfg = cfg or {}
        
        # Determine how many item rows can fit on screen.
        # Total rows minus 1 for the top navigation bar.
        item_rows = 2
        if hasattr(_renderer, "rows"):
            item_rows = _renderer.rows - 1
        elif hasattr(_renderer, "visible_rows"):
            item_rows = _renderer.visible_rows
            
        _current_state = ScreenState(screen_name, cfg, visible_rows=item_rows)
        _current_state.start_time = time.time() if not IS_MICROPYTHON else time.ticks_ms()

        
        # Immediate render upon building (pure builder contract expects side-effect of drawing)
        _draw(_current_state)
            
    return builder

# Automatically expose all screen types from ScreenType as module-level functions
current_module = sys.modules[__name__]
for attr in dir(ScreenType):
    if not attr.startswith("_") and isinstance(getattr(ScreenType, attr), str):
        screen_name = getattr(ScreenType, attr)
        setattr(current_module, screen_name, _make_screen_builder(screen_name))

# Add a generic fallback for any unknown screen requested by SeedSigner View layer
def __getattr__(name):
    if name.endswith("_screen"):
        return _make_screen_builder(name)
    raise AttributeError(f"module {__name__} has no attribute {name}")
