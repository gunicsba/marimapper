import requests
from ipaddress import ip_address
from functools import partial
import argparse
import socket
import time

RESET_BLOCK = 200  # LEDs switched off per request at start-up (WLED accepts up to 256)
DDP_PORT = 4048
DDP_MAX_PIXELS = 480  # 1440 bytes of colour: with the header the packet still fits in one WiFi frame
DDP_REPEAT = 2  # UDP has no delivery check, so every frame goes out twice
RETRIES = 5  # small boards drop a connection now and then when many requests come in a row


def post(url, payload):
    for attempt in range(RETRIES):
        try:
            return requests.post(url, json=payload, timeout=5)
        except requests.exceptions.ConnectionError:
            if attempt == RETRIES - 1:
                raise
            time.sleep(0.2 * (attempt + 1))


def wled_backend_factory(argparse_args: argparse.Namespace):
    return partial(Backend, argparse_args.server, not argparse_args.wled_http)


def wled_backend_set_args(parser):
    parser.add_argument(
        "--server",
        default="4.3.2.1",
        help="IP address of the WLED device. Several devices separated by commas, e.g. "
        "192.168.1.50,192.168.1.51, are scanned as one string: the LED numbers continue "
        "from one device to the next, in the order they are listed",
    )
    parser.add_argument(
        "--wled_http",
        action="store_true",
        help="Switch the LEDs with the JSON API over HTTP, as before. By default they are switched "
        "with DDP over UDP, which takes about a millisecond instead of a hundred or more",
    )


class Backend:
    """
    One or more WLED devices driven as one string.

    With several devices, LED 0 is the first LED of the first device and the numbers carry on
    into the next device, so a map of several devices comes out as a single 3D model.
    """

    def __init__(self, wled_base_urls, udp=True):

        addresses = [a.strip() for a in str(wled_base_urls).split(",") if a.strip()]
        if not addresses:
            raise RuntimeError("WLED backend needs at least one IP address")
        if len(set(addresses)) != len(addresses):
            raise RuntimeError(
                f"WLED backend: a device is listed more than once in {wled_base_urls}"
            )

        self.devices = [Device(address, udp) for address in addresses]

        # first global LED number of each device
        self.offsets = []
        total = 0
        for device in self.devices:
            self.offsets.append(total)
            total += device.led_count
        self.led_count = total

    def get_led_count(self):
        return self.led_count

    def set_leds(self, buffer):
        """Sets every LED at once from a list of [r, g, b]; LEDs past the end of the list go dark."""
        for device, offset in zip(self.devices, self.offsets):
            device.set_colors(buffer[offset : offset + device.led_count])

    def set_led(self, led_index: int, on: bool):
        for device, offset in zip(reversed(self.devices), reversed(self.offsets)):
            if led_index >= offset:
                if led_index - offset < device.led_count:
                    device.set_led(led_index - offset, on)
                return


class Device:

    def __init__(self, wled_base_url, udp=True):

        try:
            ip_address(wled_base_url)
        except ValueError:
            raise RuntimeError(
                f"WLED backend failed to start due as {wled_base_url} is not a valid IP address"
            )

        self.state_endpoint = f"http://{wled_base_url}/json/state"
        self.info_endpoint = f"http://{wled_base_url}/json/info"
        self.address = wled_base_url
        self.led_count = self.get_led_count()
        self.udp = udp
        if udp:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.frame = bytearray(self.led_count * 3)
            self.sequence = 0
        self.reset_wled()

    def get_led_count(self):

        # Send the HTTP GET request to WLED info API
        response = requests.get(self.info_endpoint)

        # Get the LED Count straight from the WLED Device :D
        if response.status_code != 200:
            raise ConnectionError(
                f"Failed to retrieve LED count. Status code: {response.status_code}"
            )

        info_data = response.json()
        return info_data["leds"]["count"]

    def reset_wled(self):

        # Set all the LED's to black on launch
        payload = {
            "seg": [
                {"start": 0, "stop": self.led_count, "sel": True},
                {"stop": 0},
            ]
        }

        # Send the HTTP POST request to WLED API
        response = post(self.state_endpoint, payload)

        # Check if the request was successful (HTTP status code 200)
        if response.status_code != 200:
            raise ConnectionError(
                f"Failed to retrieve LED count. Status code: {response.status_code}"
            )
        # switch them off in blocks: [start, colour, colour, ...] sets LEDs start, start+1, ...
        # one request per LED takes minutes on a long string
        for start in range(0, self.led_count, RESET_BLOCK):
            count = min(RESET_BLOCK, self.led_count - start)
            response = post(
                self.state_endpoint, {"seg": {"i": [start] + ["000000"] * count}}
            )
            if response.status_code != 200:
                raise ConnectionError(
                    f"WLED Backend failed to switch the LEDs off. Status code: {response.status_code}"
                )

    def set_led(self, led_index: int, on: bool):

        if self.udp:
            self.set_led_ddp(led_index, on)
            return

        payload = {"seg": {"i": [led_index, "FFFFFF" if on else "000000"]}}

        # Send the HTTP POST request to WLED API
        response = post(self.state_endpoint, payload)

        # Check if the request was successful (HTTP status code 200)
        if response.status_code != 200:
            raise ConnectionError(
                f"WLED Backend failed to set LED state. Status code: {response.status_code}"
            )

    def set_colors(self, colors):
        """Sets the LEDs from a list of [r, g, b], starting at LED 0; the rest go dark."""
        colors = list(colors)[: self.led_count]
        colors += [[0, 0, 0]] * (self.led_count - len(colors))
        values = [min(255, max(0, int(v))) for color in colors for v in color[:3]]
        if self.udp:
            self.frame = bytearray(values)
            self.send_ddp()
            return
        for start in range(0, self.led_count, RESET_BLOCK):
            end = min(start + RESET_BLOCK, self.led_count)
            block = [
                "%02X%02X%02X" % tuple(values[i * 3 : i * 3 + 3]) for i in range(start, end)
            ]
            post(self.state_endpoint, {"seg": {"i": [start] + block}})

    def set_led_ddp(self, led_index: int, on: bool):
        """
        Sends the whole string, so an LED left on by a lost packet is put right by the next one.
        """
        self.frame[led_index * 3 : led_index * 3 + 3] = b"\xff\xff\xff" if on else bytes(3)
        self.send_ddp()

    def send_ddp(self):
        self.sequence = self.sequence % 15 + 1
        step = DDP_MAX_PIXELS * 3
        packets = []
        for offset in range(0, len(self.frame), step):
            data = self.frame[offset : offset + step]
            last = offset + step >= len(self.frame)
            flags = 0x41 if last else 0x40  # version 1, PUSH on the last packet shows the frame
            header = bytes((flags, self.sequence, 0x01, 0x01))  # RGB, 8 bits per channel
            header += offset.to_bytes(4, "big") + len(data).to_bytes(2, "big")
            packets.append(header + data)
        for _ in range(DDP_REPEAT):
            for packet in packets:
                self.socket.sendto(packet, (self.address, DDP_PORT))
