# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A clock with a blinking colon in the left zone; the right zone shows
the German weekday (MO, DI, ...) and the date (23 Apr), taking turns.

ClockSource gives the left zone a new text whenever it is idle; a new
minute arrives with an effect. The right zone gets its texts from a
source of our own (DayAndDate). The date is too wide for the 24-px zone
in sysfont, so it uses luma's narrow "tiny" font, with a hand-made "ä"
(for "Mär"), since tiny has no umlauts.

Run:  python -m ledfx.examples.clock                  (on the display)
      python -m ledfx.examples.clock --gif clock.gif   (without hardware)
"""
from ledfx import ClockSource, Message
from ledfx.examples.common import open_display

ZONES = [(0, 4), (5, 7)]     # clock: 40 px, day and date: 24 px
CLOCK, DAY = 0, 1

WEEKDAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")
MONTHS = ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun",
          "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")

# "ä" in the style of the tiny font: its "a" plus two dots on the top row
TINY_A_UMLAUT = [3, 0x11, 0x2a, 0x3d]


class DayAndDate:
    """Source for the day zone: the weekday, then the date, and so on.
    Each text gets the font that fits it."""

    def __init__(self, anim, zone, now):
        self.anim, self.zone, self.now = anim, zone, now
        self.show_date = False

    def __call__(self):
        t = self.now()
        self.show_date = not self.show_date
        if self.show_date:
            self.anim.set_font(self.zone, "tiny")       # "23 Apr": 23 px
            return Message(f"{t.day} {MONTHS[t.month - 1]}",
                           "scroll_up", "scroll_up", pause=2)
        self.anim.set_font(self.zone, "sysfont")        # "MO": 11 px
        return Message(WEEKDAYS[t.weekday()], "wipe", "wipe", pause=2)


def main(argv=None):
    with open_display(argv, zones=ZONES, description=__doc__) as ex:
        ex.anim.set_font(CLOCK, "numeric7seg")
        ex.anim.set_source(CLOCK, ClockSource("%H:%M", effect="scroll_up",
                                              blink=":", now=ex.now))
        ex.anim.add_char("ä", TINY_A_UMLAUT, z=DAY)    # kept by set_font
        ex.anim.set_source(DAY, DayAndDate(ex.anim, DAY, ex.now))
        ex.run_for(12)                # a clock is never "done"


if __name__ == "__main__":
    main()
