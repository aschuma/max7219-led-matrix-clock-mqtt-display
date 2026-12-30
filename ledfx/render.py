"""Text to image. Knows nothing about hardware, only width and height."""
from __future__ import annotations

import copy
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from luma.core.legacy import text
from luma.core.legacy.font import proportional

from .fonts import BITMAP_FONTS, load_bitmap_font, prepare_bitmap_text

Img = Image.Image


class TextRenderer:
    """Draws text into 1-bit images of height `height`, using a luma bitmap
    font, a BDF/PCF font or a TTF font.
    Precedence: BDF/PCF over TTF over the built-in bitmap font."""

    def __init__(self, width: int, height: int, font_name: str = "cp437",
                 ttf_path: Optional[str] = None, ttf_size: int = 8,
                 ttf_y: int = 0, bdf_path: Optional[str] = None) -> None:
        if font_name not in BITMAP_FONTS:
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

    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    def with_width(self, width: int) -> "TextRenderer":
        """The same fonts, for an area `width` pixels wide (fonts are
        shared, not loaded again)."""
        r = copy.copy(self)
        r.W = width
        return r

    def draw(self, msg: str, min_width: int) -> Img:
        """Draw text in the selected font onto a wide image."""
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
        width = max(min_width, len(msg) * 8 + 8)
        big = Image.new("1", (width, self.H), 0)
        text(ImageDraw.Draw(big), (0, 0),
             prepare_bitmap_text(msg, self.font_name), fill="white",
             font=proportional(BITMAP_FONTS[self.font_name]))
        return big

    def render(self, msg: str) -> Img:
        """Render text centered into a (W, H) image."""
        big = self.draw(msg, self.W)
        box = big.getbbox()
        img = self.blank()
        if box:
            txt = big.crop((box[0], 0, box[2], self.H))
            img.paste(txt, ((self.W - txt.width) // 2, 0))
        return img

    def render_wide(self, msg: str) -> Img:
        """Render text at full width (for scrolling)."""
        big = self.draw(msg, 1)
        box = big.getbbox()
        if not box:
            return Image.new("1", (1, self.H), 0)
        return big.crop((box[0], 0, box[2], self.H))
