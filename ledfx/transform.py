# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Zone effects: flip and invert (Parola: PA_FLIP_UD, PA_FLIP_LR,
setInvert).

They are applied to a zone's finished frame, after the animation effect,
so they work with every effect:
- FLIP_UD: upside down
- FLIP_LR: mirrored (in Parola this does not work with SLICE and
  SCROLL_LEFT/RIGHT; here it does, the movement is mirrored too)
- invert:  lit and dark pixels swapped; light bars become dark bars and
  the background is lit
FLIP_UD and FLIP_LR together turn the zone by 180 degrees. For a whole
display mounted upside down, luma's `rotate=2` does the same.
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageOps

Img = Image.Image

FLIP_UD = "flip_ud"
FLIP_LR = "flip_lr"
ZONE_EFFECTS = (FLIP_UD, FLIP_LR)


def check_zone_effect(effect: str) -> str:
    if effect not in ZONE_EFFECTS:
        raise ValueError(f"zone effect must be one of {ZONE_EFFECTS}, "
                         f"not {effect!r}")
    return effect


@dataclass
class ZoneLook:
    """How a zone's frame is shown."""
    invert: bool = False
    flip_ud: bool = False
    flip_lr: bool = False

    def set_effect(self, enable: bool, effect: str) -> None:
        setattr(self, check_zone_effect(effect), enable)

    def get_effect(self, effect: str) -> bool:
        return bool(getattr(self, check_zone_effect(effect)))

    @property
    def plain(self) -> bool:
        return not (self.invert or self.flip_ud or self.flip_lr)

    def apply(self, img: Img) -> Img:
        """The frame as it should appear (a new image if anything is set,
        else `img` itself)."""
        if self.flip_ud:
            img = ImageOps.flip(img)
        if self.flip_lr:
            img = ImageOps.mirror(img)
        if self.invert:
            # not ImageChops.invert: a lit pixel may be stored as 1, which
            # that turns into 254, still lit
            img = img.point(lambda p: 0 if p else 255)
        return img
