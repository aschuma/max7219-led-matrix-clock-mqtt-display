# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Working without hardware: virtual clock, recording device, GIF export.

Example:
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    d = Display(dev, clock=clock, sleep=clock.sleep)
    run_effect(d, "wipe", d.blank(), d.render("Hallo"))
    save_gif(dev.frames, "wipe.gif")

With FakeClock everything runs instantly; the frame timestamps still
match the timing on real hardware."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from luma.core.device import dummy

Img = Image.Image


@dataclass
class FakeClock:
    """Virtual clock: sleep() only advances the time."""
    now: float = 0.0
    slept: List[float] = field(default_factory=list)

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += max(0.0, seconds)

    def advance(self, seconds: float) -> None:
        self.now += seconds


class RecordingDevice(dummy):
    """luma pseudo-device that records every frame with a timestamp.

    frames:    list of (time, image, brightness), also for brightness changes
    images:    only the images shown via display(), in order
    contrasts: list of (time, brightness) for all contrast() calls
    visible:   False between hide() and show()
    `display_cost` simulates render/send time per frame (FakeClock only)."""

    def __init__(self, width: int = 64, height: int = 8,
                 clock: Optional[FakeClock] = None,
                 display_cost: float = 0.0) -> None:
        super().__init__(width=width, height=height, mode="1")
        self.clock = clock
        self.display_cost = display_cost
        self.level: int = 255
        self.frames: List[Tuple[float, Img, int]] = []
        self.contrasts: List[Tuple[float, int]] = []
        self.images: List[Img] = []
        self.visible: bool = True        # False after hide() (shutdown)

    def _now(self) -> float:
        return self.clock() if self.clock is not None else 0.0

    def display(self, image: Img) -> None:
        super().display(image)
        shown = self.image.copy()
        self.images.append(shown)
        self.frames.append((self._now(), shown, self.level))
        if self.clock is not None and self.display_cost:
            self.clock.advance(self.display_cost)

    def hide(self) -> None:
        self.visible = False

    def show(self) -> None:
        self.visible = True

    def contrast(self, level: int) -> None:
        self.level = level
        self.contrasts.append((self._now(), level))
        # Record brightness changes as frames of their own (for fade in GIFs)
        if self.image is not None:
            self.frames.append((self._now(), self.image.copy(), level))


def led_image(img: Img, level: int = 255, scale: int = 8,
              max_level: int = 255) -> Img:
    """Paint a 1-bit image as an LED matrix (round red dots)."""
    w, h = img.size
    out = Image.new("RGB", (w * scale, h * scale), (20, 20, 20))
    draw = ImageDraw.Draw(out)
    k = 0.15 + 0.85 * min(1.0, level / max(1, max_level))
    on = (int(255 * k), int(40 * k), int(30 * k))
    off = (45, 25, 25)
    pad = max(1, scale // 8)
    px = img.load()
    for y in range(h):
        for x in range(w):
            box = (x * scale + pad, y * scale + pad,
                   (x + 1) * scale - pad - 1, (y + 1) * scale - pad - 1)
            draw.ellipse(box, fill=on if px[x, y] else off)
    return out


def save_gif(frames: Sequence[Tuple[float, Img, int]], path: str,
             scale: int = 8, end_hold: float = 1.0,
             max_level: int = 16) -> None:
    """Save recorded frames as an animated GIF.
    Each frame's duration comes from the timestamps."""
    if not frames:
        raise ValueError("no frames")
    pics: List[Img] = []
    durations: List[int] = []
    for i, (t, img, level) in enumerate(frames):
        nxt = frames[i + 1][0] if i + 1 < len(frames) else t + end_hold
        ms = int(round((nxt - t) * 1000))
        if ms <= 0 and pics:
            continue  # same instant: only the last state counts
        pics.append(led_image(img, level, scale, max_level))
        durations.append(max(20, ms))
    pics[0].save(path, save_all=True, append_images=pics[1:],
                 duration=durations, loop=0, optimize=False)
