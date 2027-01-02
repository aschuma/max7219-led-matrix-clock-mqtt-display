# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""A starter set of custom characters (icons) for Parola's addChar.

Register them all with `anim.add_chars(ICONS)` (or `renderer.add_char`
one by one), then use them in text: "{sun} 21°C", "{wifi}", "{up} 3%".

Glyphs are drawn as ASCII art here ("#" = lit, top row first) and turned
into Parola's format: width, then one byte per column, bit 0 = top row.
"""
from __future__ import annotations

from typing import Dict, List


def from_art(*rows: str) -> List[int]:
    """Glyph in Parola format from rows of '#' (lit) and '.' (dark),
    top row first, at most 8 rows."""
    if not rows or len(rows) > 8:
        raise ValueError("a glyph has 1 to 8 rows")
    width = max(len(r) for r in rows)
    cols = []
    for x in range(width):
        byte = 0
        for y, row in enumerate(rows):
            if x < len(row) and row[x] == "#":
                byte |= 1 << y
        cols.append(byte)
    return [width] + cols


ICONS: Dict[str, List[int]] = {
    "°": from_art(
        ".#.",
        "#.#",
        ".#.",
    ),
    "{up}": from_art(
        "...#...",
        "..###..",
        ".#.#.#.",
        "#..#..#",
        "...#...",
        "...#...",
        "...#...",
    ),
    "{down}": from_art(
        "...#...",
        "...#...",
        "...#...",
        "#..#..#",
        ".#.#.#.",
        "..###..",
        "...#...",
    ),
    "{left}": from_art(
        "...#...",
        "..#....",
        ".#.....",
        "#######",
        ".#.....",
        "..#....",
        "...#...",
    ),
    "{right}": from_art(
        "...#...",
        "....#..",
        ".....#.",
        "#######",
        ".....#.",
        "....#..",
        "...#...",
    ),
    "{sun}": from_art(
        "#..#..#",
        ".#...#.",
        "..###..",
        "###.###",
        "..###..",
        ".#...#.",
        "#..#..#",
    ),
    "{cloud}": from_art(
        "........",
        "...##...",
        ".##..##.",
        "#......#",
        "#......#",
        ".######.",
    ),
    "{rain}": from_art(
        "...##...",
        ".##..##.",
        "#......#",
        ".######.",
        "........",
        ".#..#..#",
        "#..#..#.",
    ),
    "{snow}": from_art(
        "#.#.#",
        ".###.",
        "##.##",
        ".###.",
        "#.#.#",
    ),
    "{wifi}": from_art(
        ".#####.",
        "#.....#",
        "..###..",
        ".#...#.",
        "...#...",
        "...#...",
    ),
    "{bell}": from_art(
        "...#...",
        "..###..",
        ".#####.",
        ".#####.",
        ".#####.",
        "#######",
        "...#...",
    ),
    "{heart}": from_art(
        ".##.##.",
        "#######",
        "#######",
        ".#####.",
        "..###..",
        "...#...",
    ),
    "{mqtt}": from_art(
        "##.....",
        "..#....",
        "#..#...",
        ".#..#..",
        "..#..#.",
        "#..#..#",
    ),
    "{temp}": from_art(
        ".###...",
        ".#.#.##",
        ".#.#...",
        ".###.##",
        ".###...",
        "#####..",
        "#####..",
        ".###...",
    ),
    "{range}": from_art(
        "..#..",
        ".###.",
        "#####",
        ".....",
        ".....",
        "#####",
        ".###.",
        "..#..",
    ),
    "{dust}": from_art(
        "..##.##.",
        ".##.##..",
        ".#......",
        ".#..#..#",
        ".#.##.##",
        "########",
        "#.#.#.##",
        "########",
    ),
    "{train}": from_art(
        ".#####.",
        "#.....#",
        "#.....#",
        "#######",
        "#.###.#",
        "#######",
        ".#...#.",
    ),
    "{soccer}": from_art(
        "..###..",
        ".#...#.",
        "#..#..#",
        "#.###.#",
        "#..#..#",
        ".#...#.",
        "..###..",
    ),
    "{school}": from_art(
        ".#...#.",
        "#######",
        "#..#..#",
        "#..#..#",
        "#.....#",
        "#..#..#",
        "#######",
    ),
    "{pi}": from_art(
        ".######",
        "#.#..#.",
        "..#..#.",
        "..#..#.",
        "..#..#.",
        "..#..#.",
        ".#...##",
    ),
}
