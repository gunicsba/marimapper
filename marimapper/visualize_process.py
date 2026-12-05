import numpy as np
import open3d
from multiprocessing import get_logger, Process, Event
from marimapper.queues import Queue3D
from marimapper.led import LED3D, View, get_next, get_distance
import time

logger = get_logger()

LABEL_EVERY = 10  # every this many LEDs gets its number drawn next to it
LABEL_GAP = 5  # LEDs next to a longer gap than this get a (red) number too, to plan a rescan
LABEL_HEIGHT = 0.6  # in LED spacings, the unit of the map
LABEL_SPACING = 2.0  # a label closer than this (in label heights) to one already drawn is left out
LABEL_COLOR = [1.0, 0.85, 0.2]
LABEL_GAP_COLOR = [1.0, 0.3, 0.3]

_label_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}


def label_shape(text: str) -> tuple[np.ndarray, np.ndarray]:
    """The outline of a number as line segments, LABEL_HEIGHT tall, starting at the origin."""
    if text not in _label_cache:
        mesh = open3d.t.geometry.TriangleMesh.create_text(text, depth=0.0).to_legacy()
        triangles = np.asarray(mesh.triangles)
        # only the outline: edges used by one triangle (the inner ones are shared by two)
        edges = np.sort(
            np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]),
            axis=1,
        )
        unique, counts = np.unique(edges, axis=0, return_counts=True)
        points = np.asarray(mesh.vertices)
        points = (points - points.min(axis=0)) * (LABEL_HEIGHT / 10.0)  # the font is ~10 units tall
        _label_cache[text] = (points, unique[counts == 1])
    return _label_cache[text]


def labels_to_points_lines_colors(leds: list[LED3D]):
    """Numbers next to every LABEL_EVERY-th LED and next to the LEDs either side of a long gap."""
    ids = sorted(led.led_id for led in leds)
    gap_edges = set()
    for before, after in zip(ids, ids[1:]):
        if after - before - 1 > LABEL_GAP:
            gap_edges.update((before, after))

    # gap edges first, as they matter most when several labels compete for the same spot
    wanted = [led for led in leds if led.led_id in gap_edges]
    wanted += [
        led for led in leds if led.led_id % LABEL_EVERY == 0 and led.led_id not in gap_edges
    ]

    all_points, all_lines, all_colors = [], [], []
    placed: list[np.ndarray] = []
    offset = np.array([0.3, 0.3, 0.0])  # beside the LED, not on top of it
    for led in wanted:
        on_gap = led.led_id in gap_edges
        position = np.asarray(led.point.position)
        if any(
            np.linalg.norm(position - other) < LABEL_SPACING * LABEL_HEIGHT
            for other in placed
        ):
            continue
        placed.append(position)
        points, lines = label_shape(str(led.led_id))
        start = sum(len(p) for p in all_points)
        all_points.append(points + position + offset)
        all_lines.append(lines + start)
        all_colors.extend([LABEL_GAP_COLOR if on_gap else LABEL_COLOR] * len(lines))

    if not all_points:
        return np.zeros((0, 3)), np.zeros((0, 2), dtype=int), np.zeros((0, 3))
    return np.vstack(all_points), np.vstack(all_lines), np.array(all_colors)

# Temporary fix to stop the zero points issue when visualising
open3d.utility.set_verbosity_level(open3d.utility.VerbosityLevel.Error)


def get_all_views(leds: list[LED3D]) -> list[View]:
    views = []
    for led in leds:
        for view in led.views:
            if view.view_id not in [v.view_id for v in views]:
                views.append(view)

    return views


