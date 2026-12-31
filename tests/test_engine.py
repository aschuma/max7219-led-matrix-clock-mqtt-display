"""The non-blocking engine (engine.Animator)."""
import logging
import random
import threading
import time
import types

import pytest

from ledfx import EFFECTS, run_effect, wipe
from ledfx.engine import Animator, Message, State
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import TextRenderer

from helpers import make_display


def make_animator(speed=1.0, display_cost=0.0, **kw):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock, display_cost=display_cost)
    anim = Animator(dev, contrast=16, speed=speed, clock=clock,
                    sleep=clock.sleep, **kw)
    return anim, dev, clock


def run_ticks(anim, clock, seconds, step=0.001):
    """Call tick() every `step` seconds of virtual time."""
    end = clock.now + seconds
    while clock.now < end:
        anim.tick()
        clock.advance(step)


def frames_of(effect, old_text, new_text):
    """Frames the blocking run_effect produces, for comparison."""
    d, dev, _ = make_display()
    run_effect(d, effect, d.render(old_text), d.render(new_text))
    return [i.tobytes() for i in dev.images]


def test_two_way_effect_exits_old_text_then_enters_new():
    anim, dev, _ = make_animator()
    anim.post(Message("OLD", pause=0))
    anim.run_until_done()
    n = len(dev.images)
    anim.post(Message("NEW", "grow_up", pause=0))
    anim.run_until_done()
    d, out, _ = make_display()
    old, new = d.render("OLD"), d.render("NEW")
    run_effect(d, "grow_up", old, d.blank())
    run_effect(d, "grow_up", d.blank(), new)
    expected = [i.tobytes() for i in out.images]
    assert [i.tobytes() for i in dev.images[n:]] == expected
    assert frames_of("grow_up", "OLD", "NEW") == expected


# ---------------------------------------------------------- generators ---
def test_effects_are_lazy_generators():
    d, dev, _ = make_display()
    steps = wipe(d, d.blank(), d.render("Hi"), 0.03)
    assert isinstance(steps, types.GeneratorType)
    assert dev.images == []            # nothing shown until iterated


@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_engine_plays_same_frames_as_blocking(name):
    random.seed(5)
    expected = frames_of(name, "", "Abc 0123")
    random.seed(5)
    anim, dev, clock = make_animator()
    anim.post(Message("Abc 0123", effect_in=name, pause=0))
    anim.run_until_done()
    assert [i.tobytes() for i in dev.images] == expected


# --------------------------------------------------------- non-blocking ---
def test_tick_never_sleeps():
    clock = FakeClock()
    dev = RecordingDevice(clock=clock)

    def no_sleep(_):
        raise AssertionError("tick() must not sleep")

    anim = Animator(dev, clock=clock, sleep=no_sleep)
    anim.post(Message("Hi", "wipe", "wipe", pause=0.5))
    for _ in range(5000):
        anim.tick()
        clock.advance(0.001)
    assert anim.done


def test_tick_before_due_does_nothing():
    anim, dev, clock = make_animator()
    anim.post(Message("Hi", "wipe"))
    anim.tick()
    assert len(dev.images) == 1
    for _ in range(10):
        anim.tick()                    # same instant: next step not due
    assert len(dev.images) == 1
    clock.advance(0.03)
    anim.tick()
    assert len(dev.images) == 2


def test_frames_follow_the_delay_even_with_render_cost():
    anim, dev, clock = make_animator(speed=1.0, display_cost=0.01)
    anim.post(Message("Hi", "wipe", pause=0))
    run_ticks(anim, clock, 3.0)
    times = [t for t, _, _ in dev.frames]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert len(times) == 65
    assert all(g == pytest.approx(0.03, abs=0.0011) for g in gaps)


