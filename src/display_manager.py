import json
import os
from src.renderers.base_renderer import BaseRenderer

class DisplayManager:
    def __init__(self, config_path: str = "config.json"):
        # Resolve config relative to the root of our runner repo
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if not os.path.isabs(config_path):
            self.config_path = os.path.join(base_dir, config_path)
        else:
            self.config_path = config_path
            
        self.config = self._load_config()
        
    def _load_config(self) -> dict:
        try:
            os.stat(self.config_path)
        except OSError:
            raise FileNotFoundError(f"Config file not found: {self.config_path}")
        with open(self.config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
            
    def create_renderer(self) -> BaseRenderer:
        display_type = self.config.get("display", {}).get("type", "lcd_20x4_sim")

        # ── Hardware character LCDs ──────────────────────────────────
        if display_type == "lcd_16x2":
            from src.renderers.lcd_hardware_renderer import LCDHardwareRenderer
            return LCDHardwareRenderer(rows=2, cols=16)
        elif display_type == "lcd_20x4":
            from src.renderers.lcd_hardware_renderer import LCDHardwareRenderer
            return LCDHardwareRenderer(rows=4, cols=20)

        # ── Headless serial console (P4 devkit, CI, no panel) ────────
        elif display_type == "serial":
            from src.renderers.serial_renderer import SerialRenderer
            cfg = self.config.get("display", {})
            return SerialRenderer(rows=int(cfg.get("rows", 16)),
                                  cols=int(cfg.get("cols", 25)))
        elif display_type.startswith("serial_"):
            from src.renderers.serial_renderer import SerialRenderer
            cols, rows = (int(n) for n in display_type[len("serial_"):].split("x"))
            return SerialRenderer(rows=rows, cols=cols)

        # ── Terminal simulators (Tier 0–3) ───────────────────────────
        elif display_type == "lcd_16x2_sim":
            from src.renderers.lcd_simulator_renderer import LCDSimulatorRenderer
            return LCDSimulatorRenderer(rows=2, cols=16)
        elif display_type == "lcd_20x4_sim":
            from src.renderers.lcd_simulator_renderer import LCDSimulatorRenderer
            return LCDSimulatorRenderer(rows=4, cols=20)
        elif display_type == "lcd_16x8_sim":
            from src.renderers.lcd_simulator_renderer import LCDSimulatorRenderer
            return LCDSimulatorRenderer(rows=8, cols=16)
        elif display_type == "lcd_25x16_sim":
            from src.renderers.lcd_simulator_renderer import LCDSimulatorRenderer
            return LCDSimulatorRenderer(rows=16, cols=25)

        # ── Pixel displays ──────────────────────────────────────────
        elif display_type == "oled_128x64":
            from src.renderers.oled_hardware_renderer import OledHardwareRenderer
            return OledHardwareRenderer(width=128, height=64)
        elif display_type == "oled_128x32":
            from src.renderers.oled_hardware_renderer import OledHardwareRenderer
            renderer = OledHardwareRenderer(width=128, height=32)
            # Physical bezels on generic 128x32 OLEDs heavily obscure the 4th row.
            # Limit the logical engine to 3 rows (1 top nav + 2 items)
            renderer.rows = 3
            renderer.text_renderer.rows = 3
            renderer.text_renderer.item_rows = 2
            renderer.visible_rows = 2
            return renderer
        elif display_type == "epaper_200x200":
            from src.renderers.epaper_hardware_renderer import EpaperHardwareRenderer
            return EpaperHardwareRenderer()
            
        raise ValueError(f"Unknown display type: {display_type}")
