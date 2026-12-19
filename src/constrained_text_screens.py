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

# Global state
_current_state = None
_renderer = None
_hardware_input = None
_result_queue = []
_initialized = False

# Sentinel values for BACK and POWER from the contract
RET_CODE__BACK_BUTTON = 1000
RET_CODE__POWER_BUTTON = 1001

# Active-low buttons with internal pull-ups. List order sets the priority
# when several buttons are held. Each chip has a default mapping; P4_PICO
# selects the Pico's six-button wiring on the same P4 firmware.
# Both P4 maps leave I2C (7/8), USB (24/25), UART0 (37/38) and SDMMC (39-44)
# free. See docs/pin_map.md for the header connections.
_BUTTON_PINS = {
    "S3": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 15), ("KEY1", 16)],
    "S2": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 10),
           ("KEY1", 1), ("KEY2", 2), ("KEY3", 3)],
    "C3": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 7), ("ENTER", 10), ("KEY1", 1)],
    "P4": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 20), ("ENTER", 21),
           ("KEY1", 22), ("KEY2", 23), ("KEY3", 26)],
    "P4_PICO": [("UP", 4), ("DOWN", 5), ("LEFT", 6), ("RIGHT", 14),
                ("ENTER", 15), ("KEY1", 16)],
}


def _chip(uname_machine):
    """The chip from os.uname().machine, "<board name> with <MCU name>". Keyed on the
    MCU, not the board name: the PSRAM-off S3 build is called "C3-proxy"."""
    mcu = uname_machine.rsplit(" with ", 1)[-1].replace("-", "").upper()
    for chip in ("S2", "P4", "C3"):
        if mcu.startswith("ESP32" + chip):
            return chip
    return "S3"


class HardwareInput:
    def __init__(self, serial=False, button_profile=None):
        self.last_pressed = None
        self.last_press_time = 0
        self._serial = None

        if IS_MICROPYTHON:
            # Serial displays default to keyboard input because unconnected
            # DevKit pins can trigger phantom presses. The Pico profile uses
            # GPIO buttons for navigation even when the display is serial.
            if serial and not button_profile:
                try:
                    from src.input.serial_input import SerialInput
                    self._serial = SerialInput()
                except Exception as e:
                    print("constrained_text_screens: serial input unavailable:", e)
            import os
            chip = _chip(os.uname().machine)
            if button_profile is not None and (button_profile != "P4_PICO" or chip != "P4"):
                raise ValueError("Unsupported button profile for " + chip)
            self.pins = [] if serial and not button_profile else [
                (key, machine.Pin(n, machine.Pin.IN, machine.Pin.PULL_UP))
                for key, n in _BUTTON_PINS[button_profile or chip]]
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

    def read(self):
        if self._serial is not None:
            event = self._serial.read()
            if event:
                return event

        if IS_MICROPYTHON:
            event = None
            for key, pin in self.pins:
                if pin.value() == 0:
                    event = key
                    break
            
            # Report a new press immediately and repeat held buttons after 300 ms.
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

