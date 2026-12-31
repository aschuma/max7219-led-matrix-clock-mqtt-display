"""Every effect produces pixel-identical frames to the original
led_effects.py (as it was before the split into ledfx).

tests/data/golden_digests.json holds, per case, the number of steps and a
SHA-1 over all frames and contrast() calls.

The effects the original did not have are pinned the same way in
tests/data/pinned_digests.json, so that a change to their frames is
noticed. After an intended change, write that file again with
    python tests/test_golden.py"""
import hashlib
import json
import os
import random

import pytest
from luma.core.device import dummy

import ledfx

# Effect names in the reference data -> current names (renamed to
# match Parola).
RENAMED = {
    "slice": "mesh", "mesh": "checker", "dissolve": "random_dots",
    "blinds": "interlace", "push_left": "scroll_left",
    # the original scan_horiz/scan_vert looked like the cursor wipes
    "scan_horiz": "wipe_cursor", "scan_vert": "wipe_cursor_down",
    "push_right": "scroll_right", "push_up": "scroll_up",
    "push_down": "scroll_down",
}
# Effects the original led_effects.py did not have ("dissolve" and
# "blinds" mean Parola's effects now), so there is no reference for them.
NEW_WITHOUT_REFERENCE = {
    "dissolve", "blinds",
    "no_effect", "opening_cursor", "closing_cursor", "scroll_up_left",
    "scroll_up_right", "scroll_down_left", "scroll_down_right",
    "grow_up", "grow_down", "slice", "sprite",
}

DATA = os.path.join(os.path.dirname(__file__), "data")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fp:
        return json.load(fp)


GOLDEN = load("golden_digests.json")
PINNED_FILE = "pinned_digests.json"
PINNED_TEXTS = [("", "Abc 0123"), ("Hallo", "Welt äöü"), ("Abc 0123", "")]


class Rec(dummy):
    """Records the same way as the generator of the reference data."""

    def __init__(self):
        super().__init__(width=64, height=8, mode="1")
        self.log = []

    def display(self, img):
        super().display(img)
        self.log.append(("img", hashlib.sha1(self.image.tobytes()).hexdigest()))

    def contrast(self, level):
        self.log.append(("contrast", level))


def digest(log):
    # json.dumps as when generating: tuples become lists
    return {"steps": len(log),
            "digest": hashlib.sha1(json.dumps(log).encode()).hexdigest()}


def no_sleep(_):
    pass


@pytest.mark.parametrize("key", sorted(k for k in GOLDEN if k != "scroll"))
def test_effect_matches_original(key):
    font, name, a, b = key.split("|")
    dev = Rec()
    d = ledfx.Display(dev, 16, font_name=font, sleep=no_sleep)
    random.seed(42)
    ledfx.run_effect(d, RENAMED.get(name, name), d.render(a), d.render(b))
    assert digest(dev.log) == GOLDEN[key]


def test_scroll_matches_original():
    dev = Rec()
    d = ledfx.Display(dev, 16, sleep=no_sleep)
    ledfx.scroll_text(d, "Luma LED Matrix Effects")
    assert digest(dev.log) == GOLDEN["scroll"]


def test_golden_covers_all_effects():
    names = {RENAMED.get(k.split("|")[1], k.split("|")[1])
             for k in GOLDEN if k != "scroll"}
    assert names == set(ledfx.EFFECTS) - NEW_WITHOUT_REFERENCE


# ------------------------------------------------- effects without reference
def play_pinned(name, a, b):
    dev = Rec()
    d = ledfx.Display(dev, 16, sleep=no_sleep)
    d.set_sprite_data(ledfx.SPRITES["walker"])
    random.seed(42)
    ledfx.run_effect(d, name, d.render(a), d.render(b))
    return digest(dev.log)


PINNED_KEYS = [f"{name}|{a}|{b}" for name in sorted(NEW_WITHOUT_REFERENCE)
               for a, b in PINNED_TEXTS]


@pytest.mark.parametrize("key", PINNED_KEYS)
def test_new_effect_frames_are_unchanged(key):
    assert play_pinned(*key.split("|")) == load(PINNED_FILE)[key]


if __name__ == "__main__":
    with open(os.path.join(DATA, PINNED_FILE), "w", encoding="utf-8") as out:
        json.dump({key: play_pinned(*key.split("|")) for key in PINNED_KEYS},
                  out, indent=1, ensure_ascii=False, sort_keys=True)
        out.write("\n")
    print(f"written: {PINNED_FILE} ({len(PINNED_KEYS)} cases)")
