# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Other effects: mesh, blinds, dissolve, random_dots, fade, plus two that
have no Parola counterpart (checker, interlace)."""
from __future__ import annotations

import random
from typing import List, Set, Tuple

from PIL import Image, ImageChops

from .base import Canvas, Img, Rect, Step, Steps, blend, mask_from

# Width of Parola's blinds in pixels (BLINDS_SIZE in MD_Parola_Blinds.cpp)
BLINDS_SIZE = 4


def mesh(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_MESH: columns move in alternate directions; even columns
    slide in from the top, odd ones from the bottom."""
    for step in range(d.H, -1, -1):
        lo, ln = d.blank(), d.blank()
        for x in range(d.W):
            sgn = 1 if x % 2 == 0 else -1
            lo.paste(old.crop((x, 0, x + 1, d.H)), (x, sgn * (d.H - step)))
            ln.paste(new.crop((x, 0, x + 1, d.H)), (x, -sgn * step))
        yield Step(ImageChops.lighter(lo, ln), delay)


def _with_bars(d: Canvas, img: Img, n: int) -> Img:
    """`img` with every column x where x % BLINDS_SIZE < n fully lit."""
    f = img.copy()
    for x in range(d.W):
        if x % BLINDS_SIZE < n:
            f.paste(1, (x, 0, x + 1, d.H))
    return f


def blinds(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_BLINDS: vertical blinds, 4 columns wide, close over old
    as lit bars, then open onto new."""
    for n in range(1, BLINDS_SIZE + 1):           # closing over old
        yield Step(_with_bars(d, old, n), delay * 4)
    for n in range(BLINDS_SIZE - 1, -1, -1):      # opening onto new
        yield Step(_with_bars(d, new, n), delay * 4)


def _checkerboard(d: Canvas, phase: int) -> Img:
    m = Image.new("1", (d.W, d.H), 0)
    px = m.load()
    for x in range(d.W):
        for y in range(d.H):
            if (x + y) % 2 == phase:
                px[x, y] = 1
    return m


def dissolve(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_DISSOLVE: old with a lit checkerboard, then new with the
    opposite checkerboard, then new."""
    yield Step(ImageChops.logical_or(old, _checkerboard(d, 0)), delay * 4)
    yield Step(ImageChops.logical_or(new, _checkerboard(d, 1)), delay * 4)
    yield Step(new, delay * 4)


def random_dots(d: Canvas, old: Img, new: Img, delay: float,
                step: int = 6) -> Steps:
    """Replace old with new pixel by pixel, in random order. Like Parola's
    PA_RANDOM, except that Parola's pattern repeats every 11 columns."""
    px: List[Tuple[int, int]] = [
        (x, y) for x in range(d.W) for y in range(d.H)
    ]
    random.shuffle(px)
    f = old.copy()
    for i in range(0, len(px), step):
        for p in px[i:i + step]:
            f.putpixel(p, new.getpixel(p))
        yield Step(f.copy(), delay)


# 4x4 Bayer matrix: thresholds 0..15 for an ordered dither
_BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
DITHER_LEVELS = 16


def dither_mask(d: Canvas, level: int) -> Img:
    """Mask with about level/16 of the pixels set (0 = none, 16 = all)."""
    m = Image.new("1", (d.W, d.H), 0)
    px = m.load()
    for y in range(d.H):
        row = _BAYER[y % 4]
        for x in range(d.W):
            if row[x % 4] < level:
                px[x, y] = 1
    return m


FADE_STEPS = 16     # brightness steps each way, whatever the base level


def _level(d: Canvas, k: int) -> int:
    """Step k of FADE_STEPS towards the canvas's base brightness. Read at
    every step, so a new base level (set_intensity) is picked up."""
    return (d.contrast * k + FADE_STEPS // 2) // FADE_STEPS


def fade(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_FADE: fade out via brightness, swap images, fade in,
    in FADE_STEPS steps each way (so it takes equally long at every
    base brightness).

    The device brightness applies to the whole display, so a canvas that
    is only part of it (a zone) fades by dithering instead: fewer and
    fewer pixels of old stay lit, then more and more of new."""
    if not d.owns_contrast:
        for level in range(DITHER_LEVELS, -1, -1):
            yield Step(ImageChops.logical_and(old, dither_mask(d, level)),
                       delay * 2)
        for level in range(0, DITHER_LEVELS + 1):
            yield Step(ImageChops.logical_and(new, dither_mask(d, level)),
                       delay * 2)
        return
    for k in range(FADE_STEPS, -1, -1):
        yield Step(contrast=_level(d, k), delay=delay * 2)
    yield Step(new)
    for k in range(0, FADE_STEPS + 1):
        yield Step(contrast=_level(d, k), delay=delay * 2)


def checker(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Not in Parola: build up a checkerboard grid in four phases."""
    done: Set[Tuple[int, int]] = set()
    for p in [(0, 0), (1, 1), (1, 0), (0, 1)]:
        done.add(p)
        m = Image.new("1", (d.W, d.H), 0)
        for x in range(d.W):
            for y in range(d.H):
                if (x % 2, y % 2) in done:
                    m.putpixel((x, y), 1)
        yield Step(blend(old, new, m), delay * 5)


def interlace(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Not in Parola: reveal even rows first, then odd rows."""
    order: List[int] = list(range(0, d.H, 2)) + list(range(1, d.H, 2))
    rects: List[Rect] = []
    for r in order:
        rects.append((0, r, d.W, r + 1))
        yield Step(blend(old, new, mask_from(d, rects)), delay * 4)
