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


def main() -> None:
    _demo_main(default_speed=ANIMATION_SPEED, default_mode="single")


if __name__ == "__main__":
    main()
