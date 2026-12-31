# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Blocking helpers: scrolling text, and text with entry and exit effects.

display_text and display_sequence queue messages on an engine.Animator and
run it until done, so they behave exactly like the non-blocking engine."""
from __future__ import annotations

from typing import Optional, Sequence

from .display import Display, Img
from .effects.base import Canvas, Step, Steps
from .engine import Animator, Message
from .timing import BASE_DELAY


def marquee(d: Canvas, img: Img, delay: float = BASE_DELAY) -> Steps:
    """Steps that scroll a wide image from right to left all the way
    through the canvas."""
    for off in range(d.W, -img.width - 1, -1):
        f = d.blank()
        f.paste(img, (off, 0))
        yield Step(f, delay)


def scroll_text(d: Display, msg: str, delay: float = BASE_DELAY) -> None:
    """Classic marquee: the text scrolls all the way through."""
    d.play(marquee(d, d.render_wide(msg), delay))


def _run(d: Display, messages: Sequence[Message],
         current: Optional[Img]) -> Img:
    anim = Animator.for_display(d, max_queue=None, image=current)
    anim.zones[0].look = d.look
    anim.zones[0].sprites = (d.sprite_in, d.sprite_out)
    for m in messages:
        anim.post(m)
    anim.run_until_done()
    return anim.zones[0].image


def display_text(d: Display, msg: str, enter: str = "wipe",
                 leave: Optional[str] = "wipe", pause: float = 1.0,
                 delay: float = BASE_DELAY,
                 current: Optional[Img] = None) -> Img:
    """Parola-style: show text with an entry and an exit effect.
    Returns the image shown last (blank if `leave` is set)."""
    return _run(d, [Message(msg, enter, leave or None, pause, delay)],
                current)


def display_sequence(d: Display, texts: Sequence[str], enter: str = "wipe",
                     change: Optional[str] = None,
                     leave: Optional[str] = None, pause: float = 1.0,
                     delay: float = BASE_DELAY,
                     current: Optional[Img] = None) -> Img:
    """Play a sequence of texts in separate steps:

        1. blank    -> text 1          (effect `enter`)
        2. text 1   -> text 2          (effect `change`, per further text)
        3. last     -> blank           (effect `leave`)

    `change` and `leave` default to the same effect as `enter`.
    With two texts that is exactly three steps. Returns the blank image.
    """
    if not texts:
        raise ValueError("at least one text is required")
    change = change or enter
    leave = leave or enter
    messages = [
        Message(t, enter if i == 0 else change,
                leave if i == len(texts) - 1 else None, pause, delay)
        for i, t in enumerate(texts)]
    return _run(d, messages, current)
