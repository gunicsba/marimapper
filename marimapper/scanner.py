# DO NOT MOVE THIS
# FATAL WEIRD CRASH IF THIS ISN'T IMPORTED FIRST DON'T ASK
from marimapper.sfm_process import SFM

from pathlib import Path
from marimapper.camera import as_device_list
from marimapper.scan_progress import RED, CameraStats, ScanDisplay, colour
from marimapper.detector_process import DetectorProcess
from marimapper.queues import Queue2D, DetectionControlEnum
from multiprocessing import get_logger, set_start_method
from marimapper.file_tools import get_all_2d_led_maps
from marimapper.utils import get_user_confirmation
from marimapper.visualize_process import VisualiseProcess
from marimapper.led import last_view
from marimapper.file_writer_process import FileWriterProcess
from functools import partial
from marimapper import sound

# This is to do with an issue with open3d bug in estimate normals
# https://github.com/isl-org/Open3D/issues/1428
# if left to its default fork start method, add_normals in sfm_process will fail
# add_normals is also in the wrong file, it should be in sfm.py, but this causes a dependancy crash
# I think there is something very wrong with open3d.geometry.PointCloud.estimate_normals()
# See https://github.com/TheMariday/marimapper/issues/46
# I would prefer not to call this here as it means that any process being called after this will have a different
# spawn method, however it makes tests more robust in isolation
# This is only an issue on Linux, as on Windows and Mac, the default start method is spawn

logger = get_logger()

# after this many leds, a camera that hasn't seen a single one gets a hint about what to check
NO_DETECTION_WARNING_AFTER = 20


def join_or_terminate(process_to_join, timeout):
    """Waits for the process to end, ends it when it doesn't in time. True when it ended by itself"""
    process_to_join.join(timeout=timeout)
    if process_to_join.exitcode is not None:
        return True
    process_to_join.terminate()
    process_to_join.join(timeout=2)
    return False


def join_with_warning(process_to_join, process_name, timeout=10):
    logger.debug(f"{process_name} stopping...")
    process_to_join.join(
        timeout=timeout
    )  # Strangely the return code for join does not match the exitcode attribute

    if process_to_join.exitcode is None:
        logger.warning(f"{process_name} failed to stop, some data might be lost")
        return
    if process_to_join.exitcode != 0:
        logger.warning(
            f"{process_name} failed to stop with exit code {process_to_join.exitcode}, some data might be lost"
        )
        return

    logger.debug(f"{process_name} stopped")


