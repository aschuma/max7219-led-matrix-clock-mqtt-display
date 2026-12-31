# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Display: ties a luma device to a text renderer and frame timing, and
plays effect steps in blocking mode.

Effects only yield steps (effects/base.py) and never touch the device.
For non-blocking playback see engine.Animator."""
from __future__ import annotations

import time
from typing import Iterable, Optional, Sequence

from PIL import Image, ImageFont

from luma.core.device import device as LumaDevice

from .effects.base import Step
from .render import CENTER, TextRenderer
from .timing import ANIMATION_SPEED, Clock, Pacer, Sleep
from .fonts import ParolaFont
from .sprites import Sprite
from .transform import ZoneLook

Img = Image.Image


class Display:
    def __init__(self, device: LumaDevice, contrast: int = 16,
                 font_name: str = "cp437", ttf_path: Optional[str] = None,
                 ttf_size: int = 8, ttf_y: int = 0,
                 bdf_path: Optional[str] = None,
                 speed: float = ANIMATION_SPEED, *,
                 parola_font: Optional[ParolaFont] = None,
                 char_spacing: int = 1,
                 clock: Clock = time.monotonic,
                 sleep: Sleep = time.sleep) -> None:
        if speed <= 0:
            raise ValueError("speed must be greater than 0")
        self.device: LumaDevice = device
        self.W: int = device.width
        self.H: int = device.height
        self.speed: float = speed
        self.contrast: int = contrast
        self.owns_contrast: bool = True   # the Display is the whole device
        # invert / flip_ud / flip_lr for everything shown (Parola's
        # setInvert and setZoneEffect on a single zone)
        self.look = ZoneLook()
        # sprites for the "sprite" effect (set_sprite_data)
        self.sprite_in: Optional[Sprite] = None
        self.sprite_out: Optional[Sprite] = None
        self.renderer = TextRenderer(self.W, self.H, font_name=font_name,
                                     ttf_path=ttf_path, ttf_size=ttf_size,
                                     ttf_y=ttf_y, bdf_path=bdf_path,
                                     parola_font=parola_font,
                                     char_spacing=char_spacing)
        self._clock: Clock = clock
        self._sleep: Sleep = sleep
        self._pacer = Pacer(clock=clock, sleep=sleep)
        device.contrast(contrast)

    # ------------------------------------------------------- canvas ---
    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    def play(self, steps: Iterable[Step]) -> None:
        """Play effect steps now and return when they are done."""
        for step in steps:
            started = self._pacer.now()
            if step.image is not None:
                self.show(step.image)
            if step.contrast is not None:
                self.set_contrast(step.contrast)
            self._pacer.wait(step.delay / self.speed, started)

    # ------------------------------------------------- direct output ---
    def show(self, img: Img) -> None:
        """Show an image immediately, without waiting."""
        self.device.display(self.look.apply(img))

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
    def set_sprite_data(self, sprite_in: Optional[Sprite],
                        sprite_out: Optional[Sprite] = None) -> None:
        """Parola's setSpriteData(): sprites for the "sprite" effect
        (sprite_out defaults to sprite_in)."""
        self.sprite_in = sprite_in
        self.sprite_out = sprite_out or sprite_in

    def add_char(self, char: str, glyph: Sequence[int]) -> None:
        """Parola's addChar(), see TextRenderer.add_char."""
        self.renderer.add_char(char, glyph)

    def add_chars(self, glyphs: "dict[str, Sequence[int]]") -> None:
        for char, glyph in glyphs.items():
            self.renderer.add_char(char, glyph)

    def del_char(self, char: str) -> bool:
        return self.renderer.del_char(char)

    def set_char_spacing(self, columns: int) -> None:
        self.renderer.set_char_spacing(columns)

    def render(self, msg: str, align: str = CENTER) -> Img:
        """Render text into a (W, H) image, centered by default."""
        return self.renderer.render(msg, align)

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
