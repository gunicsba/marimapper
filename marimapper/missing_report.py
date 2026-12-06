"""
Why are LEDs missing from the 3D map? For every LED that isn't in it this says whether it was

    (a) never detected in any 2D scan: no camera has seen it, a camera has to be placed where it can;
    (b) detected in one view only: it can't be triangulated, the same area needs another view;
    (c) detected in two or more views, but still not in the map. Either fewer than two of those views were
        registered by the reconstruction (the scan didn't share enough LEDs with the rest), or the views
        were registered and the reconstruction or the interpolation dropped the LED anyway.

The missing LEDs are grouped into runs of consecutive LEDs, as a string usually goes missing in pieces.
"""

from collections import Counter, defaultdict

from marimapper.led import LED2D
from marimapper.led_selection import describe_ranges, to_ranges

NEVER = "a"
ONE_VIEW = "b"
UNREGISTERED = "c1"
DROPPED = "c2"
SEVERAL_VIEWS = "c"  # (c) when it is unknown which views were registered

DESCRIPTIONS = {
    NEVER: "(a)  never detected in any scan",
    ONE_VIEW: "(b)  detected in one view only",
    UNREGISTERED: "(c1) detected in 2+ views, but <2 of them registered",
    DROPPED: "(c2) detected in 2+ registered views, dropped anyway",
    SEVERAL_VIEWS: "(c)  detected in 2+ views",
}

ADVICE = {
    NEVER: "place a camera where it can see them (Detect)",
    ONE_VIEW: "scan the area again from another view (Region)",
    UNREGISTERED: "rescan with more mapped LEDs in view, so the scan registers",
    DROPPED: "a reconstruction problem",
    SEVERAL_VIEWS: "",
}


def views_per_led(leds_2d: list[LED2D]) -> dict[int, set[int]]:
    views = defaultdict(set)
    for led in leds_2d:
        views[led.led_id].add(led.view_id)
    return views


def classify_missing(
    leds_2d: list[LED2D],
    mapped: set[int],
    led_count: int,
    registered_views: set[int] = None,
) -> dict[int, str]:
    """The category of every LED below led_count that is not in mapped"""
    views = views_per_led(leds_2d)
    categories = {}
    for led_id in range(led_count):
        if led_id in mapped:
            continue
        seen_in = views.get(led_id, set())
        if not seen_in:
            categories[led_id] = NEVER
        elif len(seen_in) == 1:
            categories[led_id] = ONE_VIEW
        elif registered_views is None:
            categories[led_id] = SEVERAL_VIEWS
        elif len(seen_in & registered_views) < 2:
            categories[led_id] = UNREGISTERED
        else:
            categories[led_id] = DROPPED
    return categories


def missing_runs(categories: dict[int, str]) -> list[tuple[int, int]]:
    return to_ranges(categories.keys())


def _run_line(start, end, categories, views, mapped) -> str:
    counts = Counter(categories[i] for i in range(start, end + 1))
    size = end - start + 1
    span = f"{start}-{end}" if start != end else f"{start}"
    parts = [f"{c} {counts[c]}" for c in (NEVER, ONE_VIEW, UNREGISTERED, DROPPED, SEVERAL_VIEWS) if counts[c]]
    seen = Counter(v for i in range(start, end + 1) for v in views.get(i, ()))
    seen_text = ""
    if seen:
        top = ", ".join(str(v) for v, _ in seen.most_common(4))
        seen_text = f"  seen in views {top}" + (" ..." if len(seen) > 4 else "")
    before = start - 1 if start - 1 in mapped else None
    after = end + 1 if end + 1 in mapped else None
    known = [str(e) for e in (before, after) if e is not None]
    ends = f"  between mapped {' and '.join(known)}" if known else ""
    return f"  {span:>11} ({size:>3})  {', '.join(parts)}{seen_text}{ends}"


def format_report(
    leds_2d: list[LED2D],
    mapped: set[int],
    led_count: int,
    registered_views: set[int] = None,
    min_run: int = 1,
) -> str:
    """The report as text: a summary per category, the views that added nothing, then the runs"""
    categories = classify_missing(leds_2d, mapped, led_count, registered_views)
    views = views_per_led(leds_2d)
    all_views = {led.view_id for led in leds_2d}

    lines = [
        f"{led_count} LEDs, {len(mapped & set(range(led_count)))} in the 3D map, {len(categories)} missing",
    ]
    counts = Counter(categories.values())
    for category in (NEVER, ONE_VIEW, UNREGISTERED, DROPPED, SEVERAL_VIEWS):
        if counts[category]:
            advice = f"  -> {ADVICE[category]}" if ADVICE[category] else ""
            lines.append(f"  {DESCRIPTIONS[category]:<54}{counts[category]:>5}{advice}")

    if registered_views is not None:
        unregistered = sorted(all_views - registered_views)
        lines.append(
            f"{len(all_views)} views, {len(all_views & registered_views)} registered by the reconstruction"
        )
        if unregistered:
            sizes = Counter(led.view_id for led in leds_2d)
            lines.append(
                "  not registered (view: LEDs detected): "
                + ", ".join(f"{v}: {sizes[v]}" for v in unregistered)
            )

    runs = [r for r in missing_runs(categories) if r[1] - r[0] + 1 >= min_run]
    lines.append("")
    lines.append(f"Runs of missing LEDs ({len(runs)}" + (f", at least {min_run} long" if min_run > 1 else "") + "):")
    for start, end in runs:
        lines.append(_run_line(start, end, categories, views, mapped))

    # ready to paste into --range or the scanner's Region prompt
    lines.append("")
    for category in (NEVER, ONE_VIEW, UNREGISTERED, DROPPED, SEVERAL_VIEWS):
        ids = [i for i, c in categories.items() if c == category]
        if ids:
            lines.append(f"{category} as --range: {describe_ranges(to_ranges(ids)).replace(' ', '')}")

    return "\n".join(lines)
