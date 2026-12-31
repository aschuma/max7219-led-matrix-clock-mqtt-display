# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A zone loops a playlist. A message posted in between is played next,
without interrupting the current one; priority=True puts it before the
other waiting messages. on_done callbacks report finished messages and passes.

Run:  python -m ledfx.examples.playlist                  (on the display)
      python -m ledfx.examples.playlist --gif playlist.gif   (without hardware)
"""
from ledfx import Message, Playlist
from ledfx.examples.common import open_display


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        def finished(msg):
            print("done:", msg.text)

        ex.anim.set_playlist(0, Playlist(
            [Message("Weather", "wipe", "wipe", on_done=finished),
             Message("21°C", "blinds", "fade", on_done=finished)],
            on_done=lambda playlist: print("pass complete")))
        ex.run_for(3)
        ex.anim.post(Message("Door open!", "scroll_left", "scroll_left"),
                     priority=True)
        ex.run_for(10)


if __name__ == "__main__":
    main()
