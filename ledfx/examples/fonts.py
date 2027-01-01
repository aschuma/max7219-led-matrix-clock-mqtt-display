# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Fonts: the bundled Parola fonts (sysfont, extascii, numeric7seg) show
umlauts and symbols from plain Python strings; luma's fonts are there
too (cp437 is the default).

Run:  python -m ledfx.examples.fonts                  (on the display)
      python -m ledfx.examples.fonts --gif fonts.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display

SHOW = [
    ("sysfont", "Grüße 21°C"),
    ("extascii", "„Äpfel“ 5 €"),
    ("numeric7seg", "12:34"),
    ("cp437", "Grüße"),       # luma's default font, fixed width
    ("lcd", "Grüße"),         # luma font without umlauts: ü -> ue
]


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        for font, text in SHOW:
            ex.anim.set_font(0, font)        # applies to the next message
            ex.anim.post(Message(text, "scroll_up", "scroll_up", pause=1.5))
            ex.run_until_done()


if __name__ == "__main__":
    main()
