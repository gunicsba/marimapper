import numpy as np

from marimapper.led import LED3D
from marimapper.visualize_process import (
    LABEL_COLOR,
    LABEL_GAP_COLOR,
    labels_to_points_lines_colors,
)


def make_leds(ids):
    leds = []
    for led_id in ids:
        led = LED3D(led_id)
        led.point.position = np.array([float(led_id) * 10, 0.0, 0.0])  # far apart
        leds.append(led)
    return leds


def test_labels_mark_every_10th_led_and_both_ends_of_long_gaps():
    # 0..30 then a gap of 9 (31..39), then 40..60
    leds = make_leds(list(range(0, 31)) + list(range(40, 61)))
    points, lines, colors = labels_to_points_lines_colors(leds)

    assert len(points) > 0 and len(lines) == len(colors)
    colors = [list(c) for c in colors]
    assert LABEL_GAP_COLOR in colors  # 30 and 40
    assert LABEL_COLOR in colors  # 0, 10, 20, 50 and 60


def test_no_labels_for_short_runs_without_multiples_of_10():
    points, lines, colors = labels_to_points_lines_colors(make_leds(range(1, 10)))
    assert len(points) == 0 and len(lines) == 0


def test_close_labels_are_left_out():
    leds = make_leds([25, 50])
    leds[1].point.position = leds[0].point.position.copy()  # same spot
    _, _, colors_both = labels_to_points_lines_colors(make_leds([25, 50]))
    _, _, colors_one = labels_to_points_lines_colors(leds)
    assert 0 < len(colors_one) < len(colors_both)
