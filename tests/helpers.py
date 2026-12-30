"""Shared test helpers: a Display without hardware."""
from typing import Tuple

from ledfx import Display
from ledfx.recording import FakeClock, RecordingDevice


def make_display(width: int = 64, height: int = 8, speed: float = 1.0,
                 display_cost: float = 0.0, **kw) -> Tuple[Display, RecordingDevice, FakeClock]:
    clock = FakeClock()
    dev = RecordingDevice(width, height, clock=clock,
                          display_cost=display_cost)
    d = Display(dev, 16, speed=speed, clock=clock, sleep=clock.sleep, **kw)
    return d, dev, clock
