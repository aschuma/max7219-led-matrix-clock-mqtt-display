# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Parola effects with separate entry and exit (MD_Parola_Scan, _Grow,
_Diag, _Slice, _Open/_Close with light bar, _Sprite, PA_NO_EFFECT).

Like in Parola, an entry starts from a cleared zone (the old image is
gone at once) and works within the text's limits: the first and last lit
column of the text. Every exit ends with the blank image.

Parola numbers columns from the right edge; all directions here are as
seen on the display (x grows to the right, y downwards, bit 0 = top row).

Each effect has `<name>_in(d, old, new, delay)` and
`<name>_out(d, old, new, delay)`; the registry (effects/__init__.py)
pairs them. `two_way(enter, exit)` makes one function that picks the exit
when old has something and new is blank.
"""
from __future__ import annotations

from typing import Callable, Iterator, List, Optional, Tuple

from .base import Canvas, Effect, Img, Step, Steps

VERTICAL = 3         # delay factor for the 8-frame vertical effects
SLICE_PIXELS = 3     # columns a slice moves per step
SLICE_DELAY = 0.75   # delay factor per slice step (same speed, fewer updates)


def span(img: Img) -> Optional[Tuple[int, int]]:
    """First and last lit column (inclusive), or None if empty."""
    box = img.getbbox()
    return None if box is None else (box[0], box[2] - 1)


def lit_columns(img: Img) -> List[int]:
    """x of every column that has a lit pixel, left to right."""
    s = span(img)
    if s is None:
        return []
    return [x for x in range(s[0], s[1] + 1)
            if img.crop((x, 0, x + 1, img.height)).getbbox() is not None]


def _only(d: Canvas, img: Img, box: Tuple[int, int, int, int]) -> Img:
    """img inside box, blank elsewhere."""
    f = d.blank()
    f.paste(img.crop(box), box[:2])
    return f


def _without(img: Img, box: Tuple[int, int, int, int]) -> Img:
    """img with box blanked."""
    f = img.copy()
    if box[0] < box[2] and box[1] < box[3]:
        f.paste(0, box)
    return f


def _bar(f: Img, x: int) -> None:
    if 0 <= x < f.width:
        f.paste(1, (x, 0, x + 1, f.height))


def exit_then_enter(enter: Effect, exit_: Effect) -> Effect:
    """A change of text, like in Parola: the old text leaves with the
    exit, then the new text arrives with the entry."""
    def effect(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        yield from exit_(d, old, d.blank(), delay)
        yield from enter(d, d.blank(), new, delay)
    return effect


def two_way(enter: Effect, exit_: Effect) -> Effect:
    """One function for every case: the entry when old is blank, the exit
    when only new is blank, and the exit followed by the entry when both
    show something."""
    change = exit_then_enter(enter, exit_)

    def effect(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        if old.getbbox() is None:
            return enter(d, old, new, delay)
        if new.getbbox() is None:
            return exit_(d, old, new, delay)
        return change(d, old, new, delay)
    effect.__name__ = enter.__name__.removesuffix("_in")
    effect.__doc__ = enter.__doc__
    return effect


# -------------------------------------------------------------- no effect ---
def no_effect(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_NO_EFFECT: does nothing, the zone keeps showing what it
    showed (a place holder for "entry only" or "exit only")."""
    return iter(())


