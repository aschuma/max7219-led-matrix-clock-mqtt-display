# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Animation timing."""
from __future__ import annotations

import time
from typing import Callable, Optional

# Speed of all animations (effects and scrolling):
#   1.0 = normal, 2.0 = twice as fast, 0.5 = half as fast.
# Pauses between texts (pause=...) are not affected.
ANIMATION_SPEED: float = 2.0

# Base delay per animation step in seconds (at ANIMATION_SPEED = 1.0).
BASE_DELAY: float = 0.03

Clock = Callable[[], float]
Sleep = Callable[[float], None]


class Pacer:
    """Times frames against fixed deadlines instead of `sleep(delay)` after
    each frame. The time spent rendering and sending a frame is taken off
    the wait instead of adding up (like `_lastRunTime` in Parola).

    If the last deadline is more than `resync` seconds in the past (e.g.
    after a pause, or the caller doing other work), timing starts over, so
    missed frames are not rushed through to catch up."""

    def __init__(self, clock: Clock = time.monotonic,
                 sleep: Sleep = time.sleep, resync: float = 0.1) -> None:
        self._clock = clock
        self._sleep = sleep
        self._resync = resync
        self._due: Optional[float] = None

    def now(self) -> float:
        return self._clock()

    def wait(self, seconds: float, started: Optional[float] = None) -> None:
        """Wait until `seconds` after the previous deadline.

        `started`: when the current frame began. If timing starts over, the
        time this frame took already counts towards the wait."""
        now = self._clock()
        rest = self.plan(seconds, now, started) - now
        if rest > 0:
            self._sleep(rest)

    def plan(self, seconds: float, now: float,
             started: Optional[float] = None) -> float:
        """Set and return the next deadline without sleeping (for callers
        that do their own waiting, like engine.Animator)."""
        if self._due is None or now > self._due + self._resync:
            self._due = now if started is None else started
        self._due += seconds
        return self._due

    @property
    def due(self) -> Optional[float]:
        """The current deadline, or None after reset()."""
        return self._due

    def shift(self, seconds: float) -> None:
        """Move the current deadline by `seconds` (e.g. after a suspend)."""
        if self._due is not None:
            self._due += seconds

    def reset(self) -> None:
        """The next frame starts the timing over."""
        self._due = None
