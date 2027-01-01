# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Speed: per zone, separately for entry and exit, per message, and per
effect everywhere.

Run:  python -m ledfx.examples.speed                  (on the display)
      python -m ledfx.examples.speed --gif speed.gif   (without hardware)
"""
from ledfx import Message, set_effect_speed
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        ex.anim.post(Message("normal", "scroll_left", "scroll_left"))
        ex.run_until_done()
        ex.anim.set_speed_in_out(0, 0.5, 3.0)     # slow in, fast out
        ex.anim.post(Message("in/out", "scroll_left", "scroll_left"))
        ex.run_until_done()
        ex.anim.set_speed(0, 1.0)
        ex.anim.post(Message("delay", "wipe", "wipe",
                             delay_in=0.08, delay_out=0.01))
        set_effect_speed("slice", 3.0)            # slice 3x faster, everywhere
        try:
            ex.anim.post(Message("slice", "slice", "slice"))
            ex.run_until_done()
        finally:
            set_effect_speed("slice", 1.0)


if __name__ == "__main__":
    main()
