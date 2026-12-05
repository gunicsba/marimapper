import warnings

warnings.simplefilter(
    "ignore", UserWarning
)  # see https://github.com/TheMariday/marimapper/issues/78

import multiprocessing
import argparse
import logging
from marimapper.scripts.arg_tools import (
    parse_common_args,
    add_common_args,
    add_camera_args,
    add_scanner_args,
    add_all_backend_parsers,
)
from marimapper.backends.backend_utils import backend_factories
from marimapper.scanner import Scanner
from marimapper.led_selection import (
    load_3d_positions,
    leds_near,
    to_ranges,
    describe_ranges,
)
import os


def main():

    logger = multiprocessing.log_to_stderr()
    logger.setLevel(level=logging.WARNING)

    parser = argparse.ArgumentParser(
        description="Marimapper! Scan LEDs in 3D space using your webcam",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        usage=argparse.SUPPRESS,
    )

    backend_parsers = add_all_backend_parsers(parser)
    for backend_parser in backend_parsers + [parser]:
        add_common_args(backend_parser)
        add_camera_args(backend_parser)
        add_scanner_args(backend_parser)

    # The shared options exist both before and after the backend name. A backend parser writes its
    # defaults over whatever was given before the backend name, so "marimapper --device 1,2 wled"
    # would quietly fall back to camera 0. Only set them there when they are actually given.
    shared = {action.dest for action in parser._actions}
    for backend_parser in backend_parsers:
        for action in backend_parser._actions:
            if action.dest in shared and action.dest != "help":
                action.default = argparse.SUPPRESS

    args = parser.parse_args()

    parse_common_args(args, logger)

    if not os.path.isdir(args.dir):
        raise Exception(f"path {args.dir} does not exist")

    if args.start > args.end:
        raise Exception(f"Start point {args.start} is greater the end point {args.end}")

    led_ranges = args.range
    if args.near:
        map_path = os.path.join(args.dir, "led_map_3d.csv")
        if not os.path.isfile(map_path):
            raise Exception(
                f"--near needs a 3D map to find the LEDs around {args.near}, and there is none at {map_path}"
            )
        near = leds_near(load_3d_positions(map_path), args.near, args.radius)
        led_ranges = to_ranges(near + [i for a, b in (args.range or []) for i in range(a, b + 1)])

    if led_ranges:
        count = sum(b - a + 1 for a, b in led_ranges)
        print(f"Scanning {count} LEDs: {describe_ranges(led_ranges)}")

    backend_factory = backend_factories[args.backend](args)

    scanner = Scanner(
        args.dir,
        args.device,
        args.exposure,
        args.threshold,
        backend_factory,
        args.start,
        args.end,
        args.interpolation_max_fill if args.interpolation_max_fill != -1 else 10000,
        args.interpolation_max_error if args.interpolation_max_error != -1 else 10000,
        args.disable_movement_check,
        args.camera_model,
        args.capture_only,
        preview=args.preview,
        led_ranges=led_ranges,
        play_sound=args.sound,
        background_subtraction=args.background_subtraction,
    )

    scanner.mainloop()
    scanner.close()


if __name__ == "__main__":
    main()
