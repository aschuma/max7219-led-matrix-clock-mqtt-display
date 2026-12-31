# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Effect registry and dispatch.

Effect names follow Parola where an effect has a Parola counterpart
(see docs/parola-port-plan.md, phase 7). Old names keep working through
ALIASES; each one logs a warning the first time it is used.

Effects are generators of `Step`s (see base.py). `run_effect` plays one
on a Display and blocks; `engine.Animator` plays them without blocking.

EFFECT_INFO describes each effect: its entry and its exit (the same
function for most; the Parola effects in parola.py have their own exit),
its category and whether it changes the brightness."""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass, replace
from typing import Callable, Dict, Optional, Protocol, Set, Tuple

from ..timing import BASE_DELAY
from .base import (Canvas, Effect, Img, Rect, Step, Steps, Surface, blend,
                   mask_from)
from .misc import (blinds, checker, dissolve, fade, interlace, mesh,
                   random_dots)
from . import parola
from .openclose import closing, opening
from .parola import exit_then_enter, no_effect, two_way
from .scroll import scroll_down, scroll_left, scroll_right, scroll_up
from .wipe import (print_, wipe, wipe_cursor, wipe_cursor_down, wipe_down,
                   wipe_right_to_left, wipe_up)

log = logging.getLogger("ledfx")


@dataclass(frozen=True)
class EffectInfo:
    """What an effect is and how to run it.

    enter:          blank -> text
    exit:           text -> blank
    change:         old text -> new text: `enter` if it blends the two,
                    else `exit` followed by `enter`
    category:       group, like Parola's ENA_* switches
    uses_contrast:  changes the brightness (only on a zone covering the
                    whole display; elsewhere it dithers)
    in_random:      may be picked by "random"
    speed:          speed factor of this effect everywhere (2.0 = twice
                    as fast), on top of the zone's speed; see
                    set_effect_speed
    """
    name: str
    enter: Effect
    exit: Effect
    category: str
    uses_contrast: bool = False
    in_random: bool = True
    speed: float = 1.0

    @property
    def change(self) -> Effect:
        if self.enter is self.exit:
            return self.enter
        return exit_then_enter(self.enter, self.exit)

    @property
    def description(self) -> str:
        return (self.enter.__doc__ or "").strip().split("\n")[0]


def _same(name: str, effect: Effect, category: str, **kw: bool
          ) -> EffectInfo:
    return EffectInfo(name, effect, effect, category, **kw)


def _pair(name: str, category: str, **kw: bool) -> EffectInfo:
    enter = getattr(parola, f"{name}_in")
    exit_ = getattr(parola, f"{name}_out")
    return EffectInfo(name, enter, exit_, category, **kw)


EFFECT_INFO: Dict[str, EffectInfo] = {i.name: i for i in [
    _same("print", print_, "basic"),
    _same("wipe", wipe, "wipe"),
    _same("wipe_rl", wipe_right_to_left, "wipe"),
    _same("wipe_up", wipe_up, "wipe"),
    _same("wipe_down", wipe_down, "wipe"),
    _same("wipe_cursor", wipe_cursor, "wipe"),
    _same("wipe_cursor_down", wipe_cursor_down, "wipe"),
    _same("opening", opening, "open_close"),
    _same("closing", closing, "open_close"),
    _pair("opening_cursor", "open_close"),
    _pair("closing_cursor", "open_close"),
    _same("scroll_left", scroll_left, "scroll"),
    _same("scroll_right", scroll_right, "scroll"),
    _same("scroll_up", scroll_up, "scroll"),
    _same("scroll_down", scroll_down, "scroll"),
    _pair("scroll_up_left", "diagonal"),
    _pair("scroll_up_right", "diagonal"),
    _pair("scroll_down_left", "diagonal"),
    _pair("scroll_down_right", "diagonal"),
    _pair("scan_horiz", "scan"),
    _pair("scan_horizx", "scan"),
    _pair("scan_vert", "scan"),
    _pair("scan_vertx", "scan"),
    _pair("grow_up", "grow"),
    _pair("grow_down", "grow"),
    _pair("slice", "slice"),
    _pair("sprite", "sprite", in_random=False),     # needs sprite data
    _same("mesh", mesh, "mesh"),
    _same("blinds", blinds, "blinds"),
    _same("dissolve", dissolve, "dissolve"),
    _same("random_dots", random_dots, "dissolve"),
    _same("fade", fade, "fade", uses_contrast=True),
    _same("checker", checker, "mesh"),
    _same("interlace", interlace, "blinds"),
    _same("no_effect", no_effect, "basic", in_random=False),
]}

# name -> effect function. Effects with their own exit are one function
# that picks the exit when old shows something and new is blank.
EFFECTS: Dict[str, Effect] = {
    name: info.enter if info.enter is info.exit
    else two_way(info.enter, info.exit)
    for name, info in EFFECT_INFO.items()}

# Old name -> (current name, note). Aliases are not picked by "random".
ALIASES: Dict[str, Tuple[str, str]] = {
    "push_left": ("scroll_left", "renamed to match Parola"),
    "push_right": ("scroll_right", "renamed to match Parola"),
    "push_up": ("scroll_up", "renamed to match Parola"),
    "push_down": ("scroll_down", "renamed to match Parola"),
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


def effect_info(name: str) -> EffectInfo:
    """The EffectInfo for `name` (old names allowed); "random" picks one
    at random (not no_effect). Raises KeyError for unknown names."""
    if name == "random":
        name = random.choice([n for n, i in EFFECT_INFO.items()
                              if i.in_random])
    return EFFECT_INFO[resolve_effect(name)]


def set_effect_speed(name: str, speed: float) -> None:
    """Make effect `name` faster (> 1) or slower (< 1) wherever it runs,
    e.g. set_effect_speed("slice", 2.0)."""
    if speed <= 0:
        raise ValueError("speed must be greater than 0")
    info = effect_info(name)
    EFFECT_INFO[info.name] = replace(info, speed=speed)


def get_effect(name: str, exiting: Optional[bool] = None) -> Effect:
    """The effect for `name` (old names allowed); "random" picks one at
    random. exiting=True/False: the exit or the entry implementation;
    None: one function that decides from the images. Raises KeyError for
    unknown names."""
    info = effect_info(name)
    if exiting is None:
        return EFFECTS[info.name]
    return info.exit if exiting else info.enter


class Player(Canvas, Protocol):
    """A canvas that can also play steps (Display does)."""

    def play(self, steps: Steps) -> None: ...


def run_effect(d: Player, name: str, old: Img, new: Img,
               delay: float = BASE_DELAY,
               exiting: Optional[bool] = None) -> None:
    """Play effect `name` on `d` and return when it is done.
    "random" picks one at random; see get_effect for `exiting`. The
    effect's speed (set_effect_speed) scales `delay`."""
    info = effect_info(name)
    d.play(get_effect(info.name, exiting)(d, old, new, delay / info.speed))


