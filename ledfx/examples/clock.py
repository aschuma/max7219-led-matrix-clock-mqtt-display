# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A clock with a blinking colon in the left zone, messages in the right
one. ClockSource gives the zone a new text whenever it is idle; a new
minute arrives with an effect.

Run:  python -m ledfx.examples.clock                  (on the display)
      python -m ledfx.examples.clock --gif clock.gif   (without hardware)
"""
from ledfx import ClockSource, Message
from ledfx.examples.common import open_display

ZONES = [(0, 4), (5, 7)]


def main(argv=None):
    with open_display(argv, zones=ZONES, description=__doc__) as ex:
        ex.anim.set_font(0, "numeric7seg")
        ex.anim.set_source(0, ClockSource("%H:%M", effect="scroll_up",
                                          blink=":", now=ex.now))
        ex.anim.post(Message("Hi!", "wipe", "wipe", pause=1), zone=1)
        ex.anim.post(Message("21°", "scroll_up", "scroll_up"), zone=1)
        ex.run_for(8)                 # a clock is never "done"


if __name__ == "__main__":
    main()
