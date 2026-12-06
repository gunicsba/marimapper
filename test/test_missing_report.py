import shutil
import sys
from pathlib import Path

from marimapper.led import LED2D, Point2D
from marimapper.missing_report import classify_missing, format_report, missing_runs
from marimapper.scripts.reconstruct_cli import main
from utils import get_test_dir


def seen(led_id, *views):
    return [LED2D(led_id, view, Point2D(0.5, 0.5)) for view in views]


def test_every_missing_led_gets_its_reason():
    leds_2d = seen(0, 0, 1) + seen(1, 0) + seen(2, 0, 1) + seen(3, 0, 2) + seen(4, 0, 1)
    mapped = {0, 4}
    categories = classify_missing(leds_2d, mapped, led_count=6, registered_views={0, 1})
    assert categories == {
        1: "b",  # one view only
        2: "c2",  # two registered views, and still not in the map
        3: "c1",  # view 2 wasn't registered, so only one view counts
        5: "a",  # never seen
    }


def test_without_the_registered_views_two_views_are_just_c():
    categories = classify_missing(seen(0, 0, 1), set(), led_count=1)
    assert categories == {0: "c"}


def test_missing_leds_are_grouped_into_runs():
    assert missing_runs({1: "a", 2: "b", 3: "a", 7: "a"}) == [(1, 3), (7, 7)]


def test_the_report_gives_ranges_to_paste():
    text = format_report(seen(1, 0), mapped={0, 3}, led_count=4)
    assert "a as --range: 2" in text
    assert "b as --range: 1" in text
    assert "1-2 (  2)" in text


def test_report_command_leaves_the_map_alone(tmp_path, monkeypatch, capfd):
    for csv in Path(get_test_dir("scan")).glob("led_map_2d_*.csv"):
        shutil.copy(csv, tmp_path)

    monkeypatch.setattr(
        sys, "argv", ["marimapper_reconstruct", "--dir", str(tmp_path), "--report", "--led_count", "30"]
    )
    main()

    assert not Path(tmp_path, "led_map_3d.csv").exists()
    out = capfd.readouterr().out
    assert "30 LEDs" in out and "registered" in out
