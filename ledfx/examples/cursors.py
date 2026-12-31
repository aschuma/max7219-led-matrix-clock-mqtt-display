# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Cursor effects: a lit bar runs ahead of the edge that reveals or
removes the text.

- wipe_cursor, wipe_cursor_down, wipe_cursor_up: a wipe from left to
  right, from top to bottom or from bottom to top with a lit column or
  row at the edge. They take one sweep from the old text to the new one.
- opening_cursor, closing_cursor: two lit bars, moving apart from the
  middle or together from the ends. Like in Parola, they enter and leave
  differently, and a change of text runs the exit, then the entry.

The steps are slowed down (DELAY) so the cursor is easy to follow.

Run:  python -m ledfx.examples.cursors                  (on the display)
      python -m ledfx.examples.cursors --gif cursors.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

DELAY = 0.05      # seconds per step; the default is faster


def show(ex, text, effect_in, effect_out=None, pause=1.0):
    ex.anim.post(Message(text, effect_in, effect_out, pause=pause,
                         delay=DELAY))
    ex.run_until_done()


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        # in and out with the same effect
        show(ex, "WIPE", "wipe_cursor", "wipe_cursor")
        show(ex, "DOWN", "wipe_cursor_down", "wipe_cursor_down")
        show(ex, "UP", "wipe_cursor_up", "wipe_cursor_up")
        show(ex, "OPENING", "opening_cursor", "opening_cursor")
        show(ex, "CLOSING", "closing_cursor", "closing_cursor")

        # one text replaces another
        show(ex, "OLD", "print")
        show(ex, "NEW", "wipe_cursor")         # one sweep, old -> new
        show(ex, "NEWER", "closing_cursor")    # NEW leaves, then NEWER enters

        # mixed: enter with one cursor effect, leave with another
        show(ex, "MIXED", "opening_cursor", "wipe_cursor_down")


if __name__ == "__main__":
    main()
