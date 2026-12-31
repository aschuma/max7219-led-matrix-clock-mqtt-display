"""Speeds in/out, playlists, priority, callbacks, display
control, clock source."""
from datetime import datetime, timedelta

import pytest

from ledfx import ClockSource, Playlist
from ledfx.engine import Animator, Message, State
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import TextRenderer


def make(zones=None, **kw):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=zones, speed=1.0, clock=clock,
                    sleep=clock.sleep, **kw)
    return anim, dev, clock


def texts_shown(anim, clock, seconds, step=0.001):
    """Message texts in the order they start, over `seconds`."""
    seen = []
    end = clock.now + seconds
    while clock.now < end:
        anim.tick()
        m = anim.zones[0].message
        if m is not None and (not seen or seen[-1] is not m):
            seen.append(m)
        clock.advance(step)
    return [m.text for m in seen]


# ---------------------------------------------------------------- speeds ---
def test_speed_in_out_per_zone():
    anim, dev, clock = make()
    anim.set_speed_in_out(0, 1.0, 3.0)
    anim.post(Message("Hi", "wipe", "wipe", pause=0))
    anim.run_until_done()
    # 65 frames at 30 ms in, 65 frames at 10 ms out
    assert clock.now == pytest.approx(65 * 0.03 + 65 * 0.01)


def test_delay_in_out_per_message():
    anim, dev, clock = make()
    anim.post(Message("Hi", "wipe", "wipe", pause=0, delay_in=0.01,
                      delay_out=0.02))
    anim.run_until_done()
    assert clock.now == pytest.approx(65 * 0.01 + 65 * 0.02)


def test_set_speed_sets_both():
    anim, _, _ = make()
    anim.set_speed(0, 2.0)
    z = anim.zones[0]
    assert (z.speed_in, z.speed_out, z.speed) == (2.0, 2.0, 2.0)
    with pytest.raises(ValueError):
        anim.set_speed_in_out(0, 1.0, 0)


# ------------------------------------------------------------- playlist ---
def test_playlist_loops():
    anim, _, clock = make()
    anim.set_playlist(0, Playlist([Message("A", pause=0.1),
                                   Message("B", pause=0.1)]))
    assert texts_shown(anim, clock, 0.55) == ["A", "B", "A", "B", "A", "B"]
    assert not anim.done                        # a looping list never ends


def test_playlist_without_loop_ends():
    anim, _, clock = make()
    anim.set_playlist(0, Playlist([Message("A", pause=0.1),
                                   Message("B", pause=0.1)], loop=False))
    anim.run_until_done()
    assert anim.done
    assert clock.now == pytest.approx(0.2)


def test_posted_message_comes_before_next_playlist_item():
    anim, _, clock = make()
    anim.set_playlist(0, Playlist([Message("A", pause=0.1),
                                   Message("B", pause=0.1)]))
    anim.tick()                                   # A is running
    anim.post(Message("MQTT", pause=0.1))
    assert texts_shown(anim, clock, 0.35) == ["A", "MQTT", "B", "A"]


def test_priority_goes_to_the_front():
    anim, _, clock = make(max_queue=2)
    anim.post(Message("running", pause=0.1))
    anim.tick()
    anim.post(Message("1", pause=0.1))
    anim.post(Message("2", pause=0.1))
    anim.post(Message("urgent", pause=0.1), priority=True)
    anim.tick()
    # priority is not dropped for space and does not interrupt
    assert anim.zones[0].message.text == "running"
    assert [m.text for m in anim.zones[0].queue] == ["urgent", "1", "2"]


def test_priority_messages_keep_their_order():
    anim, _, _ = make()
    anim.post(Message("running", pause=0.1))
    anim.tick()
    anim.post(Message("normal"))
    anim.post(Message("p1"), priority=True)
    anim.post(Message("p2"), priority=True)
    anim.tick()
    assert [m.text for m in anim.zones[0].queue] == ["p1", "p2", "normal"]


def test_normal_overflow_never_evicts_priority():
    anim, _, _ = make(max_queue=1)
    for text, priority in [("old", False), ("urgent", True), ("new", False)]:
        anim.post(Message(text, pause=0), priority=priority)
    anim.tick()
    assert anim.zones[0].message.text == "urgent"
    assert [m.text for m in anim.zones[0].queue] == ["new"]