# ------------------------------------------------------------------- scan ---
def _hscan_in(blank_col: bool) -> Effect:
    def run(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        s = span(new)
        if s is not None:
            for x in range(s[0], s[1]):
                col = (x, 0, x + 1, d.H)
                f = _without(new, col) if blank_col else _only(d, new, col)
                yield Step(f, delay)
        yield Step(new, delay)
    return run


def _hscan_out(blank_col: bool) -> Effect:
    def run(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        s = span(old)
        if s is not None:
            for x in range(s[0], s[1] + 1):
                col = (x, 0, x + 1, d.H)
                f = _without(old, col) if blank_col else _only(d, old, col)
                yield Step(f, delay)
        yield Step(new, delay)
    return run


def _vscan(blank_row: bool, rows: Callable[[int], range], img_of: int
           ) -> Effect:
    def run(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        src = (old, new)[img_of]
        for y in rows(d.H):
            row = (0, y, d.W, y + 1)
            f = _without(src, row) if blank_row else _only(d, src, row)
            yield Step(f, delay * VERTICAL)
        yield Step(new, delay * VERTICAL)
    return run


scan_horiz_in = _hscan_in(False)
scan_horiz_in.__doc__ = ("Parola's PA_SCAN_HORIZ: a single text column "
                         "runs left to right, then the whole text appears.")
scan_horiz_out = _hscan_out(False)
scan_horiz_out.__doc__ = ("A single column of the text runs left to right, "
                          "then the text is gone.")
scan_horizx_in = _hscan_in(True)
scan_horizx_in.__doc__ = ("Parola's PA_SCAN_HORIZX: the text with one blank "
                          "column running left to right through it.")
scan_horizx_out = _hscan_out(True)
scan_horizx_out.__doc__ = ("A blank column runs through the text, then the "
                           "text is gone.")
scan_vert_in = _vscan(False, lambda h: range(h), 1)
scan_vert_in.__doc__ = ("Parola's PA_SCAN_VERT: a single text row runs top "
                        "to bottom, then the whole text appears.")
scan_vert_out = _vscan(False, lambda h: range(h - 1, -1, -1), 0)
scan_vert_out.__doc__ = ("A single row of the text runs bottom to top, then "
                         "the text is gone.")
scan_vertx_in = _vscan(True, lambda h: range(h), 1)
scan_vertx_in.__doc__ = ("Parola's PA_SCAN_VERTX: the text with one blank "
                         "row running top to bottom through it.")
scan_vertx_out = _vscan(True, lambda h: range(h - 1, -1, -1), 0)
scan_vertx_out.__doc__ = ("A blank row runs bottom to top through the text, "
                          "then the text is gone.")


# ------------------------------------------------------------------- grow ---
def grow_up_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_GROW_UP: the text grows from the bottom row up."""
    for k in range(d.H):
        yield Step(_only(d, new, (0, d.H - k, d.W, d.H)), delay * VERTICAL)
    yield Step(new, delay * VERTICAL)


def grow_up_out(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """The text shrinks downwards: rows vanish from the top."""
    for k in range(1, d.H + 1):
        yield Step(_only(d, old, (0, k, d.W, d.H)), delay * VERTICAL)
    yield Step(new, delay * VERTICAL)


def grow_down_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_GROW_DOWN: the text grows from the top row down."""
    for k in range(1, d.H):
        yield Step(_only(d, new, (0, 0, d.W, k)), delay * VERTICAL)
    yield Step(new, delay * VERTICAL)


def grow_down_out(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """The text shrinks upwards: rows vanish from the bottom."""
    for k in range(d.H, -1, -1):
        yield Step(_only(d, old, (0, 0, d.W, k)), delay * VERTICAL)
    yield Step(new, delay * VERTICAL)


# --------------------------------------------------------------- diagonal ---
def _diag_in(mx: int, my: int) -> Effect:
    def run(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        for n in range(d.H - 1, -1, -1):
            f = d.blank()
            f.paste(new, (-mx * n, -my * n))
            yield Step(f, delay * VERTICAL)
    return run


def _diag_out(mx: int, my: int) -> Effect:
    def run(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
        for k in range(1, d.H + 1):
            f = d.blank()
            f.paste(old, (mx * k, my * k))
            yield Step(f, delay * VERTICAL)
        yield Step(new, delay * VERTICAL)
    return run


_DIAG = {"up_left": (-1, -1), "up_right": (1, -1),
         "down_left": (-1, 1), "down_right": (1, 1)}
scroll_up_left_in, scroll_up_left_out = (_diag_in(-1, -1),
                                         _diag_out(-1, -1))
scroll_up_right_in, scroll_up_right_out = (_diag_in(1, -1),
                                           _diag_out(1, -1))
scroll_down_left_in, scroll_down_left_out = (_diag_in(-1, 1),
                                             _diag_out(-1, 1))
scroll_down_right_in, scroll_down_right_out = (_diag_in(1, 1),
                                               _diag_out(1, 1))
for _name, (_mx, _my) in _DIAG.items():
    globals()[f"scroll_{_name}_in"].__doc__ = (
        f"Parola's PA_SCROLL_{_name.upper()}: the text moves "
        f"{_name.replace('_', ' and ')} diagonally into place.")
    globals()[f"scroll_{_name}_out"].__doc__ = (
        f"The text moves on {_name.replace('_', ' and ')} until it is gone.")


# ----------------------------------------------------- open/close cursors ---
def closing_cursor_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_CLOSING_CURSOR: the text appears from both of its ends
    towards its middle, with lit bars at the edges."""
    s = span(new)
    if s is not None:
        a, b = s
        half = (b - a) // 2
        for n in range(half + 1):
            f = _without(new, (a + n + 1, 0, b - n, d.H))
            if n + 1 <= half:
                _bar(f, a + n + 1)
                _bar(f, b - n - 1)
            yield Step(f, delay)
    yield Step(new, delay)


def closing_cursor_out(d: Canvas, old: Img, new: Img, delay: float
                       ) -> Steps:
    """The text vanishes from its middle outwards, with lit bars at the
    edges."""
    s = span(old)
    if s is not None:
        a, b = s
        half = (b - a) // 2
        for j in range(half + 1):
            f = _without(old, (a + half - j + 1, 0, b - half + j, d.H))
            _bar(f, a + half - j)
            _bar(f, b - half + j)
            yield Step(f, delay)
    yield Step(new, delay)


def opening_cursor_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_OPENING_CURSOR: the text appears from its middle
    outwards, with lit bars at the edges."""
    s = span(new)
    if s is not None:
        a, b = s
        half = (b - a) // 2
        for n in range(half + 1, -1, -1):
            f = d.blank()
            if a + n <= b - n:
                f.paste(new.crop((a + n, 0, b - n + 1, d.H)), (a + n, 0))
            if n >= 1:
                _bar(f, a + n - 1)
                _bar(f, b - n + 1)
            yield Step(f, delay)
    else:
        yield Step(new, delay)


def opening_cursor_out(d: Canvas, old: Img, new: Img, delay: float
                       ) -> Steps:
    """The text vanishes from both of its ends towards its middle, with
    lit bars at the edges."""
    s = span(old)
    if s is not None:
        a, b = s
        half = (b - a) // 2
        for j in range(half + 1):
            f = _without(old, (a, 0, a + j + 1, d.H))
            f.paste(0, (b - j, 0, b + 1, d.H))
            if j + 1 <= half:
                _bar(f, a + j + 1)
                _bar(f, b - j - 1)
            yield Step(f, delay)
    yield Step(new, delay)


# ------------------------------------------------------------------ slice ---
def _positions(start: int, end: int) -> Iterator[int]:
    """start, start -/+ SLICE_PIXELS, ..., always ending on end."""
    step = SLICE_PIXELS if end > start else -SLICE_PIXELS
    p = start
    while (end - p) * step > 0:
        yield p
        p += step
    yield end


def slice_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_SLICE: one by one, each lit column of the text flies in
    from the right edge to its place. Slow by nature: about 1000 steps for
    a full display, so columns move SLICE_PIXELS per step."""
    placed = d.blank()
    for x in lit_columns(new):
        col = new.crop((x, 0, x + 1, d.H))
        for p in _positions(d.W - 1, x):
            f = placed.copy()
            f.paste(col, (p, 0))
            yield Step(f, delay * SLICE_DELAY)
        placed.paste(col, (x, 0))
    yield Step(new, delay * SLICE_DELAY)


def slice_out(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """One by one, from the left, each lit column of the text flies out
    to the left."""
    left = old.copy()
    for x in lit_columns(old):
        col = old.crop((x, 0, x + 1, d.H))
        left.paste(0, (x, 0, x + 1, d.H))
        for p in _positions(x - 1, -1):
            f = left.copy()
            f.paste(col, (p, 0))
            yield Step(f, delay * SLICE_DELAY)
    yield Step(new, delay * SLICE_DELAY)



# ----------------------------------------------------------------- sprite ---
def _sprite(d: Canvas, attr: str):  # -> Optional[Sprite]
    return getattr(d, attr, None)


def _draw_sprite(f: Img, cols, lead: int, sign: int) -> None:
    """Column i of the sprite at x = lead + sign * i (column 0 leads)."""
    px = f.load()
    for i, byte in enumerate(cols):
        x = lead + sign * i
        if 0 <= x < f.width:
            for y in range(f.height):
                px[x, y] = 1 if byte >> y & 1 else 0


def sprite_in(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Parola's PA_SPRITE: the zone's sprite (set_sprite_data) runs in from
    the left edge to beyond the right edge, animating as it goes; the text
    appears behind it. Without a sprite the text is printed."""
    sp = _sprite(d, "sprite_in")
    if sp is not None:
        for k, lead in enumerate(range(0, d.W + sp.width + 1)):
            f = new.copy()
            if lead + 1 < d.W:
                f.paste(0, (lead + 1, 0, d.W, d.H))      # ahead: cleared
            _draw_sprite(f, sp.columns(k), lead, -1)
            yield Step(f, delay)        # the last one equals new
    else:
        yield Step(new, delay)


def sprite_out(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """The zone's exit sprite runs in from the right edge to beyond the
    left edge, wiping the text out behind it. Without a sprite the text
    is just gone."""
    sp = _sprite(d, "sprite_out")
    if sp is not None:
        for k, lead in enumerate(range(d.W - 1, -sp.width - 2, -1)):
            f = old.copy()
            if lead + sp.width < d.W:
                f.paste(0, (max(0, lead + sp.width), 0, d.W, d.H))  # behind
            _draw_sprite(f, sp.columns(k), lead, 1)
            yield Step(f, delay)
    yield Step(new, delay)
