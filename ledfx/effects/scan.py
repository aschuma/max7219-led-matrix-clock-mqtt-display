"""Scan effects.

Note: scan_horiz does not yet match Parola's PA_SCAN_HORIZ; it behaves like
PA_WIPE_CURSOR (see docs/parola-port-plan.md, phases 7 and 8)."""
from __future__ import annotations

from .base import Effect, Img, Surface, blend, mask_from


def scan_horiz(d: Surface, old: Img, new: Img, delay: float) -> None:
    """A vertical line moves across the display, revealing new behind it."""
    for x in range(d.W + 1):
        f = blend(old, new, mask_from(d, [(0, 0, x, d.H)]))
        if x < d.W:
            f.paste(1, (x, 0, x + 1, d.H))
        d.frame(f, delay)


def scan_vert(d: Surface, old: Img, new: Img, delay: float) -> None:
    """A horizontal line moves from top to bottom."""
    for y in range(d.H + 1):
        f = blend(old, new, mask_from(d, [(0, 0, d.W, y)]))
        if y < d.H:
            f.paste(1, (0, y, d.W, y + 1))
        d.frame(f, delay)


# Parola's WIPE_CURSOR: same idea as scan_horiz
wipe_cursor: Effect = scan_horiz
