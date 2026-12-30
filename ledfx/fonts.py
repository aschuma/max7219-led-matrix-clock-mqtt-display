"""Fonts: luma's built-in bitmap fonts plus BDF/PCF files."""
from __future__ import annotations

import gzip
import os
import tempfile
from typing import Dict, Optional, Sequence, Tuple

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
