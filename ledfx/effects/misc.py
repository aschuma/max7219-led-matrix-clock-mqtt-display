"""Other effects: blinds, mesh, slice, dissolve, fade.

Note: some names still differ from Parola (see docs/parola-port-plan.md,
phase 7): slice_ is really Parola's MESH, mesh resembles Parola's DISSOLVE,
dissolve is Parola's RANDOM."""
from __future__ import annotations

import random
from typing import List, Set, Tuple

from PIL import Image, ImageChops

from .base import Img, Rect, Surface, blend, mask_from


def blinds(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Blinds: even rows first, then odd rows."""
    order: List[int] = list(range(0, d.H, 2)) + list(range(1, d.H, 2))
    rects: List[Rect] = []
    for r in order:
        rects.append((0, r, d.W, r + 1))
        d.frame(blend(old, new, mask_from(d, rects)), delay * 4)


def mesh(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Build up a grid in four phases."""
    done: Set[Tuple[int, int]] = set()
    for p in [(0, 0), (1, 1), (1, 0), (0, 1)]:
        done.add(p)
        m = Image.new("1", (d.W, d.H), 0)
        for x in range(d.W):
            for y in range(d.H):
                if (x % 2, y % 2) in done:
                    m.putpixel((x, y), 1)
        d.frame(blend(old, new, m), delay * 5)


def slice_(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Even columns slide in from the top, odd ones from the bottom."""
    for step in range(d.H, -1, -1):
        lo, ln = d.blank(), d.blank()
        for x in range(d.W):
            sgn = 1 if x % 2 == 0 else -1
            lo.paste(old.crop((x, 0, x + 1, d.H)), (x, sgn * (d.H - step)))
            ln.paste(new.crop((x, 0, x + 1, d.H)), (x, -sgn * step))
        d.frame(ImageChops.lighter(lo, ln), delay)


def dissolve(d: Surface, old: Img, new: Img, delay: float,
             step: int = 6) -> None:
    """Replace old with new pixel by pixel, in random order."""
    px: List[Tuple[int, int]] = [
        (x, y) for x in range(d.W) for y in range(d.H)
    ]
    random.shuffle(px)
    f = old.copy()
    for i in range(0, len(px), step):
        for p in px[i:i + step]:
            f.putpixel(p, new.getpixel(p))
        d.frame(f, delay)


def fade(d: Surface, old: Img, new: Img, delay: float) -> None:
    """Fade out via brightness, swap images, fade back in."""
    top = d.contrast
    for c in range(top, -1, -1):
        d.set_contrast(c)
        d.wait(delay * 2)
    d.show(new)
    for c in range(0, top + 1):
        d.set_contrast(c)
        d.wait(delay * 2)
