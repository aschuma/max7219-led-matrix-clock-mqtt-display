# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Fonts: luma's built-in bitmap fonts, BDF/PCF files, and font tables in
the MD_MAX72XX / MD_Parola format."""
from __future__ import annotations

import gzip
import os
import re
import tempfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import BdfFontFile, Image, ImageDraw, ImageFont, PcfFontFile

from luma.core.legacy.font import (CP437_FONT, LCD_FONT, SINCLAIR_FONT,
                                   SPECCY_FONT, TINY_FONT)

# luma's built-in bitmap fonts (no download needed)
BITMAP_FONTS: Dict[str, Sequence[Sequence[int]]] = {
    "cp437": CP437_FONT,
    "lcd": LCD_FONT,
    "sinclair": SINCLAIR_FONT,
    "speccy": SPECCY_FONT,
    "tiny": TINY_FONT,
}

_TRANSLIT: Dict[str, str] = {
    "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
    "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
}


def prepare_bitmap_text(msg: str, font_name: str) -> str:
    """Convert text so that ord(char) is the glyph index in the font.
    Only cp437 has umlauts; for the other fonts they are transliterated
    (ae, oe, ue, ss)."""
    if font_name == "cp437":
        return msg.encode("cp437", "replace").decode("latin-1")
    for k, v in _TRANSLIT.items():
        msg = msg.replace(k, v)
    return "".join(c if ord(c) < 128 else "?" for c in msg)


def load_bitmap_font(path: str) -> ImageFont.ImageFont:
    """Load a BDF or PCF font (also .gz) as a PIL bitmap font.
    The file is converted to PIL's format (.pil/.pbm) in a temp folder."""
    low = path.lower()
    is_gz = low.endswith(".gz")
    base = low[:-3] if is_gz else low
    opener = gzip.open if is_gz else open
    with opener(path, "rb") as fp:
        if base.endswith(".pcf"):
            font_file = PcfFontFile.PcfFontFile(fp)
        elif base.endswith(".bdf"):
            font_file = BdfFontFile.BdfFontFile(fp)
        else:
            raise ValueError(f"Unknown format (expected .bdf/.pcf): {path}")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "font")
        font_file.save(out)
        return ImageFont.load(out + ".pil")


def check_bitmap_font(path: str, max_height: int) -> Tuple[str, int]:
    """Check without hardware whether a BDF/PCF font is usable.
    Returns (status, height); status is OK, NOUML, TALL, EMPTY or ERROR."""
    try:
        font = load_bitmap_font(path)
        height = font.getmask("Agjp|").size[1]

        def ink(ch: str) -> Optional[bytes]:
            im = Image.new("1", (40, height + 4), 0)
            ImageDraw.Draw(im).text((0, 0), ch, font=font, fill=1)
            return im.tobytes() if im.getbbox() else None

        glyphs = {ch: ink(ch) for ch in "Aag0i"}
        # Letters and digits must exist and be distinguishable
        if any(g is None for g in glyphs.values()):
            return "EMPTY", height
        if glyphs["A"] == glyphs["a"]:
            return "EMPTY", height
        if height > max_height:
            return "TALL", height
        # Usable, but without German umlauts (empty placeholder glyphs)
        if any(ink(ch) is None for ch in "äöüß"):
            return "NOUML", height
        return "OK", height
    except Exception:
        return "ERROR", 0


# ------------------------------------------------- Parola / MD_MAX72XX fonts ---
@dataclass
class ParolaFont:
    """A font in the MD_MAX72XX / MD_Parola format (also what the MD_MAX72XX
    Font Builder writes).

    glyphs maps a character code to its column bytes, bit 0 = top row.
    Text characters are looked up by `ord(char)`, or, if `encoding` is
    set, by the byte the encoding gives. ord() fits tables whose codes
    128-255 follow Latin-1, like the current MD_MAX72XX system font; a
    table in code page 437 (MD_MAX72XX's old font, USE_NEW_FONT 0) needs
    encoding="cp437", one in Windows-1252 (Parola's ExtASCII) "cp1252".
    The bundled fonts in parola_fonts.py are keyed by Unicode already.
    """
    glyphs: Dict[int, List[int]]
    height: int = 8
    first: int = 0
    last: int = 255
    encoding: Optional[str] = None
    name: str = ""

    def code(self, ch: str) -> Optional[int]:
        if self.encoding is None:
            return ord(ch)
        data = ch.encode(self.encoding, "replace")
        return data[0] if len(data) == 1 else None

    def columns(self, ch: str) -> Optional[List[int]]:
        """Column bytes for `ch`, or None if the font has no such char."""
        code = self.code(ch)
        return None if code is None else self.glyphs.get(code)


