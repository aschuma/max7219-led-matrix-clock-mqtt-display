"""Text rendering and fonts."""
import pytest

from ledfx import (TextRenderer, check_bitmap_font, load_bitmap_font,
                   prepare_bitmap_text)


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


# ------------------------------------------------------- BDF/PCF files ---
def write_bdf(path, chars, height=7):
    """A small BDF font: every character is a 4 px wide pattern of its
    own, `height` px high."""
    lines = ["STARTFONT 2.1", "FONT -test-fixed", f"SIZE {height} 75 75",
             f"FONTBOUNDINGBOX 5 {height} 0 0", "STARTPROPERTIES 2",
             f"FONT_ASCENT {height}", "FONT_DESCENT 0", "ENDPROPERTIES",
             f"CHARS {len(chars)}"]
    for ch in chars:
        code = ch.encode("latin-1")[0]
        rows = [f"{((code * (y + 3)) % 15 + 1) << 4:02X}"
                for y in range(height)]
        lines += [f"STARTCHAR c{code}", f"ENCODING {code}", "SWIDTH 500 0",
                  "DWIDTH 5 0", f"BBX 4 {height} 0 0", "BITMAP", *rows,
                  "ENDCHAR"]
    path.write_text("\n".join(lines + ["ENDFONT", ""]))
    return str(path)


LATIN = "Aag0i|jp12:"


def test_load_bitmap_font_and_render(tmp_path):
    import gzip
    path = write_bdf(tmp_path / "t.bdf", LATIN)
    r = TextRenderer(64, 8, bdf_path=path)
    assert r.bdf_height == 7
    img = r.render_wide("12:")
    assert img.width == 3 * 5 - 1 and img.getbbox() is not None
    packed = tmp_path / "t.bdf.gz"
    packed.write_bytes(gzip.compress((tmp_path / "t.bdf").read_bytes()))
    again = TextRenderer(64, 8, bdf_path=str(packed)).render_wide("12:")
    assert again.tobytes() == img.tobytes()
    with pytest.raises(ValueError):
        load_bitmap_font(write_bdf(tmp_path / "t.txt", LATIN))


@pytest.mark.parametrize("chars,height,status", [
    (LATIN + "äöüß", 7, "OK"),
    (LATIN, 7, "NOUML"),
    (LATIN + "äöüß", 12, "TALL"),
    ("A0i|", 7, "EMPTY"),                 # no lower-case letters
])
def test_check_bitmap_font_status(tmp_path, chars, height, status):
    path = write_bdf(tmp_path / "t.bdf", chars, height)
    assert check_bitmap_font(path, 8) == (status, height)