class Scanner:

    def __init__(
        self,
        output_dir: Path,
        device,
        exposure: int,
        threshold: int,
        backend_factory: partial,
        led_start: int,
        led_end: int,
        interpolation_max_fill: int,
        interpolation_max_error: float,
        check_movement: bool,
        camera_model_name: str,
        capture_only: bool = False,
        preview: bool = False,
        led_ranges: list[tuple[int, int]] = None,
        play_sound: bool = False,
        background_subtraction: bool = False,
    ):
        logger.debug("initialising scanner")
        set_start_method("spawn")  # VERY important, see top of file
        self.output_dir = output_dir
        self.play_sound = play_sound

        # every camera captures its own view of each scan
        self.view_count = len(as_device_list(device))
        self.interpolation_max_fill = interpolation_max_fill

        self.detector = DetectorProcess(
            device=device,
            dark_exposure=exposure,
            threshold=threshold,
            backend_factory=backend_factory,
            display=True,
            check_movement=check_movement,
            preview=preview,
            led_ids=self.wanted_led_ids(led_start, led_end, led_ranges),
            background_subtraction=background_subtraction,
        )

        self.file_writer = FileWriterProcess(self.output_dir)

        existing_leds = get_all_2d_led_maps(self.output_dir)

        led_count = len(self.wanted_led_ids(led_start, led_end, led_ranges))

        self.current_view = last_view(existing_leds) + 1

        self.detector_update_queue = Queue2D()

        # when only capturing there is no live 3D reconstruction and no viewer, just the 2D maps
        # on disk, the 3D map can be built from them later with marimapper_reconstruct
        self.sfm = None
        self.renderer3d = None

        if not capture_only:
            self.sfm = SFM(
                interpolation_max_fill,
                interpolation_max_error,
                existing_leds,
                led_count,
                camera_model_name=camera_model_name,
                camera_fov=60,
            )
            self.renderer3d = VisualiseProcess()

        if self.sfm is not None:
            self.detector.add_output_queue(self.sfm.get_input_queue())
        self.detector.add_output_queue(self.detector_update_queue)
        self.detector.add_output_queue(self.file_writer.get_2d_input_queue())

        if self.sfm is not None:
            self.sfm.add_output_queue(self.renderer3d.get_input_queue())
            self.sfm.add_output_queue(self.file_writer.get_3d_input_queue())
            self.sfm.add_output_info_queue(self.detector.get_input_3d_info_queue())
            self.sfm.start()
            self.renderer3d.start()
        self.detector.start()
        self.file_writer.start()

        backend_led_count = self.detector.get_led_count()
        self.led_ids = [
            led_id
            for led_id in self.wanted_led_ids(led_start, led_end, led_ranges)
            if led_id < backend_led_count
        ]

        logger.debug("scanner initialised")

    @staticmethod
    def wanted_led_ids(led_start: int, led_end: int, led_ranges=None) -> list[int]:
        """
        The leds to scan, in order: every led in led_ranges (each range includes both ends) when
        given, otherwise led_start up to and including led_end (people want the last led they name).
        """
        if led_ranges:
            return sorted({i for start, end in led_ranges for i in range(start, end + 1)})
        return list(range(led_start, led_end + 1))

    def check_for_crash(self):
        if not self.detector.is_alive():
            raise Exception("LED Detector has stopped unexpectedly")

        if self.sfm is not None and not self.sfm.is_alive():
            raise Exception("SFM has stopped unexpectedly")

        if self.renderer3d is not None and not self.renderer3d.is_alive():
            raise Exception("Visualiser has stopped unexpectedly")

        if not self.file_writer.is_alive():
            raise Exception("File writer has stopped unexpectedly")

    def close(self):
        logger.debug("scanner closing")

        self.detector.stop()
        self.file_writer.stop()
        if self.sfm is not None:
            self.sfm.stop()
            self.renderer3d.stop()

        # the 2D scans are on disk already (each is written when its scan ends), the file writer only has to finish
        # a 3D map it may be writing
        join_with_warning(self.file_writer, "File Writer")
        join_with_warning(self.detector, "detector")

        if self.renderer3d is not None:
            join_or_terminate(self.renderer3d, timeout=2)

        # a reconstruction can't be interrupted and can take minutes on a big map, there's no point in waiting:
        # it can be redone from the scans on disk at any time
        if self.sfm is not None and not join_or_terminate(self.sfm, timeout=2):
            print(
                "The 3D map was still being rebuilt, so led_map_3d.csv may not include the last scans yet. "
                f"All scans are saved: marimapper_reconstruct --dir {self.output_dir} builds it from them"
            )

        logger.debug("scanner closed")

    def camera_label(self, camera: int) -> str:
        return "The camera" if self.view_count == 1 else f"Camera {camera + 1}"

    def wait_for_scan(self):

        # each camera finishes its own view, so there is one DONE or DELETE for every camera
        views_unfinished = self.view_count
        any_view_complete = False

        led_count = len(self.led_ids)
        stats = [CameraStats() for _ in range(self.view_count)]
        events = 0
        warned = set()

        # a line for the whole scan, then one for every camera showing how many leds that camera has
        # detected so far and where it has gaps
        display = ScanDisplay(led_count, self.view_count)
        display.draw(0, stats, self.interpolation_max_fill)

        while True:

            control, data = self.detector_update_queue.get()

            if control == DetectionControlEnum.FAIL:
                logger.error("Scan failed")
                return False

            if control in [DetectionControlEnum.DETECT, DetectionControlEnum.SKIP]:
                # for every led the detector reports one result per camera, in camera order
                camera = events % self.view_count
                events += 1

                found = control == DetectionControlEnum.DETECT
                stats[camera].add(data.led_id if found else data, found)

                leds_tried = events // self.view_count  # leds every camera has reported
                display.draw(leds_tried, stats, self.interpolation_max_fill)

                for camera, camera_stats in enumerate(stats):
                    if (
                        camera_stats.detected == 0
                        and leds_tried >= NO_DETECTION_WARNING_AFTER
                        and camera not in warned
                    ):
                        warned.add(camera)
                        display.write(
                            f"{self.camera_label(camera)} hasn't detected any of the first "
                            f"{NO_DETECTION_WARNING_AFTER} LEDs yet. If it should see them, check that it "
                            f"can and that the room is dark (marimapper_check_camera shows what it sees), "
                            f"then try a higher --exposure (e.g. -8) or a lower --threshold"
                        )

            if control == DetectionControlEnum.DONE:
                done_view = data
                logger.info(f"Scan complete {done_view}")
                any_view_complete = True
                views_unfinished -= 1

            if control == DetectionControlEnum.DELETE:
                view_id = data
                logger.info(f"Deleting scan {view_id}")
                views_unfinished -= 1

            if views_unfinished == 0:
                display.finish(
                    events // self.view_count, stats, self.interpolation_max_fill
                )

                # point out the gaps the reconstruction won't be able to fill in by itself
                for camera, camera_stats in enumerate(stats):
                    for line in camera_stats.report(self.interpolation_max_fill):
                        print(
                            colour(
                                f"{self.camera_label(camera)}: {line}",
                                RED,
                                display.interactive,
                            )
                        )

                return any_view_complete

    def mainloop(self):

        while True:

            start_scan = get_user_confirmation("Start scan? [y/n]: ")

            if not start_scan:
                print("Exiting Marimapper, please wait")
                return

            self.check_for_crash()

            if len(self.led_ids) == 0:
                print("LED range is zero, are you using a dummy backend?")
                continue

            self.detector.detect_ids(self.led_ids, self.current_view)

            success = self.wait_for_scan()

            if self.play_sound:
                sound.scan_finished(success)

            if success:
                self.current_view += self.view_count
