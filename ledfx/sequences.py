"""Helpers: scrolling text, and text with entry and exit effects."""
from __future__ import annotations

from typing import Optional, Sequence

from .display import Display, Img
from .effects import run_effect
from .timing import BASE_DELAY


def scroll_text(d: Display, msg: str, delay: float = BASE_DELAY) -> None:
    """Classic marquee: the text scrolls all the way through."""
    img = d.render_wide(msg)
    for off in range(d.W, -img.width - 1, -1):
        f = d.blank()
        f.paste(img, (off, 0))
        d.frame(f, delay)


def display_text(d: Display, msg: str, enter: str = "wipe",
                 leave: Optional[str] = "wipe", pause: float = 1.0,
                 delay: float = BASE_DELAY,
                 current: Optional[Img] = None) -> Img:
    """Parola-style: show text with an entry and an exit effect.
    Returns the image shown last (blank if `leave` is set)."""
    cur = current if current is not None else d.blank()
    new = d.render(msg)
    run_effect(d, enter, cur, new, delay)
    d.hold(pause)
    if leave:
        blank = d.blank()
        run_effect(d, leave, new, blank, delay)
        return blank
    return new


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
    cur = current if current is not None else d.blank()

    # Step 1: blank -> first text
    first = d.render(texts[0])
    run_effect(d, enter, cur, first, delay)
    d.hold(pause)
    cur = first

    # Step 2 (and further): text -> next text
    for msg in texts[1:]:
        nxt = d.render(msg)
        run_effect(d, change, cur, nxt, delay)
        d.hold(pause)
        cur = nxt

    # Last step: text -> blank
    blank = d.blank()
    run_effect(d, leave, cur, blank, delay)
    return blank
