"""Text to image. Knows nothing about hardware, only width and height.

Alignment works like Parola's PA_LEFT / PA_CENTER / PA_RIGHT. Text wider
than the area is cut off: LEFT keeps its start, RIGHT its end, CENTER cuts
both sides equally."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from luma.core.legacy import text
from luma.core.legacy.font import proportional

from .fonts import BITMAP_FONTS, load_bitmap_font, prepare_bitmap_text

Img = Image.Image

LEFT = "left"
CENTER = "center"
RIGHT = "right"
ALIGNMENTS = (LEFT, CENTER, RIGHT)


def check_align(align: str) -> str:
    """Return `align` if valid, else raise ValueError."""
    if align not in ALIGNMENTS:
        raise ValueError(f"align must be one of {ALIGNMENTS}, not {align!r}")
    return align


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

    def layout(self, msg: str, align: str = CENTER) -> RenderedText:
        """Place text in a (W, H) image, aligned left, center or right."""
        check_align(align)
        txt = self.render_wide(msg)
        img = self.blank()
        if txt.getbbox() is None:
            return RenderedText(img, None, 0)
        if align == LEFT:
            x = 0
        elif align == RIGHT:
            x = self.W - txt.width
        else:
            x = (self.W - txt.width) // 2
        img.paste(txt, (x, 0))
        extent = (max(0, x), min(self.W, x + txt.width) - 1)
        return RenderedText(img, extent, txt.width)

    def render(self, msg: str, align: str = CENTER) -> Img:
        """Render text into a (W, H) image (centered by default)."""
        return self.layout(msg, align).image

    def render_wide(self, msg: str) -> Img:
        """Render text at full width (for scrolling)."""
        big = self.draw(msg, 1)
        box = big.getbbox()
        if not box:
            return Image.new("1", (1, self.H), 0)
        return big.crop((box[0], 0, box[2], self.H))
