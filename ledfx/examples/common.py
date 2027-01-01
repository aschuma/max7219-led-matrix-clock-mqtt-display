# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""The setup every example shares: a 64x8 display of 8 cascaded MAX7219
modules, either real hardware or a recording that is saved as a GIF.

    with open_display(argv, zones=[(0, 4), (5, 7)]) as ex:
        ex.anim.post(Message("Hello"))
        ex.run_until_done()

Command line options of every example:
    --gif PATH          no hardware: record and write an animated GIF
    --orientation N     block_orientation of the modules (default -90)
    --rotate N          luma rotate, 0-3 (default 0)
    --contrast N        brightness 0-255 (default 16)
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta
from typing import Any, List, Optional, Sequence, Tuple

from ..engine import Animator
from ..recording import FakeClock, RecordingDevice, save_gif

WIDTH, HEIGHT = 64, 8      # 8 modules of 8x8 in one row
MODULES = WIDTH // 8


def parse_args(argv: Optional[Sequence[str]] = None,
               description: str = "") -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=description,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gif", metavar="PATH", default=None,
                    help="Run without hardware and write an animated GIF")
    ap.add_argument("--orientation", type=int, default=-90,
                    help="block_orientation of the modules (default -90)")
    ap.add_argument("--rotate", type=int, default=0,
                    help="luma rotate, 0-3 (default 0)")
    ap.add_argument("--contrast", type=int, default=16,
                    help="Brightness 0-255 (default 16)")
    return ap.parse_args(argv)


def open_hardware(orientation: int = -90, rotate: int = 0):
    """The real 64x8 MAX7219 display on SPI port 0, device 0."""
    # Imported here only, so --gif works without spidev (e.g. on a Mac)
    from luma.core.interface.serial import noop, spi
    from luma.led_matrix.device import max7219
    return max7219(spi(port=0, device=0, gpio=noop()), cascaded=MODULES,
                   block_orientation=orientation, rotate=rotate)


class Example:
    """An Animator on the 64x8 display, plus helpers to run it.

    anim:       the Animator; post messages, set fonts, zones, ...
    device:     the luma device (hardware or RecordingDevice)
    recording:  True when writing a GIF instead of using hardware
    clock():    seconds (virtual time when recording)
    now():      wall-clock time that matches clock(), e.g. for ClockSource
    """

    def __init__(self, args: argparse.Namespace,
                 zones: Optional[List[Tuple[int, int]]] = None,
                 **animator_kw: Any) -> None:
        self.gif: Optional[str] = args.gif
        self.recording = self.gif is not None
        self._start = datetime.now()
        if self.recording:
            self._fake = FakeClock()
            self.clock = self._fake
            self.device = RecordingDevice(WIDTH, HEIGHT, clock=self._fake)
            animator_kw.setdefault("clock", self._fake)
            animator_kw.setdefault("sleep", self._fake.sleep)
        else:
            self.clock = time.monotonic
            self.device = open_hardware(args.orientation, args.rotate)
        animator_kw.setdefault("max_queue", None)    # examples queue a lot
        self.anim = Animator(self.device, contrast=args.contrast,
                             zones=zones, **animator_kw)

    def now(self) -> datetime:
        if self.recording:
            return self._start + timedelta(seconds=self._fake.now)
        return datetime.now()

    def run_until_done(self) -> None:
        """Play everything that was posted, then return."""
        self.anim.run_until_done()

    def run_for(self, seconds: float) -> None:
        """Keep the display running for `seconds`, e.g. for a clock or a
        looping playlist, which are never "done"."""
        end = self.clock() + seconds
        while self.clock() < end:
            self.anim.tick()
            rest = end - self.clock()
            if self.recording:
                deadline = self.anim.next_deadline()
                wait = rest if deadline is None else deadline - self.clock()
                self._fake.sleep(min(rest, max(0.001, wait)))
            else:
                self.anim.wait_for_work(max(0.0, min(0.05, rest)))

    def pause(self, seconds: float) -> None:
        """Wait while the display keeps showing what it shows."""
        self.run_for(seconds)

    def finish(self) -> None:
        if self.recording:
            save_gif(self.device.frames, self.gif)
            print(f"written: {self.gif} ({len(self.device.frames)} frames)")

    def __enter__(self) -> "Example":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None:
            self.finish()


def open_display(argv: Optional[Sequence[str]] = None,
                 zones: Optional[List[Tuple[int, int]]] = None,
                 description: str = "", **animator_kw: Any) -> Example:
    """Parse the common options and open the 64x8 display (or a recording
    with --gif). zones: e.g. [(0, 4), (5, 7)], whole modules, inclusive;
    None = one zone over the whole display. Further keyword arguments go
    to the Animator."""
    return Example(parse_args(argv, description), zones, **animator_kw)
