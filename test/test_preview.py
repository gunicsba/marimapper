from unittest import mock

import numpy as np

from marimapper import preview as preview_module
from marimapper.preview import Preview, count_spots


def image_with_spots(count):
    image = np.zeros((480, 640, 3), np.uint8)
    for k in range(count):
        image[100:104, 50 + k * 40 : 54 + k * 40] = 255
    return image


def test_count_spots():
    spots, centres = count_spots(image_with_spots(3), 128)
    assert spots == 3
    assert len(centres) == 3


class BackendPatch:
    def __init__(self, count):
        self.count = count
        self.buffers = []

    def get_led_count(self):
        return self.count

    def set_leds(self, buffer):
        self.buffers.append(buffer)


def test_preview_lights_a_random_batch_within_the_range(monkeypatch):
    monkeypatch.setattr(preview_module, "show_image", lambda *a, **k: None)
    monkeypatch.setattr(preview_module, "set_cam_dark", lambda *a, **k: None)

    cam = mock.MagicMock()
    cam.read.return_value = image_with_spots(2)
    backend = BackendPatch(1000)

    p = Preview(backend, [cam], 128, -10, range(200, 700))
    assert p.available

    p.step()
    lit = [i for i, color in enumerate(backend.buffers[-1]) if color != [0, 0, 0]]
    assert len(lit) == 10  # one in 50 of the 500 LEDs in range
    assert all(200 <= i < 700 for i in lit)

    p.stop()
    assert all(color == [0, 0, 0] for color in backend.buffers[-1])


def test_preview_needs_set_leds():
    class OnlySetLed:
        def get_led_count(self):
            return 10

        def set_led(self, led_id, on):
            pass

    assert not Preview(OnlySetLed(), [mock.MagicMock()], 128, -10, range(10)).available
