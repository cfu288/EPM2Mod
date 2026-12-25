"""The watch on the camera's backlight (webcamlab.ScreenWatch) and the card's changes, on a made-up camera."""

from __future__ import annotations

import struct
import threading
import time
from types import SimpleNamespace

import pytest

import webcamlab
from epm2mod import camlink, camprim, camrun, camscreen

#: The seconds the made-up camera keeps its screen lit after a press.
LIT = 0.3


class Camera:
    """A link and the camera behind it: a press lights the backlight for ``LIT`` s, then usb-screen holds it off."""

    def __init__(self) -> None:
        self.until = 0.0
        self.steps: list[str] = []
        self.photos = threading.Event()
        self.relight = 0.0  # it lights by itself, with no record, until then
        self.card = {"OLD.JPG": (1, 10), "OLD.MOV": (2, 0)}  # name: (handle, size)
        self.stuck: set[str] = set()  # the files that the clean-up cannot remove
        self.written = 0  # the Debug Log records each ring has counted

    def lit(self) -> bool:
        return time.monotonic() < self.until

    def peek(self, address: int, length: int) -> bytes:
        if address == camscreen.SCREEN_FLAGS:
            return bytes([1, not self.lit()])
        if address == camscreen.POWER_TABLE:
            table = bytearray(length)
            table[camscreen.PWM_ON] = table[camscreen.PORT_ON] = self.lit() or time.monotonic() < self.relight
            return bytes(table)
        if address in camrun.RINGS:
            return (camrun.RING_MAGIC + struct.pack("<I", self.written)).ljust(length, b"\0")[:length]
        return bytes(length)

    def key(self, key: camprim.Key, level: int) -> str:
        if not level:
            self.steps.append(f"{key.name} {'lit' if self.lit() else 'dark'}")
            self.until = time.monotonic() + LIT
            if key is camprim.Key.SHUTTER_FULL:
                self.photo("P2")
                self.photos.set()
        return ""

    def photo(self, name: str) -> None:
        self.card |= {f"{name}.JPG": (3, 20), f"{name}.ORF": (4, 30)}

    def live(self, parameter: int) -> int:
        self.steps.append(f"live {parameter:#x}")
        return camlink.OK

    def close(self) -> None:
        self.steps.append("close")








def test_what_counts_as_a_change_to_the_card() -> None:
    before = {"A.JPG": (1, 5), "B.JPG": (2, 6), "EMPTY.MOV": (3, 0), "M.MOV": (4, 9)}
    assert webcamlab.card_changes(before, {"A.JPG": (9, 5), "B.JPG": (2, 6), "M.MOV": (4, 9)}) == []
    assert webcamlab.card_changes(before, {"A.JPG": (1, 4), "N.ORF": (5, 1)}) == [
        "A.JPG: 5 B, now 4 B", "B.JPG: gone", "M.MOV: gone", "N.ORF: added, 1 B",
    ]


def test_only_records_overwritten_during_the_test_are_lost(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs 069 and 070 counted 909 and 42 lost: records of the work before the test, which the rings had overwritten."""
    monkeypatch.setattr(camrun, "decode", lambda blocks, words: [])
    camera = Camera()
    camera.written = 554  # 42 more than a ring holds
    watch = webcamlab.ScreenWatch(SimpleNamespace(build_id=bytes(8)))
    try:
        watch.start_at(camera)
        camera.written += 100
        watch.use(camera, "plug")
        watch.use(None)
        assert (watch.lost, watch.seen) == (0, [654, 654])
        camera.written += 512 + 3  # more than a ring between two reads
        watch.use(camera)
        watch.use(None)
        assert watch.lost == 6  # 3 of each ring
        camera.written = 20  # the rings started again
        watch.use(camera)
        watch.use(None)
        assert (watch.lost, watch.seen) == (6, [20, 20])
    finally:
        watch.stop()




def test_a_lost_link_does_not_stop_the_watch() -> None:
    """A session closes its link: the watch goes on with the next one."""

    class Gone(Camera):
        def peek(self, address: int, length: int) -> bytes:
            raise camlink.UnavailableError("closed")

    watch = webcamlab.ScreenWatch(None)
    try:
        watch.use(Gone(), "one")
        time.sleep(0.6)
        assert "closed" in watch.error and not watch.samples
        watch.seen = [0, 0]
        watch.use(Camera(), "two")
        assert watch.until(0, 3.0) is not None
    finally:
        watch.stop()
    assert {s[1] for s in watch.samples} == {"two"}




