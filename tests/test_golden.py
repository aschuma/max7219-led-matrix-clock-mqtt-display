"""Every effect produces pixel-identical frames to the original
led_effects.py (as it was before the split into ledfx).

tests/data/golden_digests.json holds, per case, the number of steps and a
SHA-1 over all frames and contrast() calls."""
import hashlib
import json
import os
import random

import pytest
from luma.core.device import dummy

import ledfx

# Effect names in the reference data -> current names (phase 7 renames).
# "dissolve" and "blinds" now mean Parola's effects and have no reference.
RENAMED = {
    "slice": "mesh", "mesh": "checker", "dissolve": "random_dots",
    "blinds": "interlace", "scan_horiz": "wipe_cursor",
    "scan_vert": "wipe_cursor_down", "push_left": "scroll_left",
    "push_right": "scroll_right", "push_up": "scroll_up",
    "push_down": "scroll_down",
}
NEW_WITHOUT_REFERENCE = {
    "dissolve", "blinds",                          # phase 7
    "no_effect", "opening_cursor", "closing_cursor", "scroll_up_left",
    "scroll_up_right", "scroll_down_left", "scroll_down_right",
    "scan_horiz", "scan_horizx", "scan_vert", "scan_vertx", "grow_up",
    "grow_down", "slice",                          # phase 8
    "sprite",                                      # phase 6
}

GOLDEN = json.load(open(os.path.join(os.path.dirname(__file__), "data",
                                     "golden_digests.json")))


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