BlockingEffect = Callable[..., None]


def blocking(effect: Effect) -> BlockingEffect:
    """Wrap a generator effect into a function that plays it at once, like
    the effect functions before phase 1: `blocking(wipe)(d, old, new)`."""
    name = next((name for name, registered in EFFECTS.items()
                 if registered is effect), None)

    def run(d: Player, old: Img, new: Img, delay: float = BASE_DELAY) -> None:
        speed = EFFECT_INFO[name].speed if name is not None else 1.0
        d.play(effect(d, old, new, delay / speed))
    run.__name__ = getattr(effect, "__name__", "effect")
    run.__doc__ = effect.__doc__
    return run


def legacy_dissolve(d: Player, old: Img, new: Img, delay: float = BASE_DELAY,
                    step: Optional[int] = None) -> None:
    """dissolve() of the old modules. It is Parola's dissolve now; `step`
    belonged to the pixel dissolve, so passing it still runs that one
    (deprecated: call random_dots)."""
    if step is None:
        run_effect(d, "dissolve", old, new, delay)
    else:
        if "dissolve(step)" not in _warned:
            _warned.add("dissolve(step)")
            log.warning("dissolve(step=...) is deprecated, use random_dots")
        d.play(random_dots(d, old, new, delay / EFFECT_INFO["random_dots"].speed,
                           step))


# Functions for the two-way Parola effects, by name
opening_cursor = EFFECTS["opening_cursor"]
closing_cursor = EFFECTS["closing_cursor"]
scroll_up_left = EFFECTS["scroll_up_left"]
scroll_up_right = EFFECTS["scroll_up_right"]
scroll_down_left = EFFECTS["scroll_down_left"]
scroll_down_right = EFFECTS["scroll_down_right"]
scan_horiz = EFFECTS["scan_horiz"]
scan_horizx = EFFECTS["scan_horizx"]
scan_vert = EFFECTS["scan_vert"]
scan_vertx = EFFECTS["scan_vertx"]
grow_up = EFFECTS["grow_up"]
grow_down = EFFECTS["grow_down"]
slice_ = EFFECTS["slice"]
sprite = EFFECTS["sprite"]

# Old Python names, for code that imports the functions directly
push_left, push_right = scroll_left, scroll_right
push_up, push_down = scroll_up, scroll_down

__all__ = [
    "ALIASES", "EFFECTS", "BlockingEffect", "Canvas", "Effect", "Img",
    "Player", "Rect", "Step", "Steps", "Surface", "blend", "blocking",
    "get_effect", "mask_from", "resolve_effect", "run_effect",
    "print_", "wipe", "wipe_right_to_left", "wipe_up", "wipe_down",
    "wipe_cursor", "wipe_cursor_down", "opening", "closing",
    "scroll_left", "scroll_right", "scroll_up", "scroll_down",
    "mesh", "blinds", "dissolve", "random_dots", "fade", "checker",
    "interlace", "no_effect", "opening_cursor", "closing_cursor",
    "scroll_up_left", "scroll_up_right", "scroll_down_left",
    "scroll_down_right", "scan_horiz", "scan_horizx", "scan_vert",
    "scan_vertx", "grow_up", "grow_down", "slice_", "sprite",
    "EFFECT_INFO", "EffectInfo", "effect_info", "two_way",
    "set_effect_speed",
    # old names
    "push_left", "push_right", "push_up", "push_down",
]
