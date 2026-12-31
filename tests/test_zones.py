"""Zones (whole modules), per-zone settings, dithered fade."""
import random

import pytest

from ledfx import EFFECTS
from ledfx.engine import Animator, Message, State
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import TextRenderer


def make(zones=None, speed=1.0, **kw):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, contrast=16, speed=speed, zones=zones, clock=clock,
                    sleep=clock.sleep, **kw)
    return anim, dev, clock


def lit_columns(img):
    w, h = img.size
    px = img.load()
    return {x for x in range(w) if any(px[x, y] for y in range(h))}


def run_ticks(anim, clock, seconds, step=0.001):
    end = clock.now + seconds
    while clock.now < end:
        anim.tick()
        clock.advance(step)


# --------------------------------------------------------------- layout ---
def test_default_is_one_zone_over_all_modules():
    anim, _, _ = make()
    assert len(anim.zones) == 1
    z = anim.zones[0]
    assert (z.modules, z.x0, z.W, z.owns_contrast) == ((0, 7), 0, 64, True)


def test_zones_from_modules():
    anim, _, _ = make(zones=[(0, 4), (5, 7)])
    a, b = anim.zones
    assert (a.x0, a.W, b.x0, b.W) == (0, 40, 40, 24)
    assert not a.owns_contrast and not b.owns_contrast


def test_parola_style_begin_and_set_zone():
    anim, _, _ = make()
    anim.begin(2)
    assert not anim.zones[1].assigned
    with pytest.raises(ValueError, match="no modules"):
        anim.post("x", zone=1)
    anim.set_zone(0, 0, 5)
    anim.set_zone(1, 6, 7)
    anim.post("x", zone=1)


@pytest.mark.parametrize("zones,match", [
    ([(0, 4), (4, 7)], "overlap"),
    ([(0, 8)], "not within"),
    ([(3, 2)], "not within"),
    ([(-1, 2)], "not within"),
])
def test_invalid_zones(zones, match):
    with pytest.raises(ValueError, match=match):
        make(zones=zones)


def test_unused_modules_stay_dark():
    anim, dev, _ = make(zones=[(2, 3)])
    anim.post(Message("8888888888", "print"), zone=0)
    anim.run_until_done()
    assert lit_columns(dev.images[-1]) <= set(range(16, 32))


def test_moved_zone_has_no_text_extent():
    anim, _, _ = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("Hi"), zone=0)
    anim.run_until_done()
    assert anim.get_text_extent(0) is not None
    anim.set_zone(0, 0, 1)
    assert anim.get_text_extent(0) is None


def test_zone_cannot_move_while_running():
    anim, _, _ = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("Hi", "wipe"), zone=0)
    anim.tick()
    with pytest.raises(RuntimeError):
        anim.set_zone(0, 0, 2)
    with pytest.raises(RuntimeError):
        anim.begin(1)


# ------------------------------------------------------------ separation ---
def test_text_stays_inside_its_zone():
    anim, dev, _ = make(zones=[(0, 4), (5, 7)])
    anim.post(Message("WWWWWWWWWWWW", "scroll_left", "scroll_up", pause=0),
              zone=1)
    anim.run_until_done()
    for img in dev.images:
        assert lit_columns(img) <= set(range(40, 64))


def test_text_is_centered_in_its_zone():
    anim, dev, _ = make(zones=[(0, 4), (5, 7)])
    anim.post(Message("I", "print"), zone=1)
    anim.run_until_done()
    cols = lit_columns(dev.images[-1])
    left, right = min(cols) - 40, 63 - max(cols)
    assert abs(left - right) <= 1


def test_two_zones_animate_at_once_with_one_update_per_tick():
    anim, dev, clock = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("A", "wipe", pause=0), zone=0)
    anim.post(Message("B", "wipe", pause=0), zone=1)
    anim.run_until_done()
    # both wipes are 33 frames (32 px + 1) and run in step:
    # 33 display updates, not 66
    assert len(dev.images) == 33
    assert clock.now == pytest.approx(33 * 0.03)


def test_zones_keep_their_own_speed():
    anim, dev, clock = make(zones=[(0, 3), (4, 7)])
    anim.set_speed(1, 3.0)
    anim.post(Message("A", "wipe", pause=0), zone=0)
    anim.post(Message("B", "wipe", pause=0), zone=1)
    finished = {}
    while not anim.done:
        anim.tick()
        for z in anim.zones:
            if z.done and z.index not in finished:
                finished[z.index] = clock.now
        clock.advance(0.001)
    assert finished[0] == pytest.approx(33 * 0.03, abs=0.002)
    assert finished[1] == pytest.approx(33 * 0.01, abs=0.002)


def test_zones_have_their_own_queues():
    anim, _, clock = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("A1", "wipe", pause=1), zone=0)
    anim.post(Message("A2", "print"), zone=0)
    anim.post(Message("B1", "print", pause=0), zone=1)
    run_ticks(anim, clock, 0.5)
    assert anim.zone_done(1)                 # B1 does not wait for zone 0
    assert not anim.zone_done(0)
    assert [m.text for m in anim.zones[0].queue] == ["A2"]


