# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Print and wipe effects (Parola: PA_PRINT, PA_WIPE, PA_WIPE_CURSOR)."""
from __future__ import annotations

from .base import Canvas, Img, Step, Steps, blend, mask_from


def print_(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_PRINT: new appears at once."""
    yield Step(new, 0)


def wipe(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_WIPE: reveal from left to right."""
    for x in range(d.W + 1):
        yield Step(blend(old, new, mask_from(d, [(0, 0, x, d.H)])), delay)


def wipe_right_to_left(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Reveal from right to left."""
    for x in range(d.W + 1):
        yield Step(blend(old, new, mask_from(d, [(d.W - x, 0, d.W, d.H)])), delay)


def wipe_up(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Reveal from bottom to top."""
    for y in range(d.H + 1):
        yield Step(blend(old, new, mask_from(d, [(0, d.H - y, d.W, d.H)])), delay)


def wipe_down(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Reveal from top to bottom."""
    for y in range(d.H + 1):
        yield Step(blend(old, new, mask_from(d, [(0, 0, d.W, y)])), delay)


def wipe_cursor(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_WIPE_CURSOR: like wipe, with a lit column ahead of the
    edge."""
    for x in range(d.W + 1):
        f = blend(old, new, mask_from(d, [(0, 0, x, d.H)]))
        if x < d.W:
            f.paste(1, (x, 0, x + 1, d.H))
        yield Step(f, delay)


def wipe_cursor_down(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Like wipe_down, with a lit row ahead of the edge."""
    for y in range(d.H + 1):
        f = blend(old, new, mask_from(d, [(0, 0, d.W, y)]))
        if y < d.H:
            f.paste(1, (0, y, d.W, y + 1))
        yield Step(f, delay)


def wipe_cursor_up(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Like wipe_up, with a lit row ahead of the edge."""
    for y in range(d.H + 1):
        f = blend(old, new, mask_from(d, [(0, d.H - y, d.W, d.H)]))
        if y < d.H:
            f.paste(1, (0, d.H - y - 1, d.W, d.H - y))
        yield Step(f, delay)
