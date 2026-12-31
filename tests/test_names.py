"""Phase 7: Parola names, the new dissolve and blinds, and old names."""
import logging

import pytest

import ledfx
from ledfx import ALIASES, EFFECTS, resolve_effect, run_effect
from ledfx.effects import _warned

from helpers import make_display


def lit_columns(img):
    """x positions of fully lit columns."""
    w, h = img.size
    px = img.load()
    return [x for x in range(w) if all(px[x, y] for y in range(h))]


def test_dissolve_is_parolas_two_step_checkerboard():
    d, dev, _ = make_display()
    old, new = d.render("Abc"), d.render("Xyz")
    run_effect(d, "dissolve", old, new)
    assert len(dev.images) == 3
    first, second, last = dev.images
    px1, px2 = first.load(), second.load()
    for x in range(d.W):
        for y in range(d.H):
            if (x + y) % 2 == 0:
                assert px1[x, y]          # checkerboard lit over old
            else:
                assert px1[x, y] == old.getpixel((x, y))
            if (x + y) % 2 == 1:
                assert px2[x, y]          # opposite checkerboard over new
            else:
                assert px2[x, y] == new.getpixel((x, y))
    assert last.tobytes() == new.tobytes()


def test_blinds_are_vertical_bars_four_wide():
    d, dev, _ = make_display()
    run_effect(d, "blinds", d.blank(), d.render("Hi"))
    assert len(dev.images) == 8
    # closing: 1, 2, 3, 4 of every 4 columns lit
    assert lit_columns(dev.images[0]) == list(range(0, 64, 4))
    assert lit_columns(dev.images[1]) == [x for x in range(64) if x % 4 < 2]
    assert lit_columns(dev.images[3]) == list(range(64))      # fully closed
    # opening onto new: 3, 2, 1, 0 columns lit
    assert lit_columns(dev.images[4]) == [x for x in range(64) if x % 4 < 3]


def test_aliases_point_to_registered_effects():
    for old, (new, note) in ALIASES.items():
        assert old not in EFFECTS
        assert new in EFFECTS
        assert note


@pytest.mark.parametrize("old,new", [("push_left", "scroll_left"),
                                     ("push_down", "scroll_down")])
def test_old_names_play_the_same_frames(old, new):
    a, dev_a, _ = make_display()
    b, dev_b, _ = make_display()
    run_effect(a, old, a.blank(), a.render("Hi"))
    run_effect(b, new, b.blank(), b.render("Hi"))
    assert [i.tobytes() for i in dev_a.images] == \
           [i.tobytes() for i in dev_b.images]


def test_old_name_warns_once(caplog):
    _warned.discard("push_up")
    with caplog.at_level(logging.WARNING, logger="ledfx"):
        assert resolve_effect("push_up") == "scroll_up"
        assert resolve_effect("push_up") == "scroll_up"
    warnings = [r for r in caplog.records if "push_up" in r.getMessage()]
    assert len(warnings) == 1
    assert "scroll_up" in warnings[0].getMessage()


def test_current_names_do_not_warn(caplog):
    with caplog.at_level(logging.WARNING, logger="ledfx"):
        for name in EFFECTS:
            assert resolve_effect(name) == name
    assert not caplog.records


def test_old_python_names_still_importable():
    assert ledfx.push_left is ledfx.scroll_left
    # since phase 8 these names mean Parola's effects
    assert ledfx.slice_ is ledfx.EFFECTS["slice"]
    assert not hasattr(ledfx, "scan_horiz")      # scan effects removed
    with pytest.raises(KeyError):
        ledfx.resolve_effect("scan_horiz")


def test_demo_accepts_old_names(tmp_path):
    from ledfx.demo import main
    main(["--record", str(tmp_path), "--effects", "push_left"])
    assert (tmp_path / "push_left.gif").exists()
