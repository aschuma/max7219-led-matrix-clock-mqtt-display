"""Leftovers: escaping custom keys, hidden characters (blinking colon),
per-effect speed."""
from datetime import datetime

import pytest
from PIL import ImageFont

from ledfx import ClockSource, EFFECT_INFO, set_effect_speed
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import PHANTOM, TextRenderer, hidden

from helpers import make_display

BOX = [3, 7, 5, 7]


def cols(img):
    px = img.load()
    return [sum(1 << y for y in range(img.height) if px[x, y])
            for x in range(img.width)]


# ------------------------------------------------------------- escape ---
def test_backslash_shows_the_key_itself():
    r = TextRenderer(64, 8)
    plain = r.render_wide("{sun}").tobytes()
    r.add_char("{sun}", BOX)
    assert cols(r.render_wide("{sun}")) == [7, 5, 7]
    assert r.render_wide("\\{sun}").tobytes() == plain


def test_backslash_before_other_text_is_kept():
    r = TextRenderer(64, 8)
    r.add_char("{sun}", BOX)
    assert r.render_wide("a\\b").tobytes() == \
        TextRenderer(64, 8).render_wide("a\\b").tobytes()


def test_escape_without_custom_chars_changes_nothing():
    """No custom keys: the text takes the old drawing path unchanged."""
    r = TextRenderer(64, 8)
    assert r._split("\\{x}") == [("text", "\\{x}")]


# ------------------------------------------------------------- hidden ---
@pytest.mark.parametrize("font", ["cp437", "tiny"])
@pytest.mark.parametrize("spacing", [1, 2])
def test_hidden_keeps_width_and_hides_ink(font, spacing):
    r = TextRenderer(64, 8, font, char_spacing=spacing)
    on = r.render("12:34")
    off = r.render(hidden("12:34", ":"))
    assert on.size == off.size
    diff = [x for x, (a, b) in enumerate(zip(cols(on), cols(off))) if a != b]
    assert diff                                     # the colon is gone ...
    assert all(cols(off)[x] == 0 for x in diff)     # ... nothing else moved
    assert cols(on)[:diff[0]] == cols(off)[:diff[0]]
    assert cols(on)[diff[-1] + 1:] == cols(off)[diff[-1] + 1:]


def test_hidden_with_pil_font_and_custom_key():
    r = TextRenderer(64, 8)
    r.bdf = ImageFont.load_default_imagefont()
    on, off = r.render("1:2"), r.render(hidden("1:2", ":"))
    assert on.size == off.size and on.tobytes() != off.tobytes()
    r2 = TextRenderer(64, 8)
    r2.add_char("{box}", BOX)
    a = r2.render_wide("1{box}2")
    b = r2.render_wide("1" + PHANTOM + "{box}2")
    assert a.width == b.width
    x = cols(a).index(7)                            # where the box starts
    assert cols(a)[x:x + 3] == [7, 5, 7] and cols(b)[x:x + 3] == [0, 0, 0]


@pytest.mark.parametrize("text", [":12", "12:", ":"])
@pytest.mark.parametrize("pil", [False, True], ids=["column", "pil"])
def test_hidden_at_the_edge_keeps_its_place(text, pil):
    r = TextRenderer(64, 8)
    if pil:
        r.bdf = ImageFont.load_default_imagefont()
    on, off = r.layout(text), r.layout(hidden(text, ":"))
    assert (off.width, off.extent) == (on.width, on.extent)
    seg = TextRenderer(64, 8, "numeric7seg")     # ":" is one column wide
    assert seg.layout(hidden(":", ":")).extent == seg.layout(":").extent
    visible = [x for x, c in enumerate(cols(off.image)) if c]
    assert set(visible) < {x for x, c in enumerate(cols(on.image)) if c}
    assert [cols(off.image)[x] for x in visible] == \
        [cols(on.image)[x] for x in visible]         # the rest did not move


def test_trailing_phantom_is_ignored():
    r = TextRenderer(64, 8)
    assert r.render("12" + PHANTOM).tobytes() == r.render("12").tobytes()


# ------------------------------------------------------ blinking clock ---
class FakeNow:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def test_clock_blinks_colon():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 5, 100_000))
    src = ClockSource("%H:%M", blink=":", now=now)
    assert src().text == "12:34"
    assert src() is None
    now.t = now.t.replace(microsecond=600_000)
    m = src()
    assert m.text == hidden("12:34", ":") and m.effect_in == "print"
    now.t = now.t.replace(second=6, microsecond=0)
    assert src().text == "12:34"


def test_clock_blink_on_display_does_not_move_digits():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 5, 100_000))
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, speed=1.0, clock=clock, sleep=clock.sleep)
    anim.set_source(0, ClockSource("%H:%M", blink=":", now=now))
    anim.tick()
    on = dev.images[-1]
    now.t = now.t.replace(microsecond=700_000)
    for _ in range(5):                  # IN -> PAUSE -> IDLE -> new text
        clock.advance(0.1)
        anim.tick()
    off = dev.images[-1]
    r = TextRenderer(64, 8)
    assert on.tobytes() == r.render("12:34").tobytes()
    assert off.tobytes() == r.render(hidden("12:34", ":")).tobytes()
    assert off.getbbox() == on.getbbox()


def test_clock_without_blink_never_hides():
    now = FakeNow(datetime(2026, 12, 30, 12, 34, 5, 900_000))
    assert ClockSource("%H:%M", now=now)().text == "12:34"


# ------------------------------------------------------ effect speed ---
@pytest.fixture
def restore_speed():
    saved = dict(EFFECT_INFO)
    yield
    EFFECT_INFO.clear()
    EFFECT_INFO.update(saved)


def test_effect_speed_in_engine(restore_speed):
    def duration():
        clock = FakeClock()
        dev = RecordingDevice(64, 8, clock=clock)
        anim = Animator(dev, speed=1.0, clock=clock, sleep=clock.sleep)
        anim.post(Message("Hi", "wipe", "wipe", pause=0))
        anim.run_until_done()
        return clock.now
    base = duration()
    set_effect_speed("wipe", 2.0)
    assert duration() == pytest.approx(base / 2)


def test_effect_speed_in_blocking_playback(restore_speed):
    from ledfx import run_effect
    d, dev, clock = make_display()
    run_effect(d, "grow_up", d.blank(), d.render("Hi"))
    base = clock.now
    d2, dev2, clock2 = make_display()
    set_effect_speed("grow_up", 0.5)
    run_effect(d2, "grow_up", d2.blank(), d2.render("Hi"))
    assert clock2.now == pytest.approx(base * 2, rel=0.05)


def test_effect_speed_validation_and_aliases(restore_speed):
    with pytest.raises(ValueError):
        set_effect_speed("wipe", 0)
    with pytest.raises(KeyError):
        set_effect_speed("nope", 1.0)
    set_effect_speed("push_left", 3.0)                 # old name allowed
    assert EFFECT_INFO["scroll_left"].speed == 3.0


def test_clock_source_asked_just_before_a_change_asks_again_at_once():
    times = iter([datetime(2026, 1, 1, 12, 0, 0, 100_000),    # colon lit
                  datetime(2026, 1, 1, 12, 0, 0, 499_990),    # still lit
                  datetime(2026, 1, 1, 12, 0, 0, 500_010)])
    src = ClockSource("%H:%M", blink=":", now=lambda: next(times))
    assert src() is not None
    assert src() is None
    assert src.next_delay() < 0.001          # not half a second later
