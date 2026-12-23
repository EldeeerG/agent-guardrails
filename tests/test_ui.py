import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from guardrails import cli
from guardrails.ui import measure

GREY, DARK, BLUE, RED = (238, 238, 238), (60, 60, 60), (30, 90, 220), (220, 40, 40)
BUTTON = (560, 420, 160, 48)


def screen(*shapes, background=GREY) -> Image.Image:
    im = Image.new("RGB", (1280, 800), background)
    draw = ImageDraw.Draw(im)
    for (x, y, w, h), color in shapes:
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=color)
    return im


def test_single_accent_button_passes():
    r = measure.measure(screen((BUTTON, BLUE)), BUTTON)
    assert r.passed, r.failures


def test_two_equal_buttons_fail_the_squint_test():
    r = measure.measure(screen((BUTTON, BLUE), ((200, 150, 160, 48), BLUE)), BUTTON)
    assert r.ratio < measure.MIN_RATIO
    assert any("squint" in f for f in r.failures)


def test_focus_that_is_not_the_most_prominent_fails():
    r = measure.measure(screen((BUTTON, (215, 215, 215)), ((200, 150, 200, 80), DARK)), BUTTON)
    assert not r.peak_in_focus
    assert not r.passed


def test_empty_focus_box_fails():
    assert not measure.measure(screen(), BUTTON).passed


def test_large_flat_focus_passes():
    cover = (90, 150, 500, 500)
    r = measure.measure(screen((cover, DARK)), cover)
    assert r.passed, r.failures


# Labelled by eye from screenshots: these look neutral, although HSV calls the dark ones strongly saturated.
NEUTRAL = ["0a0f19", "0d1117", "0f172a", "1e293b", "161616", "eef3ff", "fdf6ec"]
COLORFUL = ["ffd6e0", "d1fae5", "1e1b4b", "3b0a0a", "0d4a2a", "4a5a8a", "2b5fc7"]


@pytest.mark.parametrize("color", NEUTRAL)
def test_near_neutral_background_passes(color):
    r = measure.measure(screen((BUTTON, BLUE), background=f"#{color}"), BUTTON)
    assert not any("background" in f for f in r.failures), r.failures
    assert r.accent_percent == 0


@pytest.mark.parametrize("color", COLORFUL)
def test_colorful_background_fails(color):
    r = measure.measure(screen((BUTTON, (255, 255, 255)), background=f"#{color}"), BUTTON)
    assert any("background" in f for f in r.failures), r


def test_accent_outside_the_focus_box_fails():
    r = measure.measure(screen((BUTTON, BLUE), ((0, 0, 1280, 120), RED)), BUTTON)
    assert r.accent_percent == pytest.approx(15, abs=0.5)
    assert any("accent" in f for f in r.failures)


def test_accent_inside_the_focus_box_is_not_counted():
    assert measure.measure(screen((BUTTON, BLUE)), BUTTON).accent_percent == 0


@pytest.mark.parametrize("box", [(0, 0, 0, 10), (-1, 0, 10, 10), (1200, 700, 200, 200), (0, 0, 1280, 800)])
def test_bad_focus_box_is_rejected(box):
    with pytest.raises(ValueError):
        measure.measure(screen(), box)


def run_ui(monkeypatch, *args) -> int:
    monkeypatch.setattr(sys, "argv", ["guard", "ui", *args])
    with pytest.raises(SystemExit) as e:
        cli.main()
    return e.value.code


def test_cli_exit_codes(monkeypatch, tmp_path, capsys):
    good, bad = tmp_path / "good.png", tmp_path / "bad.png"
    screen((BUTTON, BLUE)).save(good)
    screen((BUTTON, BLUE), ((200, 150, 160, 48), BLUE)).save(bad)
    fokus = ",".join(map(str, BUTTON))
    assert run_ui(monkeypatch, str(good), "--fokus", fokus) == 0
    assert "PASS" in capsys.readouterr().out
    assert run_ui(monkeypatch, str(bad), "--fokus", fokus) == 1
    assert "FAIL" in capsys.readouterr().out
    assert run_ui(monkeypatch, str(good), "--fokus", "1,2,3") == 2
    assert run_ui(monkeypatch, str(good), "--fokus", "0,0,9000,10") == 2
    assert run_ui(monkeypatch, str(tmp_path / "none.png"), "--fokus", fokus) == 2


def test_fractional_focus_box_is_accepted(monkeypatch, tmp_path):
    """getBoundingClientRect returns fractions."""
    png = tmp_path / "good.png"
    screen((BUTTON, BLUE)).save(png)
    assert run_ui(monkeypatch, str(png), "--fokus", "560.4,419.6,159.8,48.2") == 0


@pytest.mark.parametrize("module", ["guardrails.hooks", "guardrails.agy", "guardrails.cli"])
def test_hooks_do_not_load_pillow(module):
    code = f"import sys, {module}; sys.exit('PIL' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


FIXTURES = Path(__file__).parent / "fixtures" / "ui"
BOXES = json.loads((FIXTURES / "boxes.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", BOXES)
def test_calibration_screenshots(name):
    with Image.open(FIXTURES / f"{name}.png") as image:
        r = measure.measure(image, tuple(BOXES[name]))
    assert r.passed == name.startswith("pass"), (name, r, r.failures)
