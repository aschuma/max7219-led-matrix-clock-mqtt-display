# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Non-blocking animation engine with zones, modelled on Parola's
displayAnimate().

Usage:
    anim = Animator(device, zones=[(0, 4), (5, 7)])   # modules 0-4, 5-7
    anim.post(Message("12:34"), zone=0)
    anim.post(Message("Hello", effect_in="wipe", effect_out="scroll_up"),
              zone=1)
    while True:
        anim.tick()                  # returns at once, never sleeps
        ...                          # other work
        anim.wait_for_work(0.05)     # sleep until the next frame is due

How it works:
- The display is split into zones of whole modules (8 columns each).
  Without `zones`, one zone covers the whole display. Parola-style
  `begin(n)` and `set_zone(z, start, end)` work too.
- Text is aligned per message or per zone (left, center, right). Text
  wider than its zone is cut off, or with overflow="scroll" scrolls in
  from the right until its end is visible (then pause and effect_out).
- Each zone runs one message at a time:
      IDLE -> IN -> PAUSE -> OUT -> IDLE
  IN plays `effect_in` from the zone's current image to the text, PAUSE
  keeps the text for `pause` seconds, OUT plays `effect_out` to blank.
  Without `effect_out` the text stays, and the next message's
  `effect_in` starts from it (text A -> text B).
- A message that arrives while another one runs waits in the zone's
  queue; it never interrupts. When the queue is full, the oldest waiting
  message is dropped. post(..., priority=True) puts it before the
  ordinary messages (behind earlier priority messages); priority messages
  are never dropped for space.
- A zone can loop a playlist; posted messages come before its next item.
  When a zone has nothing else to do, it asks its source (e.g. a clock,
  see sources.py) for a new text.
