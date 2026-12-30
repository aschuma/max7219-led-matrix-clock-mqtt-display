"""ledfx: Parola-style effects for luma.led_matrix (MAX7219).

Modules:
    fonts      built-in bitmap fonts, loading and checking BDF/PCF fonts
    render     text to image (TextRenderer)
    display    Display: device + renderer + frame timing
    timing     ANIMATION_SPEED, BASE_DELAY, Pacer
    effects    all effects, EFFECTS, run_effect
    sequences  scroll_text, display_text, display_sequence
    recording  FakeClock, RecordingDevice, save_gif (no hardware needed)
    demo       demo program (python3 -m ledfx.demo)

Plan for the next steps: docs/parola-port-plan.md
"""
from .display import Display
from .effects import (ALIASES, EFFECTS, Effect, Img, Rect, Surface, blend,
                      blinds, checker, closing, dissolve, fade, interlace,
                      mask_from, mesh, opening, print_, push_down, push_left,
                      push_right, push_up, random_dots, resolve_effect,
                      run_effect, scan_horiz, scan_vert, scroll_down,
                      scroll_left, scroll_right, scroll_up, slice_, wipe,
                      wipe_cursor, wipe_cursor_down, wipe_down,
                      wipe_right_to_left, wipe_up)
from .fonts import (BITMAP_FONTS, check_bitmap_font, load_bitmap_font,
                    prepare_bitmap_text)
from .render import TextRenderer
from .sequences import display_sequence, display_text, scroll_text
from .timing import ANIMATION_SPEED, BASE_DELAY, Pacer

__all__ = [
    "ALIASES", "ANIMATION_SPEED", "BASE_DELAY", "BITMAP_FONTS", "Display",
    "EFFECTS", "Effect", "Img", "Pacer", "Rect", "Surface", "TextRenderer",
    "blend", "blinds", "check_bitmap_font", "checker", "closing",
    "display_sequence", "display_text", "dissolve", "fade", "interlace",
    "load_bitmap_font", "mask_from", "mesh", "opening",
    "prepare_bitmap_text", "print_", "random_dots", "resolve_effect",
    "run_effect", "scroll_down", "scroll_left", "scroll_right", "scroll_text",
    "scroll_up", "wipe", "wipe_cursor", "wipe_cursor_down", "wipe_down",
    "wipe_right_to_left", "wipe_up",
    # old names
    "push_down", "push_left", "push_right", "push_up", "scan_horiz",
    "scan_vert", "slice_",
]
