"""Non-blocking animation engine, modelled on Parola's displayAnimate().

Usage:
    anim = Animator(device)
    anim.post(Message("Hello", effect_in="wipe", effect_out="scroll_up"))
    while True:
        anim.tick()                  # returns at once, never sleeps
        ...                          # update the clock, other work
        anim.wait_for_work(0.05)     # sleep until the next frame is due

How it works:
- The display is split into zones (one zone covering the whole display
  for now; phase 2 adds more). Each zone runs one message at a time:
      IDLE -> IN -> PAUSE -> OUT -> IDLE
  IN plays `effect_in` from the zone's current image to the text, PAUSE
  keeps the text for `pause` seconds, OUT plays `effect_out` to blank.
  Without `effect_out` the text stays, and the next message's
  `effect_in` starts from it (text A -> text B).
- A message that arrives while another one runs waits in the zone's
  queue; it never interrupts. When the queue is full, the oldest waiting
  message is dropped.
- `tick()` advances every zone whose next step is due by one step, then
  sends the whole display once (like Parola's update(OFF) ... update(ON)).
- `post()` may be called from any thread (e.g. an MQTT callback). Only
  `tick()` touches the device, so call it from one thread only.
"""
from __future__ import annotations

import enum
import logging
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Deque, List, Optional, Tuple, Union

from PIL import Image

from luma.core.device import device as LumaDevice

from .effects import get_effect, resolve_effect
from .effects.base import Img, Step, Steps
from .render import TextRenderer
from .timing import ANIMATION_SPEED, BASE_DELAY, Clock, Pacer, Sleep

if TYPE_CHECKING:
    from .display import Display

log = logging.getLogger("ledfx")

DEFAULT_MAX_QUEUE = 10


@dataclass(frozen=True)
class Message:
    """A text to show in a zone.

    effect_in:  effect from the zone's current image to the text
    effect_out: effect from the text to blank, or None to keep the text
    pause:      seconds the text stays between the effects (not scaled)
    delay:      base delay per animation step (scaled by the speed)
    """
    text: str
    effect_in: str = "print"
    effect_out: Optional[str] = None
    pause: float = 1.0
    delay: float = BASE_DELAY

    def validate(self) -> None:
        """Raise KeyError for unknown effect names."""
        for name in (self.effect_in, self.effect_out):
            if name is not None and name != "random":
                resolve_effect(name)


class State(enum.Enum):
    IDLE = "idle"
    IN = "in"
    PAUSE = "pause"
    OUT = "out"


class Zone:
    """One area of the display with its own state machine and queue.
    A Zone is also the canvas its effects draw on."""

    def __init__(self, x0: int, width: int, height: int,
                 renderer: TextRenderer, contrast: int = 16,
                 speed: float = ANIMATION_SPEED,
                 max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                 drop_duplicates: bool = False,
                 image: Optional[Img] = None) -> None:
        self.x0 = x0
        self.W = width
        self.H = height
        self.renderer = renderer
        self.contrast = contrast
        self.speed = speed
        self.max_queue = max_queue
        self.drop_duplicates = drop_duplicates
        self.image: Img = image.copy() if image is not None else self.blank()
        self.state = State.IDLE
        self.message: Optional[Message] = None
        self.queue: Deque[Message] = deque()
        self._steps: Optional[Steps] = None
        self._pacer = Pacer()   # used for planning only, never sleeps

    # ------------------------------------------------------- canvas ---
    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    # -------------------------------------------------------- queue ---
    def enqueue(self, msg: Message) -> None:
        if self.drop_duplicates and self.queue and self.queue[-1] == msg:
            log.info("zone at x=%d: dropped duplicate message %r",
                     self.x0, msg.text)
            return
        if self.max_queue is not None and len(self.queue) >= self.max_queue:
            dropped = self.queue.popleft()
            log.warning("zone at x=%d: queue full (%d), dropped oldest "
                        "waiting message %r", self.x0, self.max_queue,
                        dropped.text)
        self.queue.append(msg)

    @property
    def done(self) -> bool:
        """Nothing running and nothing waiting."""
        return self.state is State.IDLE and not self.queue

    # ------------------------------------------------------- timing ---
    def due(self, now: float) -> Optional[float]:
        """When the zone next needs a tick, or None if it has nothing to
        do. A zone with new work and no deadline is due now."""
        if self.done:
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
                self.message = self.queue.popleft()
                self._start(State.IN, self.message.effect_in,
                            self.renderer.render(self.message.text))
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

    def _start(self, state: State, effect_name: str, new: Img) -> None:
        assert self.message is not None
        effect = get_effect(effect_name)
        self._steps = effect(self, self.image, new, self.message.delay)
        self.state = state


