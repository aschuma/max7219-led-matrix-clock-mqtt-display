"""Basic rules for every effect, also on narrower surfaces
(preparation for zones)."""
import random

import pytest

from ledfx import EFFECTS, run_effect

from helpers import make_display

PAIRS = [("", "Abc 0123"), ("Hallo", "Welt"), ("Abc 0123", "")]
WIDTHS = [64, 24, 8]


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("pair", PAIRS, ids=["enter", "change", "leave"])
@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_effect_rules(name, pair, width):
    d, dev, clock = make_display(width=width)
    old, new = d.render(pair[0]), d.render(pair[1])
    random.seed(1)
    run_effect(d, name, old, new)

    if name == "no_effect":                  # by design: nothing happens
        assert dev.images == []
        return
    assert dev.images, "at least one frame"
    assert dev.images[-1].tobytes() == new.tobytes(), "ends showing new"
    assert all(img.size == (width, 8) for img in dev.images)
    # brightness is back at the base level afterwards
    assert dev.level == d.contrast


def test_random_picks_a_registered_effect():
    d, dev, _ = make_display()
    new = d.render("X")
    random.seed(3)
    run_effect(d, "random", d.blank(), new)
    assert dev.images[-1].tobytes() == new.tobytes()


def test_unknown_effect_raises():
    d, _, _ = make_display()
    with pytest.raises(KeyError):
        run_effect(d, "nope", d.blank(), d.blank())