def test_timeline_in_pause_out():
    anim, dev, clock = make_animator(speed=2.0)
    anim.post(Message("Hi", "wipe", "wipe", pause=1.0, delay=0.03))
    anim.run_until_done()
    # 65 + 65 frames at 15 ms, plus 1 s pause (not scaled by speed)
    assert len(dev.images) == 130
    assert clock.now == pytest.approx(130 * 0.015 + 1.0)
    assert dev.images[-1].getbbox() is None


def test_next_deadline():
    anim, dev, clock = make_animator()
    assert anim.next_deadline() is None          # nothing to do
    anim.post(Message("Hi", "wipe"))
    assert anim.next_deadline() == clock.now     # new work: due now
    anim.tick()
    assert anim.next_deadline() == pytest.approx(clock.now + 0.03)


# --------------------------------------------------------------- queue ---
def test_messages_wait_in_order_and_never_interrupt():
    anim, dev, clock = make_animator()
    anim.post(Message("A", "wipe", "wipe", pause=0.2))
    run_ticks(anim, clock, 0.5)                   # A is mid-animation
    assert anim.zones[0].message.text == "A"
    anim.post(Message("B", "print", pause=0.2))
    anim.post(Message("C", "print", pause=0.2))
    seen = []
    while not anim.done:
        anim.tick()
        m = anim.zones[0].message
        if m is not None and (not seen or seen[-1] != m.text):
            seen.append(m.text)
        clock.advance(0.001)
    assert seen == ["A", "B", "C"]


def test_change_path_starts_from_current_text():
    # Without effect_out the text stays and the next message changes it
    anim, dev, clock = make_animator()
    r = TextRenderer(64, 8)
    anim.post(Message("A", "print", pause=0.1))
    anim.post(Message("B", "wipe", pause=0.1))
    anim.run_until_done()
    a, b = r.render("A"), r.render("B")
    # first wipe frame (mask empty) still shows A, not blank
    assert dev.images[1].tobytes() == a.tobytes()
    assert dev.images[-1].tobytes() == b.tobytes()


def test_queue_full_drops_oldest_waiting(caplog):
    anim, dev, clock = make_animator(max_queue=2)
    anim.post(Message("running", "wipe", pause=0))
    anim.tick()                                   # "running" starts
    with caplog.at_level(logging.WARNING, logger="ledfx"):
        for t in ["1", "2", "3"]:
            anim.post(Message(t, "print", pause=0))
        anim.tick()
    assert [m.text for m in anim.zones[0].queue] == ["2", "3"]
    assert any("dropped oldest" in r.getMessage() and "'1'" in r.getMessage()
               for r in caplog.records)


def test_drop_duplicates_option():
    anim, _, _ = make_animator(drop_duplicates=True)
    m = Message("same", "print")
    anim.post(Message("running", "wipe"))
    anim.tick()
    anim.post(m)
    anim.post(m)
    anim.tick()
    assert list(anim.zones[0].queue) == [m]


def test_drop_duplicates_also_compares_with_the_running_message():
    anim, _, _ = make_animator(drop_duplicates=True)
    m = Message("same", "print", pause=0.5)
    anim.post(m)
    anim.tick()
    anim.post(m)
    anim.post(Message("other"))
    anim.post(m)                                  # not a repeat any more
    anim.tick()
    assert [x.text for x in anim.zones[0].queue] == ["other", "same"]


def test_max_queue_zero_drops_with_a_warning(caplog):
    anim, _, _ = make_animator(max_queue=0)
    anim.post(Message("lost"))
    anim.tick()
    assert anim.done
    assert "dropped message 'lost'" in caplog.text


@pytest.mark.parametrize("field", ["pause", "delay", "delay_in",
                                   "delay_out"])
def test_negative_times_are_rejected_when_posted(field):
    anim, _, _ = make_animator()
    with pytest.raises(ValueError, match=field):
        anim.post(Message("x", **{field: -0.1}))


def test_start_image_must_fit_the_display():
    from PIL import Image
    with pytest.raises(ValueError, match="64x8"):
        make_animator(image=Image.new("1", (10, 3)))


