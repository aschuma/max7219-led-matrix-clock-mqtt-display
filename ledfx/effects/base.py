"""Shared types and helpers for the effects.

Every effect is a transition from image `old` to image `new` on a surface
(`Surface`). Effects only know the surface, never the device: that lets
them run in zones later and be tested without hardware."""
from __future__ import annotations

from typing import Callable, Iterable, Protocol, Tuple

from PIL import Image

Img = Image.Image
Rect = Tuple[int, int, int, int]  # (left, top, right, bottom)


class Surface(Protocol):
    """What an effect needs from its output surface."""
    W: int
    H: int
    contrast: int  # base brightness that fade returns to

    def blank(self) -> Img: ...
    def show(self, img: Img) -> None: ...
    def wait(self, seconds: float) -> None: ...
    def frame(self, img: Img, delay: float) -> None: ...
    def set_contrast(self, level: int) -> None: ...


Effect = Callable[[Surface, Img, Img, float], None]


def mask_from(d: Surface, rects: Iterable[Rect]) -> Img:
    m = Image.new("1", (d.W, d.H), 0)
    for r in rects:
        m.paste(1, r)
    return m


def blend(old: Img, new: Img, mask: Img) -> Img:
    """Show new where mask is set, old elsewhere."""
    return Image.composite(new, old, mask)
