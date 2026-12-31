"""The bundled Parola fonts (ledfx/parola_fonts.py)."""
import os

import pytest

from ledfx import (EXT_ASCII, NUMERIC_7SEG, PAROLA_FONTS, SYSFONT,
                   TextRenderer, load_parola_fonts)
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice

PAROLA = os.path.join(os.path.dirname(__file__), os.pardir, "_parola")


def cols(img):
    """Column bytes of a 1-bit image, trailing blank columns removed."""
    out = [sum(1 << y for y in range(img.height) if img.getpixel((x, y)))
           for x in range(img.width)]
    while out and out[-1] == 0:
        out.pop()
    return out


def test_registry():
    assert PAROLA_FONTS == {"sysfont": SYSFONT, "extascii": EXT_ASCII,
                            "numeric7seg": NUMERIC_7SEG}
    for name, font in PAROLA_FONTS.items():
        assert font.name == name and font.height == 8
        assert all(font.glyphs.values())          # no empty glyphs stored


def test_glyphs_are_keyed_by_unicode():
    assert SYSFONT.columns("ü") == [0x3a, 0x40, 0x40, 0x7a]
    assert SYSFONT.columns("€") == [0x3e, 0x55, 0x55, 0x55, 0x41]
    assert SYSFONT.columns("♥") == [0x1c, 0x3e, 0x7c, 0x3e, 0x1c]
    assert SYSFONT.columns("°") == [0x02, 0x05, 0x02]
    assert EXT_ASCII.columns("€") is not None          # Windows-1252 0x80
    assert EXT_ASCII.columns("—") is not None          # 0x97
    assert EXT_ASCII.columns("\x80") is None           # no raw C codes
    assert NUMERIC_7SEG.columns("0") == [0x7f, 0x41, 0x41, 0x41, 0x7f]
    assert NUMERIC_7SEG.columns("G") is None


@pytest.mark.parametrize("name", sorted(PAROLA_FONTS))
def test_font_by_name_matches_font_object(name):
    by_name = TextRenderer(64, 8, name)
    by_obj = TextRenderer(64, 8, parola_font=PAROLA_FONTS[name])
    assert by_name.parola is PAROLA_FONTS[name]
    assert cols(by_name.render("12:34")) == cols(by_obj.render("12:34"))


def test_explicit_parola_font_wins_over_name():
    r = TextRenderer(64, 8, "sysfont", parola_font=NUMERIC_7SEG)
    assert r.parola is NUMERIC_7SEG


def test_unknown_font_name():
    with pytest.raises(ValueError):
        TextRenderer(64, 8, "nosuchfont")


def test_umlauts_render_without_transliteration():
    r = TextRenderer(64, 8, "sysfont")
    img = r.render_wide("ü")
    assert cols(img) == SYSFONT.columns("ü")


def test_set_font_by_name_in_a_zone():
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, contrast=16, clock=clock, sleep=clock.sleep)
    anim.set_font(0, "numeric7seg")
    anim.post(Message("8", pause=0))
    anim.run_until_done()
    frame = dev.images[-1]
    lit = [x for x in range(64) if any(frame.getpixel((x, y))
                                       for y in range(8))]
    assert len(lit) == 5                           # the 7-segment "8"


@pytest.mark.skipif(not os.path.isdir(PAROLA), reason="_parola not present")
def test_bundled_fonts_match_the_c_tables():
    """Every glyph equals its C original (sysfont: Latin-1 codes only,
    ExtASCII: decoded as Windows-1252)."""
    sys_c = load_parola_fonts(os.path.join(
        PAROLA, "MD_MAX72XX", "src", "MD_MAX72xx_font.cpp"))["_sysfont"]
    for code in range(160, 256):
        if sys_c.glyphs[code]:
            assert SYSFONT.glyphs[code] == sys_c.glyphs[code], code
    ext_c = load_parola_fonts(os.path.join(
        PAROLA, "MD_Parola", "examples", "Parola_UFT-8_Display",
        "Parola_Fonts_data.h"))["ExtASCII"]
    for code, glyph in ext_c.glyphs.items():
        if glyph and code >= 32 and code != 127:
            try:
                ch = bytes([code]).decode("cp1252")
            except UnicodeDecodeError:
                continue
            assert EXT_ASCII.columns(ch) == glyph, code
