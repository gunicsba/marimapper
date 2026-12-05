import logging
import importlib.metadata
from marimapper.database_populator import camera_models, camera_model_radial
from marimapper.backends.backend_utils import backend_arg_setters
from marimapper.camera import parse_devices

from pathlib import Path
import os
import argparse


def add_camera_args(parser):

    camera_options = parser.add_argument_group("camera options")

    camera_options.add_argument(
        "--device",
        type=parse_devices,
        help="Camera device index, set to 1 if using a laptop with a USB webcam. "
        "A network video stream URL also works, e.g. http://192.168.1.20:8080/video or rtsp://... "
        "Give several cameras separated by commas, e.g. 1,2, to capture every led from "
        "all of them at once: each camera becomes its own view of the scan",
        default="0",
    )

    camera_options.add_argument(
        "--exposure",
        type=int,
        help="Camera exposure, the lower the value, the darker the image",
        default=-10,
    )
    camera_options.add_argument(
        "--threshold",
        type=int,
        choices=range(0, 255),
        metavar="[0-255]",
        help="LED detection threshold, increasing this number will reduce false positive detections",
        default=128,
    )


def add_common_args(parser) -> None:

    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Print version and exit",
    )

    parser.add_argument("-v", "--verbose", action="store_true")


def add_reconstruction_args(parser) -> None:
    """The options that decide how the 3D map is built from the 2D maps, for a parser or an argument group"""

    parser.add_argument(
        "--interpolation_max_fill",
        type=int,
        default=5,
        help="The maximum number of consecutive LEDs that can be interpolated based on adjacent LEDs. Set to -1 for no limit",
    )

    parser.add_argument(
        "--interpolation_max_error",
        type=float,
        default=0.2,
        help="The maximum variance in led spacing whilst interpolating LEDs, set to -1 for no limit",
    )

    parser.add_argument(
        "--camera_model",
        type=str,
        choices=[model.__name__ for model in camera_models],
        default=camera_model_radial.__name__,
        help="Sets the camera model used for reconstruction, choose camera_model_opencv_full for higher accuracy",
    )


def parse_led_ranges(text: str) -> list[tuple[int, int]]:
    """ "300-500,1600-1900,42" as [(300, 500), (1600, 1900), (42, 42)]"""
    ranges = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        start, _, end = part.partition("-")
        try:
            start, end = int(start), int(end) if end else int(start)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"'{part}' is not an LED range like 300-500 or a single LED like 42"
            )
        if start < 0 or end < start:
            raise argparse.ArgumentTypeError(
                f"'{part}': a range goes from the lower LED to the higher one"
            )
        ranges.append((start, end))
    if not ranges:
        raise argparse.ArgumentTypeError("no LED range given")
    return ranges


def parse_led_list(text: str) -> list[int]:
    """ "42,1700" as [42, 1700]"""
    try:
        leds = [int(part) for part in text.split(",") if part.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a list of LED numbers like 42,1700")
    if not leds or min(leds) < 0:
        raise argparse.ArgumentTypeError(f"'{text}' is not a list of LED numbers like 42,1700")
    return leds


def add_scanner_args(parser) -> None:

    scanner_options = parser.add_argument_group("scanner options")

    scanner_options.add_argument(
        "--dir",
        type=Path,
        default=os.getcwd(),
        help="the location for your maps, defaults to the current working directory",
    )

    scanner_options.add_argument(
        "--start", type=int, help="Index of the first led you want to scan", default=0
    )

    scanner_options.add_argument(
        "--end",
        type=int,
        help="Index of the last led you want to scan up to the backend's limit",
        default=10000,
    )

    scanner_options.add_argument(
        "--range",
        type=parse_led_ranges,
        default=None,
        help="Several LED ranges to scan instead of --start and --end, each including both ends, "
        "e.g. 300-500,1600-1900 (a single LED like 42 works too). All of them form one scan, so each "
        "camera still gives one view",
    )

    scanner_options.add_argument(
        "--near",
        type=parse_led_list,
        default=None,
        help="Scan the LEDs around these LEDs, e.g. 42 or 42,1700, found in the led_map_3d.csv in --dir "
        "(LEDs within --radius of them, and the unmapped LEDs next to those). Can be combined with --range",
    )

    scanner_options.add_argument(
        "--radius",
        type=float,
        default=10.0,
        help="How far around the --near LEDs to scan, in the units of the 3D map (about one LED spacing)",
    )

    scanner_options.add_argument(
        "--no_background_subtraction",
        dest="background_subtraction",
        action="store_false",
        help="Look for the LED in the whole picture, as before. By default every camera takes a picture just "
        "before each LED goes on and only light that is new since then counts, so a window or a lamp in view "
        "doesn't get in the way",
    )

    scanner_options.add_argument(
        "--no_sound",
        dest="sound",
        action="store_false",
        help="Don't play a sound when a scan ends (rising tones when it worked, a low one when it didn't)",
    )

    scanner_options.add_argument(
        "--no_preview",
        dest="preview",
        action="store_false",
        help="Don't light random LEDs between scans. The preview shows how many of them each camera "
        "sees, to help place the cameras before a scan",
    )

    scanner_options.add_argument(
        "--disable_movement_check",
        action="store_false",
        help="Disables checking of movement when a scan completes",
    )

    add_reconstruction_args(scanner_options)

    scanner_options.add_argument(
        "--capture_only",
        action="store_true",
        help="Only capture the 2D maps: no live 3D reconstruction and no 3D window. "
        "Build the 3D map afterwards from the saved scans with marimapper_reconstruct",
    )


def parse_common_args(args: argparse.Namespace, logger: logging.Logger) -> None:
    if args.verbose:
        logger.setLevel(logging.DEBUG)
    if args.version:
        version = importlib.metadata.version("marimapper")
        print(f"Marimapper version: {version}")
        quit()

    if not hasattr(args, "backend"):
        args.backend = "dummy"


def add_all_backend_parsers(parser, required=False) -> list[argparse.ArgumentParser]:
    backend_subparsers = []

    backend_subparser = parser.add_subparsers(
        help="Backend to use to control the LEDs", required=required
    )

    for backend_name, backend_arg_setter in backend_arg_setters.items():
        backend_parser = backend_subparser.add_parser(
            backend_name,
            formatter_class=argparse.ArgumentDefaultsHelpFormatter,
            usage=argparse.SUPPRESS,
        )
        backend_parser.set_defaults(backend=backend_name)
        backend_parser_group = backend_parser.add_argument_group(
            f"{backend_name} options"
        )

        backend_arg_setter(backend_parser_group)

        backend_subparsers.append(backend_parser)

    return backend_subparsers