- Each zone has its own font, speed and timing. `tick()` advances every
  zone whose next step is due by one step, then sends the whole display
  once (like Parola's update(OFF) ... update(ON)).
- A zone can have an overlay (set_overlay, see overlays.py): drawn over
  whatever the zone shows or animates, on its own schedule, e.g. a
  blinking colon.
- Per zone, the finished frame can be inverted, flipped upside down or
  mirrored (set_invert, set_zone_effect), with any effect.
- The device brightness is shared by all zones, so `fade` changes it only
  in a zone that covers the whole display; other zones fade by dithering.
- `post()` may be called from any thread (e.g. an MQTT callback). All
  other methods, including `tick()`, belong to one thread.
"""
from __future__ import annotations

import enum
import logging
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import (TYPE_CHECKING, Callable, Deque, List, Optional,
                    Sequence, Tuple, Union)

from PIL import Image

from luma.core.device import device as LumaDevice

from .effects import effect_info, resolve_effect
from .effects.base import Img, Step, Steps
from .effects.scroll import scroll_through
from .fonts import ParolaFont
from .sprites import Sprite
from .render import CENTER, RIGHT, RenderedText, TextRenderer, check_align
from .timing import ANIMATION_SPEED, BASE_DELAY, Clock, Pacer, Sleep
from .transform import ZoneLook

if TYPE_CHECKING:
    from .display import Display
    from .overlays import Overlay

log = logging.getLogger("ledfx")

DEFAULT_MAX_QUEUE = 10
OVERFLOWS = ("clip", "scroll")
MODULE_WIDTH = 8   # columns per MAX7219 module
# Zones due within this many seconds share one tick and one display update
# (Parola counts in whole milliseconds, which has the same effect).
TICK_TOLERANCE = 0.001
SOURCE_POLL_INTERVAL = 0.05


@dataclass(frozen=True)
class Message:
    """A text to show in a zone.

    effect_in:  effect from the zone's current image to the text
    effect_out: effect from the text to blank, or None to keep the text
    pause:      seconds the text stays between the effects (not scaled)
    delay:      base delay per animation step (scaled by the zone speed)
    align:      "left", "center" or "right"; None = the zone's alignment
    overflow:   what to do with text wider than the zone:
                "clip"   cut it off according to the alignment (Parola)
                "scroll" scroll it in from the right until its end is
                         visible, instead of effect_in; then pause and
                         effect_out as usual
    delay_in, delay_out:
                base delay for the entry or exit effect only, instead of
                `delay` (like Parola's separate in and out speeds)
    sprite_in, sprite_out:
                sprites for the "sprite" effect of this message, instead
                of the zone's (Animator.set_sprite_data)
    indent:     columns the text is moved to the right from where `align`
                puts it, e.g. a margin in an inverted zone (not used by
                text that scrolls through)
    on_done:    called with the message when it is finished (after
                effect_out, or after the pause without one). Runs inside
                tick(); exceptions are logged, not raised.
    """
    text: str
    effect_in: str = "print"
    effect_out: Optional[str] = None
    pause: float = 1.0
    delay: float = BASE_DELAY
    align: Optional[str] = None
    overflow: str = "clip"
    delay_in: Optional[float] = None
    delay_out: Optional[float] = None
    on_done: Optional[Callable[["Message"], None]] = None
    sprite_in: Optional[Sprite] = None
    sprite_out: Optional[Sprite] = None
    indent: int = 0

    def validate(self) -> None:
        """Raise KeyError for unknown effect names, ValueError for unknown
        alignment or overflow values and for negative times or indents."""
        for name in ("pause", "delay", "delay_in", "delay_out", "indent"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} must be 0 or more, not {value!r}")
        for name in (self.effect_in, self.effect_out):
            if name is not None and name != "random":
                resolve_effect(name)
        if self.align is not None:
            check_align(self.align)
        if self.overflow not in OVERFLOWS:
            raise ValueError(f"overflow must be one of {OVERFLOWS}, "
                             f"not {self.overflow!r}")


@dataclass
class Playlist:
    """Messages a zone plays in order, by default over and over.

    Messages posted to the zone are played before the playlist's next
    item, so new information comes next without interrupting anything.
    on_done is called after the last item of every pass.
    """
    messages: Sequence[Message]
    loop: bool = True
    on_done: Optional[Callable[["Playlist"], None]] = None

    def __post_init__(self) -> None:
        if not self.messages:
            raise ValueError("a playlist needs at least one message")
        for m in self.messages:
            m.validate()


# A text source: called when its zone has nothing to do; returns a message
# to show, or None to keep the current text. An idle zone asks every
# SOURCE_POLL_INTERVAL seconds; a source with a method next_delay() -> float
# (seconds from now) is asked again after that time instead. When the zone
# has shown something else since the source's last message (a posted
# message, clear(), reset(), set_zone()), a source with a method refresh()
# is told so and asked at once; it should then return its text again.
# A source that raises is logged once and asked again as usual. See
# sources.ClockSource.
Source = Callable[[], Optional[Message]]


def _call(callback: Callable[..., None], arg: object) -> None:
    try:
        callback(arg)
    except Exception:  # a callback must not stop the animation
        log.exception("ledfx: on_done callback failed")


class State(enum.Enum):
    IDLE = "idle"
    IN = "in"
    PAUSE = "pause"
    OUT = "out"


class Zone:
    """One area of the display: whole modules, with its own state machine,
    queue, font and speed. A Zone is also the canvas its effects draw on.

    A zone without modules (after `Animator.begin(n)`, before `set_zone`)
    takes no messages and shows nothing."""

    def __init__(self, index: int, height: int, renderer: TextRenderer,
                 contrast: int = 16, speed: float = ANIMATION_SPEED,
                 max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                 drop_duplicates: bool = False) -> None:
        self.index = index
        self.modules: Optional[Tuple[int, int]] = None
        self.x0 = 0
        self.W = 0
        self.H = height
        self.owns_contrast = False
        self.renderer = renderer
        self.contrast = contrast
        self.speed_in = speed
        self.speed_out = speed
        self.max_queue = max_queue
        self.drop_duplicates = drop_duplicates
        self.align = CENTER
        self.scroll_spacing: Optional[int] = None   # see scroll_through
        self.sprites: Tuple[Optional[Sprite], Optional[Sprite]] = (None, None)
        self.look = ZoneLook()       # invert / flip, applied in frame()
        self.text: Optional[RenderedText] = None   # text of the message
        self.image: Img = self.blank()
        self.state = State.IDLE
        self.message: Optional[Message] = None
        self.queue: Deque[Message] = deque()
        # Queue order: restarting item, priority items, ordinary FIFO.
        self._priority_count = 0
        self._restart_ends_pass: Optional[bool] = None
        self.playlist: Optional[Playlist] = None
        self.source: Optional[Source] = None
        self.overlay: Optional["Overlay"] = None
        self._overlay_due = 0.0
        self._source_due = 0.0
        self._source_message: Optional[Message] = None  # its last message
        self._source_stale = False   # the zone shows something else
        self._source_failed = False
        self._next_item = 0                     # playlist position
        self._item_ends_pass = False            # current item is the last
        self.suspended = False
        self.dirty = False           # image changed outside of a step
        # brightness to set at the next tick (after a cut-short fade)
        self.pending_contrast: Optional[int] = None
        self._suspended_at = 0.0
        self._steps: Optional[Steps] = None
        self._pacer = Pacer()        # used for planning only, never sleeps

    @property
    def sprite_in(self) -> Optional[Sprite]:
        """Sprite for the "sprite" entry: the message's, else the zone's."""
        m = self.message
        return m.sprite_in if m is not None and m.sprite_in else \
            self.sprites[0]

    @property
    def sprite_out(self) -> Optional[Sprite]:
        m = self.message
        return m.sprite_out if m is not None and m.sprite_out else \
            self.sprites[1]

    @property
    def speed(self) -> float:
        return self.speed_in

    @speed.setter
    def speed(self, value: float) -> None:
        self.speed_in = self.speed_out = value

    def __repr__(self) -> str:
        return (f"Zone({self.index}, modules={self.modules}, "
                f"state={self.state.value}, queued={len(self.queue)})")

    # ------------------------------------------------------- canvas ---
    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    # ------------------------------------------------------- layout ---
    @property
    def assigned(self) -> bool:
        return self.modules is not None

    def place(self, start: int, end: int, all_modules: int) -> None:
        """Cover modules start..end (inclusive) of `all_modules`."""
        self.modules = (start, end)
        self.x0 = start * MODULE_WIDTH
        self.W = (end - start + 1) * MODULE_WIDTH
        self.owns_contrast = (start == 0 and end == all_modules - 1)
        self.renderer = self.renderer.with_width(self.W)
        self.image = self.blank()
        self.text = None
        self.dirty = True
        self._source_is_stale()

    def set_renderer(self, renderer: TextRenderer) -> None:
        self.renderer = renderer.with_width(self.W)

    # -------------------------------------------------------- queue ---
    def enqueue(self, msg: Message, priority: bool = False) -> None:
        restarting = int(self._restart_ends_pass is not None)
        if priority:            # behind earlier priority messages
            self.queue.insert(restarting + self._priority_count, msg)
            self._priority_count += 1
            return
        # the message it would follow: the last waiting, else the running
        before = self.queue[-1] if self.queue else self.message
        if self.drop_duplicates and before == msg:
            log.info("zone %d: dropped duplicate message %r",
                     self.index, msg.text)
            return
        first_regular = restarting + self._priority_count
        if self.max_queue is not None \
                and len(self.queue) - first_regular >= self.max_queue:
            if first_regular == len(self.queue):      # max_queue is 0
                log.warning("zone %d: queue full (%d), dropped message %r",
                            self.index, self.max_queue, msg.text)
                return
            dropped = self.queue[first_regular]
            del self.queue[first_regular]
            log.warning("zone %d: queue full (%d), dropped oldest waiting "
                        "message %r", self.index, self.max_queue,
                        dropped.text)
        self.queue.append(msg)

    @property
    def done(self) -> bool:
        """Nothing running and nothing waiting (a looping playlist is never
        done; a source is only asked when the zone is done)."""
        return (self.state is State.IDLE and not self.queue
                and not self._playlist_pending)

    @property
    def _playlist_pending(self) -> bool:
        p = self.playlist
        return p is not None and (p.loop or self._next_item < len(p.messages))

    def set_playlist(self, playlist: Optional[Playlist]) -> None:
        """Play `playlist` from its first item once the current message is
        finished; None stops the playlist."""
        self.playlist = playlist
        self._next_item = 0
        self._item_ends_pass = False
        if self._restart_ends_pass is not None:
            self._restart_ends_pass = False

    def _next_message(self) -> Optional[Message]:
        if self.queue:
            self._item_ends_pass = bool(self._restart_ends_pass)
            if self._restart_ends_pass is not None:
                self._restart_ends_pass = None
            elif self._priority_count:
                self._priority_count -= 1
            return self.queue.popleft()
        if self._playlist_pending:
            assert self.playlist is not None
            items = self.playlist.messages
            if self._next_item >= len(items):        # looping: start over
                self._next_item = 0
            msg = items[self._next_item]
            self._next_item += 1
            self._item_ends_pass = self._next_item == len(items)
            return msg
        return None

    # ------------------------------------------------------ control ---
    def clear(self) -> None:
        """Blank the zone now. A running effect draws over it again with
        its next step."""
        self.image = self.blank()
        self.dirty = True
        self._source_is_stale()

    def reset(self) -> None:
        """Restart the current message from the beginning (blank zone,
        then its entry effect). The brightness goes back to its base
        level, in case a fade was running."""
        if self.message is not None:
            self.queue.appendleft(self.message)
            self._restart_ends_pass = self._item_ends_pass
        if self._steps is not None and self.owns_contrast:
            self.pending_contrast = self.contrast    # a fade may be cut
        self.message = None
        self.text = None
        self._steps = None
        self.state = State.IDLE
        self._pacer.reset()
        self.clear()

    def suspend(self, flag: bool, now: float) -> None:
        """Freeze (True) or continue (False) the zone. Time spent
        suspended does not count, also not towards a pause."""
        if flag and not self.suspended:
            self._suspended_at = now
        elif not flag and self.suspended:
            self._pacer.shift(now - self._suspended_at)
        self.suspended = flag

    def resync(self) -> None:
        """Start the timing over at the next tick."""
        self._pacer.reset()

    # ------------------------------------------------------- timing ---
    def due(self, now: float) -> Optional[float]:
        """When the zone next needs a tick, or None if it has nothing to
        do. A zone with new work and no deadline is due now."""
        if self.done or self.suspended or not self.assigned:
            return None
        return self._pacer.due if self._pacer.due is not None else now

    def source_due(self) -> Optional[float]:
        if self.source is not None and self.assigned and self.done \
                and not self.suspended:
            return self._source_due
        return None

    def poll_source(self, now: float) -> None:
        due = self.source_due()
        if due is None or now < due:
            return
        assert self.source is not None
        self._source_due = now + SOURCE_POLL_INTERVAL
        try:
            if self._source_stale:
                self._source_stale = False
                refresh = getattr(self.source, "refresh", None)
                if refresh is not None:
                    refresh()
            msg = self.source()
            next_delay = getattr(self.source, "next_delay", None)
            if next_delay is not None:
                self._source_due = now + next_delay()
            if msg is not None:
                msg.validate()
                self._source_message = msg
                self.enqueue(msg)
            self._source_failed = False
        except Exception:
            if not self._source_failed:       # not again with every poll
                log.exception("ledfx: source of zone %d failed (logged "
                              "once until it works again)", self.index)
            self._source_failed = True

    def _source_is_stale(self) -> None:
        """The zone no longer shows the source's text: ask it now."""
        self._source_stale = True
        self._source_due = 0.0

    def set_source(self, source: Optional[Source], now: float) -> None:
        self.source = source
        self._source_due = now
        self._source_message = None
        self._source_stale = self._source_failed = False

    def _schedule(self, now: float, seconds: float) -> None:
        self._pacer.plan(seconds, now)

    # -------------------------------------------------- state machine ---
    def advance(self, now: float) -> Optional[Step]:
        """Move the state machine on until one step was played or the zone
        has to wait. Returns the step played, if any."""
        while True:
            if self.state is State.IDLE:
                msg = self._next_message()
                if msg is None:
                    self._pacer.reset()
                    return None
                self._start_message(msg)
                continue

            if self.state in (State.IN, State.OUT):
                assert self._steps is not None
                step = next(self._steps, None)
                if step is None:                  # effect finished
                    self._steps = None
                    if self.state is State.IN:
                        assert self.message is not None
                        self.state = State.PAUSE
                        self._schedule(now, self.message.pause)
                        return None
                    self.text = None              # OUT finished
                    self._finish()
                    continue
                if step.image is not None:
                    self.image = step.image
                speed = self.speed_in if self.state is State.IN \
                    else self.speed_out
                self._schedule(now, step.delay / speed)
                return step

            # PAUSE is over
            assert self.message is not None
            if self.message.effect_out is not None:
                self._start(State.OUT, self.message.effect_out, self.blank())
            else:
                self._finish()

    def _finish(self) -> None:
        """The current message is done: back to IDLE, run callbacks."""
        msg = self.message
        completed = self.playlist if self._item_ends_pass else None
        self.state = State.IDLE
        self.message = None
        self._item_ends_pass = False
        if msg is not None and msg.on_done is not None:
            _call(msg.on_done, msg)
        if completed is not None and completed.on_done is not None:
            _call(completed.on_done, completed)

    def _start_message(self, msg: Message) -> None:
        self.message = msg
        if msg is not self._source_message:
            self._source_is_stale()
        align = msg.align or self.align
        if msg.overflow == "scroll":
            text = self.renderer.layout(msg.text, RIGHT)
            if not text.fits:
                self.text = text
                self.state = State.IN
                self._steps = scroll_through(
                    self, self.image, self.renderer.render_wide(msg.text),
                    msg.delay if msg.delay_in is None else msg.delay_in,
                    self.scroll_spacing)
                return
        self.text = self.renderer.layout(msg.text, align, msg.indent)
        self._start(State.IN, msg.effect_in, self.text.image)

    def _start(self, state: State, effect_name: str, new: Img) -> None:
        msg = self.message
        assert msg is not None
        delay = msg.delay_in if state is State.IN else msg.delay_out
        if delay is None:
            delay = msg.delay
        info = effect_info(effect_name)       # "random" picks here
        if state is State.OUT:
            effect = info.exit
        elif self.image.getbbox() is not None and new.getbbox() is not None:
            effect = info.change
        else:
            effect = info.enter
        self._steps = effect(self, self.image, new, delay / info.speed)
        self.state = state


ZoneSpec = Tuple[int, int]   # (first module, last module), inclusive


class Animator:
    """Drives the zones of one luma device without blocking."""

    def __init__(self, device: LumaDevice,
                 renderer: Optional[TextRenderer] = None,
                 contrast: int = 16, speed: float = ANIMATION_SPEED, *,
                 zones: Optional[Sequence[ZoneSpec]] = None,
                 max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                 drop_duplicates: bool = False,
                 image: Optional[Img] = None,
                 clock: Clock = time.monotonic,
                 sleep: Sleep = time.sleep,
                 set_contrast: bool = True) -> None:
        if speed <= 0:
            raise ValueError("speed must be greater than 0")
        if device.width % MODULE_WIDTH:
            raise ValueError(f"display width {device.width} is not a "
                             f"multiple of {MODULE_WIDTH}")
        self.device = device
        self.W: int = device.width
        self.H: int = device.height
        self.modules: int = self.W // MODULE_WIDTH
        self.contrast = contrast
        self.speed = speed
        self.renderer = renderer or TextRenderer(self.W, self.H)
        self.max_queue = max_queue
        self.drop_duplicates = drop_duplicates
        self.zones: List[Zone] = []
        self._clock = clock
        self._sleep = sleep
        self._inbox: "queue.Queue[Tuple[int, Message, bool]]" = \
            queue.Queue()
        self._wake = threading.Event()
        self._advanced = False
        self._shut_down = False

        self.begin(len(zones) if zones else 1)
        if zones:
            for z, (start, end) in enumerate(zones):
                self.set_zone(z, start, end)
        if image is not None:
            if len(self.zones) != 1:
                raise ValueError("image= needs exactly one zone")
            if image.size != (self.zones[0].W, self.H):
                raise ValueError(f"image= must be {self.zones[0].W}x{self.H}"
                                 f" pixels, not {image.size[0]}x"
                                 f"{image.size[1]}")
            self.zones[0].image = image.copy()
        for zone in self.zones:     # nothing shown yet: no need to redraw
            zone.dirty = False
        if set_contrast:
            device.contrast(contrast)

    @classmethod
    def for_display(cls, d: "Display", *,
                    max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                    image: Optional[Img] = None) -> "Animator":
        """An animator with one zone that uses the device, font, speed,
        contrast and clock of an existing Display (without resetting the
        contrast)."""
        return cls(d.device, d.renderer, d.contrast, d.speed,
                   max_queue=max_queue, image=image, clock=d._clock,
                   sleep=d._sleep, set_contrast=False)

    # -------------------------------------------------------- zones ---
    def begin(self, num_zones: int = 1) -> None:
        """Parola's begin(): start over with `num_zones` zones. With one
        zone it covers the whole display; otherwise give each zone its
        modules with set_zone()."""
        if num_zones < 1:
            raise ValueError("at least one zone is required")
        if self.zones and not self.done:
            raise RuntimeError("begin() while zones are still running")
        self.zones = [Zone(i, self.H, self.renderer, self.contrast,
                           self.speed, self.max_queue, self.drop_duplicates)
                      for i in range(num_zones)]
        if num_zones == 1:
            self.set_zone(0, 0, self.modules - 1)

    def set_zone(self, z: int, module_start: int, module_end: int) -> None:
        """Parola's setZone(): zone `z` covers modules module_start to
        module_end (inclusive, 0 = leftmost). Zones may not overlap, and a
        zone can only be moved while it is done."""
        zone = self.zone(z)
        if not 0 <= module_start <= module_end < self.modules:
            raise ValueError(
                f"zone {z}: modules {module_start}..{module_end} not within "
                f"0..{self.modules - 1} (or start after end)")
        for other in self.zones:
            if other is zone or other.modules is None:
                continue
            a, b = other.modules
            if module_start <= b and a <= module_end:
                raise ValueError(
                    f"zone {z}: modules {module_start}..{module_end} "
                    f"overlap zone {other.index} ({a}..{b})")
        if not zone.done:
            raise RuntimeError(f"zone {z} is running; it can only be moved "
                               f"when it is done")
        zone.place(module_start, module_end, self.modules)

    def zone(self, z: int) -> Zone:
        if not 0 <= z < len(self.zones):
            raise IndexError(f"no zone {z}")
        return self.zones[z]

    def set_font(self, z: int, font_name: str = "cp437",
                 ttf_path: Optional[str] = None, ttf_size: int = 8,
                 ttf_y: int = 0, bdf_path: Optional[str] = None,
                 parola_font: Optional[ParolaFont] = None) -> None:
        """Use another font in zone `z` (from the next message on). Custom
        characters and character spacing are kept."""
        old = self.zone(z).renderer
        self.zone(z).set_renderer(TextRenderer(
            self.W, self.H, font_name=font_name, ttf_path=ttf_path,
            ttf_size=ttf_size, ttf_y=ttf_y, bdf_path=bdf_path,
            parola_font=parola_font, char_spacing=old.char_spacing,
            custom_chars={k: [len(v)] + v for k, v in old.custom.items()}))

    def set_sprite_data(self, z: int, sprite_in: Optional[Sprite],
                        sprite_out: Optional[Sprite] = None) -> None:
        """Parola's setSpriteData(): the sprites the "sprite" effect of zone
        `z` uses for entering and leaving (sprite_out defaults to
        sprite_in). Messages can bring their own."""
        self.zone(z).sprites = (sprite_in, sprite_out or sprite_in)

    def set_char_spacing(self, z: int, columns: int) -> None:
        """Parola's setCharSpacing(): blank columns between the characters
        of zone `z` (default 1; from the next message on)."""
        self.zone(z).renderer.set_char_spacing(columns)

    def set_scroll_spacing(self, z: int, columns: Optional[int]) -> None:
        """Parola's setScrollSpacing(): for messages with overflow="scroll",
        the text starts this many blank columns after the end of the text
        before it (None: a whole zone width behind it, the default)."""
        if columns is not None and columns < 0:
            raise ValueError("scroll spacing must be 0 or more")
        self.zone(z).scroll_spacing = columns

    def add_char(self, char: str, glyph: Sequence[int],
                 z: Optional[int] = None) -> None:
        """Parola's addChar(): draw `char` (a character or a token such as
        "{sun}") with `glyph` (width, then column bytes, bit 0 = top row),
        in zone `z` or in all zones."""
        for zone in self._selected(z):
            zone.renderer.add_char(char, glyph)

    def add_chars(self, glyphs: "dict[str, Sequence[int]]",
                  z: Optional[int] = None) -> None:
        """add_char() for each entry, e.g. glyphs.ICONS."""
        for char, glyph in glyphs.items():
            self.add_char(char, glyph, z)

    def del_char(self, char: str, z: Optional[int] = None) -> None:
        """Parola's delChar(): back to the font's own glyph."""
        for zone in self._selected(z):
            zone.renderer.del_char(char)

    def set_alignment(self, z: int, align: str) -> None:
        """Parola's setTextAlignment(): default alignment of zone `z` for
        messages without their own ("left", "center", "right")."""
        self.zone(z).align = check_align(align)

    def get_text_extent(self, z: int) -> Optional[Tuple[int, int]]:
        """Parola's getTextExtent(): first and last display column
        (inclusive, 0 = leftmost) of the text zone `z` is showing or
        animating, or None if there is none."""
        zone = self.zone(z)
        if zone.text is None or zone.text.extent is None:
            return None
        a, b = zone.text.extent
        return zone.x0 + a, zone.x0 + b

    def set_invert(self, z: int, invert: bool) -> None:
        """Parola's setInvert(): show zone `z` inverted (lit and dark
        swapped)."""
        zone = self.zone(z)
        zone.look.invert = invert
        zone.dirty = True

    def get_invert(self, z: int) -> bool:
        return self.zone(z).look.invert

    def set_zone_effect(self, z: int, enable: bool, effect: str) -> None:
        """Parola's setZoneEffect(): turn "flip_ud" (upside down) or
        "flip_lr" (mirrored) on or off for zone `z`."""
        zone = self.zone(z)
        zone.look.set_effect(enable, effect)
        zone.dirty = True

    def get_zone_effect(self, z: int, effect: str) -> bool:
        return self.zone(z).look.get_effect(effect)

    def set_speed(self, z: int, speed: float) -> None:
        """Speed factor of zone `z` (1.0 normal, 2.0 twice as fast), for
        entry and exit effects."""
        self.set_speed_in_out(z, speed, speed)

    def set_speed_in_out(self, z: int, speed_in: float,
                         speed_out: float) -> None:
        """Parola's setSpeedInOut(): separate speed factors for the entry
        and the exit effects of zone `z`."""
        if speed_in <= 0 or speed_out <= 0:
            raise ValueError("speed must be greater than 0")
        zone = self.zone(z)
        zone.speed_in, zone.speed_out = speed_in, speed_out

    # ----------------------------------------------- playlist, source ---
    def set_playlist(self, z: int, playlist: Optional[Playlist]) -> None:
        """Let zone `z` play `playlist` (looping by default) whenever no
        posted message is waiting; None stops it. The running message is
        finished first."""
        if not self.zone(z).assigned:
            raise ValueError(f"zone {z} has no modules; call set_zone()")
        self.zone(z).set_playlist(playlist)

    def set_source(self, z: int, source: Optional[Source]) -> None:
        """Ask `source` for a new message while zone `z` is done, e.g. a
        sources.ClockSource (see `Source` for how often). None removes
        it."""
        if not self.zone(z).assigned:
            raise ValueError(f"zone {z} has no modules; call set_zone()")
        self.zone(z).set_source(source, self._clock())

    def set_overlay(self, z: int, overlay: Optional["Overlay"]) -> None:
        """Draw `overlay` over zone `z` from the next tick on, e.g. an
        overlays.Blink. None removes it."""
        zone = self.zone(z)
        zone.overlay = overlay
        zone._overlay_due = self._clock()
        zone.dirty = True

    # ------------------------------------------------ display control ---
    def shutdown(self, flag: bool) -> None:
        """Parola's displayShutdown(): switch the display off (True, low
        power, content kept) or on again (False). Animations go on."""
        self._shut_down = flag
        if flag:
            self.device.hide()
        else:
            self.device.show()

    @property
    def is_shut_down(self) -> bool:
        return self._shut_down

    def set_intensity(self, level: int) -> None:
        """Parola's setIntensity(): brightness of the whole display (luma's
        contrast, 0-255). fade returns to this level from now on."""
        if not 0 <= level <= 255:
            raise ValueError("intensity must be within 0..255")
        self.contrast = level
        for zone in self.zones:
            zone.contrast = level
        self.device.contrast(level)

    def is_animation_advanced(self) -> bool:
        """Parola's isAnimationAdvanced(): True if the last tick() changed
        what the display shows."""
        return self._advanced

    # --------------------------------------------------------- input ---
    def post(self, msg: Union[Message, str], zone: int = 0,
             priority: bool = False) -> None:
        """Queue a message for a zone. Safe to call from any thread.
        With priority=True it goes before the ordinary messages, behind
        earlier priority messages (it still waits for the running
        message). Raises KeyError for unknown effect
        names, IndexError for unknown zones, ValueError for zones without
        modules."""
        if isinstance(msg, str):
            msg = Message(msg)
        msg.validate()
        if not self.zone(zone).assigned:
            raise ValueError(f"zone {zone} has no modules; call set_zone()")
        self._inbox.put((zone, msg, priority))
        self._wake.set()

    def display_zone_text(self, z: int, text: str,
                          align: Optional[str] = None,
                          delay: float = BASE_DELAY, pause: float = 1.0,
                          effect_in: str = "print",
                          effect_out: Optional[str] = None) -> None:
        """Parola's displayZoneText(), with its argument order. `delay`
        (Parola's speed) and `pause` are seconds; the text waits in the
        zone's queue instead of replacing the running one."""
        self.post(Message(text, effect_in, effect_out, pause, delay, align),
                  z)

    def _drain_inbox(self) -> None:
        while True:
            try:
                zone, msg, priority = self._inbox.get_nowait()
            except queue.Empty:
                return
            # begin() or set_zone() may have run since the post()
            if zone >= len(self.zones) or not self.zones[zone].assigned:
                log.warning("zone %d is gone, dropped message %r", zone,
                            msg.text)
                continue
            self.zones[zone].enqueue(msg, priority)

    # ------------------------------------------------------ control ---
    def _selected(self, z: Optional[int]) -> List[Zone]:
        return list(self.zones) if z is None else [self.zone(z)]

    def zone_done(self, z: int) -> bool:
        """Parola's getZoneStatus(): True if zone `z` has nothing running
        and nothing waiting."""
        self._drain_inbox()
        return self.zone(z).done

    def clear(self, z: Optional[int] = None) -> None:
        """Blank one zone (or all) now; shown with the next tick."""
        for zone in self._selected(z):
            zone.clear()

    def reset(self, z: Optional[int] = None) -> None:
        """Restart the current message of one zone (or all)."""
        for zone in self._selected(z):
            zone.reset()

    def suspend(self, flag: bool, z: Optional[int] = None) -> None:
        """Freeze (True) or continue (False) one zone (or all)."""
        now = self._clock()
        for zone in self._selected(z):
            zone.suspend(flag, now)

    def synch_zone_start(self) -> None:
        """Parola's synchZoneStart(): all zones take their next step on
        the same tick and keep in step from there."""
        for zone in self.zones:
            zone.resync()

    # --------------------------------------------------------- output ---
    def tick(self) -> bool:
        """Advance every zone that is due by one step and update the
        display once. Never sleeps. Returns True when all zones are done
        (nothing running, nothing waiting)."""
        self._drain_inbox()
        now = self._clock()
        changed = False
        contrast: Optional[int] = None
        for z in self.zones:
            z.poll_source(now)
            if z.overlay is not None and now >= z._overlay_due:
                z._overlay_due = now + z.overlay.advance()
                changed = True
            if z.dirty:
                changed = True
                z.dirty = False
            if z.pending_contrast is not None:
                contrast, z.pending_contrast = z.pending_contrast, None
            due = z.due(now)
            if due is None or due > now + TICK_TOLERANCE:
                continue
            step = z.advance(now)
            if step is not None:
                changed |= step.image is not None
                if step.contrast is not None and z.owns_contrast:
                    contrast = step.contrast
        if changed:
            self.device.display(self.frame())
        if contrast is not None:
            self.device.contrast(contrast)
        self._advanced = changed or contrast is not None
        return self.done

    def frame(self) -> Img:
        """The whole display as the zones currently show it."""
        img = Image.new("1", (self.W, self.H), 0)
        for z in self.zones:
            if z.assigned:
                image = z.image if z.overlay is None else z.overlay(z.image)
                img.paste(z.look.apply(image), (z.x0, 0))
        return img

    @property
    def done(self) -> bool:
        return self._inbox.empty() and all(z.done for z in self.zones)

    def next_deadline(self) -> Optional[float]:
        """When tick() next has something to do, including idle sources
        and overlays."""
        return self._next_deadline(include_sources=True)

    def _next_deadline(self, *, include_sources: bool) -> Optional[float]:
        now = self._clock()
        if not self._inbox.empty() or any(
                z.dirty or z.pending_contrast is not None
                for z in self.zones):
            return now
        dues = [d for d in (z.due(now) for z in self.zones) if d is not None]
        if include_sources:
            dues.extend(d for d in (z.source_due() for z in self.zones)
                        if d is not None)
            dues.extend(z._overlay_due for z in self.zones
                        if z.overlay is not None)
        return min(dues) if dues else None

    # ------------------------------------------------------- waiting ---
    def wait_for_work(self, max_wait: float = 0.05) -> None:
        """Sleep until the next step is due, at most `max_wait` seconds.
        Wakes up early when post() is called from another thread."""
        deadline = self.next_deadline()
        timeout = max_wait
        if deadline is not None:
            timeout = min(max_wait, max(0.0, deadline - self._clock()))
        if timeout > 0:
            self._wake.wait(timeout)
        self._wake.clear()

    def run_until_done(self) -> None:
        """Blocking: tick until all queued messages are done. Uses the
        injected sleep, so it also runs instantly with a FakeClock.
        Returns early if only suspended zones are left."""
        while not self.tick():
            deadline = self._next_deadline(include_sources=False)
            if deadline is None:
                break
            rest = deadline - self._clock()
            if rest > 0:
                self._sleep(rest)
