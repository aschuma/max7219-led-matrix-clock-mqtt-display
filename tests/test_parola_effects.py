"""Phase 8: the Parola effects with their own entry and exit."""
import random

import pytest
from PIL import Image

from ledfx import EFFECT_INFO, EFFECTS, effect_info, get_effect
from ledfx.effects.parola import SLICE_DELAY, SLICE_PIXELS, lit_columns, span
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice


class Canvas:
    W, H = 64, 8
    contrast = 16
    owns_contrast = True

    def blank(self):
        return Image.new("1", (self.W, self.H), 0)


D = Canvas()


def text_image():
    """Columns 10..19 fully lit, 22 and 24 lit: span 10..24, with gaps."""
    img = D.blank()
    img.paste(1, (10, 0, 20, 8))
    img.paste(1, (22, 0, 23, 8))
    img.paste(1, (24, 0, 25, 8))
    return img


NEW = text_image()
BLANK = D.blank()


def frames(name, old, new, exiting):
    return [s.image for s in get_effect(name, exiting)(D, old, new, 0.03)]


def lit_rows(img):
    return [y for y in range(img.height)
            if img.crop((0, y, img.width, y + 1)).getbbox()]


def cols_lit(img):
    return lit_columns(img)


# ---------------------------------------------------------- registry ---
def test_every_effect_has_info_and_description():
    assert set(EFFECT_INFO) == set(EFFECTS)
    for name, info in EFFECT_INFO.items():
        assert info.name == name
        assert info.description, name
        assert info.category


def test_fade_is_the_only_contrast_effect():
    assert [n for n, i in EFFECT_INFO.items() if i.uses_contrast] == ["fade"]


def test_random_never_picks_no_effect():
    random.seed(0)
    picked = {effect_info("random").name for _ in range(500)}
    assert "no_effect" not in picked
    assert "slice" in picked


def test_two_way_function_picks_exit_by_images():
    exit_frames = [s.image for s in EFFECTS["grow_up"](D, NEW, BLANK, 0.03)]
    assert exit_frames == frames("grow_up", NEW, BLANK, True)
    enter_frames = [s.image for s in EFFECTS["grow_up"](D, BLANK, NEW, 0.03)]
    assert enter_frames == frames("grow_up", BLANK, NEW, False)


def test_engine_uses_the_exit_for_effect_out():
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, speed=1.0, clock=clock, sleep=clock.sleep)
    anim.post(Message("Hi", "grow_up", "grow_up", pause=0))
    anim.run_until_done()
    # entry: rows appear from the bottom; exit: rows vanish from the top
    shown = [lit_rows(i) for i in dev.images if i.getbbox()]
    tops = [r[0] for r in shown]
    k = tops.index(min(tops))
    assert tops[:k + 1] == sorted(tops[:k + 1], reverse=True)   # growing up
    assert tops[k:] == sorted(tops[k:])                         # top shrinks
    assert dev.images[-1].getbbox() is None


# -------------------------------------------------------------- scan ---
def test_scan_horiz():
    fin = frames("scan_horiz", BLANK, NEW, False)
    assert len(fin) == 24 - 10 + 1
    for x, f in zip(range(10, 24), fin):
        assert cols_lit(f) in ([x], [])              # one column (or a gap)
    assert fin[-1] == NEW
    fout = frames("scan_horiz", NEW, BLANK, True)
    assert [cols_lit(f) for f in fout[:10]] == [[x] for x in range(10, 20)]
    assert fout[-1] == BLANK


def test_scan_horizx():
    fin = frames("scan_horizx", BLANK, NEW, False)
    assert set(cols_lit(NEW)) - set(cols_lit(fin[0])) == {10}
    assert fin[-1] == NEW
    fout = frames("scan_horizx", NEW, BLANK, True)
    assert set(cols_lit(NEW)) - set(cols_lit(fout[-2])) == {24}
    assert fout[-1] == BLANK


def test_scan_vert():
    fin = frames("scan_vert", BLANK, NEW, False)
    assert [lit_rows(f) for f in fin[:8]] == [[y] for y in range(8)]
    assert fin[-1] == NEW
    fout = frames("scan_vert", NEW, BLANK, True)
    assert [lit_rows(f) for f in fout[:8]] == [[y] for y in range(7, -1, -1)]
    assert fout[-1] == BLANK
    fx = frames("scan_vertx", BLANK, NEW, False)
    assert lit_rows(fx[0]) == list(range(1, 8))


# -------------------------------------------------------------- grow ---
def test_grow_up():
    fin = frames("grow_up", BLANK, NEW, False)
    assert [lit_rows(f) for f in fin] == \
        [list(range(8 - k, 8)) for k in range(8)] + [list(range(8))]
    fout = frames("grow_up", NEW, BLANK, True)
    assert [lit_rows(f) for f in fout[:8]] == \
        [list(range(k, 8)) for k in range(1, 9)]
    assert fout[-1] == BLANK


