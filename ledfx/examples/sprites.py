# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""The sprite effect: an animated sprite runs through the zone, revealing
the text on entry and wiping it out on exit. Built-in sprites, or your
own drawn as ASCII art (one string tuple per animation frame).

Run:  python -m ledfx.examples.sprites                  (on the display)
      python -m ledfx.examples.sprites --gif sprites.gif   (without hardware)
"""
from ledfx import SPRITES, Message, Sprite
from ledfx.examples.common import open_display

# Two frames; the left column is the side the sprite moves towards
CHOMP = Sprite.from_art(
    (".###.", "#####", "###..", "##...", "###..", "#####", ".###."),
    (".###.", "#####", "#####", "#####", "#####", "#####", ".###."),
    name="chomp")


def main(argv=None):
    with open_display(argv, description=__doc__) as ex:
        ex.anim.set_sprite_data(0, SPRITES["walker"])   # arrow, chevrons, walker
        ex.anim.post(Message("Walker", "sprite", "sprite"))
        ex.anim.post(Message("Chomp", "sprite", "sprite",
                             sprite_in=CHOMP, sprite_out=CHOMP))
        ex.run_until_done()


if __name__ == "__main__":
    main()
