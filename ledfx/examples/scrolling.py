# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Text wider than the display: cut off (default) or scrolled through
with overflow="scroll". Scroll spacing makes repeated long texts follow
each other like a ticker.

Run:  python -m ledfx.examples.scrolling                  (on the display)
      python -m ledfx.examples.scrolling --gif scrolling.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

LONG = "Living room 21.5°C, humidity 45%"


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        ex.anim.post(Message(LONG, "print", "wipe", align="left"))  # clipped
        ex.anim.set_scroll_spacing(0, 16)     # 16 columns between texts
        for _ in range(2):
            ex.anim.post(Message(LONG, overflow="scroll", pause=0.5,
                                 effect_out="scroll_left"))
        ex.run_until_done()


if __name__ == "__main__":
    main()
