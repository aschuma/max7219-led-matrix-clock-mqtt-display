# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Shared types and helpers for the effects.

Every effect is a transition from image `old` to image `new` on a canvas.
An effect is a generator: it yields one `Step` per frame and never draws
or sleeps itself. Whoever runs it decides when the next step is due:
`Display.play()` blocks, `engine.Animator` advances one step per tick.
That lets effects run side by side in zones and be tested without
hardware."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Iterator, Optional, Protocol, Tuple

from PIL import Image

Img = Image.Image
Rect = Tuple[int, int, int, int]  # (left, top, right, bottom)


class Canvas(Protocol):
    """What an effect needs to know about the area it animates."""
    W: int
    H: int
    contrast: int        # base brightness that fade returns to
    owns_contrast: bool  # True if the canvas is the whole display, so an
                         # effect may change the device brightness

    def blank(self) -> Img: ...


# Old name from phase 0
Surface = Canvas


@dataclass(frozen=True)
class Step:
    """One frame of an effect.

    image:    image to show, or None to keep the current one
    delay:    base delay in seconds until the next step (scaled by speed)
    contrast: brightness to set after showing the image, or None
    """
    image: Optional[Img] = None
    delay: float = 0.0
    contrast: Optional[int] = None


Steps = Iterator[Step]
Effect = Callable[[Canvas, Img, Img, float], Steps]


def mask_from(d: Canvas, rects: Iterable[Rect]) -> Img:
    m = Image.new("1", (d.W, d.H), 0)
    for r in rects:
        m.paste(1, r)
    return m


def blend(old: Img, new: Img, mask: Img) -> Img:
    """Show new where mask is set, old elsewhere."""
    return Image.composite(new, old, mask)
