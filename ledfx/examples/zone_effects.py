# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Zone effects: invert, upside down (flip_ud) or mirrored (flip_lr),
per zone, on top of every animation effect.

Run:  python -m ledfx.examples.zone_effects                  (on the display)
      python -m ledfx.examples.zone_effects --gif zone_effects.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

ZONES = [(0, 3), (4, 7)]


def main(argv=None):
    with open_display(argv, zones=ZONES, description=__doc__) as ex:
        ex.anim.set_invert(1, True)
        for z in (0, 1):
            ex.anim.post(Message("Inv", "wipe", "wipe"), zone=z)
        ex.run_until_done()
        ex.anim.set_invert(1, False)
        ex.anim.set_zone_effect(0, True, "flip_ud")
        ex.anim.set_zone_effect(1, True, "flip_lr")
        for z in (0, 1):
            ex.anim.post(Message("Flip", "scroll_left", "scroll_left"),
                         zone=z)
        ex.run_until_done()


if __name__ == "__main__":
    main()
