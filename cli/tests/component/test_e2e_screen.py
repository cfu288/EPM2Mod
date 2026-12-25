"""The camera screen test (tests/e2e/test_webcam.py, test_screen) on a made-up camera: its steps in order, each press
sent only while the screen is dark, and the backlight read through the whole test. The Debug Log is empty here; the
judges of its records are in tests/unit/test_camscreen.py."""

from __future__ import annotations

import contextlib
import hashlib
import struct
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from e2e import test_webcam
from epm2mod import camlink, camprim, camrecipes, camrun, camscreen, camtether, camwebcam, macptp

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


def _run(camera: Camera, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run test_screen on ``camera``; return {field: (measured, expected)}."""

    def webcam(open_recorder: Any, decoder: Any, latest: Any, report: Any, stop: Any, session: Any, **_: Any) -> None:
        """A session that streams until ``stop`` and takes the photo it is asked for."""
        session.recorder = SimpleNamespace(link=open_recorder())
        while not stop.wait(0.01):
            if session.asked.is_set():
                camera.steps.append("the computer's photo")
                camera.photo("P1")
                camera.until = time.monotonic() + LIT
                session.asked.clear()
                report.photos.append((1.0, 2.0, True))

    class Tether:
        """Tethered shooting that ends when a photo lands."""

        def __init__(self, open_link: Any, folder: Path, say: Any) -> None:
            self.open_link, self.status, self.error = open_link, camtether.WAITING, None
            self.report = SimpleNamespace(completed=[])

        def run(self, count: int) -> None:
            self.open_link()
            camera.until = time.monotonic() + LIT  # its wake request
            self.status = camtether.CONNECTED
            if camera.photos.wait(20):
                self.report.completed.append("P1")

        def stop(self) -> None:
            camera.photos.set()

    monkeypatch.setattr(camwebcam, "run", webcam)
    monkeypatch.setattr(camwebcam, "Decoder", lambda width: None)
    monkeypatch.setattr(camtether, "Tether", Tether)
    monkeypatch.setattr(test_webcam.cammovie, "open_recorder", lambda open_link, *a, **k: open_link())
    monkeypatch.setattr(macptp, "open_mtp", lambda allow: camera)
    monkeypatch.setattr(camrecipes, "settings_for", lambda cam, values: contextlib.nullcontext())
    monkeypatch.setattr(camrecipes, "restart_camera", lambda cam, mode, opener: camera)
    monkeypatch.setattr(camrecipes, "open_session", lambda cam: camera.steps.append("live 0x3"))
    monkeypatch.setattr(camrecipes, "take_photo", lambda cam: camera.key(camprim.Key.SHUTTER_FULL, 0))
    monkeypatch.setattr(camprim, "ui_key", lambda link, key, level: camera.key(key, level))
    monkeypatch.setattr(camprim, "live", lambda link, parameter: camera.live(parameter))
    monkeypatch.setattr(camscreen, "watch", lambda *a: [])
    monkeypatch.setattr(test_webcam, "_card", lambda link: dict(camera.card))

    def clear(link: Any, before: set[str], folder: Path) -> list[str]:
        for name in camera.card.keys() - before - camera.stuck:
            del camera.card[name]
        return []

    monkeypatch.setattr(test_webcam, "clear_new_files", clear)
    monkeypatch.setattr(test_webcam, "empty_movies", lambda link: [])
    monkeypatch.setattr(test_webcam, "noted_movies", lambda link: [])
    monkeypatch.setattr(test_webcam, "REPORTS", tmp_path)
    monkeypatch.setattr(test_webcam, "SCREEN_START", 0.1)
    monkeypatch.setattr(test_webcam, "SCREEN_QUIET", 1.5)
    monkeypatch.setattr(test_webcam.ScreenWatch, "EVERY", 0.02)
    monkeypatch.setattr(test_webcam.ScreenWatch, "LOG_EVERY", 0.1)
    env = SimpleNamespace(
        need=lambda *a: None, build="webcam-16", cam=None, link=camera, allow=None, opener=None,
        released=contextlib.nullcontext,
    )
    got: dict[str, Any] = {}
    test_webcam.test_screen(env, lambda field, measured, expected: got.update({field: (measured, expected)}))  # type: ignore[arg-type]
    return got


def test_the_screen_test_presses_only_a_dark_screen_and_needs_nobody(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    camera = Camera()
    got = _run(camera, tmp_path, monkeypatch)
    assert got["LCD and SCR"][0]["SCR8"] is True
    assert got["photos landed while tethering"] == (1, 1) and got["Debug Log records lost"] == (0, 0)
    assert got["photos the test took"] == (2, 2) and got["changes to the card after the test"] == ([], [])
    keys = [s for s in camera.steps if s.startswith("SHUTTER") or "photo" in s]
    assert keys == [
        "SHUTTER_HALF dark", "SHUTTER_HALF dark", "the computer's photo",
        "SHUTTER_HALF dark", "SHUTTER_FULL dark", "SHUTTER_HALF dark",
    ]
    # the press with no session: the session that carried it ends while the screen is lit
    assert camera.steps[-3:] == ["SHUTTER_HALF dark", "live 0x200", "close"]
    assert not [t for t in threading.enumerate() if "ScreenWatch" in repr(t)]


def test_a_file_that_stays_and_a_photo_from_a_half_press_show(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    camera = Camera()
    camera.photo("P0")  # before the test: stays
    camera.stuck = {"P1.JPG", "SESSION.MOV", "P3.JPG"}
    key = camera.key

    def fault(k: camprim.Key, level: int) -> str:
        camera.card |= {"P3.JPG": (7, 1), "SESSION.MOV": (8, 0)}
        return key(k, level)

    monkeypatch.setattr(camera, "key", fault)
    got = _run(camera, tmp_path, monkeypatch)
    assert got["photos the test took"] == (3, 2) and got["empty movies the test left"] == (["SESSION.MOV"], [])
    assert got["changes to the card after the test"][0] == ["P1.JPG: added, 20 B", "P3.JPG: added, 1 B", "SESSION.MOV: added, 0 B"]


def test_what_counts_as_a_change_to_the_card() -> None:
    before = {"A.JPG": (1, 5), "B.JPG": (2, 6), "EMPTY.MOV": (3, 0), "M.MOV": (4, 9)}
    assert test_webcam.card_changes(before, {"A.JPG": (9, 5), "B.JPG": (2, 6), "M.MOV": (4, 9)}) == []
    assert test_webcam.card_changes(before, {"A.JPG": (1, 4), "N.ORF": (5, 1)}) == [
        "A.JPG: 5 B, now 4 B", "B.JPG: gone", "M.MOV: gone", "N.ORF: added, 1 B",
    ]


def test_only_records_overwritten_during_the_test_are_lost(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs 069 and 070 counted 909 and 42 lost: records of the work before the test, which the rings had overwritten."""
    monkeypatch.setattr(camrun, "decode", lambda blocks, words: [])
    camera = Camera()
    camera.written = 554  # 42 more than a ring holds
    watch = test_webcam.ScreenWatch(SimpleNamespace(build_id=bytes(8)))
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


def test_a_backlight_that_the_camera_lights_by_itself_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner used to watch for this: a light with no record in the Debug Log."""
    camera = Camera()
    quiet = test_webcam.ScreenWatch.use

    def use(watch: Any, link: Any, phase: str = "") -> Any:
        if phase == "webcam":
            camera.relight = time.monotonic() + 1.2
        return quiet(watch, link, phase)

    monkeypatch.setattr(test_webcam.ScreenWatch, "use", use)
    assert _run(camera, tmp_path, monkeypatch)["LCD and SCR"][0]["SCR8"] is False


def test_a_lost_link_does_not_stop_the_watch() -> None:
    """A session closes its link: the watch goes on with the next one."""

    class Gone(Camera):
        def peek(self, address: int, length: int) -> bytes:
            raise camlink.UnavailableError("closed")

    watch = test_webcam.ScreenWatch(None)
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




def test_the_install_checks_the_file_first_and_judges_the_update(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """--install: the camera runs webcam-15, and test_usb_update writes webcam-16. The file must be the one that the
    record names, or no flash command starts."""
    image = tmp_path / "image.BIN"
    image.write_bytes(b"firmware")
    what = {"result": "0x0000"}
    log = [
        {"event": "usb_fw_reg", "args": {}},
        {"event": "usb_fw_op", "args": {}},
        {"event": "usb_screen", "time_us": 1, "args": {"what": {"action": 8, "live_on": 0}}},
        {"event": "usb_fw_screen", "args": {"what": what}},
        {"event": "boot", "args": {}},
    ]
    flashed: list[list[str]] = []

    def flash(cli: list[str], stdin: Any, timeout: float) -> Any:
        flashed.append(cli)
        return subprocess.CompletedProcess(cli, 0, "flash: the running build has the update operations in USB mode MTP", "")

    monkeypatch.setenv("EPM2_E2E_IMAGE", str(image))
    monkeypatch.setattr(test_webcam.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    monkeypatch.setattr(test_webcam, "run_shown", flash)
    monkeypatch.setattr(test_webcam, "to_usb_screen", lambda env, say: 0x6005)
    monkeypatch.setattr(test_webcam, "REPORTS", tmp_path)
    monkeypatch.setattr(test_webcam.cammovie, "firmware_label", lambda peek: "2027.03.05")
    monkeypatch.setattr(test_webcam.camrun, "Rings", lambda link, words: SimpleNamespace(poll=lambda: log))
    monkeypatch.setattr(macptp, "open_mtp", lambda allow: Camera())
    monkeypatch.setattr(camrecipes, "settings_for", lambda cam, values: contextlib.nullcontext())
    env = SimpleNamespace(
        need=lambda *a: None, build="webcam-15", cam=None, allow=None,
        released=contextlib.nullcontext, at_usb_screen=contextlib.nullcontext,
    )

    def install(sha256: str) -> dict[str, Any]:
        got: dict[str, Any] = {}

        def measure(field: str, measured: Any, expected: Any) -> None:
            got[field] = measured
            assert measured == expected

        options = {"build": "webcam-16", "sha256": sha256}
        test_webcam.test_usb_update(env, measure, SimpleNamespace(getoption=options.get))  # type: ignore[arg-type]
        return got

    with pytest.raises(AssertionError):
        install("ab" * 32)
    assert not flashed
    got = install(hashlib.sha256(b"firmware").hexdigest())
    assert set(got["MTP1-MTP3, SCRUP and SCR5"]) == {"MTP1", "MTP2", "MTP3", "SCRUP", "SCR5"}
    assert [c[3:] for c in flashed] == [["camera", "flash", "--disable-ibis", "webcam-16", "--image-on-stdin", "2027.03.05"]]
