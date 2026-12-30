"""The old modules keep offering their previous API."""
import pytest

import led_effects
import led_effects2
from helpers import make_display
from ledfx import set_effect_speed
from ledfx.recording import FakeClock, RecordingDevice

OLD_API = [
    "ANIMATION_SPEED", "BASE_DELAY", "BITMAP_FONTS", "Display", "EFFECTS",
    "Effect", "Img", "Rect", "blend", "check_bitmap_font", "display_text",
    "load_bitmap_font", "mask_from", "prepare_bitmap_text", "run_effect",
    "scroll_text", "print_", "wipe", "wipe_right_to_left", "wipe_up",
    "wipe_down", "wipe_cursor", "opening", "closing", "scan_horiz",
    "scan_vert", "blinds", "mesh", "slice_", "push_left", "push_right",
    "push_up", "push_down", "dissolve", "fade", "main",
]


def test_led_effects_api():
    for name in OLD_API:
        assert hasattr(led_effects, name), name
    assert led_effects.ANIMATION_SPEED == 2.0


def test_led_effects2_api():
    for name in OLD_API + ["display_sequence"]:
        assert hasattr(led_effects2, name), name
    assert led_effects2.ANIMATION_SPEED == 1.9


def test_led_effects2_display_default_speed():
    clock = FakeClock()
    dev = RecordingDevice(clock=clock)
    d = led_effects2.Display(dev, clock=clock, sleep=clock.sleep)
    assert d.speed == 1.9


@pytest.mark.parametrize("module", [led_effects, led_effects2])
def test_legacy_dissolve_explicit_step_controls_random_dots(module):
    d, dev, _ = make_display()
    new = d.render("Hi")
    module.dissolve(d, d.blank(), new, 0.03, step=64)
    assert len(dev.images) == 8
    assert dev.images[-1].tobytes() == new.tobytes()


@pytest.mark.parametrize("effect", [led_effects.wipe, led_effects.EFFECTS["wipe"]])
def test_legacy_effect_uses_configured_speed(effect):
    d, _, clock = make_display()
    old, new = d.blank(), d.render("Hi")
    effect(d, old, new, 0.03)
    normal = clock.now
    set_effect_speed("wipe", 2)
    try:
        effect(d, old, new, 0.03)
    finally:
        set_effect_speed("wipe", 1)
    assert clock.now - normal == pytest.approx(normal / 2)


def test_old_display_attributes():
    d, _, _ = make_display()
    for attr in ["device", "W", "H", "speed", "contrast", "font_name", "ttf",
                 "bdf", "bdf_height", "ttf_y", "blank", "wait", "frame",
                 "_draw", "render", "render_wide"]:
        assert hasattr(d, attr), attr


def test_display_sequence_steps():
    d, dev, clock = make_display()
    out = led_effects2.display_sequence(d, ["A", "B"], enter="print",
                                        pause=0.5)
    assert out.getbbox() is None
    assert len(dev.images) == 3      # blank->A, A->B, B->blank
    assert clock.now == 1.0          # two pauses


def test_old_effect_functions_still_run_immediately():
    d, dev, _ = make_display()
    new = d.render("Hi")
    led_effects.wipe(d, d.blank(), new)
    assert len(dev.images) == 65
    assert dev.images[-1].tobytes() == new.tobytes()
    led_effects2.EFFECTS["dissolve"](d, new, d.blank())
    assert dev.images[-1].getbbox() is None
