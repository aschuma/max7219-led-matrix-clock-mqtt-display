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
  message is dropped.
- Each zone has its own font, speed and timing. `tick()` advances every
  zone whose next step is due by one step, then sends the whole display
  once (like Parola's update(OFF) ... update(ON)).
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
from typing import (TYPE_CHECKING, Deque, List, Optional, Sequence, Tuple,
                    Union)

from PIL import Image

from luma.core.device import device as LumaDevice

from .effects import get_effect, resolve_effect
from .effects.base import Img, Step, Steps
from .effects.scroll import scroll_through
from .render import CENTER, RIGHT, RenderedText, TextRenderer, check_align
from .timing import ANIMATION_SPEED, BASE_DELAY, Clock, Pacer, Sleep
from .transform import ZoneLook

if TYPE_CHECKING:
    from .display import Display

log = logging.getLogger("ledfx")

DEFAULT_MAX_QUEUE = 10
OVERFLOWS = ("clip", "scroll")
MODULE_WIDTH = 8   # columns per MAX7219 module
# Zones due within this many seconds share one tick and one display update
# (Parola counts in whole milliseconds, which has the same effect).
TICK_TOLERANCE = 0.001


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
    """
    text: str
    effect_in: str = "print"
    effect_out: Optional[str] = None
    pause: float = 1.0
    delay: float = BASE_DELAY
    align: Optional[str] = None
    overflow: str = "clip"

    def validate(self) -> None:
        """Raise KeyError for unknown effect names, ValueError for unknown
        alignment or overflow values."""
        for name in (self.effect_in, self.effect_out):
            if name is not None and name != "random":
                resolve_effect(name)
        if self.align is not None:
            check_align(self.align)
        if self.overflow not in OVERFLOWS:
            raise ValueError(f"overflow must be one of {OVERFLOWS}, "
                             f"not {self.overflow!r}")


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
        self.speed = speed
        self.max_queue = max_queue
        self.drop_duplicates = drop_duplicates
        self.align = CENTER
        self.look = ZoneLook()       # invert / flip, applied in frame()
        self.text: Optional[RenderedText] = None   # text of the message
        self.image: Img = self.blank()
        self.state = State.IDLE
        self.message: Optional[Message] = None
        self.queue: Deque[Message] = deque()
        self.suspended = False
        self.dirty = False           # image changed outside of a step
        self._suspended_at = 0.0
        self._steps: Optional[Steps] = None
        self._pacer = Pacer()        # used for planning only, never sleeps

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
        self.dirty = True

    def set_renderer(self, renderer: TextRenderer) -> None:
        self.renderer = renderer.with_width(self.W)

    # -------------------------------------------------------- queue ---
    def enqueue(self, msg: Message) -> None:
        if self.drop_duplicates and self.queue and self.queue[-1] == msg:
            log.info("zone %d: dropped duplicate message %r",
                     self.index, msg.text)
            return
        if self.max_queue is not None and len(self.queue) >= self.max_queue:
            dropped = self.queue.popleft()
            log.warning("zone %d: queue full (%d), dropped oldest waiting "
                        "message %r", self.index, self.max_queue,
                        dropped.text)
        self.queue.append(msg)

    @property
    def done(self) -> bool:
        """Nothing running and nothing waiting."""
        return self.state is State.IDLE and not self.queue

    # ------------------------------------------------------ control ---
    def clear(self) -> None:
        """Blank the zone now. A running effect draws over it again with
        its next step."""
        self.image = self.blank()
        self.dirty = True

    def reset(self) -> None:
        """Restart the current message from the beginning (blank zone,
        then its entry effect)."""
        if self.message is not None:
            self.queue.appendleft(self.message)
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

    def _schedule(self, now: float, seconds: float) -> None:
        self._pacer.plan(seconds, now)

    # -------------------------------------------------- state machine ---
    def advance(self, now: float) -> Optional[Step]:
        """Move the state machine on until one step was played or the zone
        has to wait. Returns the step played, if any."""
        while True:
            if self.state is State.IDLE:
                if not self.queue:
                    self._pacer.reset()
                    return None
                self._start_message(self.queue.popleft())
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
                    self.state = State.IDLE       # OUT finished
                    self.message = None
                    self.text = None
                    continue
                if step.image is not None:
                    self.image = step.image
                self._schedule(now, step.delay / self.speed)
                return step

            # PAUSE is over
            assert self.message is not None
            if self.message.effect_out is not None:
                self._start(State.OUT, self.message.effect_out, self.blank())
            else:
                self.state = State.IDLE
                self.message = None

    def _start_message(self, msg: Message) -> None:
        self.message = msg
        align = msg.align or self.align
        if msg.overflow == "scroll":
            text = self.renderer.layout(msg.text, RIGHT)
            if not text.fits:
                self.text = text
                self.state = State.IN
                self._steps = scroll_through(
                    self, self.image, self.renderer.render_wide(msg.text),
                    msg.delay)
                return
        self.text = self.renderer.layout(msg.text, align)
        self._start(State.IN, msg.effect_in, self.text.image)

    def _start(self, state: State, effect_name: str, new: Img) -> None:
        assert self.message is not None
        effect = get_effect(effect_name)
        self._steps = effect(self, self.image, new, self.message.delay)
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
        self._inbox: "queue.Queue[Tuple[int, Message]]" = queue.Queue()
        self._wake = threading.Event()

        self.begin(len(zones) if zones else 1)
        if zones:
            for z, (start, end) in enumerate(zones):
                self.set_zone(z, start, end)
        if image is not None:
            if len(self.zones) != 1:
                raise ValueError("image= needs exactly one zone")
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
                 ttf_y: int = 0, bdf_path: Optional[str] = None) -> None:
        """Use another font in zone `z` (from the next message on)."""
        self.zone(z).set_renderer(TextRenderer(
            self.W, self.H, font_name=font_name, ttf_path=ttf_path,
            ttf_size=ttf_size, ttf_y=ttf_y, bdf_path=bdf_path))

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
        """Speed factor of zone `z` (1.0 normal, 2.0 twice as fast)."""
        if speed <= 0:
            raise ValueError("speed must be greater than 0")
        self.zone(z).speed = speed

    # --------------------------------------------------------- input ---
    def post(self, msg: Union[Message, str], zone: int = 0) -> None:
        """Queue a message for a zone. Safe to call from any thread.
        Raises KeyError for unknown effect names, IndexError for unknown
        zones, ValueError for zones without modules."""
        if isinstance(msg, str):
            msg = Message(msg)
        msg.validate()
        if not self.zone(zone).assigned:
            raise ValueError(f"zone {zone} has no modules; call set_zone()")
        self._inbox.put((zone, msg))
        self._wake.set()

    def display_zone_text(self, z: int, text: str, effect_in: str = "print",
                          effect_out: Optional[str] = None,
                          pause: float = 1.0,
                          delay: float = BASE_DELAY,
                          align: Optional[str] = None) -> None:
        """Like Parola's displayZoneText(), but the text waits in the
        zone's queue instead of replacing the running one."""
        self.post(Message(text, effect_in, effect_out, pause, delay, align),
                  z)

    def _drain_inbox(self) -> None:
        while True:
            try:
                zone, msg = self._inbox.get_nowait()
            except queue.Empty:
                return
            self.zones[zone].enqueue(msg)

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
            if z.dirty:
                changed = True
                z.dirty = False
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
        return self.done

    def frame(self) -> Img:
        """The whole display as the zones currently show it."""
        img = Image.new("1", (self.W, self.H), 0)
        for z in self.zones:
            if z.assigned:
                img.paste(z.look.apply(z.image), (z.x0, 0))
        return img

    @property
    def done(self) -> bool:
        return self._inbox.empty() and all(z.done for z in self.zones)

    def next_deadline(self) -> Optional[float]:
        """When tick() next has something to do, or None if all zones are
        done (or suspended); only post() can create new work then."""
        now = self._clock()
        if not self._inbox.empty() or any(z.dirty for z in self.zones):
            return now
        dues = [d for d in (z.due(now) for z in self.zones) if d is not None]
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
            deadline = self.next_deadline()
            if deadline is None:
                break
            rest = deadline - self._clock()
            if rest > 0:
                self._sleep(rest)