def test_reset_last_playlist_item_still_completes_the_pass():
    anim, _, _ = make()
    done = []
    playlist = Playlist([Message("A", "wipe", pause=0)], loop=False,
                        on_done=done.append)
    anim.set_playlist(0, playlist)
    anim.tick()
    anim.reset(0)
    anim.reset(0)
    anim.run_until_done()
    assert done == [playlist]


def test_on_done_callbacks():
    anim, _, clock = make()
    done = []
    passes = []
    anim.set_playlist(0, Playlist(
        [Message("A", pause=0.1, on_done=lambda m: done.append(m.text)),
         Message("B", "wipe", "wipe", pause=0.1,
                 on_done=lambda m: done.append(m.text))],
        loop=False, on_done=lambda p: passes.append(len(p.messages))))
    anim.run_until_done()
    assert done == ["A", "B"]
    assert passes == [2]


def test_failing_callback_does_not_stop_animation(caplog):
    def boom(_):
        raise RuntimeError("boom")

    anim, dev, _ = make()
    anim.post(Message("A", pause=0, on_done=boom))
    anim.post(Message("B", pause=0))
    anim.run_until_done()
    assert anim.done
    assert "on_done callback failed" in caplog.text


def test_replacing_playlist_finishes_running_message_first():
    anim, _, clock = make()
    anim.set_playlist(0, Playlist([Message("A", "wipe", pause=0.1)]))
    anim.tick()
    anim.set_playlist(0, Playlist([Message("X", pause=0.1)]))
    assert texts_shown(anim, clock, 2.5)[:2] == ["A", "X"]


def test_empty_playlist_rejected():
    with pytest.raises(ValueError):
        Playlist([])
    with pytest.raises(KeyError):
        Playlist([Message("x", "nope")])


# ------------------------------------------------------ display control ---
def test_shutdown_switches_display_off_and_on():
    anim, dev, _ = make()
    anim.shutdown(True)
    assert not dev.visible and anim.is_shut_down
    anim.shutdown(False)
    assert dev.visible and not anim.is_shut_down


def test_set_intensity_is_new_base_for_fade():
    anim, dev, _ = make()
    anim.set_intensity(40)
    assert dev.level == 40
    anim.post(Message("Hi", "fade", pause=0))
    anim.run_until_done()
    levels = [lvl for _, lvl in dev.contrasts]
    assert max(levels) == 40 and levels[-1] == 40
    with pytest.raises(ValueError):
        anim.set_intensity(300)


def test_fade_takes_equally_long_at_every_intensity():
    durations = []
    for level in (1, 16, 255):
        anim, dev, clock = make()
        anim.set_intensity(level)
        anim.post(Message("Hi", "fade", pause=0))
        anim.run_until_done()
        durations.append(clock.now)
        assert dev.level == level
    assert durations[0] == pytest.approx(durations[1]) == \
        pytest.approx(durations[2])


def test_reset_during_fade_restores_the_brightness():
    anim, dev, clock = make()
    anim.post(Message("Hi", "fade", pause=0))
    for _ in range(12):
        anim.tick()
        clock.advance(0.06)
    assert dev.level < 16                         # mid-fade
    anim.reset()
    assert anim.next_deadline() == clock.now
    anim.tick()
    assert dev.level == 16


def test_set_intensity_during_fade_is_kept():
    anim, dev, clock = make()
    anim.post(Message("Hi", "fade", pause=0))
    for _ in range(5):
        anim.tick()
        clock.advance(0.06)
    anim.set_intensity(100)
    anim.run_until_done()
    assert dev.level == 100


def test_is_animation_advanced():
    anim, _, clock = make()
    anim.tick()
    assert not anim.is_animation_advanced()
    anim.post(Message("Hi", "wipe"))
    anim.tick()
    assert anim.is_animation_advanced()
    anim.tick()                                   # next step not due yet
    assert not anim.is_animation_advanced()


# ---------------------------------------------------------------- clock ---
class FakeNow:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def test_clock_source_prints_first_then_effect_on_new_minute():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 50))
    src = ClockSource("%H:%M", effect="scroll_up", now=now)
    first = src()
    assert (first.text, first.effect_in) == ("12:34", "print")
    assert src() is None                          # same text: nothing
    now.t += timedelta(seconds=15)
    m = src()
    assert (m.text, m.effect_in) == ("12:35", "scroll_up")


