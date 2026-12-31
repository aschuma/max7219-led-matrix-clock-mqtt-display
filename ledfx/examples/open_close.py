# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Opening and closing: the text is revealed from the middle outwards
(opening) or from both edges towards the middle (closing).

opening and closing take one sweep from the old image to the new one, so
they also turn one text straight into another. Their cursor versions
(opening_cursor, closing_cursor) add lit bars at the edges and run an
exit, then an entry; the cursors example shows them on their own.

Run:  python -m ledfx.examples.open_close                  (on the display)
      python -m ledfx.examples.open_close --gif open_close.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

ZONES = [(0, 3), (4, 7)]       # two zones of 32 px
DELAY = 0.04      # seconds per step; the default is faster


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        post = ex.anim.post

        # in and out
        post(Message("OPENING", "opening", "opening", delay=DELAY))
        post(Message("CLOSING", "closing", "closing", delay=DELAY))
        # open in, close out
        post(Message("OPEN", "opening", "closing", delay=DELAY))
        ex.run_until_done()

        # changing text in one sweep: each message replaces the last
        for text in ("12:58", "12:59", "13:00"):
            post(Message(text, "opening", pause=0.8, delay=DELAY))
        post(Message("13:00", "print", "closing", pause=0, delay=DELAY))
        ex.run_until_done()

        # plain against cursor version, side by side in two zones
        ex.anim.begin(len(ZONES))                 # Parola-style zones
        for z, (start, end) in enumerate(ZONES):
            ex.anim.set_zone(z, start, end)
            ex.anim.set_font(z, "sysfont")        # narrow: leaves a gap
        for z, effect in enumerate(("opening", "opening_cursor")):
            post(Message("OPEN", effect, effect, pause=1.5, delay=DELAY),
                 zone=z)
        ex.run_until_done()


if __name__ == "__main__":
    main()