def parse_parola_font(data: Sequence[int], name: str = "",
                      encoding: Optional[str] = None) -> ParolaFont:
    """Read a font table in the MD_MAX72XX format:

        optional header  'F', version, first, last, height
                         (version 2: first and last are 16 bit, big endian;
                         no header: version 0, codes 0-255, height 8)
        per character    width, then `width` column bytes

    Only fonts up to 8 pixels high are supported (no double height)."""
    data = list(data)
    pos, first, last, height = 0, 0, 255, 8
    if data and data[0] == ord("F"):
        if len(data) < 2 or len(data) < {1: 5, 2: 7}.get(data[1], 2):
            raise ValueError(f"font {name or ''}: the header is cut off")
        version = data[1]
        if version == 1:
            first, last, height = data[2], data[3], data[4]
            pos = 5
        elif version == 2:
            first = (data[2] << 8) | data[3]
            last = (data[4] << 8) | data[5]
            height = data[6]
            pos = 7
        else:                   # like Parola: any other version has
            pos = 2             # no further fields, the defaults apply
    if height > 8:
        raise ValueError(f"font {name or ''} is {height} px high; only fonts "
                         f"up to 8 px are supported")
    glyphs: Dict[int, List[int]] = {}
    for code in range(first, last + 1):
        if pos >= len(data):
            raise ValueError(f"font {name or ''} ends at character {code}, "
                             f"expected up to {last}")
        width = data[pos]
        cols = data[pos + 1:pos + 1 + width]
        if len(cols) != width:
            raise ValueError(f"font {name or ''}: character {code} is cut off")
        glyphs[code] = cols
        pos += 1 + width
    return ParolaFont(glyphs, height, first, last, encoding, name)


_C_ARRAY = re.compile(
    r"(\w+)\s*\[\s*\]\s*(?:PROGMEM\s*)?=\s*(?:PROGMEM\s*)?\{(.*?)\}\s*;",
    re.S)
# A character literal, or a whole number: hex, 0b binary, Arduino's
# B00101 binary, octal (leading 0) or decimal, with an optional u/l suffix.
# Digits inside identifiers (F_PMAN1) are not numbers.
_C_NUMBER = r"(?:0[xX][0-9a-fA-F]+|0[bB][01]+|B[01]{1,8}|\d+)"
_C_TOKEN = re.compile(r"'(\\.|[^'])'|(?<![\w.])(" + _C_NUMBER +
                      r")[uUlL]*(?![\w.])")
_C_ESCAPES = {"n": 10, "t": 9, "r": 13, "0": 0}


def _c_int(tok: str) -> int:
    """Value of a C integer literal (see _C_NUMBER)."""
    if tok[0] == "B":
        return int(tok[1:], 2)
    if len(tok) > 1 and tok[0] == "0" and tok.isdigit():
        return int(tok, 8)
    return int(tok, 0)


def _c_values(body: str) -> List[int]:
    values: List[int] = []
    for m in _C_TOKEN.finditer(body):
        ch = m.group(1)
        if ch is None:
            values.append(_c_int(m.group(2)))
        elif ch.startswith("\\"):                        # '\n', '\''
            values.append(_C_ESCAPES.get(ch[1], ord(ch[1])))
        else:                                            # 'F'
            values.append(ord(ch))
    return values


def load_parola_fonts(path: str, encoding: Optional[str] = None
                      ) -> Dict[str, ParolaFont]:
    """Read every font table from a C/C++ source or header file, e.g. a
    Font Builder output or an MD_Parola example's font data file.
    Returns {array name: font}. Arrays that are not valid font tables
    (or taller than 8 px) are skipped."""
    with open(path, encoding="utf-8", errors="replace") as fp:
        src = fp.read()
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    fonts: Dict[str, ParolaFont] = {}
    for name, body in _C_ARRAY.findall(src):
        try:
            fonts[name] = parse_parola_font(_c_values(body), name, encoding)
        except (ValueError, IndexError):
            continue
    return fonts
