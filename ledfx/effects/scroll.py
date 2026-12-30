"""Push effects (correspond to Parola's PA_SCROLL_LEFT/RIGHT/UP/DOWN)."""
from __future__ import annotations

from .base import Img, Surface


def push_left(d: Surface, old: Img, new: Img, delay: float) -> None:
    """new pushes old out to the left."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(new, (d.W - o, 0))
        d.frame(f, delay)


def push_right(d: Surface, old: Img, new: Img, delay: float) -> None:
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (o, 0))
        f.paste(new, (o - d.W, 0))
        d.frame(f, delay)


def push_up(d: Surface, old: Img, new: Img, delay: float) -> None:
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, -o))
        f.paste(new, (0, d.H - o))
        d.frame(f, delay * 3)


def push_down(d: Surface, old: Img, new: Img, delay: float) -> None:
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, o))
        f.paste(new, (0, o - d.H))
        d.frame(f, delay * 3)
