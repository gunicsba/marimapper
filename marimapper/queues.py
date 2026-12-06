from marimapper.led import LED2D, LED3D, LEDInfo
from multiprocessing import Queue
from typing import Union, Any
from enum import Enum


class DetectionControlEnum(Enum):
    DETECT = 0
    SKIP = 1
    FAIL = 2
    DONE = 3
    DELETE = 4


class BaseQueue:

    def __init__(self):
        self._queue: Queue = Queue()

    def empty(self) -> bool:
        return self._queue.empty()

    def cancel_join_thread(self) -> None:
        """Lets the process that put things in this queue end even if nobody reads them any more"""
        self._queue.cancel_join_thread()


class RequestDetectionsQueue(BaseQueue):

    def request(self, led_ids, view_id: int) -> None:
        """The leds to scan (any ids, in the order given) and the view of the first camera."""
        self._queue.put((list(led_ids), view_id))

    def get_ids_view(self, timeout=None) -> tuple[list[int], int]:
        return self._queue.get(timeout=timeout)


class Queue2D(BaseQueue):

    def put(self, control: DetectionControlEnum, data: Union[LED2D, int, None]) -> None:
        self._queue.put((control, data))

    def get(self, timeout=None) -> tuple[DetectionControlEnum, Any]:
        return self._queue.get(timeout=timeout)


class Queue3D(BaseQueue):

    def put(self, leds: list[LED3D]) -> None:
        self._queue.put(leds)

    def get(self, timeout=None) -> list[LED3D]:
        return self._queue.get(timeout=timeout)


class Queue3DInfo(BaseQueue):

    def put(self, led_states: dict[int, LEDInfo]) -> None:
        self._queue.put(led_states)

    def get(self, timeout=None) -> dict[int, LEDInfo]:
        return self._queue.get(timeout=timeout)