def test_grow_down():
    fin = frames("grow_down", BLANK, NEW, False)
    assert [lit_rows(f) for f in fin] == [list(range(k)) for k in range(1, 9)]
    fout = frames("grow_down", NEW, BLANK, True)
    assert [lit_rows(f) for f in fout[:9]] == \
        [list(range(k)) for k in range(8, -1, -1)]
    assert fout[-1] == BLANK


# ---------------------------------------------------------- diagonal ---
@pytest.mark.parametrize("name,mx,my", [
    ("scroll_up_left", -1, -1), ("scroll_up_right", 1, -1),
    ("scroll_down_left", -1, 1), ("scroll_down_right", 1, 1)])
def test_diagonal(name, mx, my):
    fin = frames(name, BLANK, NEW, False)
    assert len(fin) == 8
    first = D.blank()
    first.paste(NEW, (-mx * 7, -my * 7))
    assert fin[0] == first                     # starts 7 px off ...
    assert fin[-1] == NEW                      # ... and moves into place
    fout = frames(name, NEW, BLANK, True)
    second = D.blank()
    second.paste(NEW, (mx * 2, my * 2))
    assert fout[1] == second                   # moves on in the same way
    assert fout[-1] == BLANK


# ------------------------------------------------------------ cursor ---
def test_closing_cursor_in():
    fin = frames("closing_cursor", BLANK, NEW, False)
    # first frame: the outer columns of the text, bars next to them
    assert cols_lit(fin[0]) == [10, 11, 23, 24]
    assert fin[-1] == NEW


def test_closing_cursor_out():
    fout = frames("closing_cursor", NEW, BLANK, True)
    a, b = span(NEW)
    half = (b - a) // 2
    assert {a + half, b - half} <= set(cols_lit(fout[0]))   # bars in middle
    assert fout[-1] == BLANK


def test_opening_cursor_in():
    fin = frames("opening_cursor", BLANK, NEW, False)
    a, b = span(NEW)
    half = (b - a) // 2
    # first frame: only the bars at the (empty) middle; with an odd width
    # both are the same column
    assert cols_lit(fin[0]) == sorted({a + half, b - half})
    assert fin[-1] == NEW


def test_opening_cursor_out():
    fout = frames("opening_cursor", NEW, BLANK, True)
    assert 10 not in cols_lit(fout[0]) and 24 not in cols_lit(fout[0])
    assert 11 in cols_lit(fout[0]) and 23 in cols_lit(fout[0])  # bars
    assert fout[-1] == BLANK


def test_cursor_effects_on_empty_text():
    for name in ("opening_cursor", "closing_cursor"):
        assert frames(name, BLANK, BLANK, False)[-1] == BLANK


# ------------------------------------------------------------- slice ---
def test_slice_in_flies_columns_in_one_by_one():
    fin = frames("slice", BLANK, NEW, False)
    targets = cols_lit(NEW)                  # 10..19, 22, 24
    placed = []
    for f in fin:
        lit = cols_lit(f)
        moving = [x for x in lit if x not in placed]
        assert len(moving) <= 1
        if moving and moving[0] == targets[len(placed)]:
            placed.append(moving[0])
    assert placed == targets
    assert fin[-1] == NEW
    expected = sum(len(range(63, x - 1, -SLICE_PIXELS)) +
                   ((63 - x) % SLICE_PIXELS != 0) for x in targets) + 1
    assert len(fin) == expected


def test_slice_out_flies_columns_out_to_the_left():
    fout = frames("slice", NEW, BLANK, True)
    for f in fout[:-1]:
        lit = cols_lit(f)
        assert len([x for x in lit if x < 10]) <= 1   # one flying column
    assert fout[-1] == BLANK


def test_slice_steps_are_short():
    steps = list(get_effect("slice", False)(D, BLANK, NEW, 0.04))
    assert steps[0].delay == pytest.approx(0.04 * SLICE_DELAY)


# --------------------------------------------------------- no_effect ---
def test_no_effect_keeps_what_is_shown():
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, speed=1.0, clock=clock, sleep=clock.sleep)
    anim.post(Message("Hi", "print", "no_effect", pause=0))
    anim.run_until_done()
    assert anim.zones[0].image.getbbox() is not None   # text stays
    anim.post(Message("Ho", "no_effect", "wipe", pause=0))
    anim.run_until_done()
    assert anim.done and anim.zones[0].image.getbbox() is None


def test_span_and_lit_columns():
    assert span(BLANK) is None and lit_columns(BLANK) == []
    assert span(NEW) == (10, 24)
    assert lit_columns(NEW) == list(range(10, 20)) + [22, 24]
