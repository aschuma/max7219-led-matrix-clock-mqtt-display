"""Text rendering and fonts."""
import pytest

from ledfx import TextRenderer, check_bitmap_font, prepare_bitmap_text


def test_render_is_centered():
    r = TextRenderer(64, 8)
    img = r.render("I")
    left, _, right, _ = img.getbbox()
    assert img.size == (64, 8)
    assert abs(left - (64 - right)) <= 1


def test_render_empty_is_blank():
    r = TextRenderer(64, 8)
    assert r.render("").getbbox() is None
    assert r.render_wide("").size == (1, 8)


def test_render_wide_is_cropped_to_text():
    r = TextRenderer(64, 8)
    img = r.render_wide("Luma LED Matrix Effects")
    assert img.width > 64
    box = img.getbbox()
    assert box[0] == 0 and box[2] == img.width


@pytest.mark.parametrize("font", ["cp437", "lcd", "sinclair", "speccy",
                                  "tiny"])
def test_all_builtin_fonts_render(font):
    assert TextRenderer(64, 8, font_name=font).render("Abc 12").getbbox()


def test_unknown_font_raises():
    with pytest.raises(ValueError):
        TextRenderer(64, 8, font_name="nope")


def test_umlauts():
    assert prepare_bitmap_text("Grüße", "tiny") == "Gruesse"
    assert prepare_bitmap_text("ä", "cp437") == chr(0x84)
    assert prepare_bitmap_text("€", "tiny") == "?"


def test_check_bitmap_font_missing_file():
    assert check_bitmap_font("/does/not/exist.bdf", 8) == ("ERROR", 0)
