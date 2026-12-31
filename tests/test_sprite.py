"""The sprite effect."""
import os

import pytest
from PIL import Image

from ledfx import SPRITES, EFFECT_INFO, Sprite, get_effect, load_sprites
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice

from helpers import make_display

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAROLA = os.path.join(ROOT, "_parola")

# 3 columns, 2 frames; column 0 (the leading edge) is a full bar
SP = Sprite.from_data([0xFF, 0x81, 0x81,
                       0xFF, 0x42, 0x42], width=3, frames=2)


class Canvas:
    W, H = 64, 8
    contrast = 16
    owns_contrast = True
    sprite_in = SP
    sprite_out = SP

    def blank(self):
        return Image.new("1", (self.W, self.H), 0)


D = Canvas()
NEW = D.blank()
NEW.paste(1, (20, 2, 40, 6))
BLANK = D.blank()


def col(img, x):
    return sum(1 << y for y in range(8) if img.getpixel((x, y)))


def run(old, new, exiting, d=D):
    return [s.image for s in get_effect("sprite", exiting)(d, old, new, 0.03)]


# ------------------------------------------------------------ data ---
def test_sprite_validation_and_frames():
    assert SP.columns(0) == (0xFF, 0x81, 0x81)
    assert SP.columns(3) == (0xFF, 0x42, 0x42)          # wraps
    with pytest.raises(ValueError):
        Sprite.from_data([1, 2, 3], width=2, frames=2)
    with pytest.raises(ValueError):
        Sprite.from_data([256], width=1)


def test_from_art_pads_frames_and_builtins_are_valid():
    s = Sprite.from_art(("#",), ("##",))
    assert (s.width, s.frames, s.data) == (2, 2, (1, 0, 1, 1))
    for name, sp in SPRITES.items():
        assert sp.width >= 1 and sp.frames >= 1, name


def test_load_sprites_from_sketch(tmp_path):
    ino = tmp_path / "s.ino"
    ino.write_text('''
#define W_BOX 2
const uint8_t F_BOX = 3;   // frames
const uint8_t PROGMEM box[F_BOX * W_BOX] =  // a box
{
  0x01, 0x02,
  0x03, 0x04,
  0x05, 0x06,
};
const uint8_t PROGMEM swapped[W_BOX * F_BOX] = { 1,2, 3,4, 5,6 };
const uint8_t other[] = { 1, 2 };
const uint8_t W_HEX = 0x02;
const uint8_t PROGMEM hexed[1 * W_HEX] = { B00000001, 0x80 };
''')
    sprites = load_sprites(str(ino))
    assert set(sprites) == {"box", "swapped", "hexed"}
    assert sprites["hexed"].data == (1, 128)
    assert (sprites["box"].width, sprites["box"].frames) == (2, 3)
    assert sprites["swapped"] == Sprite((1, 2, 3, 4, 5, 6), 2, 3, "swapped")


@pytest.mark.skipif(not os.path.isdir(PAROLA), reason="_parola not present")
def test_real_parola_sprites():
    sprites = load_sprites(os.path.join(
        PAROLA, "MD_Parola", "examples", "Parola_Sprites_Library",
        "Parola_Sprites_Library.ino"))
    assert (sprites["pacman1"].width, sprites["pacman1"].frames) == (8, 6)
    assert sprites["pacman1"].columns(0)[1] == 0x81     # open mouth leads
    assert {"rocket", "heart", "invader", "pacman2"} <= set(sprites)


# ---------------------------------------------------------- effect ---
def test_sprite_in_runs_left_to_right_revealing_the_text():
    frames = run(BLANK, NEW, False)
    assert len(frames) == 64 + 3 + 1
    # first frame: leading edge at x=0, the rest of it is off screen
    assert col(frames[0], 0) == 0xFF and frames[0].crop(
        (1, 0, 64, 8)).getbbox() is None
    # sprite at lead=30: drawn mirrored (leading edge on the right),
    # text visible behind (left), cleared ahead (right)
    f = frames[30]
    assert [col(f, x) for x in (28, 29, 30)] == [0x81, 0x81, 0xFF]  # frame 0
    assert [col(frames[31], x) for x in (29, 30)] == [0x42, 0x42]  # frame 1
    assert col(f, 25) == col(NEW, 25)                  # behind: text
    assert f.crop((31, 0, 64, 8)).getbbox() is None    # ahead: cleared
    assert frames[-1] == NEW


def test_sprite_out_runs_right_to_left_wiping_the_text():
    frames = run(NEW, BLANK, True)
    assert len(frames) == 64 + 3 + 1 + 1
    f = frames[30]                                      # lead = 63 - 30
    lead = 33
    assert [col(f, x) for x in (lead, lead + 1, lead + 2)] == [0xFF, 0x81,
                                                              0x81]
    assert col(f, 25) == col(NEW, 25)                  # ahead: text
    assert f.crop((lead + 3, 0, 64, 8)).getbbox() is None   # behind: gone
    assert frames[-1] == BLANK


def test_without_sprite_it_prints():
    class NoSprite(Canvas):
        sprite_in = sprite_out = None
    assert run(BLANK, NEW, False, NoSprite()) == [NEW]
    assert run(NEW, BLANK, True, NoSprite()) == [BLANK]


def test_sprite_is_not_picked_by_random():
    assert not EFFECT_INFO["sprite"].in_random


# ---------------------------------------------------------- wiring ---
def make(zones=None):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=zones, speed=1.0, clock=clock,
                    sleep=clock.sleep)
    return anim, dev


def test_zone_sprite_and_message_override():
    other = Sprite.from_data([0x18], width=1)
    anim, dev = make(zones=[(0, 3), (4, 7)])
    anim.set_sprite_data(1, SP)
    assert anim.zone(1).sprites == (SP, SP)
    anim.post(Message("Hi", "sprite", "sprite", pause=0), zone=1)
    anim.post(Message("Hi", "sprite", pause=0, sprite_in=other), zone=0)
    anim.run_until_done()
    shown = {col(img, x) for img in dev.images for x in range(32, 64)}
    assert 0x81 in shown                         # zone 1: SP
    left = {col(img, x) for img in dev.images for x in range(0, 32)}
    assert 0x18 in left and 0x81 not in left     # zone 0: its own sprite
    assert dev.images[-1].crop((0, 0, 32, 8)).getbbox() is not None
    assert dev.images[-1].crop((32, 0, 64, 8)).getbbox() is None


def test_display_sprite_used_by_blocking_and_display_text():
    from ledfx import display_text, run_effect
    d, dev, _ = make_display()
    d.set_sprite_data(SP)
    run_effect(d, "sprite", d.blank(), d.render("Hi"))
    assert any(col(img, 10) == 0x81 for img in dev.images)
    n = len(dev.images)
    display_text(d, "Ho", enter="sprite", leave="sprite", pause=0)
    assert len(dev.images) - n > 2 * 64
    assert dev.images[-1].getbbox() is None


def test_demo_sprite_option(tmp_path):
    from ledfx.demo import main
    main(["--record", str(tmp_path), "--effects", "sprite", "--sprite",
          "walker"])
    assert (tmp_path / "sprite.gif").exists()
    with pytest.raises(SystemExit):
        main(["--record", str(tmp_path), "--effects", "sprite", "--sprite",
              "nope"])
