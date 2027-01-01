# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Text to image. Knows nothing about hardware, only width and height.

Alignment works like Parola's PA_LEFT / PA_CENTER / PA_RIGHT. Text wider
than the area is cut off: LEFT keeps its start, RIGHT its end, CENTER cuts
both sides equally.

Custom characters (Parola's addChar) work with every font: the text is
split into runs of normal text and custom glyphs. A custom character can be
a single character ("°") or a token ("{sun}"); the longest match wins.

A backslash before a custom key shows the key itself ("\\{sun}" -> "{sun}");
a backslash before anything else is an ordinary character. PHANTOM before
a character draws it dark but keeps its width (for a blinking colon), also
at the start or the end of the text.

Blank columns at the start and the end of a text are cut off, so leading
and trailing spaces do not move it.

Character spacing (Parola's setCharSpacing) is the number of blank columns
after each character. The luma bitmap fonts are proportional: empty columns
of each glyph are trimmed, a space is 3 columns plus the spacing. Parola
fonts keep their glyphs as they are. For BDF/PCF and TTF fonts, spacing - 1
is added to each character's own advance."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from luma.core.legacy import text
from luma.core.legacy.font import proportional

from .fonts import (BITMAP_FONTS, ParolaFont, load_bitmap_font,
                    prepare_bitmap_text)
from .parola_fonts import PAROLA_FONTS

Img = Image.Image
Span = Tuple[int, int]      # first column, column after the last

LEFT = "left"
CENTER = "center"
RIGHT = "right"
ALIGNMENTS = (LEFT, CENTER, RIGHT)


def check_align(align: str) -> str:
    """Return `align` if valid, else raise ValueError."""
    if align not in ALIGNMENTS:
        raise ValueError(f"align must be one of {ALIGNMENTS}, not {align!r}")
    return align


# Run kinds of TextRenderer._split
TEXT, CUSTOM, HIDDEN = "text", "custom", "hidden"

# Put before a character (or a custom key) to draw it dark but keep its
# width, e.g. a blinking colon that does not move the digits:
# "12" + PHANTOM + ":34". See hidden().
PHANTOM = "\ue0ff"


def hidden(text: str, chars: str) -> str:
    """`text` with each of `chars` drawn dark (keeping its width)."""
    return "".join(PHANTOM + c if c in chars else c for c in text)


def glyph_columns(glyph: Sequence[int]) -> List[int]:
    """Check a glyph in Parola's format (width, then the column bytes,
    bit 0 = top row) and return its columns."""
    if not glyph:
        raise ValueError("a glyph needs at least its width")
    width, cols = glyph[0], list(glyph[1:])
    if width != len(cols):
        raise ValueError(f"glyph width {width} does not match its "
                         f"{len(cols)} columns")
    if any(not 0 <= c <= 255 for c in cols):
        raise ValueError("glyph columns must be bytes (0..255)")
    return cols


def columns_image(cols: Sequence[int], height: int, y: int = 0) -> Img:
    """Columns (bit 0 = top row) as a 1-bit image."""
    img = Image.new("1", (max(1, len(cols)), height), 0)
    px = img.load()
    for x, byte in enumerate(cols):
        for j in range(8):
            if byte >> j & 1 and 0 <= y + j < height:
                px[x, y + j] = 1
    return img


@dataclass(frozen=True)
class RenderedText:
    """Text placed in an area.

    image:  the area with the text, (W, H)
    extent: first and last column (inclusive) the text occupies within the
            area, clipped to it; None for empty text. Like Parola's
            _limitLeft/_limitRight (getTextExtent).
    width:  full width of the text in pixels (may exceed the area)
    """
    image: Img
    extent: Optional[Tuple[int, int]]
    width: int

    @property
    def fits(self) -> bool:
        return self.width <= self.image.width


class TextRenderer:
    """Draws text into 1-bit images of height `height`, using a luma bitmap
    font, a Parola font table, a BDF/PCF font or a TTF font.
    Precedence: BDF/PCF over TTF over Parola over the luma bitmap font.

    font_name is a luma font (BITMAP_FONTS) or a bundled Parola font
    (PAROLA_FONTS: "sysfont", "extascii", "numeric7seg"); parola_font,
    if given, takes precedence over a Parola font_name."""

    def __init__(self, width: int, height: int, font_name: str = "cp437",
                 ttf_path: Optional[str] = None, ttf_size: int = 8,
                 ttf_y: int = 0, bdf_path: Optional[str] = None,
                 parola_font: Optional[ParolaFont] = None,
                 char_spacing: int = 1,
                 custom_chars: Optional[Mapping[str, Sequence[int]]] = None
                 ) -> None:
        if font_name not in BITMAP_FONTS and font_name not in PAROLA_FONTS:
            raise ValueError(f"Unknown font: {font_name}")
        self.W: int = width
        self.H: int = height
        self.font_name: str = font_name
        self.ttf: Optional[ImageFont.FreeTypeFont] = (
            ImageFont.truetype(ttf_path, ttf_size) if ttf_path else None)
        self.bdf: Optional[ImageFont.ImageFont] = (
            load_bitmap_font(bdf_path) if bdf_path else None)
        # Cell height of the BDF/PCF font (0 = no BDF font)
        self.bdf_height: int = (
            self.bdf.getmask("Agjp|").size[1] if self.bdf else 0)
        self.ttf_y: int = ttf_y
        self.parola: Optional[ParolaFont] = (
            parola_font or PAROLA_FONTS.get(font_name))
        self.char_spacing: int = 1
        self.set_char_spacing(char_spacing)
        self.custom: Dict[str, List[int]] = {}
        for key, glyph in (custom_chars or {}).items():
            self.add_char(key, glyph)

    # ------------------------------------------------ settings ---
    def set_char_spacing(self, columns: int) -> None:
        if columns < 0:
            raise ValueError("char spacing must be 0 or more")
        self.char_spacing = columns

    def add_char(self, char: str, glyph: Sequence[int]) -> None:
        """Parola's addChar(): draw `char` (a character or a token like
        "{sun}") with `glyph` (Parola format: width, then the column
        bytes, bit 0 = top row). Overrides the font's own glyph."""
        if not char:
            raise ValueError("char must not be empty")
        self.custom[char] = glyph_columns(glyph)

    def del_char(self, char: str) -> bool:
        """Parola's delChar(): back to the font's glyph. False if `char`
        had no custom glyph."""
        return self.custom.pop(char, None) is not None

    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    def with_width(self, width: int) -> "TextRenderer":
        """The same fonts, for an area `width` pixels wide (fonts are
        shared, not loaded again)."""
        r = copy.copy(self)
        r.W = width
        r.custom = dict(self.custom)     # custom chars are per renderer
        return r

    # ------------------------------------------------- drawing ---
    def _split(self, msg: str) -> List[Tuple[str, str]]:
        """Runs of (kind, text): kind TEXT (plain text), CUSTOM (one custom
        key) or HIDDEN (one character or key, drawn dark, see PHANTOM).
        A backslash before a custom key shows the key as plain text."""
        runs: List[Tuple[str, str]] = []
        keys = sorted(self.custom, key=len, reverse=True)
        plain = ""

        def key_at(i: int) -> Optional[str]:
            return next((k for k in keys if msg.startswith(k, i)), None)

        def flush() -> None:
            nonlocal plain
            if plain:
                runs.append((TEXT, plain))
                plain = ""

        i = 0
        while i < len(msg):
            ch = msg[i]
            escaped = key_at(i + 1) if ch == "\\" else None
            if escaped is not None:                  # "\{sun}" -> "{sun}"
                plain += escaped
                i += 1 + len(escaped)
                continue
            if ch == PHANTOM:
                if i + 1 < len(msg):
                    flush()
                    key = key_at(i + 1) or msg[i + 1]
                    runs.append((HIDDEN, key))
                    i += 1 + len(key)
                else:
                    i += 1
                continue
            key = key_at(i)
            if key is None:
                plain += ch
                i += 1
                continue
            flush()
            runs.append((CUSTOM, key))
            i += len(key)
        flush()
        return runs

    @property
    def _column_font(self) -> bool:
        return self.bdf is None and self.ttf is None

    def _text_columns(self, run: str) -> List[int]:
        """Columns of a plain run in a column font (luma or Parola)."""
        n = self.char_spacing
        cols: List[int] = []
        if self.parola is not None:
            fallback = self.parola.columns("?") or []
            for ch in run:
                glyph = self.parola.columns(ch)
                cols += (fallback if glyph is None else glyph) + [0] * n
            return cols
        font = proportional(BITMAP_FONTS[self.font_name])
        for ch in prepare_bitmap_text(run, self.font_name):
            glyph = font[ord(ch)]       # luma: trimmed + 1 blank column
            if ord(ch) == 32:
                cols += [0] * (3 + n)
            else:
                cols += glyph[:-1] + [0] * n
        return cols

    def _pil_font(self) -> ImageFont.ImageFont:
        return self.bdf if self.bdf is not None else self.ttf  # type: ignore

    def _pil_text(self, t: str) -> str:
        # PIL bitmap fonts only know Latin-1 (umlauts ok, rest -> "?")
        if self.bdf is not None:
            return t.encode("latin-1", "replace").decode("latin-1")
        return t

    def _pil_parts(self, run: str) -> List[Tuple[Img, int]]:
        """(image, advance) pieces of a plain run in a PIL font."""
        font = self._pil_font()
        t = self._pil_text(run)
        extra = self.char_spacing - 1
        pieces = [t] if extra == 0 else list(t)
        parts = []
        for p in pieces:
            adv = int(round(font.getlength(p)))
            img = Image.new("1", (adv + 8, self.H), 0)
            draw = ImageDraw.Draw(img)
            draw.fontmode = "1"
            draw.text((0, self.ttf_y), p, font=font, fill="white")
            parts.append((img, max(0, adv + extra)))
        return parts

    def draw(self, msg: str, min_width: int,
             hidden: Optional[List[Span]] = None) -> Img:
        """Draw text in the selected font onto a wide image. `hidden`
        collects the columns of the characters drawn dark (PHANTOM)."""
        runs = self._split(msg)
        if any(kind != TEXT for kind, _ in runs) \
                or "".join(t for _, t in runs) != msg \
                or self.parola is not None or self.char_spacing != 1:
            return self._draw_runs(runs, min_width, hidden)
        return self._draw_plain(msg, min_width)

    def _run_columns(self, kind: str, t: str) -> List[int]:
        if kind == HIDDEN:
            visible = self._run_columns(
                CUSTOM if t in self.custom else TEXT, t)
            return [0] * len(visible)
        if kind == CUSTOM:
            return self.custom[t] + [0] * self.char_spacing
        return self._text_columns(t)

    def _draw_runs(self, runs: List[Tuple[str, str]], min_width: int,
                   hidden: Optional[List[Span]] = None) -> Img:
        n = self.char_spacing
        if hidden is None:
            hidden = []
        if self._column_font:
            cols: List[int] = []
            for kind, t in runs:
                if kind == HIDDEN:
                    ink = self._run_columns(
                        CUSTOM if t in self.custom else TEXT, t)
                    lit = [i for i, c in enumerate(ink) if c]
                    if lit:
                        hidden.append((len(cols) + lit[0],
                                       len(cols) + lit[-1] + 1))
                cols += self._run_columns(kind, t)
            img = columns_image(cols, self.H)
            if img.width < min_width:
                big = Image.new("1", (min_width, self.H), 0)
                big.paste(img, (0, 0))
                img = big
            return img
        parts: List[Tuple[Img, int]] = []
        x = 0
        for kind, t in runs:
            if kind != TEXT and t in self.custom:
                cols = self.custom[t]
                part = [(columns_image(cols, self.H), len(cols) + n)]
            else:
                part = self._pil_parts(t)
            if kind == HIDDEN:              # keep the advance, drop the ink
                at = x
                for img, adv in part:
                    box = img.getbbox()
                    if box is not None:
                        hidden.append((at + box[0], at + box[2]))
                    at += adv
                part = [(Image.new("1", img.size, 0), adv)
                        for img, adv in part]
            parts += part
            x += sum(adv for _, adv in part)
        width = max(min_width, sum(a for _, a in parts) + 8)
        big = Image.new("1", (width, self.H), 0)
        x = 0
        for img, adv in parts:
            big.paste(img, (x, 0), img)       # OR, overhangs survive
            x += adv
        return big

    def _draw_plain(self, msg: str, min_width: int) -> Img:
        if self.bdf is not None:
            # PIL bitmap fonts only know Latin-1 (umlauts ok, rest -> "?")
            t = msg.encode("latin-1", "replace").decode("latin-1")
            width = min_width
            if t:
                width = max(min_width, self.bdf.getmask(t).size[0] + 8)
            big = Image.new("1", (width, self.H), 0)
            ImageDraw.Draw(big).text((0, self.ttf_y), t, font=self.bdf,
                                     fill="white")
            return big
        if self.ttf is not None:
            width = max(min_width, int(self.ttf.getlength(msg)) + 8)
            big = Image.new("1", (width, self.H), 0)
            draw = ImageDraw.Draw(big)
            draw.fontmode = "1"  # no anti-aliasing
            draw.text((0, self.ttf_y), msg, font=self.ttf, fill="white")
            return big
        # transliteration can make the text longer (ä -> ae)
        prepared = prepare_bitmap_text(msg, self.font_name)
        width = max(min_width, len(prepared) * 8 + 8)
        big = Image.new("1", (width, self.H), 0)
        text(ImageDraw.Draw(big), (0, 0), prepared, fill="white",
             font=proportional(BITMAP_FONTS[self.font_name]))
        return big

    def layout(self, msg: str, align: str = CENTER,
               indent: int = 0) -> RenderedText:
        """Place text in a (W, H) image, aligned left, center or right,
        then moved `indent` columns to the right."""
        check_align(align)
        txt = self._wide(msg)
        img = self.blank()
        if txt is None:
            return RenderedText(img, None, 0)
        if align == LEFT:
            x = 0
        elif align == RIGHT:
            x = self.W - txt.width
        else:
            x = (self.W - txt.width) // 2
        x += indent
        img.paste(txt, (x, 0))
        extent = (max(0, x), min(self.W, x + txt.width) - 1)
        return RenderedText(img, extent, txt.width)

    def render(self, msg: str, align: str = CENTER) -> Img:
        """Render text into a (W, H) image (centered by default)."""
        return self.layout(msg, align).image

    def render_wide(self, msg: str) -> Img:
        """Render text at full width (for scrolling)."""
        wide = self._wide(msg)
        return Image.new("1", (1, self.H), 0) if wide is None else wide

    def _wide(self, msg: str) -> Optional[Img]:
        """The text cut to its first and last column (lit or hidden), or
        None if it has neither."""
        hidden: List[Span] = []
        big = self.draw(msg, 1, hidden)
        box = big.getbbox()
        spans = hidden + ([(box[0], box[2])] if box else [])
        if not spans:
            return None
        return big.crop((min(a for a, _ in spans), 0,
                         max(b for _, b in spans), self.H))
