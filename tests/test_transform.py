"""Flip and invert per zone."""
import random

import pytest
from PIL import ImageChops, ImageOps

from ledfx import EFFECTS, FLIP_LR, FLIP_UD
from ledfx.engine import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import LEFT, TextRenderer

from helpers import make_display


def make(zones=None):
    clock = FakeClock()
    dev = RecordingDevice(64, 8, clock=clock)
    anim = Animator(dev, zones=zones, speed=1.0, clock=clock,
                    sleep=clock.sleep)
    return anim, dev


def zone_part(img, x0, x1):
    return img.crop((x0, 0, x1, 8))


TEXT = TextRenderer(32, 8).render("Ab", LEFT)   # asymmetric on purpose


@pytest.mark.parametrize("setup,expected", [
    (lambda a: a.set_invert(1, True), ImageChops.invert(TEXT)),
    (lambda a: a.set_zone_effect(1, True, FLIP_UD), ImageOps.flip(TEXT)),
    (lambda a: a.set_zone_effect(1, True, FLIP_LR), ImageOps.mirror(TEXT)),
    (lambda a: (a.set_zone_effect(1, True, FLIP_UD),
                a.set_zone_effect(1, True, FLIP_LR)), TEXT.rotate(180)),
], ids=["invert", "flip_ud", "flip_lr", "both_flips"])
def test_zone_effects(setup, expected):
    anim, dev = make(zones=[(0, 3), (4, 7)])
    setup(anim)
    anim.post(Message("Ab", align=LEFT), zone=0)
    anim.post(Message("Ab", align=LEFT), zone=1)
    anim.run_until_done()
    img = dev.images[-1]
    # zone 0 untouched, zone 1 transformed
    assert zone_part(img, 0, 32).tobytes() == TEXT.tobytes()
    assert zone_part(img, 32, 64).tobytes() == expected.tobytes()


def test_inverted_text_of_a_parola_font_is_dark():
    anim, dev = make(zones=[(0, 3), (4, 7)])
    anim.set_font(1, "sysfont")
    anim.set_invert(1, True)
    anim.post(Message("Ab", align=LEFT), zone=1)
    anim.run_until_done()
    text = TextRenderer(32, 8, font_name="sysfont").render("Ab", LEFT)
    shown = zone_part(dev.images[-1], 32, 64)
    assert ImageChops.logical_xor(shown, text).histogram()[255] == 32 * 8


def test_inverted_zone_is_lit_when_empty():
    anim, dev = make(zones=[(0, 3), (4, 7)])
    anim.set_invert(1, True)
    anim.tick()                               # redraw after the change
    img = dev.images[-1]
    assert zone_part(img, 32, 64).histogram()[255] == 32 * 8
    assert zone_part(img, 0, 32).getbbox() is None


def test_changing_look_redraws_without_a_message():
    anim, dev = make()
    anim.post(Message("Hi"))
    anim.run_until_done()
    n = len(dev.images)
    anim.set_zone_effect(0, True, FLIP_UD)
    anim.tick()
    assert len(dev.images) == n + 1
    assert dev.images[-1].tobytes() == ImageOps.flip(
        dev.images[-2]).tobytes()


def test_getters_and_validation():
    anim, _ = make()
    assert not anim.get_invert(0)
    anim.set_invert(0, True)
    assert anim.get_invert(0)
    anim.set_zone_effect(0, True, FLIP_LR)
    assert anim.get_zone_effect(0, FLIP_LR)
    assert not anim.get_zone_effect(0, FLIP_UD)
    with pytest.raises(ValueError):
        anim.set_zone_effect(0, True, "rotate")


@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_every_effect_works_flipped_and_inverted(name):
    plain, dev_p = make()
    looked, dev_l = make()
    looked.set_invert(0, True)
    looked.set_zone_effect(0, True, FLIP_LR)
    looked.tick()                    # the redraw caused by the new look
    start = len(dev_l.images)
    for anim in (plain, looked):
        random.seed(9)
        anim.post(Message("Abc", name, name, pause=0))
        anim.run_until_done()
    shown = dev_l.images[start:]
    assert len(dev_p.images) == len(shown)
    for a, b in zip(dev_p.images, shown):
        # every lit pixel is dark, also the bars the effects store as 1
        assert ImageChops.logical_xor(b, ImageOps.mirror(a)).histogram()[
            255] == 64 * 8


def test_display_look_applies_to_blocking_playback():
    from ledfx import run_effect
    d, dev, _ = make_display()
    d.look.invert = True
    d.look.flip_ud = True
    new = d.render("Hi")
    run_effect(d, "wipe", d.blank(), new)
    assert dev.images[-1].tobytes() == ImageChops.invert(
        ImageOps.flip(new)).tobytes()


def test_display_look_applies_to_display_text():
    from ledfx import display_text
    d, dev, _ = make_display()
    d.look.flip_lr = True
    display_text(d, "Ab", enter="print", leave=None, pause=0)
    assert dev.images[-1].tobytes() == ImageOps.mirror(
        d.render("Ab")).tobytes()


def test_demo_flags(tmp_path):
    from ledfx.demo import main
    main(["--record", str(tmp_path), "--effects", "wipe", "--invert",
          "--flip-ud", "--mode", "zones"])
    assert (tmp_path / "zones.gif").exists()
