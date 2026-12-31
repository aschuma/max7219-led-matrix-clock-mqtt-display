# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""The smallest example: one text with an entry and an exit effect.

Run:  python -m ledfx.examples.hello                  (on the display)
      python -m ledfx.examples.hello --gif hello.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        ex.anim.post(Message("Hello!", effect_in="scroll_left",
                             effect_out="scroll_up", pause=2))
        ex.run_until_done()


if __name__ == "__main__":
    main()
