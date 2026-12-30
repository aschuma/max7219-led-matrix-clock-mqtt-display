"""Print and wipe effects (Parola: PA_PRINT, PA_WIPE, PA_WIPE_CURSOR)."""
from __future__ import annotations

from .base import Img, Surface, blend, mask_from


def print_(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Parola's PA_PRINT: new appears at once."""
    d.frame(new, 0)


def wipe(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Parola's PA_WIPE: reveal from left to right."""
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, x, d.H)])), delay)


def wipe_right_to_left(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from right to left."""
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(d.W - x, 0, d.W, d.H)])), delay)


def wipe_up(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from bottom to top."""
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, d.H - y, d.W, d.H)])), delay)


def wipe_down(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from top to bottom."""
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, d.W, y)])), delay)


def wipe_cursor(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Parola's PA_WIPE_CURSOR: like wipe, with a lit column ahead of the
    edge."""
    for x in range(d.W + 1):
        f = blend(old, new, mask_from(d, [(0, 0, x, d.H)]))
        if x < d.W:
            f.paste(1, (x, 0, x + 1, d.H))
        d.frame(f, delay)


def wipe_cursor_down(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Like wipe_down, with a lit row ahead of the edge."""
    for y in range(d.H + 1):
        f = blend(old, new, mask_from(d, [(0, 0, d.W, y)]))
        if y < d.H:
            f.paste(1, (0, y, d.W, y + 1))
        d.frame(f, delay)