class Animator:
    """Drives the zones of one luma device without blocking."""

    def __init__(self, device: LumaDevice,
                 renderer: Optional[TextRenderer] = None,
                 contrast: int = 16, speed: float = ANIMATION_SPEED, *,
                 max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                 drop_duplicates: bool = False,
                 image: Optional[Img] = None,
                 clock: Clock = time.monotonic,
                 sleep: Sleep = time.sleep,
                 set_contrast: bool = True) -> None:
        if speed <= 0:
            raise ValueError("speed must be greater than 0")
        self.device = device
        self.W: int = device.width
        self.H: int = device.height
        self.contrast = contrast
        self.speed = speed
        self.renderer = renderer or TextRenderer(self.W, self.H)
        self.zones: List[Zone] = [
            Zone(0, self.W, self.H, self.renderer, contrast, speed,
                 max_queue, drop_duplicates, image)]
        self._clock = clock
        self._sleep = sleep
        self._inbox: "queue.Queue[Tuple[int, Message]]" = queue.Queue()
        self._wake = threading.Event()
        if set_contrast:
            device.contrast(contrast)

    @classmethod
    def for_display(cls, d: "Display", *,
                    max_queue: Optional[int] = DEFAULT_MAX_QUEUE,
                    image: Optional[Img] = None) -> "Animator":
        """An animator that uses the device, font, speed, contrast and
        clock of an existing Display (without resetting the contrast)."""
        return cls(d.device, d.renderer, d.contrast, d.speed,
                   max_queue=max_queue, image=image, clock=d._clock,
                   sleep=d._sleep, set_contrast=False)

    # --------------------------------------------------------- input ---
    def post(self, msg: Union[Message, str], zone: int = 0) -> None:
        """Queue a message for a zone. Safe to call from any thread.
        Raises KeyError for unknown effect names, IndexError for unknown
        zones."""
        if isinstance(msg, str):
            msg = Message(msg)
        msg.validate()
        if not 0 <= zone < len(self.zones):
            raise IndexError(f"no zone {zone}")
        self._inbox.put((zone, msg))
        self._wake.set()

    def _drain_inbox(self) -> None:
        while True:
            try:
                zone, msg = self._inbox.get_nowait()
            except queue.Empty:
                return
            self.zones[zone].enqueue(msg)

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
            due = z.due(now)
            if due is None or due > now:
                continue
            step = z.advance(now)
            if step is not None:
                changed |= step.image is not None
                if step.contrast is not None:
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
            img.paste(z.image, (z.x0, 0))
        return img

    @property
    def done(self) -> bool:
        return self._inbox.empty() and all(z.done for z in self.zones)

    def next_deadline(self) -> Optional[float]:
        """When tick() next has something to do, or None if all zones are
        done (only post() can create new work then)."""
        if not self._inbox.empty():
            return self._clock()
        now = self._clock()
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
        injected sleep, so it also runs instantly with a FakeClock."""
        while not self.tick():
            deadline = self.next_deadline()
            if deadline is None:
                break
            rest = deadline - self._clock()
            if rest > 0:
                self._sleep(rest)
