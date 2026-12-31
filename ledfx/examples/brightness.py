# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Brightness: set_intensity for the whole display, the fade effect, and
shutdown (display off, animations go on).

Run:  python -m ledfx.examples.brightness                  (on the display)
      python -m ledfx.examples.brightness --gif brightness.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        for level in (1, 16, 64, 16):
            ex.anim.set_intensity(level)
            ex.anim.post(Message(f"level {level}", pause=1))
            ex.run_until_done()
        ex.anim.post(Message("fade", "fade", "fade", pause=1))
        ex.run_until_done()
        ex.anim.post(Message("off/on", pause=3))
        ex.pause(1)
        ex.anim.shutdown(True)
        ex.pause(1)
        ex.anim.shutdown(False)
        ex.run_until_done()


if __name__ == "__main__":
    main()
