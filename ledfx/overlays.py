# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
"""Overlays: something drawn over a zone on its own schedule, whatever
the zone shows or animates below it.

An overlay has two methods:
    advance() -> float   look at the time, decide what to draw from now
                         on and return the seconds until that changes
    __call__(image)      the zone's image with the overlay drawn in (a
                         new image; `image` itself must stay as it is)
Attach it with Animator.set_overlay(zone, overlay). Only advance() reads
the time, so what is drawn and when it changes next always belong to the
same moment.

Example, a clock whose colon blinks without the text ever changing:
    anim.post(Message("12:34"), zone=0)
    anim.set_overlay(0, Blink([(17, 0, 18, 8)]))    # the colon's column
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Iterable, List, Protocol

from .effects.base import Img, Rect


class Overlay(Protocol):
    def advance(self) -> float: ...

    def __call__(self, image: Img) -> Img: ...


class Blink:
    """Blanks `rects` (zone coordinates) in the second half of every
    second, e.g. the colon of a clock.

    enabled: False shows the zone as it is (set it back to True and the
             zone's `dirty` flag to redraw at once)
    now:     returns the current time (for tests)
    """

    def __init__(self, rects: Iterable[Rect],
                 now: Callable[[], datetime] = datetime.now) -> None:
        self.rects: List[Rect] = list(rects)
        self.now = now
        self.enabled = True
        self.dark = False

    def advance(self) -> float:
        microsecond = self.now().microsecond
        self.dark = microsecond >= 500_000
        return (500_000 - microsecond % 500_000) / 1_000_000

    def __call__(self, image: Img) -> Img:
        if not (self.enabled and self.dark):
            return image
        image = image.copy()
        for rect in self.rects:
            image.paste(0, rect)
        return image
