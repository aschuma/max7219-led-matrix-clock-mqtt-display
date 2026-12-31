# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A clock with a blinking colon in the left zone; the right zone shows
the German weekday (MO, DI, ...) and the date (23 APR), taking turns.

ClockSource gives the left zone a new text whenever it is idle; a new
minute arrives with an effect. The right zone gets its texts from a
source of our own (DayAndDate). Both use luma's narrow "tiny" font, since
the date is too wide for the 24-px zone in sysfont; tiny has no umlauts,
so a hand-made "Ä" (for "MÄR") is added.

Run:  python -m ledfx.examples.clock                  (on the display)
      python -m ledfx.examples.clock --gif clock.gif   (without hardware)
"""
from ledfx import ClockSource, Message
from ledfx.examples.common import open_display

ZONES = [(0, 4), (5, 7)]     # clock: 40 px, day and date: 24 px
CLOCK, DAY = 0, 1

WEEKDAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")
MONTHS = ("JAN", "FEB", "MÄR", "APR", "MAI", "JUN",
          "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ")

# "Ä" in the style of the tiny font: its "A" plus two dots on the top row
TINY_A_UMLAUT = [3, 0x3d, 0x0a, 0x3d]


class DayAndDate:
    """Source for the day zone: the weekday, then the date, and so on."""

    def __init__(self, now):
        self.now = now
        self.show_date = False

    def __call__(self):
        t = self.now()
        self.show_date = not self.show_date
        if self.show_date:                               # "23 APR": 23 px
            return Message(f"{t.day} {MONTHS[t.month - 1]}",
                           "scroll_up", "scroll_up", pause=2)
        return Message(WEEKDAYS[t.weekday()], "wipe", "wipe", pause=2)


def main(argv=None):
    with open_display(argv, zones=ZONES, description=__doc__) as ex:
        ex.anim.set_font(CLOCK, "numeric7seg")
        ex.anim.set_source(CLOCK, ClockSource("%H:%M", effect="scroll_up",
                                              blink=":", now=ex.now))
        ex.anim.set_font(DAY, "tiny")
        ex.anim.add_char("Ä", TINY_A_UMLAUT, z=DAY)
        ex.anim.set_source(DAY, DayAndDate(ex.now))
        ex.run_for(12)                # a clock is never "done"


if __name__ == "__main__":
    main()