def _mpy_config():
    import json
    try:
        with open("config.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _mpy_display(config=None):
    """The device's display, from the "display" block of config.json on its
    filesystem -- the same format and type names as the Pi's. Without one, a P4
    uses the serial console (a devkit has no panel attached); every other chip
    keeps the 20x4 LCD at 0x27 on I2C0 SCL 9 / SDA 8."""
    import os
    is_p4 = _chip(os.uname().machine) == "P4"
    if config is None:
        config = _mpy_config()
    cfg = config.get("display", {})
    kind = cfg.get("type")
    if kind is None:
        kind = "serial" if is_p4 else "lcd_20x4"
    if kind == "serial" or kind.startswith("serial_"):
        from src.renderers.serial_renderer import SerialRenderer
        if kind == "serial":
            rows = int(cfg.get("rows", 16))
            cols = int(cfg.get("cols", 25))
        else:
            cols, rows = (int(n) for n in kind[len("serial_"):].split("x"))
        return SerialRenderer(rows=rows, cols=cols)
    addr = cfg.get("i2c_address")
    if isinstance(addr, str):
        addr = int(addr, 16)
    sda, scl = (7, 8) if is_p4 else (8, 9)
    pico = is_p4 and config.get("button_profile") == "P4_PICO"
    # The Pico breadboard setup was tested at standard-mode I2C (100 kHz).
    i2c = machine.I2C(0, scl=machine.Pin(scl), sda=machine.Pin(sda),
                      freq=100000 if pico else 400000)
    if kind in ("lcd_20x4", "lcd_16x2"):
        from src.drivers.lcd_i2c_mpy import LCDI2CMPY
        cols, rows = (int(n) for n in kind[4:].split("x"))
        return LCDI2CMPY(i2c, addr or 0x27, rows=rows, cols=cols)
    if kind in ("oled_128x64", "oled_128x32"):
        import ssd1306
        from src.drivers.framebuf_mpy import MicroPythonFramebufRenderer
        width, height = (int(n) for n in kind[5:].split("x"))
        panel = ssd1306.SSD1306_I2C(width, height, i2c, addr=addr or 0x3C)
        if cfg.get("rotation") == 180:
            # The SSD1306 driver sets both remap bits at startup.
            # rotate(0) clears them, reversing both axes for a 180° turn.
            panel.rotate(0)
        display = MicroPythonFramebufRenderer(panel, width=width, height=height)
        if height == 32:
            display.rows = 3  # the bezel hides the 4th row; display_manager does the same on the Pi
        return display
    raise ValueError("Unknown display type: " + kind)


def init():
    global _renderer, _hardware_input, _initialized
    
    if _initialized:
        return
        
    print("constrained_text_screens: init() called by SeedSigner View layer.")
    
    config = {}
    if IS_MICROPYTHON:
        config = _mpy_config()
        try:
            _renderer = _mpy_display(config)
            print("constrained_text_screens: %dx%d display initialized." % (_renderer.cols, _renderer.rows))
        except Exception as e:
            print("constrained_text_screens: Failed to init display on MPY", e)
    else:
        manager = DisplayManager("config.json")
        _renderer = manager.create_renderer()
        print(f"constrained_text_screens: CPython display initialized ({manager.config.get('display', {}).get('type')})")
        
    serial_display = bool(getattr(_renderer, "is_serial", False))
    _hardware_input = HardwareInput(
        serial=IS_MICROPYTHON and serial_display,
        button_profile=config.get("button_profile"))
    if IS_MICROPYTHON and config.get("button_profile"):
        print("constrained_text_screens: P4 Pico GPIO buttons.")
    elif IS_MICROPYTHON and serial_display:
        print("constrained_text_screens: serial keys: w/a/s/d move, Enter select, q back.")
    _initialized = True

    # Monkey-patch lvgl_screen_runner to intercept optical flows. On MicroPython
    # this is the only patch that matters: the camera/QR entry points live in this
    # module, and the bridge implements them against the microSD card.
    try:
        import seedsigner.gui.lvgl_screen_runner as runner
        runner.run_camera_scan = _intercept_run_camera_scan
        runner.run_camera_entropy = _intercept_run_camera_entropy
        runner.run_qr_display_screen = _intercept_run_qr_display_screen
        print("constrained_text_screens: monkey-patched lvgl_screen_runner optical flows.")
    except ImportError:
        pass

    try:
        _install_qr_encoder_standins()
    except ImportError:
        pass

    if not IS_MICROPYTHON:
        # CPython-only: stop upstream's PIL/ST7789 path claiming SPI0.
        try:
            from seedsigner.hardware.displays.display_driver import DisplayDriverFactory
            class DummyDisplay:
                width = 240
                height = 240
                def show_image(self, *args, **kwargs): pass
                def clear(self, *args, **kwargs): pass
                def show(self, *args, **kwargs): pass
            DisplayDriverFactory.instantiate_display_driver = lambda *args, **kwargs: DummyDisplay()

            print("constrained_text_screens: monkey-patched upstream display driver.")
        except ImportError:
            pass


def _install_qr_encoder_standins(encode_qr=None):
    """Replace the cUR-backed UR encoders with data-only stand-ins.

    `run_qr_display_screen` is always routed to `_intercept_run_qr_display_screen`
    on this constrained UI, and that writer only reads `encoder.psbt` (PSBT) or
    the xpub inputs. Constructing a real encoder would fountain-encode a UR and,
    on MicroPython, require the native cUR module (`uUR`), which the crypto-only
    firmware build deliberately does not link. The stand-ins keep the upstream
    views' constructors working while the microSD writer does the actual export.
    CPython has no cUR either, so it needs them too.
    """
    if encode_qr is None:
        import seedsigner.models.encode_qr as encode_qr

    class PsbtEncoderStandIn:
        def __init__(self, psbt, **kwargs):
            self.psbt = psbt

    class XpubEncoderStandIn:
        def __init__(self, seed, derivation, network, sig_type, **kwargs):
            self.seed = seed
            self.derivation = derivation
            self.network = network
            self.sig_type = sig_type

    encode_qr.UrPsbtQrEncoder = PsbtEncoderStandIn
    encode_qr.UrXpubQrEncoder = XpubEncoderStandIn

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


# --- microSD: kernel mount on the Pi, block device on MicroPython -------------

def _sd_manager():
    """The microSD manager for this platform: CPython's mount(8)-based one, or
    MicroPython's machine.SDCard one. Both expose the same classmethod API."""
    if IS_MICROPYTHON:
        from src.hardware.microsd_mpy import MicroSDManagerMPY
        return MicroSDManagerMPY
    from src.hardware.microsd import MicroSDManager
    return MicroSDManager


# SeedSigner's MicroSD facade calls these three on ESP32 via
# `import seedsigner_lvgl_screens as _facade`; the bridge is that module.
def sd_ensure():
    if not IS_MICROPYTHON:
        return True
    try:
        return _sd_manager().ensure_mounted()
    except Exception:
        return False


def sd_live():
    if not IS_MICROPYTHON:
        return True
    try:
        return _sd_manager().is_live()
    except Exception:
        return False


def sd_poll():
    if not IS_MICROPYTHON:
        return None
    try:
        return _sd_manager().poll()
    except Exception:
        return None


# --- Optical Flow Interception ---
def _intercept_run_camera_entropy(*, seed_hash=None):
    global _current_state
    from src.screen_state import ScreenState, ScreenType
    # Fallback to Dice for constrained displays
    cfg = {
        "top_nav": {"title": "Camera Offline"},
        "title": "Camera Offline",
        "text": "Image Entropy is not supported on this hardware. Please use Dice Rolls.",
        "status_type": "warning",
        "button_data": [{"text": "OK"}]
    }
    state = ScreenState(ScreenType.LARGE_ICON_STATUS, cfg)
    _current_state = state
    _draw(state)
    
    # Flush pending inputs to avoid auto-dismissal
    clear_result_queue()
    if hasattr(HardwareInput, '_keyboard_hook'):
        while HardwareInput._keyboard_hook.read_event(timeout=0): pass
        
    time.sleep(0.5)  # Give the user time to release the selection button.
    
    # Wait for user input to clear the warning
    while True:
        event = poll_for_result()
        if event is not None:
            if event[0] == "button_selected":
                break
        time.sleep(0.05)
        
    return None # Upstream treats None as Cancelled and returns gracefully

def _sd_picker_title(instructions_text):
    """Name the SD picker after the scan step it replaces.

    The camera overlay knows whether it is loading a transaction, a SeedQR, a
    descriptor, etc. only through its instruction line. On a headless device the
    title is the sole cue for which step is running, and several flows show a
    picker in a row.
    """
    text = (instructions_text or "").lower()
    if "transaction" in text or "psbt" in text:
        return "Load Transaction"
    if "seedqr" in text or "seed qr" in text:
        return "Load SeedQR"
    if "descriptor" in text:
        return "Load Descriptor"
    if "address" in text:
        return "Load Address"
    if "message" in text:
        return "Load Message"
    return "Load from SD Card"


def _intercept_run_camera_scan(decoder, *, instructions_text=None):
    global _current_state
    try:
        MicroSDManager = _sd_manager()
    except ImportError:
        class MicroSDManager:
            @classmethod
            def list_files(cls): return []
    
    from seedsigner.hardware.scan_consumer import ScanResult
    
    files = MicroSDManager.list_files()
    if not files:
        cfg = {
            "top_nav": {"title": "No SD Card", "show_back_button": True},
            "title": "No SD Card",
            "text": "Please insert an SD card with .psbt or .json files.",
            "status_type": "error",
            "button_data": [{"text": "OK"}]
        }
        state = ScreenState(ScreenType.LARGE_ICON_STATUS, cfg)
        _current_state = state
        _draw(state)
        
        # Flush pending inputs
        clear_result_queue()
        if hasattr(HardwareInput, '_keyboard_hook'):
            while HardwareInput._keyboard_hook.read_event(timeout=0): pass
            
        time.sleep(0.5)
        while True:
            event = poll_for_result()
            if event is not None and event[0] == "button_selected":
                break
            time.sleep(0.05)
        return ScanResult(decoder, False, True, "cancelled", 0, 0)
        
    # Build list for user
    button_data = [{"text": f} for f in files]
    picker_title = _sd_picker_title(instructions_text)
    cfg = {
        "top_nav": {"title": picker_title, "show_back_button": True},
        "title": picker_title,
        "button_data": button_data
    }
    
    state = ScreenState(ScreenType.BUTTON_LIST, cfg)
    _current_state = state
    _draw(state)
    
    time.sleep(0.5)
    
    selected_index = None
    while True:
        event = poll_for_result()
        if event is not None:
            if event[0] == "button_selected":
                if event[1] == RET_CODE__BACK_BUTTON:
                    return ScanResult(decoder, False, True, "cancelled", 0, 0)
                selected_index = event[1]
                break
        time.sleep(0.05)
        
    filename = files[selected_index]
    file_bytes = MicroSDManager.read_file(filename)
    # If the file is a raw binary PSBT, convert it to base64 so the QR decoder can parse it
    if file_bytes.startswith(b"psbt\xff"):
        import binascii
        file_text = binascii.b2a_base64(file_bytes).decode('utf-8').strip()
    else:
        file_text = file_bytes.decode('utf-8').strip()
        
    # Feed it into the decoder as if it was scanned from a camera frame
    decoder.add_data(file_text)
    
    return ScanResult(decoder, True, False, "complete", 1, 0)

def _intercept_run_qr_display_screen(encoder, *, allow_screensaver=False):
    global _current_state
    try:
        MicroSDManager = _sd_manager()
    except ImportError:
        class MicroSDManager:
            @classmethod
            def write_file(cls, name, data): pass
            
    status_text = "QR data saved to SD Card."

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
    elif hasattr(encoder, "data"):
        # The text UI exports static QR payloads (addresses or signed messages)
        # to microSD without rendering a QR image.
        data = encoder.data
        if isinstance(data, str):
            data = data.encode()
        MicroSDManager.write_file("qr_data.txt", data)
        
    cfg = {
        "top_nav": {"title": "Success"},
        "title": "Success",
        "text": status_text,
        "status_type": "success",
        "button_data": [{"text": "OK"}]
    }
    state = ScreenState(ScreenType.LARGE_ICON_STATUS, cfg)
    _current_state = state
    _draw(state)
    
    # Flush pending inputs
    clear_result_queue()
    if hasattr(HardwareInput, '_keyboard_hook'):
        while HardwareInput._keyboard_hook.read_event(timeout=0): pass
        
    time.sleep(0.5)
    while True:
        event = poll_for_result()
        if event is not None and event[0] == "button_selected":
            break
        time.sleep(0.05)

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
    global _current_state, _renderer, _hardware_input, _result_queue
    
    if _result_queue:
        return _result_queue.pop(0)
        
    if not _current_state or not _hardware_input or not _renderer:
        return None
        
    # Read the configured input source: GPIO buttons or the serial keyboard.
    event = _hardware_input.read()
    
    # CPython also accepts keyboard input when stdin is a terminal. Under
    # systemd, stdin may lack the terminal settings required by termios.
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
            if event == "UP":
                needs_render = _current_state.move_up()
            elif event == "DOWN":
                needs_render = _current_state.move_down()
            elif event == "LEFT":
                needs_render = _current_state.move_left()
            elif event == "RIGHT":
                needs_render = _current_state.move_right()
            elif event == "ENTER":
                action = _current_state.on_enter()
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

    # Animation ticking
    if _current_state.tick():
        needs_render = True
        
    if needs_render:
        _draw(_current_state)
    # Polling should not block heavily; a short sleep caps the loop at ~100 Hz
    # and keeps a headless serial console from flooding the UART (marquee frames
    # otherwise re-render every tick) without hurting button latency.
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
