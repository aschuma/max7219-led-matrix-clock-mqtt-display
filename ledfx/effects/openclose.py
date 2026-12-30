"""Opening and closing (Parola: PA_OPENING, PA_CLOSING)."""
from __future__ import annotations

from .base import Img, Surface, blend, mask_from


def opening(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from the center outwards."""
    c = d.W // 2
    for h in range(c + 2):
        d.frame(blend(old, new, mask_from(d, [(c - h, 0, c + h, d.H)])), delay)


def closing(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Reveal from the edges towards the center."""
    for h in range(d.W // 2 + 2):
        d.frame(blend(old, new, mask_from(
            d, [(0, 0, h, d.H), (d.W - h, 0, d.W, d.H)])), delay)
