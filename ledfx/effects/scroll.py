"""Scroll effects (Parola: PA_SCROLL_LEFT/RIGHT/UP/DOWN): new pushes old
out of the display."""
from __future__ import annotations

from .base import Img, Surface


def scroll_left(d: Surface, old: Img, new: Img, delay: float) -> None:
    """new pushes old out to the left."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(new, (d.W - o, 0))
        d.frame(f, delay)


def scroll_right(d: Surface, old: Img, new: Img, delay: float) -> None:
    """new pushes old out to the right."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (o, 0))
        f.paste(new, (o - d.W, 0))
        d.frame(f, delay)


def scroll_up(d: Surface, old: Img, new: Img, delay: float) -> None:
    """new pushes old out at the top."""
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, -o))
        f.paste(new, (0, d.H - o))
        d.frame(f, delay * 3)


def scroll_down(d: Surface, old: Img, new: Img, delay: float) -> None:
    """new pushes old out at the bottom."""
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, o))
        f.paste(new, (0, o - d.H))
        d.frame(f, delay * 3)
