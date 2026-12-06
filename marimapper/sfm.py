import gc
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
import pycolmap

from marimapper.database_populator import (
    populate_database,
    camera_model_radial,
    camera_model_type,
)
from marimapper.led import LED3D, LED2D, get_view_ids
from marimapper.model import binary_to_led_map_3d
from marimapper.pycolmap_tools.read_write_model import read_images_binary
from marimapper.utils import SupressLogging
from multiprocessing import get_logger

logger = get_logger()


@contextmanager
def temporary_directory():
    """
    A folder that is removed afterwards, like tempfile.TemporaryDirectory, but patient about it: on Windows a
    file that is still open can't be deleted, and the reconstruction's database.db can be held a moment longer
    by COLMAP or by a virus scanner or the search indexer looking at the new file. Instead of crashing the
    reconstruction over it, the removal is retried and, if it still fails, the (small) folder is left behind.
    """
    path = tempfile.mkdtemp(prefix="marimapper_")
    try:
        yield path
    finally:
        for attempt in range(10):
            try:
                shutil.rmtree(path)
                break
            except OSError:
                gc.collect()  # lets go of anything of ours that still holds the database open
                time.sleep(0.2 * (attempt + 1))
        else:
            logger.debug(f"could not remove the temporary folder {path}, leaving it")


def sfm(
    leds_2d: list[LED2D],
    camera_model: camera_model_type = camera_model_radial,
    camera_fov: int = 60,
    registered_views: set = None,
) -> list[LED3D]:
    """
    Builds the 3D LEDs from the 2D detections. Give a set as registered_views to also learn which views
    (scans) the reconstruction managed to place, the others add nothing to the map.
    """
    # if no leds, don't bother
    if len(leds_2d) == 0:
        logger.debug("no leds :(")
        return []

    logger.debug("Reconstructing science...")

    # also if we're just on 1 view, don't bother
    if len(get_view_ids(leds_2d)) <= 1:
        logger.debug("<= 1 view :(")
        return []

    with temporary_directory() as temp_dir:
        database_path = Path(temp_dir, "database.db")

        populate_database(database_path, leds_2d, camera_model, camera_fov)

        options = pycolmap.IncrementalPipelineOptions()
        options.triangulation.ignore_two_view_tracks = False  # used to be true
        options.min_num_matches = 9  # default 15
        options.mapper.abs_pose_min_num_inliers = 9  # default 30
        options.mapper.init_min_num_inliers = 50  # used to be 100

        with SupressLogging():
            pycolmap.incremental_mapping(
                database_path=database_path,
                image_path=temp_dir,
                output_path=temp_dir,
                options=options,
            )

        # NOTE!
        # There might be more map folders than just "0", however this is the base section and only the one we're
        # interested in at the moment. We could iterate through all avaliable maps
        # However I think it might be misleading or confusing as they will appear with no relative transform.
        # Because of this, lots of existing functionality like inter-led distance might break
        # Leaving it out for now but perhaps something to come back to.

        leds_3d = []
        for map_id in range(0, 10):
            if not Path(temp_dir, f"{map_id}", "points3D.bin").exists():
                break

            new_map = binary_to_led_map_3d(Path(temp_dir))

            logger.debug(
                f"sfm managed to reconstruct {len(new_map)} leds in map {map_id}"
            )

            leds_3d = new_map if len(new_map) > len(leds_3d) else leds_3d

        if registered_views is not None and Path(temp_dir, "0", "images.bin").exists():
            # binary_to_led_map_3d reads model 0, so the views are taken from there too.
            # The images are named after their view in populate_database
            images = read_images_binary(str(Path(temp_dir, "0", "images.bin")))
            registered_views.update(int(image.name) for image in images.values())

        return leds_3d
