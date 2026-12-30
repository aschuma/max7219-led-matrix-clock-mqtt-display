"""Scroll effects (Parola: PA_SCROLL_LEFT/RIGHT/UP/DOWN): new pushes old
out of the display."""
from __future__ import annotations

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


def scroll_through(d: Canvas, old: Img, text: Img, delay: float) -> Steps:
    """For text wider than the canvas: the full-width `text` image scrolls
    in from the right, pushing old out, until its end reaches the right
    edge. The last frame is the text aligned right."""
    for o in range(1, text.width + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(text, (d.W - o, 0))
        yield Step(f, delay)
