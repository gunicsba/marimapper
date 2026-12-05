import numpy as np
import pytest

from marimapper.led_selection import leds_near, to_ranges, describe_ranges, GAP_EXTEND


def line(ids, x_of=lambda i: float(i)):
    return {i: np.array([x_of(i), 0.0, 0.0]) for i in ids}


def test_leds_within_the_radius():
    positions = line(range(0, 100))
    assert leds_near(positions, [50], 2.0) == [48, 49, 50, 51, 52]


def test_an_unmapped_run_between_two_leds_in_the_area_is_taken_whole():
    positions = line([10, 11, 30, 31])  # 12-29 unmapped
    positions[30] = np.array([12.0, 0, 0])  # the string folds back: 30 sits right next to 11
    positions[31] = np.array([13.0, 0, 0])
    selected = leds_near(positions, [11], 3.0)
    assert set(range(10, 32)) <= set(selected)  # 12-29 lie between 11 and 30, both in the area
    # and up to GAP_EXTEND further at the open ends of the string
    assert selected == list(range(10 - GAP_EXTEND, 32 + GAP_EXTEND))


def test_an_unmapped_run_with_one_end_in_the_area_is_taken_a_little_way():
    positions = line([10, 11, 100])
    positions[100] = np.array([500.0, 0, 0])  # far away
    selected = leds_near(positions, [11], 3.0)
    assert selected == list(range(10 - GAP_EXTEND, 12 + GAP_EXTEND))
    assert 100 not in selected


def test_the_centre_must_be_in_the_map():
    with pytest.raises(ValueError):
        leds_near(line([1, 2]), [42], 5.0)


def test_led_count_limits_the_selection():
    assert max(leds_near(line([0, 1, 2]), [2], 1.0, led_count=5)) == 4


def test_ranges():
    assert to_ranges([8, 1, 2, 3, 7]) == [(1, 3), (7, 8)]
    assert describe_ranges([(1, 3), (42, 42)]) == "1-3, 42"
