# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Custom characters: the starter icons, your own glyphs drawn as ASCII
art, and extra spacing between characters. They work with every font.

Run:  python -m ledfx.examples.custom_chars                  (on the display)
      python -m ledfx.examples.custom_chars --gif custom_chars.gif   (without hardware)
"""
from ledfx import ICONS, Message, from_art
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        ex.anim.add_chars(ICONS)             # {sun} {rain} {up} {heart} ...
        ex.anim.add_char("{box}", from_art("#####",
                                           "#...#",
                                           "#.#.#",
                                           "#...#",
                                           "#####"))
        ex.anim.post(Message("{sun} 21°", "wipe", "wipe"))
        ex.anim.post(Message("{rain}{up} {box}", "wipe", "wipe"))
        ex.anim.post(Message("\\{sun}", "wipe", "wipe"))  # the token itself
        ex.anim.set_char_spacing(0, 3)
        ex.anim.post(Message("WIDE", "wipe", "wipe"))
        ex.run_until_done()


if __name__ == "__main__":
    main()
