# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Examples, one per feature. Each runs on the 64x8 display, or with
--gif PATH without hardware (it then writes an animated GIF):

    python -m ledfx.examples.hello
    python -m ledfx.examples.fonts --gif fonts.gif

    hello         the smallest example: one text, entry and exit effect
    effects       a tour of the entry and exit effects
    cursors       wipe and opening/closing with a lit cursor bar
    open_close    opening and closing, also from one text to the next
    alignment     left, center, right; per message or per zone
    scrolling     long texts: clipped, or scrolled through like a ticker
    zones         two parts of the display animating independently
    clock         clock with blinking colon, German weekday and date
    playlist      a looping playlist, priority messages, on_done callbacks
    fonts         bundled Parola fonts with umlauts, and luma's fonts
    custom_chars  icons, your own glyphs, character spacing
    sprites       the sprite effect with built-in and own sprites
    zone_effects  invert, upside down and mirrored zones
    speed         speed per zone, entry/exit, message and effect
    brightness    intensity, the fade effect, display off and on

common.py has the shared setup (open_display): the 64x8 display or the
recording, and helpers to run the Animator.
"""

EXAMPLES = ("hello", "effects", "cursors", "open_close", "alignment",
            "scrolling", "zones", "clock", "playlist", "fonts",
            "custom_chars", "sprites", "zone_effects", "speed", "brightness")
