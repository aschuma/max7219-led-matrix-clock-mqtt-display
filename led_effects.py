#!/usr/bin/env python3
"""
Compatibility wrapper: the code now lives in the `ledfx` package.

Old imports such as `from led_effects import Display, run_effect` keep
working. As a script it runs the demo in "single" mode (text in and out
with the same effect), like the previous version:
    python3 led_effects.py --effects wipe dissolve slice
    python3 led_effects.py --record out/        (no hardware, GIFs)
All options: python3 led_effects.py --help
"""
from ledfx import *  # noqa: F401,F403  (keep offering the old API)
from ledfx import ANIMATION_SPEED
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


def main() -> None:
    _demo_main(default_speed=ANIMATION_SPEED, default_mode="single")


if __name__ == "__main__":
    main()
