# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Zones: parts of the display (whole modules) with their own queue,
font, speed and effects, animating independently.

Run:  python -m ledfx.examples.zones                  (on the display)
      python -m ledfx.examples.zones --gif zones.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

ZONES = [(0, 4), (5, 7)]     # modules 0-4 (40 px) and 5-7 (24 px)


def main(argv=None):
    with open_display(argv, zones=ZONES, description=__doc__) as ex:
        ex.anim.post(Message("12:34", "scroll_down", pause=6), zone=0)
        for text in ("21°", "45%", "OK"):
            ex.anim.post(Message(text, "blinds", "wipe", pause=1), zone=1)
        ex.run_until_done()


if __name__ == "__main__":
    main()
