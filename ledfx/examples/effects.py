# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A tour of the entry and exit effects. Every message enters with one
effect and leaves with another; ledfx.EFFECTS lists all names.

Run:  python -m ledfx.examples.effects                  (on the display)
      python -m ledfx.examples.effects --gif effects.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

TOUR = [
    ("wipe", "wipe"),
    ("scroll_up", "scroll_down"),
    ("opening_cursor", "closing_cursor"),
    ("scan_horiz", "scan_vertx"),
    ("grow_up", "grow_down"),
    ("scroll_up_left", "scroll_down_right"),
    ("slice", "slice"),
    ("blinds", "mesh"),
    ("dissolve", "fade"),
    ("random", "random"),            # any effect, picked at random
]


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        for effect_in, effect_out in TOUR:
            ex.anim.post(Message(effect_in, effect_in, effect_out, pause=1))
        ex.run_until_done()


if __name__ == "__main__":
    main()
