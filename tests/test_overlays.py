"""Overlays: drawn over a zone on their own schedule."""
from datetime import datetime, timedelta

from ledfx import Blink, Message
from ledfx.engine import Animator
from ledfx.recording import FakeClock, RecordingDevice

START = datetime(2026, 1, 1, 12, 0, 0)
RECT = (0, 0, 8, 8)


def make():
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=[(0, 3), (4, 7)], clock=clock,
                    sleep=clock.sleep)
    blink = Blink([RECT], now=lambda: START + timedelta(seconds=clock.now))
    return anim, dev, clock, blink


def test_blink_blanks_its_rects_every_other_half_second_while_idle():
    anim, dev, clock, blink = make()
    anim.post(Message("WWWW", pause=0), zone=0)
    anim.post(Message("WWWW", pause=0), zone=1)
    anim.run_until_done()
    text = dev.images[-1]
    anim.set_overlay(0, blink)
    seen = []
    while clock.now < 1.6:
        anim.tick()
        seen.append((round(clock.now, 3),
                     dev.images[-1].crop(RECT).getbbox() is not None))
        clock.sleep(anim.next_deadline() - clock.now)   # nothing else due
    assert seen == [(0, True), (0.5, False), (1, True), (1.5, False)]
    rest = (8, 0, 64, 8)                     # only the rect is touched
    assert dev.images[-1].crop(rest).tobytes() == text.crop(rest).tobytes()
    assert anim.zone(0).image.crop(RECT).getbbox() is not None


def test_blink_asked_just_before_a_change_asks_again_at_once():
    times = iter([START.replace(microsecond=499_990),
                  START.replace(microsecond=500_010)])
    blink = Blink([RECT], now=lambda: next(times))
    assert blink.advance() < 0.001 and not blink.dark
    assert blink.advance() > 0.49 and blink.dark


def test_blink_interval_of_a_second_is_dark_in_odd_seconds():
    for second, microsecond, dark, rest in (
            (0, 0, False, 1), (0, 900_000, False, 0.1),
            (1, 250_000, True, 0.75), (2, 0, False, 1)):
        blink = Blink([RECT], interval=1, now=lambda: START.replace(
            second=second, microsecond=microsecond))
        assert round(blink.advance(), 6) == rest
        assert blink.dark is dark
