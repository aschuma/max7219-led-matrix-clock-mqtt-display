# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""ledfx: Parola-style effects for luma.led_matrix (MAX7219).

Modules:
    fonts      built-in bitmap fonts, loading and checking BDF/PCF fonts
    render     text to image with alignment (TextRenderer, LEFT/CENTER/RIGHT)
    display    Display: device + renderer + frame timing, blocking play()
    engine     Animator, Message, Playlist: non-blocking playback with zones,
               queues and playlists
    glyphs     ICONS: starter set of custom characters (add_char)
    sources    ClockSource: text that updates itself (e.g. the time)
    overlays   Blink: drawn over a zone on its own schedule
    timing     ANIMATION_SPEED, BASE_DELAY, Pacer
    transform  flip and invert (FLIP_UD, FLIP_LR, ZoneLook)
    effects    all effects (generators of Steps), EFFECTS, run_effect
    sequences  scroll_text, display_text, display_sequence
    recording  FakeClock, RecordingDevice, save_gif (no hardware needed)
    demo       demo program (python3 -m ledfx.demo)
    examples   one example per feature (python3 -m ledfx.examples.hello)
"""
from . import effects as _effects
from .display import Display
from .effects import *  # noqa: F401,F403  (all effects and helpers)
from .engine import Animator, Message, Playlist, Source, State, Zone
from .fonts import (BITMAP_FONTS, ParolaFont, check_bitmap_font,
                    load_bitmap_font, load_parola_fonts, parse_parola_font,
                    prepare_bitmap_text)
from .glyphs import ICONS, from_art
from .overlays import Blink, Overlay
from .parola_fonts import EXT_ASCII, NUMERIC_7SEG, PAROLA_FONTS, SYSFONT
from .render import (CENTER, LEFT, RIGHT, RenderedText, TextRenderer,
                     check_align)
from .sequences import (display_sequence, display_text, marquee,
                        scroll_text)
from .sources import ClockSource
from .sprites import SPRITES, Sprite, load_sprites
from .timing import ANIMATION_SPEED, BASE_DELAY, Pacer
from .transform import FLIP_LR, FLIP_UD, ZoneLook

__all__ = list(_effects.__all__) + [
    "ANIMATION_SPEED", "BASE_DELAY", "BITMAP_FONTS", "CENTER", "LEFT",
    "RIGHT", "FLIP_LR", "FLIP_UD", "ICONS",
    "EXT_ASCII", "NUMERIC_7SEG", "PAROLA_FONTS", "SYSFONT",
    "Animator", "Blink", "ClockSource", "Display", "Message", "Overlay",
    "Pacer", "ParolaFont",
    "Playlist", "RenderedText", "Source", "State", "TextRenderer", "Zone",
    "ZoneLook",
    "check_align", "check_bitmap_font", "display_sequence", "display_text",
    "from_art", "load_bitmap_font", "load_parola_fonts", "marquee",
    "parse_parola_font", "prepare_bitmap_text", "scroll_text",
    "SPRITES", "Sprite", "load_sprites",
]
