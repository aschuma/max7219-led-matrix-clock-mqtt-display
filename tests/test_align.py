"""Alignment, text extent, long text."""
import pytest
from PIL import Image

from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import CENTER, LEFT, RIGHT, TextRenderer

LONG = "This text is far too long for 64 px"


def cols(img):
    box = img.getbbox()
    return (box[0], box[2] - 1) if box else None


def make(zones=None):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=zones, speed=1.0, clock=clock,
                    sleep=clock.sleep)
    return anim, dev, clock


# ---------------------------------------------------------------- render ---
def test_short_text_left_center_right():
    r = TextRenderer(64, 8)
    w = r.render_wide("Hi").width
    assert cols(r.render("Hi", LEFT)) == (0, w - 1)
    assert cols(r.render("Hi", RIGHT)) == (64 - w, 63)
    left, right = cols(r.render("Hi", CENTER))
    assert abs(left - (63 - right)) <= 1


def test_extent_matches_image():
    r = TextRenderer(64, 8)
    for align in (LEFT, CENTER, RIGHT):
        t = r.layout("Hello", align)
        assert t.extent == cols(t.image)
        assert t.fits


def test_empty_text_has_no_extent():
    t = TextRenderer(64, 8).layout("", LEFT)
    assert t.extent is None and t.image.getbbox() is None


def test_long_text_is_cut_like_parola():
    r = TextRenderer(64, 8)
    wide = r.render_wide(LONG)
    assert wide.width > 64
    left = r.layout(LONG, LEFT)
    right = r.layout(LONG, RIGHT)
    center = r.layout(LONG, CENTER)
    assert not left.fits and left.width == wide.width
    # LEFT keeps the start, RIGHT the end, CENTER the middle
    assert left.image.tobytes() == wide.crop((0, 0, 64, 8)).tobytes()
    assert right.image.tobytes() == wide.crop(
        (wide.width - 64, 0, wide.width, 8)).tobytes()
    off = (wide.width - 64) // 2
    assert center.image.tobytes() == wide.crop(
        (off, 0, off + 64, 8)).tobytes()
    assert left.extent == right.extent == center.extent == (0, 63)


def test_invalid_alignment():
    with pytest.raises(ValueError):
        TextRenderer(64, 8).render("x", "middle")


def test_center_is_unchanged_default():
    r = TextRenderer(64, 8)
    assert r.render("Abc").tobytes() == r.render("Abc", CENTER).tobytes()


# ----------------------------------------------------------------- engine ---
def test_message_alignment_in_zone():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.post(Message("Hi", align=LEFT), zone=1)
    anim.run_until_done()
    left, _ = cols(dev.images[-1])
    assert left == 32                     # starts at the zone's first column


def test_zone_default_alignment():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.set_alignment(1, RIGHT)
    anim.post(Message("Hi"), zone=1)
    anim.run_until_done()
    assert cols(dev.images[-1])[1] == 63
    with pytest.raises(ValueError):
        anim.set_alignment(1, "up")


def test_message_alignment_overrides_zone():
    anim, dev, _ = make()
    anim.set_alignment(0, RIGHT)
    anim.post(Message("Hi", align=LEFT))
    anim.run_until_done()
    assert cols(dev.images[-1])[0] == 0


def test_get_text_extent_in_display_columns():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    assert anim.get_text_extent(1) is None
    anim.post(Message("Hi", "wipe", "wipe", pause=1, align=LEFT), zone=1)
    anim.tick()
    w = TextRenderer(32, 8).render_wide("Hi").width
    assert anim.get_text_extent(1) == (32, 32 + w - 1)
    anim.run_until_done()
    assert anim.get_text_extent(1) is None     # gone after effect_out


def test_invalid_align_or_overflow_rejected_at_post():
    anim, _, _ = make()
    with pytest.raises(ValueError):
        anim.post(Message("x", align="middle"))
    with pytest.raises(ValueError):
        anim.post(Message("x", overflow="wrap"))


# ------------------------------------------------------------- long text ---
def test_overflow_scroll_scrolls_long_text_through():
    anim, dev, clock = make()
    r = TextRenderer(64, 8)
    wide = r.render_wide(LONG)
    anim.post(Message(LONG, overflow="scroll", pause=0.5,
                      effect_out="scroll_left"))
    anim.run_until_done()
    # one frame per pixel until the end is visible, then scroll_left out
    assert len(dev.images) == wide.width + 65
    end_of_in = dev.images[wide.width - 1]
    assert end_of_in.tobytes() == r.render(LONG, RIGHT).tobytes()
    # frame k shows the first k columns of the text at the right edge
    for k in (1, 10, 64):
        frame = dev.images[k - 1]
        assert frame.crop((64 - k, 0, 64, 8)).tobytes() == \
            wide.crop((0, 0, k, 8)).tobytes()
    assert dev.images[-1].getbbox() is None


def test_overflow_scroll_short_text_uses_effect_in():
    anim, dev, _ = make()
    anim.post(Message("Hi", effect_in="wipe", overflow="scroll"))
    anim.run_until_done()
    assert len(dev.images) == 65                  # a normal wipe


def test_overflow_scroll_starts_from_current_text():
    anim, dev, _ = make()
    r = TextRenderer(64, 8)
    anim.post(Message("Hello", pause=0))
    anim.post(Message(LONG, overflow="scroll", pause=0))
    anim.run_until_done()
    # second frame: "Hello" pushed one pixel to the left
    shifted = Image.new("1", (64, 8), 0)
    shifted.paste(r.render("Hello"), (-1, 0))
    second = dev.images[1].crop((0, 0, 63, 8))
    assert second.tobytes() == shifted.crop((0, 0, 63, 8)).tobytes()


def test_overflow_clip_is_default():
    anim, dev, _ = make()
    anim.post(Message(LONG, align=LEFT))
    anim.run_until_done()
    assert len(dev.images) == 1
    assert dev.images[0].tobytes() == TextRenderer(64, 8).render(
        LONG, LEFT).tobytes()


def test_indent_moves_the_text_to_the_right():
    r = TextRenderer(64, 8)
    plain, moved = r.layout("Hi", LEFT), r.layout("Hi", LEFT, 3)
    a, b = plain.extent
    assert moved.extent == (a + 3, b + 3) == cols(moved.image)
    with pytest.raises(ValueError):
        Message("Hi", indent=-1).validate()
