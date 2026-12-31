"""Custom characters, character and scroll spacing, Parola fonts."""
import os

import pytest
from PIL import Image, ImageFont

from ledfx import ICONS, from_art, load_parola_fonts, parse_parola_font
from ledfx.effects.scroll import scroll_through
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import LEFT, TextRenderer

from helpers import make_display

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAROLA = os.path.join(ROOT, "_parola")

BOX = [3, 7, 5, 7]                      # 3 columns: a small box


def cols(img):
    """Columns of an image as bytes (bit 0 = top row)."""
    px = img.load()
    return [sum(1 << y for y in range(img.height) if px[x, y])
            for x in range(img.width)]


def make(zones=None):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=zones, speed=1.0, clock=clock,
                    sleep=clock.sleep)
    return anim, dev, clock


# ------------------------------------------------------ the column path ---
@pytest.mark.parametrize("font", ["cp437", "lcd", "sinclair", "speccy",
                                  "tiny"])
@pytest.mark.parametrize("msg", ["Hello World", "12:34", " a  b ",
                                 "Grüße ÄÖÜ", "|!.,;"])
def test_column_path_matches_luma(font, msg):
    """With spacing 1 the new column renderer draws exactly like luma's
    proportional legacy text, which the golden frames are based on."""
    r = TextRenderer(64, 8, font)
    assert r._draw_runs([("text", msg)], 1).getbbox() == \
        r._draw_plain(msg, 1).getbbox()
    a = r.render_wide(msg)
    r.set_char_spacing(1)
    r.add_char("\ue000", BOX)                     # forces the run path
    b = r.render_wide(msg)
    assert a.tobytes() == b.tobytes()


# ---------------------------------------------------- custom characters ---
def test_custom_char_and_token():
    r = TextRenderer(64, 8)
    r.add_char("{box}", BOX)
    img = r.render_wide("{box}")
    assert cols(img) == [7, 5, 7]
    # in text: glyph + 1 blank column, then the text
    mixed = r.render_wide("{box}1")
    one = r.render_wide("1")
    assert cols(mixed)[:4] == [7, 5, 7, 0]
    assert cols(mixed)[4:] == cols(one)


def test_custom_char_overrides_font_and_del_char_restores():
    r = TextRenderer(64, 8)
    plain = r.render_wide("A").tobytes()
    r.add_char("A", BOX)
    assert cols(r.render_wide("A")) == [7, 5, 7]
    assert r.del_char("A")
    assert not r.del_char("A")
    assert r.render_wide("A").tobytes() == plain


def test_longest_token_wins():
    r = TextRenderer(64, 8)
    r.add_char("{", [1, 1])
    r.add_char("{up}", [2, 255, 255])
    assert cols(r.render_wide("{up}")) == [255, 255]


def test_glyph_validation():
    r = TextRenderer(64, 8)
    for bad in ([], [3, 1, 2], [1, 256]):
        with pytest.raises(ValueError):
            r.add_char("x", bad)
    with pytest.raises(ValueError):
        r.add_char("", BOX)


def test_custom_chars_with_pil_fonts():
    """Custom glyphs mix with PIL (BDF/PCF, TTF) fonts too."""
    r = TextRenderer(64, 8)
    r.bdf = ImageFont.load_default_imagefont()     # a PIL bitmap font
    one = r.render_wide("1")
    r.add_char("{box}", BOX)
    img = r.render_wide("1{box}")
    assert cols(img)[-3:] == [7, 5, 7]
    assert cols(img)[:one.width] == cols(one)
    # extra spacing (spacing - 1) is added after each character's advance
    narrow = r.render_wide("11").width
    r.set_char_spacing(3)
    assert r.render_wide("11").width == narrow + 2


def test_from_art_and_icons():
    assert from_art("#.", ".#") == [2, 1, 2]
    with pytest.raises(ValueError):
        from_art(*["#"] * 9)
    r = TextRenderer(64, 8)
    for key, glyph in ICONS.items():
        r.add_char(key, glyph)
        assert r.render_wide(key).getbbox() is not None, key
        assert glyph[0] <= 8


