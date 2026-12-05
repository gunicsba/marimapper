import argparse

import pytest

from marimapper.scripts.arg_tools import parse_led_ranges
from marimapper.scanner import Scanner


def test_parse_led_ranges():
    assert parse_led_ranges("300-500,1600-1900") == [(300, 500), (1600, 1900)]
    assert parse_led_ranges(" 42 , 7-9") == [(42, 42), (7, 9)]

    for bad in ["", "a-b", "500-300", "-5"]:
        with pytest.raises(argparse.ArgumentTypeError):
            parse_led_ranges(bad)


def test_wanted_led_ids():
    assert Scanner.wanted_led_ids(3, 5) == [3, 4, 5]
    # ranges replace start and end, overlaps are scanned once and in order
    assert Scanner.wanted_led_ids(0, 10000, [(8, 9), (1, 2), (2, 3)]) == [1, 2, 3, 8, 9]
