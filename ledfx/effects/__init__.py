"""Effect registry and dispatch.

Effect names follow Parola where an effect has a Parola counterpart
(see docs/parola-port-plan.md, phase 7). Old names keep working through
ALIASES; each one logs a warning the first time it is used."""
from __future__ import annotations

import logging
import random
from typing import Dict, Set, Tuple

from ..timing import BASE_DELAY
from .base import Effect, Img, Rect, Surface, blend, mask_from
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


def run_effect(d: Surface, name: str, old: Img, new: Img,
               delay: float = BASE_DELAY) -> None:
    """Play effect `name`; "random" picks one at random."""
    if name == "random":
        name = random.choice(list(EFFECTS))
    EFFECTS[resolve_effect(name)](d, old, new, delay)


# Old Python names, for code that imports the functions directly
slice_ = mesh
push_left, push_right = scroll_left, scroll_right
push_up, push_down = scroll_up, scroll_down
scan_horiz, scan_vert = wipe_cursor, wipe_cursor_down

__all__ = [
    "ALIASES", "EFFECTS", "Effect", "Img", "Rect", "Surface", "blend",
    "mask_from", "resolve_effect", "run_effect",
    "print_", "wipe", "wipe_right_to_left", "wipe_up", "wipe_down",
    "wipe_cursor", "wipe_cursor_down", "opening", "closing",
    "scroll_left", "scroll_right", "scroll_up", "scroll_down",
    "mesh", "blinds", "dissolve", "random_dots", "fade", "checker",
    "interlace",
    # old names
    "slice_", "push_left", "push_right", "push_up", "push_down",
    "scan_horiz", "scan_vert",
]