def test_message_for_a_zone_that_is_gone_is_dropped(caplog):
    anim, dev, _ = make_animator(zones=[(0, 3), (4, 7)])
    anim._inbox.put((1, Message("late"), False))  # posted just before ...
    anim.zones = anim.zones[:1]                   # ... begin(1) elsewhere
    anim.tick()
    assert anim.done and "dropped message 'late'" in caplog.text


def test_unknown_effect_is_rejected_when_posted():
    anim, _, _ = make_animator()
    with pytest.raises(KeyError):
        anim.post(Message("x", effect_in="nope"))
    with pytest.raises(IndexError):
        anim.post(Message("x"), zone=3)


def test_post_from_other_threads():
    anim, dev, clock = make_animator(max_queue=None)
    threads = [threading.Thread(target=anim.post,
                                args=(Message(f"m{i}", "print", pause=0),))
               for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    anim.run_until_done()
    assert len(dev.images) == 20


def test_wait_for_work_wakes_up_on_post():
    anim, _, _ = make_animator()
    anim._clock = time.monotonic                  # real clock for the wait
    t = threading.Timer(0.05, anim.post, args=(Message("x"),))
    t.start()
    start = time.monotonic()
    anim.wait_for_work(max_wait=5.0)
    assert time.monotonic() - start < 2.0
    t.join()


def test_random_effect_in_message():
    anim, dev, clock = make_animator()
    random.seed(2)
    anim.post(Message("Hi", "random", "random", pause=0))
    anim.run_until_done()
    assert dev.images[-1].getbbox() is None


def test_state_machine_states():
    anim, _, clock = make_animator()
    z = anim.zones[0]
    assert z.state is State.IDLE and z.done
    anim.post(Message("Hi", "wipe", "wipe", pause=0.5))
    anim.tick()
    assert z.state is State.IN
    run_ticks(anim, clock, 65 * 0.03 + 0.01)
    assert z.state is State.PAUSE
    run_ticks(anim, clock, 0.5)
    assert z.state is State.OUT
    anim.run_until_done()
    assert z.state is State.IDLE and z.done


def test_fade_contrast_goes_to_device():
    anim, dev, clock = make_animator()
    anim.post(Message("Hi", "fade", pause=0))
    anim.run_until_done()
    levels = [lvl for _, lvl in dev.contrasts]
    assert levels[0] == 16                        # set by Animator()
    assert levels[1:18] == list(range(16, -1, -1))
    assert levels[-1] == 16


# ------------------------------------------- blocking helpers use the engine
def old_display_text(d, msg, enter, leave, pause):
    """The old blocking implementation, for comparison."""
    new = d.render(msg)
    run_effect(d, enter, d.blank(), new)
    d.hold(pause)
    if leave:
        run_effect(d, leave, new, d.blank())


@pytest.mark.parametrize("enter,leave", [("wipe", "wipe"),
                                         ("scroll_up", None),
                                         ("fade", "dissolve")])
def test_display_text_matches_old_behaviour(enter, leave):
    from ledfx import display_text
    d1, dev1, c1 = make_display()
    old_display_text(d1, "Hello", enter, leave, 0.7)
    d2, dev2, c2 = make_display()
    display_text(d2, "Hello", enter, leave, pause=0.7)
    assert [i.tobytes() for i in dev1.images] == \
           [i.tobytes() for i in dev2.images]
    assert dev1.contrasts == dev2.contrasts
    assert c2.now == pytest.approx(c1.now)


def test_display_sequence_with_many_texts_is_not_cut_by_queue_limit():
    from ledfx import display_sequence
    d, dev, clock = make_display()
    texts = [str(i) for i in range(15)]
    display_sequence(d, texts, enter="print", pause=0.1)
    # one frame per text plus the final blank
    assert len(dev.images) == 16
    assert clock.now == pytest.approx(1.5)