def test_clock_source_seconds_print_without_effect():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 58))
    src = ClockSource("%H:%M:%S", effect="scroll_up", now=now)
    src()
    now.t += timedelta(seconds=1)
    assert src().effect_in == "print"             # 12:34:59
    now.t += timedelta(seconds=1)
    assert src().effect_in == "scroll_up"         # 12:35:00


@pytest.mark.parametrize(("blink", "delay"), [("", 0.75), (":", 0.25)])
def test_idle_clock_schedules_next_wall_clock_boundary(blink, delay, monkeypatch):
    anim, _, clock = make()
    start = datetime(2026, 12, 30, 12, 34, 59, 250_000)
    anim.set_source(0, ClockSource(blink=blink, now=lambda: start +
                                   timedelta(seconds=clock.now)))
    anim.run_until_done()
    assert anim.next_deadline() == pytest.approx(delay)
    waits = []
    monkeypatch.setattr(anim._wake, "wait", waits.append)
    anim.wait_for_work(max_wait=5)
    assert waits == [pytest.approx(delay)]
    clock.advance(waits[0])
    anim.tick()
    assert anim.zones[0].message is not None


def test_clock_zone_next_to_message_zone():
    anim, dev, clock = make(zones=[(0, 4), (5, 7)])
    start = datetime(2026, 12, 30, 12, 34, 59, 900_000)
    anim.set_source(0, ClockSource("%H:%M", now=lambda: start +
                                   timedelta(seconds=clock.now)))
    anim.post(Message("Hi", "wipe", "wipe", pause=0.5), zone=1)
    anim.tick()
    r = TextRenderer(40, 8)
    assert dev.images[-1].crop((0, 0, 40, 8)).tobytes() == \
        r.render("12:34").tobytes()
    # the minute changes while zone 1 is animating
    end = clock.now + 1.0
    while clock.now < end:
        anim.tick()
        clock.advance(0.001)
    assert anim.zones[0].state is State.IDLE
    assert dev.images[-1].crop((0, 0, 40, 8)).tobytes() == \
        r.render("12:35").tobytes()


def clock_anim():
    anim, dev, clock = make()
    start = datetime(2026, 12, 30, 12, 0, 5)
    anim.set_source(0, ClockSource("%H:%M", now=lambda: start +
                                   timedelta(seconds=clock.now)))
    anim.tick()
    return anim, dev, clock, TextRenderer(64, 8).render("12:00").tobytes()


def test_clock_returns_after_a_posted_message():
    anim, dev, clock, time_shown = clock_anim()
    assert dev.images[-1].tobytes() == time_shown
    anim.post(Message("Door!", pause=1))
    anim.run_until_done()
    assert dev.images[-1].tobytes() != time_shown
    assert anim.next_deadline() <= clock.now      # asked at once
    anim.tick()
    assert dev.images[-1].tobytes() == time_shown
    assert anim.zones[0].message.effect_in == "print"


def test_clock_returns_after_clear():
    anim, dev, clock, time_shown = clock_anim()
    anim.run_until_done()
    anim.clear(0)
    anim.tick()
    assert dev.images[-1].tobytes() == time_shown


def test_clock_source_accepts_random_effect():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 50))
    src = ClockSource(effect="random", now=now)
    src()
    now.t += timedelta(seconds=15)
    assert src().effect_in == "random"
    with pytest.raises(KeyError):
        ClockSource(effect="nope")


def test_failing_source_is_logged_once_until_it_works_again(caplog):
    fail = [True]

    def src():
        if fail[0]:
            raise RuntimeError("boom")
        return None

    anim, _, clock = make()
    anim.set_source(0, src)

    def poll(seconds):
        end = clock.now + seconds
        while clock.now < end:
            anim.tick()
            clock.advance(0.01)

    poll(1)
    assert caplog.text.count("source of zone 0 failed") == 1
    fail[0] = False
    poll(0.2)
    fail[0] = True
    poll(0.2)
    assert caplog.text.count("source of zone 0 failed") == 2


def test_source_is_not_asked_while_zone_is_busy():
    calls = []

    def src():
        calls.append(1)
        return None

    anim, _, clock = make()
    anim.set_source(0, src)
    anim.post(Message("Hi", "wipe", pause=0.2))
    anim.tick()
    n = len(calls)
    for _ in range(100):
        anim.tick()
        clock.advance(0.001)
    assert len(calls) == n                        # busy: not asked
    anim.run_until_done()
    anim.tick()
    assert len(calls) > n                         # idle again: asked
