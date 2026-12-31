# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Text sources: give a zone new text whenever it has nothing else to do.

A source is any callable returning a Message or None (keep the current
text). Attach it with Animator.set_source(zone, source).

Example, a clock on modules 0-4 and messages on 5-7:
    anim = Animator(device, zones=[(0, 4), (5, 7)])
    anim.set_source(0, ClockSource("%H:%M", effect="scroll_up", blink=":"))
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Optional

from .effects import resolve_effect
from .engine import Message
from .render import hidden
from .timing import BASE_DELAY


class ClockSource:
    """The current time as text.

    The text is checked whenever the zone is idle. When only the seconds
    changed (e.g. with fmt "%H:%M:%S"), the new text is printed without an
    effect; when the minute changed, `effect` is used. The first text is
    printed, and so is the time when it returns after the zone has shown
    something else (a posted message, clear(), ...).

    fmt:    strftime format, e.g. "%H:%M" or "%H:%M:%S"
    effect: entry effect for a new minute, e.g. "scroll_up" or "random"
    blink:  characters that blink (dark in the second half of every
            second), e.g. ":"; they keep their width, so the digits do
            not move, also with proportional fonts. "" = no blinking.
    now:    returns the current time (for tests)
    """

    def __init__(self, fmt: str = "%H:%M", effect: str = "scroll_up",
                 align: Optional[str] = None, delay: float = BASE_DELAY,
                 blink: str = "",
                 now: Callable[[], datetime] = datetime.now) -> None:
        if effect != "random":
            resolve_effect(effect)
        self.blink = blink
        self.fmt = fmt
        self.effect = effect
        self.align = align
        self.delay = delay
        self.now = now
        self._text: Optional[str] = None
        self._minute: Optional[str] = None
        self._asked: Optional[datetime] = None

    def next_delay(self) -> float:
        """Seconds until the text can change next: the next full second,
        or half second with blinking. Counted from the time the text was
        last made for: asked just before a change, the text is still the
        old one, and a later time here would skip the change."""
        interval = 500_000 if self.blink else 1_000_000
        asked = self._asked or self.now()
        return (interval - asked.microsecond % interval) / 1_000_000

    def refresh(self) -> None:
        """The zone has shown something else: give the text again, printed
        without an effect."""
        self._text = None

    def __call__(self) -> Optional[Message]:
        t = self._asked = self.now()
        text = t.strftime(self.fmt)
        if self.blink and t.microsecond >= 500_000:
            text = hidden(text, self.blink)
        if text == self._text:
            return None
        minute = t.strftime("%Y%m%d%H%M")
        effect = "print"
        if self._minute is not None and minute != self._minute:
            effect = self.effect
        self._text, self._minute = text, minute
        return Message(text, effect, pause=0, delay=self.delay,
                       align=self.align)