def test_custom_chars_in_zones_and_set_font_keeps_them():
    anim, dev, _ = make(zones=[(0, 3), (4, 7)])
    anim.add_chars({"°": BOX}, z=1)
    anim.post(Message("°", align=LEFT), zone=0)
    anim.post(Message("°", align=LEFT), zone=1)
    anim.run_until_done()
    img = dev.images[-1]
    assert cols(img.crop((32, 0, 35, 8))) == [7, 5, 7]
    assert cols(img.crop((0, 0, 3, 8))) != [7, 5, 7]   # cp437's own °
    anim.set_font(1, "tiny")
    assert "°" in anim.zone(1).renderer.custom
    anim.del_char("°")
    assert "°" not in anim.zone(1).renderer.custom


def test_display_add_char():
    d, dev, _ = make_display()
    d.add_char("{box}", BOX)
    assert cols(d.render_wide("{box}")) == [7, 5, 7]


# ------------------------------------------------------- char spacing ---
def test_char_spacing():
    r = TextRenderer(64, 8)
    base = r.render_wide("III").width
    r.set_char_spacing(3)
    assert r.render_wide("III").width == base + 2 * 2
    r.set_char_spacing(0)
    assert r.render_wide("III").width == base - 2
    with pytest.raises(ValueError):
        r.set_char_spacing(-1)


def test_char_spacing_in_zone():
    anim, dev, _ = make()
    anim.set_char_spacing(0, 3)
    anim.post(Message("II", align=LEFT))
    anim.run_until_done()
    r = TextRenderer(64, 8, char_spacing=3)
    assert dev.images[-1].tobytes() == r.render("II", LEFT).tobytes()


# ------------------------------------------------------- scroll spacing ---
class Canvas64:
    W, H = 64, 8

    def blank(self):
        return Image.new("1", (64, 8), 0)


def test_scroll_through_default_unchanged():
    d = Canvas64()
    text = Image.new("1", (100, 8), 1)
    frames = list(scroll_through(d, d.blank(), text, 0.03))
    assert len(frames) == 100


def test_scroll_through_spacing_starts_after_old_text():
    d = Canvas64()
    old = d.blank()
    old.paste(1, (0, 0, 20, 8))                   # old text ends at x=19
    text = Image.new("1", (100, 8), 1)
    frames = list(scroll_through(d, old, text, 0.03, spacing=5))
    # first frame: gap of 5 columns, moved by one
    first = cols(frames[0].image)
    assert first[18] == 255 and first[19:24] == [0] * 5 and first[24] == 255
    assert cols(frames[-1].image) == [255] * 64   # text's end at the edge
    assert len(frames) == 25 - (64 - 100)


def test_long_message_ticker_with_scroll_spacing():
    anim, dev, _ = make()
    anim.set_scroll_spacing(0, 4)
    long = "A long message that runs"
    anim.post(Message(long, pause=0, overflow="scroll"))
    anim.post(Message(long, pause=0, overflow="scroll"))
    anim.run_until_done()
    text = TextRenderer(64, 8).render_wide(long)
    w = text.width
    # first run comes in from the edge (w steps); the second starts 4
    # columns after the first's end, which sits at the right edge
    assert len(dev.images) == w + (w + 4)
    c = cols(dev.images[w + 4])      # 5 steps into the second run
    assert c[58] != 0                # last column of the first run
    assert c[59:63] == [0] * 4       # the scroll spacing
    assert c[63] != 0                # first column of the second run
    with pytest.raises(ValueError):
        anim.set_scroll_spacing(0, -1)


