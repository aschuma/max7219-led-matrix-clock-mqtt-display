"""Effect registry and dispatch."""
from __future__ import annotations

import random
from typing import Dict

from ..timing import BASE_DELAY
from .base import Effect, Img, Rect, Surface, blend, mask_from
from .misc import blinds, dissolve, fade, mesh, slice_
from .openclose import closing, opening
from .scan import scan_horiz, scan_vert, wipe_cursor
from .scroll import push_down, push_left, push_right, push_up
from .wipe import (print_, wipe, wipe_down, wipe_right_to_left,
                   wipe_up)

EFFECTS: Dict[str, Effect] = {
    "print": print_,
    "wipe": wipe,
    "wipe_rl": wipe_right_to_left,
    "wipe_up": wipe_up,
    "wipe_down": wipe_down,
    "wipe_cursor": wipe_cursor,
    "opening": opening,
    "closing": closing,
    "scan_horiz": scan_horiz,
    "scan_vert": scan_vert,
    "blinds": blinds,
    "mesh": mesh,
    "slice": slice_,
    "push_left": push_left,
    "push_right": push_right,
    "push_up": push_up,
    "push_down": push_down,
    "dissolve": dissolve,
    "fade": fade,
}


def run_effect(d: Surface, name: str, old: Img, new: Img,
               delay: float = BASE_DELAY) -> None:
    """Play effect `name`; "random" picks one at random."""
    if name == "random":
        name = random.choice(list(EFFECTS))
    EFFECTS[name](d, old, new, delay)


__all__ = [
    "EFFECTS", "Effect", "Img", "Rect", "Surface", "blend", "mask_from",
    "run_effect",
    "print_", "wipe", "wipe_right_to_left", "wipe_up", "wipe_down",
    "wipe_cursor", "opening", "closing", "scan_horiz", "scan_vert",
    "blinds", "mesh", "slice_", "push_left", "push_right", "push_up",
    "push_down", "dissolve", "fade",
]
