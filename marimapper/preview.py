"""
Camera placement preview, shown while the scanner waits between scans.

A random handful of LEDs is lit and changed every second, and every camera window marks the light
spots it finds with the same threshold the scan uses. Each window also says what share of the lit
LEDs that camera sees, averaged over the last batches, so a camera can be moved until it sees as
many as possible before the (slow) scan starts.
"""

import random
import time
from multiprocessing import get_logger

import cv2
import numpy as np

from marimapper.detector import set_cam_dark, show_image, detector_window_name

logger = get_logger()

BATCH_SECONDS = 1.0  # how long one random set of LEDs stays lit
SETTLE_SECONDS = 0.4  # time for the LEDs to switch and the cameras to catch up before counting
LIT_SHARE = 50  # one in this many LEDs is lit at a time
HISTORY = 15  # batches averaged for the "sees about x%" figure
BRIGHTEN = 4  # the dark exposure makes the scene almost black, this makes it recognisable


def count_spots(image: np.ndarray, threshold: int) -> tuple[int, np.ndarray]:
    """Light spots above the threshold: their number and their centres."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) > 2 else image
    mask = (gray > threshold).astype(np.uint8)
    count, _, _, centroids = cv2.connectedComponentsWithStats(mask)
    return count - 1, centroids[1:]  # label 0 is the background


class Preview:

    def __init__(self, led_backend, cams, threshold, dark_exposure, led_ids=None):
        self._backend = led_backend
        self._cams = cams
        self._threshold = threshold
        self._dark_exposure = dark_exposure

        led_count = led_backend.get_led_count()
        self._led_count = led_count
        if led_ids is None:
            led_ids = range(led_count)
        self._ids = sorted({i for i in led_ids if 0 <= i < led_count})
        self._batch = max(1, len(self._ids) // LIT_SHARE)

        self._active = False
        self._next_change = 0.0
        self._settled_at = 0.0
        self._lit = 0
        self._best = [0] * len(cams)  # most spots seen per camera in this batch
        self._history = [[] for _ in cams]  # share of lit LEDs seen, per batch

        self.available = hasattr(led_backend, "set_leds") and len(self._ids) > 0
        if not self.available:
            logger.info("placement preview needs a backend that can set several LEDs at once")

    def stop(self):
        """Darkens the LEDs before a scan; the scan sets the cameras itself."""
        if self._active:
            self._backend.set_leds([[0, 0, 0]] * self._led_count)
            self._active = False

    def step(self):
        now = time.time()

        if not self._active:
            for cam in self._cams:
                set_cam_dark(cam, self._dark_exposure)
            self._active = True
            self._next_change = now

        if now >= self._next_change:
            if self._lit:
                for index, best in enumerate(self._best):
                    self._history[index].append(min(1.0, best / self._lit))
                    self._history[index] = self._history[index][-HISTORY:]
            lit = random.sample(self._ids, min(self._batch, len(self._ids)))
            buffer = [[0, 0, 0]] * self._led_count
            for led_id in lit:
                buffer[led_id] = [255, 255, 255]
            self._backend.set_leds(buffer)
            self._lit = len(lit)
            self._best = [0] * len(self._cams)
            self._next_change = now + BATCH_SECONDS
            self._settled_at = now + SETTLE_SECONDS

        for index, cam in enumerate(self._cams):
            image = cam.read()
            spots, centres = count_spots(image, self._threshold)
            if now >= self._settled_at:
                self._best[index] = max(self._best[index], spots)

            view = cv2.convertScaleAbs(image, alpha=BRIGHTEN)
            for u, v in centres:
                cv2.circle(view, (int(u), int(v)), 8, (0, 255, 0), 2)

            history = self._history[index]
            share = f"sees about {int(100 * sum(history) / len(history))}% of them" if history else "measuring..."
            lines = [
                f"Placement preview: {self._lit} random LEDs lit, {spots} spots seen",
                share,
                "start the scan when the cameras are placed",
            ]
            for row, text in enumerate(lines):
                cv2.putText(view, text, (10, 28 + row * 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
                cv2.putText(view, text, (10, 28 + row * 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

            show_image(view, detector_window_name(index, len(self._cams)))
