"""Every example in ledfx/examples runs without hardware and writes a GIF."""
import importlib

import pytest

from ledfx.examples import EXAMPLES
from ledfx.examples.common import open_display


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_runs_and_writes_a_gif(name, tmp_path, capsys):
    gif = tmp_path / f"{name}.gif"
    importlib.import_module(f"ledfx.examples.{name}").main(
        ["--gif", str(gif)])
    assert gif.stat().st_size > 0
    assert "written:" in capsys.readouterr().out


def test_examples_list_is_complete():
    import pathlib
    folder = pathlib.Path(__file__).parent.parent / "ledfx" / "examples"
    files = {p.stem for p in folder.glob("*.py")} - {"__init__", "common"}
    assert files == set(EXAMPLES)


def test_run_for_advances_virtual_time(tmp_path):
    with open_display(["--gif", str(tmp_path / "x.gif")]) as ex:
        ex.anim.post("Hi")
        start = ex.clock()
        ex.run_for(2.5)
        assert ex.clock() - start == pytest.approx(2.5, abs=0.01)
        assert (ex.now() - ex._start).total_seconds() == \
            pytest.approx(ex.clock(), abs=0.01)
