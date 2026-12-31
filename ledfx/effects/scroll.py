# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Scroll effects (Parola: PA_SCROLL_LEFT/RIGHT/UP/DOWN): new pushes old
out of the display."""
from __future__ import annotations

from typing import Optional

from .base import Canvas, Img, Step, Steps


def scroll_left(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """new pushes old out to the left."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(new, (d.W - o, 0))
        yield Step(f, delay)


def scroll_right(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """new pushes old out to the right."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (o, 0))
        f.paste(new, (o - d.W, 0))
        yield Step(f, delay)


def scroll_up(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """new pushes old out at the top."""
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, -o))
        f.paste(new, (0, d.H - o))
        yield Step(f, delay * 3)


def scroll_down(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """new pushes old out at the bottom."""
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, o))
        f.paste(new, (0, o - d.H))
        yield Step(f, delay * 3)


def scroll_through(d: Canvas, old: Img, text: Img, delay: float,
                   spacing: Optional[int] = None) -> Steps:
    """For text wider than the canvas: the full-width `text` image scrolls
    in from the right, pushing old out, until its end reaches the right
    edge. The last frame is the text aligned right.

    spacing: None = the text starts right of the canvas, a whole canvas
             behind old. A number = the text starts that many blank columns
             after the last lit column of old (Parola's scroll spacing), so
             a repeated long message runs like a ticker. If old is
             empty, the text comes in from the right edge."""
    start = d.W
    box = old.getbbox()
    if spacing is not None and box is not None:   # empty old: from the edge
        start = box[2] + spacing
    for o in range(1, max(1, start - (d.W - text.width)) + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(text, (start - o, 0))
        yield Step(f, delay)