# --------------------------------------------------------- Parola fonts ---
def test_parse_parola_font_versions():
    v1 = parse_parola_font([ord("F"), 1, 65, 66, 7, 2, 1, 2, 1, 255])
    assert (v1.first, v1.last, v1.height) == (65, 66, 7)
    assert v1.glyphs == {65: [1, 2], 66: [255]}
    v2 = parse_parola_font([ord("F"), 2, 0, 65, 0, 65, 8, 1, 9])
    assert v2.glyphs == {65: [9]}
    v0 = parse_parola_font([1, 3] * 256)
    assert len(v0.glyphs) == 256 and v0.glyphs[0] == [3]
    with pytest.raises(ValueError):
        parse_parola_font([ord("F"), 1, 65, 65, 16, 1, 1])   # 16 px high
    with pytest.raises(ValueError):
        parse_parola_font([ord("F"), 1, 65, 66, 8, 1, 1])    # cut off
    for header in ([ord("F")], [ord("F"), 1, 65], [ord("F"), 2, 0, 65, 0]):
        with pytest.raises(ValueError, match="header"):
            parse_parola_font(header)


def test_c_number_literals(tmp_path):
    src = tmp_path / "f.h"
    src.write_text('''
const uint8_t font7[] = { 'F', 1, 'A', 'B', 8,
  2, B0000111, 010,      // Arduino binary, octal
  3, 0x01u, '\\n', '\\\'',  // suffix, escapes
};
''')
    fonts = load_parola_fonts(str(src))
    assert fonts["font7"].glyphs == {65: [7, 8], 66: [1, 10, 39]}


def test_load_parola_fonts_from_c_source(tmp_path):
    src = tmp_path / "Font_Data.h"
    src.write_text('''
// a comment with { braces };
MD_MAX72XX::fontType_t tiny[] PROGMEM =
{
  'F', 1, 'A', 'B', 8,   /* header */
  2, 0x7F, 0b0001001,    // A
  1, 255,                // B
};
const uint8_t notAFont[] = { 1, 2, 3 };
''')
    fonts = load_parola_fonts(str(src))
    assert list(fonts) == ["tiny"]
    assert fonts["tiny"].glyphs == {65: [127, 9], 66: [255]}


def test_parola_font_rendering_keeps_glyphs_and_spacing():
    font = parse_parola_font([ord("F"), 1, 32, 66, 8,
                              2, 0, 0,                      # space
                              *([0] * 32),                  # 33..64 empty
                              3, 0, 7, 0,                   # A, padded
                              1, 255])                      # B
    r = TextRenderer(64, 8, parola_font=font)
    assert cols(r.render_wide("AB")) == [7, 0, 0, 255]   # kept + 1 spacing
    r.set_char_spacing(2)
    assert cols(r.render_wide("A B")) == [7, 0, 0, 0, 0, 0, 0, 0, 255]


def test_parola_font_encoding():
    data = [ord("F"), 2, 0, 0, 0, 255, 8] + [1, 0] * 256
    font = parse_parola_font(data, encoding="cp437")
    font.glyphs[0x84] = [255]                          # ä in cp437
    assert font.columns("ä") == [255]
    assert parse_parola_font(data).columns("ä") == [0]   # by ord(): 0xE4
    assert parse_parola_font(data).columns("€") is None  # beyond 255


@pytest.mark.skipif(not os.path.isdir(PAROLA), reason="_parola not present")
def test_real_parola_fonts():
    sys = load_parola_fonts(os.path.join(
        PAROLA, "MD_MAX72XX", "src", "MD_MAX72xx_font.cpp"))["_sysfont"]
    assert sys.glyphs[65] == [126, 9, 9, 9, 126]
    r = TextRenderer(64, 8, parola_font=sys)
    assert r.render("Hello").getbbox() is not None
    seg = load_parola_fonts(os.path.join(
        PAROLA, "MD_Parola", "examples", "Parola_Zone_TimeMsg",
        "Font_Data.h"))
    assert "numeric7Seg" in seg


def test_demo_parola_font_and_icons(tmp_path):
    from ledfx.demo import main
    src = tmp_path / "f.h"
    data = ", ".join(["'F'", "1", "32", "126", "8"] + ["1, 255"] * 95)
    src.write_text("const uint8_t myFont[] = { " + data + " };")
    main(["--record", str(tmp_path), "--effects", "print",
          "--parola-font", f"{src}:myFont", "--char-spacing", "2",
          "--icons", "--text", "{sun} 21°"])
    assert (tmp_path / "print.gif").exists()
