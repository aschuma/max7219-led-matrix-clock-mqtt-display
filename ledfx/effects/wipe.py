"""Print and wipe effects (Parola: PA_PRINT, PA_WIPE, PA_WIPE_CURSOR)."""
from __future__ import annotations

from .base import Img, Surface, blend, mask_from


def print_(d: Surface, old: Img, new: Img, delay: float) -> None:
    d.frame(new, 0)


def wipe(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from left to right."""
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, x, d.H)])), delay)


def wipe_right_to_left(d: Surface, old: Img, new: Img, delay: float) -> None:
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(d.W - x, 0, d.W, d.H)])), delay)


def wipe_up(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from bottom to top."""
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, d.H - y, d.W, d.H)])), delay)


def wipe_down(d: Surface, old: Img, new: Img, delay: float) -> None:
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, d.W, y)])), delay)
