import pytest
import tempfile
from pathlib import Path


def test_basic_usage():

    temp_backend_file = tempfile.NamedTemporaryFile(delete=False, suffix=".py")
    temp_backend_file.write(
        b"""
class Backend:

    def __init__(self):
        pass

    def get_led_count(self):
        return 1

    def set_led(self, led_index, on):
        pass
"""
    )
    from marimapper.backends.custom.custom_backend import load_custom_backend

    temp_backend_file.close()
    backend = load_custom_backend(Path(temp_backend_file.name))

    assert backend.get_led_count() == 1


def test_invalid_backend_due_to_missing_function():
    temp_backend_file = tempfile.NamedTemporaryFile(delete=False, suffix=".py")
    temp_backend_file.write(
        b"""
class Backend:

        def __init__(self):
            pass

        def get_leds(self): # Should be get_led_count()
            return 1

        def set_led(self, led_index, on):
            pass
    """
    )
    temp_backend_file.close()

    from marimapper.backends.custom.custom_backend import load_custom_backend

    with pytest.raises(RuntimeError):
        load_custom_backend(Path(temp_backend_file.name))


def test_invalid_backend_due_to_missing_function_arguments():
    temp_backend_file = tempfile.NamedTemporaryFile(delete=False, suffix=".py")
    temp_backend_file.write(
        b"""
class Backend:

        def __init__(self):
            pass

        def get_led_count(self) -> int:
            return 1

        def set_led(self, led_index): # this is missing the on parameter
            pass
    """
    )
    temp_backend_file.close()

    from marimapper.backends.custom.custom_backend import load_custom_backend

    with pytest.raises(RuntimeError):
        load_custom_backend(Path(temp_backend_file.name))


def test_fadecandy(monkeypatch):

    from marimapper.backends.fadecandy import opc

    def get_client_patch(uri):
        class ClientPatch:
            def put_pixels(self, _):
                pass

        return ClientPatch()

    monkeypatch.setattr(opc, "Client", get_client_patch)

    from marimapper.backends.fadecandy import fadecandy_backend

    fadecandy_backend.Backend("1.2.3.4")


def test_wled(monkeypatch):

    import requests

    def return_response_patch(*arg, **kwargs):
        class ResponsePatch:
            status_code = 200

            def json(self):
                return {"leds": {"count": 1}}

        return ResponsePatch()

    monkeypatch.setattr(requests, "post", return_response_patch)
    monkeypatch.setattr(requests, "get", return_response_patch)

    from marimapper.backends.wled import wled_backend

    wled_backend.Backend("1.2.3.4")

    with pytest.raises(RuntimeError):
        wled_backend.Backend("bananas")


def test_wled_several_devices(monkeypatch):

    import requests

    counts = {"1.2.3.4": 3, "1.2.3.5": 2}
    lit = []

    class ResponsePatch:
        status_code = 200

        def __init__(self, url):
            self.url = url

        def json(self):
            return {"leds": {"count": counts[self.url.split("/")[2]]}}

    def get_patch(url, *arg, **kwargs):
        return ResponsePatch(url)

    def post_patch(url, *arg, json=None, **kwargs):
        seg = json["seg"]
        if isinstance(seg, dict) and seg["i"][1] == "FFFFFF":
            lit.append((url.split("/")[2], seg["i"][0]))
        return ResponsePatch(url)

    monkeypatch.setattr(requests, "post", post_patch)
    monkeypatch.setattr(requests, "get", get_patch)

    from marimapper.backends.wled import wled_backend

    backend = wled_backend.Backend("1.2.3.4, 1.2.3.5", udp=False)
    assert backend.get_led_count() == 5

    for i in range(6):  # 5 is past the end and is ignored
        backend.set_led(i, True)

    assert lit == [
        ("1.2.3.4", 0),
        ("1.2.3.4", 1),
        ("1.2.3.4", 2),
        ("1.2.3.5", 0),
        ("1.2.3.5", 1),
    ]

    with pytest.raises(RuntimeError):
        wled_backend.Backend("1.2.3.4,1.2.3.4")

    with pytest.raises(RuntimeError):
        wled_backend.Backend("1.2.3.4,bananas")


def test_fcmega(monkeypatch):

    import serial.tools.list_ports

    class SerialPatch:

        def __init__(self, _):
            self.is_open = True

        def write(self, _):
            pass

        def read(self, _):
            return b"1"

    def comports_patch():
        class ComportPatch:
            serial_number = "FCM000"
            name = "10"

        return [ComportPatch()]

    monkeypatch.setattr(serial, "Serial", SerialPatch)
    monkeypatch.setattr(serial.tools.list_ports, "comports", comports_patch)

    from marimapper.backends.fcmega import fcmega_backend

    fcmega_backend.Backend()


def test_pixelblaze(monkeypatch):

    from marimapper.backends.pixelblaze import pixelblaze_backend

    class PixelblazePatch:
        def __init__(self, _):
            pass

        def setActivePatternByName(self, _):
            pass

    monkeypatch.setattr(pixelblaze_backend.pixelblaze, "Pixelblaze", PixelblazePatch)

    pixelblaze_backend.Backend("1.2.3.4")

    with pytest.raises(RuntimeError):
        pixelblaze_backend.Backend("bananas")


def test_dummy_backend():
    from marimapper.backends.dummy import dummy_backend

    dummy = dummy_backend.Backend()
    assert dummy.get_led_count() == 0


def test_wled_ddp(monkeypatch):

    import requests
    import socket

    class ResponsePatch:
        status_code = 200

        def json(self):
            return {"leds": {"count": 600}}

    monkeypatch.setattr(requests, "post", lambda *a, **k: ResponsePatch())
    monkeypatch.setattr(requests, "get", lambda *a, **k: ResponsePatch())

    sent = []

    class SocketPatch:
        def __init__(self, *args):
            pass

        def sendto(self, packet, address):
            sent.append((packet, address))

    monkeypatch.setattr(socket, "socket", SocketPatch)

    from marimapper.backends.wled import wled_backend

    backend = wled_backend.Backend("1.2.3.4,1.2.3.5")
    assert backend.get_led_count() == 1200

    backend.set_led(601, True)  # LED 1 of the second device

    # 600 LEDs need two packets (480 + 120), and every frame is sent twice
    assert len(sent) == 4
    assert all(address == ("1.2.3.5", 4048) for _, address in sent)

    first, second = sent[0][0], sent[1][0]
    assert first[0] == 0x40 and second[0] == 0x41  # PUSH only on the last packet
    assert int.from_bytes(second[4:8], "big") == 480 * 3  # offset in bytes
    assert first[10 + 3 : 10 + 6] == b"\xff\xff\xff"  # LED 1 is on
    assert first[10:13] == bytes(3)  # LED 0 is off

    sent.clear()
    backend.set_led(601, False)
    assert sent[0][0][10 + 3 : 10 + 6] == bytes(3)

    # set_leds spreads one buffer over both devices, a short buffer leaves the rest dark
    sent.clear()
    backend.set_leds([[0, 0, 0]] * 599 + [[1, 2, 3]] + [[4, 5, 6]])
    to_first = [p for p, address in sent if address[0] == "1.2.3.4"]
    to_second = [p for p, address in sent if address[0] == "1.2.3.5"]
    assert to_first[1][10 + 119 * 3 : 10 + 120 * 3] == bytes((1, 2, 3))  # LED 599 in packet 2
    assert to_second[0][10:13] == bytes((4, 5, 6))
    assert to_second[0][13:16] == bytes(3)
