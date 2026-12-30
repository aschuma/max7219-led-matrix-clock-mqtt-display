"""Effect registry and dispatch.

Effect names follow Parola where an effect has a Parola counterpart
(see docs/parola-port-plan.md, phase 7). Old names keep working through
ALIASES; each one logs a warning the first time it is used.

Effects are generators of `Step`s (see base.py). `run_effect` plays one
on a Display and blocks; `engine.Animator` plays them without blocking."""
from __future__ import annotations

import logging
import random
from typing import Callable, Dict, Protocol, Set, Tuple

from ..timing import BASE_DELAY
from .base import (Canvas, Effect, Img, Rect, Step, Steps, Surface, blend,
                   mask_from)
from .misc import (blinds, checker, dissolve, fade, interlace, mesh,
                   random_dots)
from .openclose import closing, opening
from .scroll import scroll_down, scroll_left, scroll_right, scroll_up
from .wipe import (print_, wipe, wipe_cursor, wipe_cursor_down, wipe_down,
                   wipe_right_to_left, wipe_up)

log = logging.getLogger("ledfx")

EFFECTS: Dict[str, Effect] = {
    "print": print_,
    "wipe": wipe,
    "wipe_rl": wipe_right_to_left,
    "wipe_up": wipe_up,
    "wipe_down": wipe_down,
    "wipe_cursor": wipe_cursor,
    "wipe_cursor_down": wipe_cursor_down,
    "opening": opening,
    "closing": closing,
    "scroll_left": scroll_left,
    "scroll_right": scroll_right,
    "scroll_up": scroll_up,
    "scroll_down": scroll_down,
    "mesh": mesh,
    "blinds": blinds,
    "dissolve": dissolve,
    "random_dots": random_dots,
    "fade": fade,
    "checker": checker,
    "interlace": interlace,
}

# Old name -> (current name, note). Aliases are not picked by "random".
ALIASES: Dict[str, Tuple[str, str]] = {
    "push_left": ("scroll_left", "renamed to match Parola"),
    "push_right": ("scroll_right", "renamed to match Parola"),
    "push_up": ("scroll_up", "renamed to match Parola"),
    "push_down": ("scroll_down", "renamed to match Parola"),
    # Temporary until Parola's real versions exist (plan, phase 8)
    "slice": ("mesh", "the old 'slice' was Parola's MESH; "
                      "'slice' will become Parola's SLICE"),
    "scan_horiz": ("wipe_cursor", "will become Parola's SCAN_HORIZ"),
    "scan_vert": ("wipe_cursor_down", "will become Parola's SCAN_VERT"),
}

_warned: Set[str] = set()


def resolve_effect(name: str) -> str:
    """Return the registered name for `name`, following ALIASES.
    Raises KeyError for unknown names."""
    if name in EFFECTS:
        return name
    if name in ALIASES:
        target, note = ALIASES[name]
        if name not in _warned:
            _warned.add(name)
            log.warning("effect '%s' is deprecated, use '%s' (%s)",
                        name, target, note)
        return target
    raise KeyError(name)


def get_effect(name: str) -> Effect:
    """The effect for `name` (old names allowed); "random" picks one of
    EFFECTS at random. Raises KeyError for unknown names."""
    if name == "random":
        name = random.choice(list(EFFECTS))
    return EFFECTS[resolve_effect(name)]


class Player(Canvas, Protocol):
    """A canvas that can also play steps (Display does)."""

    def play(self, steps: Steps) -> None: ...


def run_effect(d: Player, name: str, old: Img, new: Img,
               delay: float = BASE_DELAY) -> None:
    """Play effect `name` on `d` and return when it is done.
    "random" picks one at random."""
    d.play(get_effect(name)(d, old, new, delay))


BlockingEffect = Callable[..., None]


def blocking(effect: Effect) -> BlockingEffect:
    """Wrap a generator effect into a function that plays it at once, like
    the effect functions before phase 1: `blocking(wipe)(d, old, new)`."""
    def run(d: Player, old: Img, new: Img, delay: float = BASE_DELAY) -> None:
        d.play(effect(d, old, new, delay))
    run.__name__ = getattr(effect, "__name__", "effect")
    run.__doc__ = effect.__doc__
    return run


# Old Python names, for code that imports the functions directly
slice_ = mesh
push_left, push_right = scroll_left, scroll_right
push_up, push_down = scroll_up, scroll_down
scan_horiz, scan_vert = wipe_cursor, wipe_cursor_down

__all__ = [
    "ALIASES", "EFFECTS", "BlockingEffect", "Canvas", "Effect", "Img",
    "Player", "Rect", "Step", "Steps", "Surface", "blend", "blocking",
    "get_effect", "mask_from", "resolve_effect", "run_effect",
    "print_", "wipe", "wipe_right_to_left", "wipe_up", "wipe_down",
    "wipe_cursor", "wipe_cursor_down", "opening", "closing",
    "scroll_left", "scroll_right", "scroll_up", "scroll_down",
    "mesh", "blinds", "dissolve", "random_dots", "fade", "checker",
    "interlace",
    # old names
    "slice_", "push_left", "push_right", "push_up", "push_down",
    "scan_horiz", "scan_vert",
]
