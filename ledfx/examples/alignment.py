# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Text alignment: per message, or as the default of a zone.

Run:  python -m ledfx.examples.alignment                  (on the display)
      python -m ledfx.examples.alignment --gif alignment.gif   (without hardware)
"""
from ledfx import Message
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        for align in ("left", "center", "right"):
            ex.anim.post(Message(align, "print", "wipe", align=align))
        ex.anim.set_alignment(0, "right")    # default for zone 0 from now
        ex.anim.post(Message("21.5", "print", "wipe"))
        ex.run_until_done()


if __name__ == "__main__":
    main()
