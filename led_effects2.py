#!/usr/bin/env python3
"""
Compatibility wrapper: the code now lives in the `ledfx` package.

Like led_effects.py, but with speed 1.9 and the "sequence" demo flow
(blank -> text 1 -> text 2 -> blank), like the previous version:
    python3 led_effects2.py --text2 "Hello world"
    python3 led_effects2.py --record out/       (no hardware, GIFs)
All options: python3 led_effects2.py --help
"""
from typing import Optional

from luma.core.device import device as LumaDevice

from ledfx import *  # noqa: F401,F403  (keep offering the old API)
from ledfx import Display as _Display
from ledfx.demo import main as _demo_main

# In ledfx, effect functions are generators (phase 1). The old API ran them
# at once, so the effect functions and EFFECTS here are blocking versions.
import ledfx.effects as _fx  # noqa: E402

for _name in ["print_", "wipe", "wipe_right_to_left", "wipe_up", "wipe_down",
              "wipe_cursor", "wipe_cursor_down", "opening", "closing",
              "scroll_left", "scroll_right", "scroll_up", "scroll_down",
              "mesh", "blinds", "random_dots", "fade", "checker",
              "interlace", "slice_", "push_left", "push_right", "push_up",
              "push_down", "scan_horiz", "scan_vert"]:
    globals()[_name] = _fx.blocking(getattr(_fx, _name))
EFFECTS = {_n: _fx.blocking(_e) for _n, _e in _fx.EFFECTS.items()}
dissolve = EFFECTS["dissolve"] = _fx.legacy_dissolve

ANIMATION_SPEED: float = 1.9


class Display(_Display):
    """Like ledfx.Display, but with this module's default speed."""

    def __init__(self, device: LumaDevice, contrast: int = 16,
                 font_name: str = "cp437", ttf_path: Optional[str] = None,
                 ttf_size: int = 8, ttf_y: int = 0,
                 bdf_path: Optional[str] = None,
                 speed: float = ANIMATION_SPEED, **timing: object) -> None:
        super().__init__(device, contrast, font_name, ttf_path, ttf_size,
                         ttf_y, bdf_path, speed, **timing)  # type: ignore


def main() -> None:
    _demo_main(default_speed=ANIMATION_SPEED, default_mode="sequence")


if __name__ == "__main__":
    main()
