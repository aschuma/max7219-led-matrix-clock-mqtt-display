"""Deadline-based timing: render time per frame does not add up."""
import pytest

from ledfx import Pacer, display_text, run_effect

from helpers import make_display


def test_render_cost_does_not_add_up():
    # 65 frames of 30 ms each; every frame costs 10 ms of "render time"
    d, dev, clock = make_display(speed=1.0, display_cost=0.010)
    run_effect(d, "wipe", d.blank(), d.render("Hallo"), delay=0.03)
    frames = len(dev.images)
    assert frames == 65
    # the old way (sleep after each frame) would take 65 * 40 ms = 2.6 s
    assert clock.now == pytest.approx(frames * 0.03, abs=0.011)


def test_frames_are_evenly_spaced():
    d, dev, clock = make_display(speed=1.0, display_cost=0.010)
    run_effect(d, "wipe", d.blank(), d.render("Hallo"), delay=0.03)
    times = [t for t, _, _ in dev.frames]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert all(g == pytest.approx(0.03) for g in gaps)


def test_speed_scales_delay():
    d, dev, clock = make_display(speed=2.0)
    run_effect(d, "wipe", d.blank(), d.render("Hallo"), delay=0.03)
    assert clock.now == pytest.approx(65 * 0.015)


def test_hold_is_not_scaled_and_resets_pacing():
    d, dev, clock = make_display(speed=2.0)
    display_text(d, "Hi", enter="print", leave="print", pause=1.0)
    # print waits 0 s; the pause stays 1 s despite speed=2
    assert clock.now == pytest.approx(1.0)


def test_pacer_resyncs_after_long_gap():
    clock_now = [0.0]
    slept = []

    def sleep(s):
        slept.append(s)
        clock_now[0] += s

    p = Pacer(clock=lambda: clock_now[0], sleep=sleep, resync=0.1)
    p.wait(0.03)
    clock_now[0] += 5.0          # the caller was busy for a long time
    p.wait(0.03)
    # no rushing to catch up: a full 30 ms again from now
    assert slept == [pytest.approx(0.03), pytest.approx(0.03)]


def test_pacer_skips_sleep_when_late():
    clock_now = [0.0]
    slept = []
    p = Pacer(clock=lambda: clock_now[0], sleep=slept.append, resync=0.1)
    p.wait(0.03)                 # deadline 0.03 (sleep not performed)
    clock_now[0] = 0.08          # 50 ms late, within resync
    p.wait(0.03)                 # deadline 0.06 has already passed
    assert slept == [pytest.approx(0.03)]
