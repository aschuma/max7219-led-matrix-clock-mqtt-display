"""ledfx: Parola-style effects for luma.led_matrix (MAX7219).

Modules:
    fonts      built-in bitmap fonts, loading and checking BDF/PCF fonts
    render     text to image with alignment (TextRenderer, LEFT/CENTER/RIGHT)
    display    Display: device + renderer + frame timing, blocking play()
    engine     Animator, Message, Playlist: non-blocking playback with zones,
               queues and playlists
    glyphs     ICONS: starter set of custom characters (add_char)
    sources    ClockSource: text that updates itself (e.g. the time)
    timing     ANIMATION_SPEED, BASE_DELAY, Pacer
    transform  flip and invert (FLIP_UD, FLIP_LR, ZoneLook)
    effects    all effects (generators of Steps), EFFECTS, run_effect
    sequences  scroll_text, display_text, display_sequence
    recording  FakeClock, RecordingDevice, save_gif (no hardware needed)
    demo       demo program (python3 -m ledfx.demo)

Plan for the next steps: docs/parola-port-plan.md
"""
from .display import Display
from .effects import (ALIASES, EFFECTS, Canvas, Effect, Img, Rect, Step,
                      Steps, Surface, blend, blinds, blocking, checker,
                      closing, dissolve, fade, get_effect, interlace,
                      mask_from, mesh, opening, print_, push_down, push_left,
                      push_right, push_up, random_dots, resolve_effect,
                      run_effect, scan_horiz, scan_vert, scroll_down,
                      scroll_left, scroll_right, scroll_up, slice_, wipe,
                      wipe_cursor, wipe_cursor_down, wipe_down,
                      wipe_right_to_left, wipe_up)
from .engine import Animator, Message, Playlist, Source, State, Zone
from .fonts import (BITMAP_FONTS, check_bitmap_font, load_bitmap_font,
                    prepare_bitmap_text)
from .sources import ClockSource
from .fonts import ParolaFont, load_parola_fonts, parse_parola_font
from .glyphs import ICONS, from_art
from .render import (CENTER, LEFT, RIGHT, RenderedText, TextRenderer,
                     check_align)
from .sequences import (display_sequence, display_text, marquee,
                        scroll_text)
from .timing import ANIMATION_SPEED, BASE_DELAY, Pacer
from .transform import FLIP_LR, FLIP_UD, ZoneLook

__all__ = [
    "ALIASES", "ANIMATION_SPEED", "Animator", "CENTER", "LEFT", "RIGHT",
    "RenderedText", "check_align", "ParolaFont", "load_parola_fonts",
    "parse_parola_font", "ICONS", "from_art", "ClockSource", "Playlist", "Source", "FLIP_LR", "FLIP_UD", "ZoneLook", "BASE_DELAY", "BITMAP_FONTS",
    "Canvas", "Display", "EFFECTS", "Effect", "Img", "Message", "Pacer",
    "Rect", "State", "Step", "Steps", "Surface", "TextRenderer", "Zone",
    "blend", "blocking", "get_effect", "blinds", "check_bitmap_font", "checker", "closing",
    "display_sequence", "display_text", "dissolve", "fade", "interlace",
    "load_bitmap_font", "marquee", "mask_from", "mesh", "opening",
    "prepare_bitmap_text", "print_", "random_dots", "resolve_effect",
    "run_effect", "scroll_down", "scroll_left", "scroll_right", "scroll_text",
    "scroll_up", "wipe", "wipe_cursor", "wipe_cursor_down", "wipe_down",
    "wipe_right_to_left", "wipe_up",
    # old names
    "push_down", "push_left", "push_right", "push_up", "scan_horiz",
    "scan_vert", "slice_",
]