class VisualiseProcess(Process):

    def __init__(self):
        logger.debug("Renderer3D initialising")
        super().__init__()
        self._vis = None
        self._input_queue = Queue3D()
        self._exit_event = Event()
        self.point_cloud = None
        self.line_set = None
        self.strip_set = None
        self.label_set = None
        self.daemon = True
        logger.debug("Renderer3D initialised")

    def get_input_queue(self) -> Queue3D:
        return self._input_queue

    def stop(self):
        self._exit_event.set()

    def run(self):
        logger.debug("Renderer3D process starting")
        initialised = False

        while not self._exit_event.is_set():

            if not self._input_queue.empty():
                leds = self._input_queue.get()
                if len(leds) < 9:
                    continue

                if not initialised:
                    self.initialise_visualiser__()
                    self.reload_geometry__(leds, True)
                    initialised = True
                else:
                    self.reload_geometry__(leds)

            if initialised:
                self._vis.poll_events()
                self._vis.update_renderer()
                time.sleep(1 / 60)
            else:
                time.sleep(1)

    def initialise_visualiser__(self):
        logger.debug("Renderer3D process initialising visualiser")

        self._vis = (
            open3d.visualization.Visualizer()
        )  # This needs to be updated to O3DVisualizer
        self._vis.create_window(
            window_name="MariMapper",
            width=640,
            height=640,
        )

        view_ctl = (
            self._vis.get_view_control()
        )  # I'm not sure the camera controls work anymore, bar the z dist
        view_ctl.set_up((0, 1, 0))
        view_ctl.set_lookat((0, 0, 0))
        view_ctl.set_zoom(0.3)
        # set far distance to 20000x the inter-led distance
        view_ctl.set_constant_z_far(20000)

        render_options = self._vis.get_render_option()
        render_options.point_show_normal = True
        render_options.point_color_option = open3d.visualization.PointColorOption.Color
        render_options.background_color = [0.2, 0.2, 0.2]

        logger.debug("Renderer3D process initialised visualiser")

    def reload_geometry__(self, leds: list[LED3D], first=False):

        logger.debug("Renderer3D process reloading geometry")

        logger.debug(f"Fetched led map with size {len(leds)}")
        all_views = get_all_views(leds)

        p, l, c = view_to_points_lines_colors(all_views)

        if self.point_cloud is None:
            self.point_cloud = open3d.geometry.PointCloud()
        if self.line_set is None:
            self.line_set = open3d.geometry.LineSet()
        if self.strip_set is None:
            self.strip_set = open3d.geometry.LineSet()
        if self.label_set is None:
            self.label_set = open3d.geometry.LineSet()

        label_points, label_lines, label_colors = labels_to_points_lines_colors(leds)
        self.label_set.points = open3d.utility.Vector3dVector(label_points)
        self.label_set.lines = open3d.utility.Vector2iVector(label_lines)
        self.label_set.colors = open3d.utility.Vector3dVector(label_colors)

        self.line_set.points = open3d.utility.Vector3dVector(p)
        self.line_set.lines = open3d.utility.Vector2iVector(l)
        self.line_set.colors = open3d.utility.Vector3dVector(c)

        self.point_cloud.points = open3d.utility.Vector3dVector(
            np.array([led.point.position for led in leds])
        )
        self.point_cloud.normals = open3d.utility.Vector3dVector(
            np.array([led.point.normal for led in leds]) * 0.2
        )
        self.point_cloud.colors = open3d.utility.Vector3dVector(
            np.array([led.get_color() for led in leds])
        )

        self.strip_set.points = self.point_cloud.points

        strips = []
        for led_index, led in enumerate(leds):
            next_led = get_next(led, leds)
            if next_led is not None and (next_led.led_id - led.led_id == 1):
                if get_distance(led, next_led) < 1.50:  # + 50%
                    strips.append((led_index, leds.index(next_led)))

        self.strip_set.lines = open3d.utility.Vector2iVector(strips)
        self.strip_set.colors = open3d.utility.Vector3dVector(
            [[0.8, 0.8, 0.8] for _ in range(len(self.strip_set.lines))]
        )

        if first:
            self._vis.add_geometry(
                open3d.geometry.TriangleMesh.create_coordinate_frame()
            )
            # We only update the bounding box on the point cloud in case
            # the camera has shot off into the distance
            self._vis.add_geometry(self.point_cloud, reset_bounding_box=True)
            self._vis.add_geometry(self.line_set, reset_bounding_box=False)
            self._vis.add_geometry(self.strip_set, reset_bounding_box=False)
            self._vis.add_geometry(self.label_set, reset_bounding_box=False)
        else:
            self._vis.update_geometry(self.point_cloud)
            self._vis.update_geometry(self.line_set)
            self._vis.update_geometry(self.strip_set)
            self._vis.update_geometry(self.label_set)

        logger.debug("Renderer3D process reloaded geometry")


def view_to_points_lines_colors(views):  # returns points and lines

    all_points: list[np.ndarray] = []
    all_lines: list[np.ndarray] = []

    camera_scale = 2.0

    camera_cone_points = np.array(
        [[0, 0, 0], [-1, -1, 2], [1, -1, 2], [1, 1, 2], [-1, 1, 2], [0, 1.5, 2]]
    )

    camera_cone_points *= camera_scale

    camera_cone_lines = np.array(
        [[0, 1], [0, 2], [0, 3], [0, 4], [1, 2], [2, 3], [3, 4], [4, 1], [3, 5], [4, 5]]
    )

    for i, view in enumerate(views):

        points_in_world = [
            (view.rotation @ p + view.position) for p in camera_cone_points
        ]

        offset = i * len(camera_cone_points)

        all_points.extend(points_in_world)
        all_lines.extend(camera_cone_lines + offset)

    all_colors = [[0.8, 0.8, 0.8] for _ in range(len(all_lines))]

    return all_points, all_lines, all_colors