def test_per_zone_font():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.set_font(1, font_name="tiny")
    anim.post(Message("Ab", "print"), zone=0)
    anim.post(Message("Ab", "print"), zone=1)
    anim.run_until_done()
    img = dev.images[-1]
    left = img.crop((0, 0, 32, 8))
    right = img.crop((32, 0, 64, 8))
    assert left.tobytes() == TextRenderer(32, 8).render("Ab").tobytes()
    assert right.tobytes() == TextRenderer(32, 8, "tiny").render(
        "Ab").tobytes()


def test_display_zone_text_queues():
    anim, _, _ = make(zones=[(0, 3), (4, 7)])
    anim.display_zone_text(1, "Hi", effect_in="wipe", effect_out="wipe",
                           pause=0.5)
    anim.display_zone_text(1, "Ho")
    assert not anim.zone_done(1)
    assert [m.text for m in anim.zones[1].queue] == ["Hi", "Ho"]


def test_display_zone_text_accepts_parola_positional_order():
    anim, _, _ = make()
    anim.display_zone_text(0, "Hi", "left", 0.02, 0.5, "wipe", "scroll_up")
    anim.tick()
    assert anim.zones[0].message == Message("Hi", "wipe", "scroll_up",
                                           0.5, 0.02, "left")


# --------------------------------------------------------------- control ---
def test_suspend_freezes_one_zone_and_keeps_its_pause():
    anim, dev, clock = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("A", "print", "print", pause=1.0), zone=0)
    anim.tick()                  # print shows the text ...
    anim.tick()                  # ... and its end starts the pause
    assert anim.zones[0].state is State.PAUSE
    anim.suspend(True, z=0)
    run_ticks(anim, clock, 5.0)
    assert anim.zones[0].state is State.PAUSE   # frozen in its pause
    anim.suspend(False, z=0)
    t0 = clock.now
    while not anim.done:
        anim.tick()
        clock.advance(0.001)
    # the rest of the pause (~1 s) still runs after the suspend
    assert clock.now - t0 == pytest.approx(1.0, abs=0.01)


def test_clear_blanks_zone_on_next_tick():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("A", "print"), zone=0)
    anim.post(Message("B", "print"), zone=1)
    anim.run_until_done()
    anim.clear(0)
    anim.tick()
    assert lit_columns(dev.images[-1]) <= set(range(32, 64))
    assert lit_columns(dev.images[-1])


def test_reset_restarts_current_message():
    anim, dev, clock = make()
    anim.post(Message("Hi", "wipe", "wipe", pause=0))
    run_ticks(anim, clock, 0.5)
    anim.reset()
    assert anim.zones[0].state is State.IDLE
    assert anim.zones[0].queue[0].text == "Hi"
    n = len(dev.images)
    anim.run_until_done()
    # the whole message again; the blank from the reset and the first
    # (still blank) wipe frame go out in the same tick
    assert len(dev.images) - n == 65 + 65
    assert dev.images[n].getbbox() is None


def test_synch_zone_start_aligns_zones():
    anim, dev, clock = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("A", "wipe", pause=0), zone=0)
    anim.tick()
    clock.advance(0.013)                     # zone 1 starts out of step
    anim.post(Message("B", "wipe", pause=0), zone=1)
    anim.tick()
    anim.synch_zone_start()
    anim.tick()
    due = [z.due(clock.now) for z in anim.zones]
    assert due[0] == pytest.approx(due[1])


# ------------------------------------------------------------------ fade ---
def test_fade_in_partial_zone_dithers_and_keeps_brightness():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("8888", "fade", pause=0), zone=1)
    anim.run_until_done()
    assert [lvl for _, lvl in dev.contrasts] == [16]   # only the initial
    # lit pixels in zone 1 per frame (mode "1": lit pixels are 255)
    counts = [img.crop((32, 0, 64, 8)).histogram()[255]
              for img in dev.images]
    assert len(counts) == 34
    assert counts[16] == 0 and counts[17] == 0          # fully dark between
    assert counts[17:] == sorted(counts[17:])            # fades in
    assert dev.images[-1].crop((32, 0, 64, 8)).tobytes() == \
        TextRenderer(32, 8).render("8888").tobytes()


def test_fade_in_full_zone_uses_brightness():
    anim, dev, _ = make()
    anim.post(Message("Hi", "fade", pause=0))
    anim.run_until_done()
    levels = [lvl for _, lvl in dev.contrasts]
    assert min(levels) == 0 and levels[-1] == 16


@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_every_effect_works_in_a_narrow_zone(name):
    if name == "no_effect":
        pytest.skip("shows nothing; see test_parola_effects")
    anim, dev, _ = make(zones=[(0, 4), (5, 7)])
    random.seed(4)
    anim.post(Message("Abc", name, name, pause=0), zone=1)
    anim.run_until_done()
    for img in dev.images:
        assert lit_columns(img) <= set(range(40, 64))
    assert dev.images[-1].getbbox() is None
    assert dev.level == 16
