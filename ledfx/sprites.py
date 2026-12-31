# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Sprites for the sprite effect (Parola: PA_SPRITE, setSpriteData).

A sprite is an animation of `frames` frames, each `width` columns wide;
`data` holds frames x width column bytes (bit 0 = top row), frame after
frame, exactly as in Parola's examples. Column 0 of a frame is the
sprite's leading edge: the side it moves towards. So the same data faces
forwards on entry (moving right) and on exit (moving left).

Parola's sprite tables (Parola_Sprites_*.ino: pacman, ghost, rocket, ...)
can be read with load_sprites(); they are not bundled. SPRITES has a few
simple ones of our own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .fonts import _C_NUMBER, _c_int, _c_values
from .glyphs import from_art


@dataclass(frozen=True)
class Sprite:
    data: Tuple[int, ...]
    width: int
    frames: int = 1
    name: str = ""

    def __post_init__(self) -> None:
        if self.width < 1 or self.frames < 1:
            raise ValueError("a sprite needs a width and frames of 1 or more")
        if len(self.data) != self.width * self.frames:
            raise ValueError(f"sprite {self.name!r}: {len(self.data)} bytes, "
                             f"expected {self.frames} x {self.width}")
        if any(not 0 <= b <= 255 for b in self.data):
            raise ValueError("sprite data must be bytes (0..255)")

    @classmethod
    def from_data(cls, data: Sequence[int], width: int, frames: int = 1,
                  name: str = "") -> "Sprite":
        """Like Parola's setSpriteData(data, width, frames)."""
        return cls(tuple(data), width, frames, name)

    @classmethod
    def from_art(cls, *frames: Sequence[str], name: str = "") -> "Sprite":
        """Frames drawn as rows of '#' and '.', top row first; the LEFT
        column is the leading edge (the side the sprite moves towards)."""
        glyphs = [from_art(*rows) for rows in frames]
        width = max(g[0] for g in glyphs)
        data: List[int] = []
        for g in glyphs:
            data += g[1:] + [0] * (width - g[0])
        return cls(tuple(data), width, len(glyphs), name)

    def columns(self, frame: int) -> Tuple[int, ...]:
        f = frame % self.frames
        return self.data[f * self.width:(f + 1) * self.width]


_CONST = re.compile(r"(?:#define\s+(\w+)\s+(" + _C_NUMBER + r")\b)|"
                    r"(?:const\s+\w+\s+(\w+)\s*=\s*(" + _C_NUMBER +
                    r")\s*;)")
_ARRAY = re.compile(r"(\w+)\s*\[\s*(\w+)\s*\*\s*(\w+)\s*\]\s*=\s*\{(.*?)\}\s*;",
                    re.S)


def load_sprites(path: str) -> Dict[str, Sprite]:
    """Read every sprite table from a C/C++/Arduino file declared like
    Parola's examples:

        const uint8_t F_ROCKET = 2;        // frames
        const uint8_t W_ROCKET = 11;       // width
        const uint8_t PROGMEM rocket[F_ROCKET * W_ROCKET] = { ... };

    The size names starting with F_ are the frames and W_ the width;
    otherwise the first factor is the frames. Returns {name: sprite}."""
    with open(path, encoding="utf-8", errors="replace") as fp:
        src = fp.read()
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    consts: Dict[str, int] = {}
    for m in _CONST.finditer(src):
        name, value = (m.group(1), m.group(2)) if m.group(1) else \
            (m.group(3), m.group(4))
        consts[name] = _c_int(value)
    sprites: Dict[str, Sprite] = {}
    for name, a, b, body in _ARRAY.findall(src):
        try:
            na = consts[a] if a in consts else _c_int(a)
            nb = consts[b] if b in consts else _c_int(b)
        except (ValueError, IndexError):
            continue
        frames, width = (nb, na) if a.upper().startswith("W") or \
            b.upper().startswith("F") else (na, nb)
        try:
            sprites[name] = Sprite(tuple(_c_values(body)), width, frames,
                                   name)
        except ValueError:
            continue
    return sprites


SPRITES: Dict[str, Sprite] = {
    "arrow": Sprite.from_art((
        "...#....",
        "..##....",
        ".#######",
        "########",
        ".#######",
        "..##....",
        "...#....",
    ), name="arrow"),
    "chevrons": Sprite.from_art((
        "#...#...",
        ".#...#..",
        "..#...#.",
        "...#...#",
        "..#...#.",
        ".#...#..",
        "#...#...",
    ), (
        ".#...#..",
        "..#...#.",
        "...#...#",
        "....#...",
        "...#...#",
        "..#...#.",
        ".#...#..",
    ), name="chevrons"),
    "walker": Sprite.from_art((
        "..##.",
        "..##.",
        ".###.",
        "#.##.",
        "..##.",
        ".#..#",
        "#...#",
    ), (
        ".##..",
        ".##..",
        ".###.",
        ".##.#",
        ".##..",
        "..#..",
        "..#..",
    ), name="walker"),
}
