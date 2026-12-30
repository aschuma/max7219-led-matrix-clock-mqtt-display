"""Display: ties a luma device to a text renderer and frame timing.

Effects only use the surface interface (`Surface` in effects/base.py) and
never touch the device directly."""
from __future__ import annotations

import time
from typing import Optional

from PIL import Image, ImageFont

from luma.core.device import device as LumaDevice

from .render import TextRenderer
from .timing import ANIMATION_SPEED, Clock, Pacer, Sleep

Img = Image.Image


class Display:
    def __init__(self, device: LumaDevice, contrast: int = 16,
                 font_name: str = "cp437", ttf_path: Optional[str] = None,
                 ttf_size: int = 8, ttf_y: int = 0,
                 bdf_path: Optional[str] = None,
                 speed: float = ANIMATION_SPEED, *,
                 clock: Clock = time.monotonic,
                 sleep: Sleep = time.sleep) -> None:
        if speed <= 0:
            raise ValueError("speed must be greater than 0")
        self.device: LumaDevice = device
        self.W: int = device.width
        self.H: int = device.height
        self.speed: float = speed
        self.contrast: int = contrast
        self.renderer = TextRenderer(self.W, self.H, font_name=font_name,
                                     ttf_path=ttf_path, ttf_size=ttf_size,
                                     ttf_y=ttf_y, bdf_path=bdf_path)
        self._sleep: Sleep = sleep
        self._pacer = Pacer(clock=clock, sleep=sleep)
        device.contrast(contrast)

    # ---------------------------------------------- surface interface ---
    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    def show(self, img: Img) -> None:
        """Show an image immediately, without waiting."""
        self.device.display(img)

    def wait(self, seconds: float) -> None:
        """Wait an animation delay, scaled by the speed."""
        self._pacer.wait(seconds / self.speed)

    def frame(self, img: Img, delay: float) -> None:
        # Note the time before sending: sending is part of the delay
        started = self._pacer.now()
        self.show(img)
        self._pacer.wait(delay / self.speed, started)

    def set_contrast(self, level: int) -> None:
        """Set the device brightness (for fade). `self.contrast` stays the
        base level that effects return to."""
        self.device.contrast(level)

    def hold(self, seconds: float) -> None:
        """Keep the current image for `seconds` (not scaled by speed)."""
        self._sleep(seconds)
        self._pacer.reset()

    # ---------------------------------------------------------- text ---
    def render(self, msg: str) -> Img:
        """Render text centered into a (W, H) image."""
        return self.renderer.render(msg)

    def render_wide(self, msg: str) -> Img:
        """Render text at full width (for scrolling)."""
        return self.renderer.render_wide(msg)

    # Compatibility with the old Display class from led_effects.py
    def _draw(self, msg: str, min_width: int) -> Img:
        return self.renderer.draw(msg, min_width)

    @property
    def font_name(self) -> str:
        return self.renderer.font_name

    @property
    def ttf(self) -> Optional[ImageFont.FreeTypeFont]:
        return self.renderer.ttf

    @property
    def bdf(self) -> Optional[ImageFont.ImageFont]:
        return self.renderer.bdf

    @property
    def bdf_height(self) -> int:
        return self.renderer.bdf_height

    @property
    def ttf_y(self) -> int:
        return self.renderer.ttf_y
