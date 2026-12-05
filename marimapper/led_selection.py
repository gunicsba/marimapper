"""
Picking the LEDs to scan by where they are: every LED near a given one in an existing 3D map.

Rescanning one part of an object (the side a camera can see) is easier to say as "around LED 42" than as a
list of LED numbers, as a string can wind back and forth through the same spot.
"""

import csv
from pathlib import Path

import numpy as np

# an unmapped run next to an LED in the area is taken this far when its other end is outside the area
GAP_EXTEND = 10


def load_3d_positions(map_path: Path) -> dict[int, np.ndarray]:
    positions = {}
    with open(map_path, newline="") as f:
        for row in csv.DictReader(f):
            positions[int(row["index"])] = np.array(
                [float(row["x"]), float(row["y"]), float(row["z"])]
            )
    return positions


def leds_near(
    positions: dict[int, np.ndarray],
    centres: list[int],
    radius: float,
    led_count: int = None,
) -> list[int]:
    """
    The LEDs within radius of any of the centre LEDs, plus the unmapped LEDs that probably lie in the area:
    a run of unmapped LEDs between two LEDs in the area is taken whole, and one with only one end in the area
    is taken up to GAP_EXTEND LEDs from that end.
    """
    missing = [c for c in centres if c not in positions]
    if missing:
        raise ValueError(
            f"LED {', '.join(map(str, missing))} isn't in the 3D map, so its position is unknown"
        )

    ids = np.array(sorted(positions))
    points = np.array([positions[i] for i in ids])
    inside = np.zeros(len(ids), dtype=bool)
    for centre in centres:
        inside |= np.linalg.norm(points - positions[centre], axis=1) <= radius

    selected = set(ids[inside].tolist())
    mapped = ids.tolist()
    last = (led_count - 1) if led_count else mapped[-1] + GAP_EXTEND

    # the unmapped runs before the first mapped LED, between two mapped LEDs and after the last one
    bounds = [(None, mapped[0])] + list(zip(mapped, mapped[1:])) + [(mapped[-1], None)]
    for before, after in bounds:
        first = 0 if before is None else before + 1
        end = last if after is None else after - 1
        if end < first:
            continue
        before_in = before in selected
        after_in = after in selected
        if before_in and after_in:
            selected.update(range(first, end + 1))
        elif before_in:
            selected.update(range(first, min(end, first + GAP_EXTEND - 1) + 1))
        elif after_in:
            selected.update(range(max(first, end - GAP_EXTEND + 1), end + 1))

    return sorted(i for i in selected if i >= 0 and (led_count is None or i < led_count))


def to_ranges(led_ids) -> list[tuple[int, int]]:
    """[1, 2, 3, 7, 8] as [(1, 3), (7, 8)]"""
    ranges = []
    for led_id in sorted(set(led_ids)):
        if ranges and led_id == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], led_id)
        else:
            ranges.append((led_id, led_id))
    return ranges


def describe_ranges(ranges) -> str:
    return ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in ranges)
