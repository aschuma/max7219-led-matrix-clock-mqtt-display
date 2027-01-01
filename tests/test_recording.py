"""GIF export and the demo without hardware."""
import os

from PIL import Image

from ledfx import run_effect
from ledfx.demo import main
from ledfx.recording import save_gif

from helpers import make_display


def test_save_gif_uses_frame_times(tmp_path):
    d, dev, clock = make_display(speed=1.0)
    run_effect(d, "push_up", d.blank(), d.render("Hi"), delay=0.03)
    path = str(tmp_path / "x.gif")
    save_gif(dev.frames, path, end_hold=0.5)
    gif = Image.open(path)
    assert gif.n_frames == len(dev.images)
    assert gif.size == (64 * 8, 8 * 8)
    gif.seek(0)
    assert gif.info["duration"] == 90      # 3 * 30 ms


def test_fade_contrast_steps_are_recorded(tmp_path):
    d, dev, clock = make_display()
    old = d.render("A")
    d.show(old)                       # old is already on the display
    run_effect(d, "fade", old, d.render("B"))
    assert [lvl for _, lvl in dev.contrasts][-1] == 16
    path = str(tmp_path / "fade.gif")
    save_gif(dev.frames, path)
    # 17 steps out (16..0) + 17 steps in (0..16); frames at the same instant
    # (show old + step 16, show new + step 0) are merged
    assert Image.open(path).n_frames == 17 + 17


def test_demo_record_writes_one_gif_per_effect(tmp_path):
    out = tmp_path / "out"
    main(["--record", str(out), "--effects", "wipe", "fade"])
    assert sorted(os.listdir(out)) == ["fade.gif", "finale.gif", "wipe.gif"]


def test_demo_rejects_unknown_effect(tmp_path):
    import pytest
    with pytest.raises(SystemExit) as e:
        main(["--record", str(tmp_path), "--effects", "nope"])
    assert e.value.code == 2


def test_demo_zones_mode(tmp_path):
    main(["--record", str(tmp_path), "--mode", "zones",
          "--effects", "wipe", "fade"])
    assert os.listdir(tmp_path) == ["zones.gif"]


def test_demo_records_an_effect_that_shows_nothing(tmp_path):
    main(["--effects", "no_effect", "--record", str(tmp_path)])
    assert (tmp_path / "no_effect.gif").exists()
    assert (tmp_path / "finale.gif").exists()
