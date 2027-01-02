"""The camera cases that need USB (webcam, tethering, the screen, card files) on the made-up camera: each runs to its end and
passes when the shipped code does what it should, and fails when it does not. The emulator has no USB, so this is their
rehearsal before a camera runs them."""

from __future__ import annotations

import dataclasses
import io
import json
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import envs
import featurecases
import webcamlab
from cameralab import CameraLab
from fakecam import FakeCamera
from featurecases import Body, CameraCase, run_camera
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from epm2mod import (
    camconnect, camdevelop, camlink, cammovie, camprim, camrecipes, camrun, camscreen, camshot, camtether, camwebcam, codedeps, macptp, testcases,
)  # fmt: skip
from epm2mod import camera as camera_module
from epm2mod.errors import UnavailableError

sys.path.insert(0, str(envs.ROOT / "cli" / "tests" / "features"))
import test_camera_api as api  # noqa: E402
import test_card_over_usb as card  # noqa: E402
import test_raw_art_bkt as raw_edit  # noqa: E402
import test_screen_over_usb as screen  # noqa: E402
import test_tethering as tethering  # noqa: E402
import test_webcam as webcam  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore")


def good_report() -> dict[str, Any]:
    """The report of a session as the camera gave it in run 064: 29.97 frames a second, no gap, ended as asked."""
    frames = [(n, n * 1001 / 30000 - 0.02, n * 1001 / 30000) for n in range(900)]
    return {
        "product": 0x012F, "width": 1920, "height": 1080, "frames": frames, "missed": 0, "restarts": [], "skipped": 9,
        "free_before": 5, "free_after": 5, "switch_after": 0, "clients": {"viewer": 900}, "cuts": {"listed": 899}, "ended": "stopped",
        "lines": [(0.0, "start: x"), (30.0, "end: y")], "photos": [],
    }  # fmt: skip


class World:
    """The made-up camera, and what the shipped commands do to it."""

    def __init__(self, tmp_path: Path, patch: pytest.MonkeyPatch, mine: dict[int, int] | None = None) -> None:
        """``mine``: the owner's own settings."""
        self.camera = camera = FakeCamera({"P1010001.JPG": b"old"})
        for page in camshot.PAGES:  # live view shows a picture
            camera.memory[page + camshot.MIDDLE[0]] = bytes(range(256)) * (camshot.MIDDLE[1] // 256)
        camera.usb, camera.gui, camera.quality = "mtp", 0x5100, ()
        camera.settings |= {i: [0, 0] for i in featurecases.START}
        camera.settings |= {i: [0, 0] for i in (25, 43, 45, 48, 82, 161, 405, *featurecases.MODE)}
        camera.settings |= {82: [4, 4]} | {i: [v, v] for i, v in (mine or {}).items()}
        self.kept: dict[str, Any] = {}
        self.report = good_report()
        self.commands: list[list[str]] = []
        self.journal = tmp_path / "camera-restore.json"
        patch.setattr(envs, "REPORTS", tmp_path)
        for module in (featurecases, webcam, api):
            patch.setattr(module, "REPORTS", tmp_path)
        patch.setattr(macptp, "JOURNAL", self.journal)
        patch.setattr(macptp, "open_mtp", lambda allow: camera.open("mtp"))
        patch.setattr(camlink, "connect", lambda allow, mode: camera.open(mode))
        patch.setattr(webcamlab, "empty_movies", lambda link: [])
        patch.setattr(CameraLab, "mode", lambda *_: None)  # the made-up camera has no mode screen
        patch.setattr(webcam.subprocess, "run", self.run)
        self.env = envs.CameraEnv("webcam-17", link=camera.link())
        self.env.words = SimpleNamespace(build_id=bytes(8))

    def run(self, args: list[str], **_: Any) -> Any:
        """``epm2mod camera webcam``: write the report."""
        self.commands.append(args)
        if "webcam" in args:
            self.camera.gui = 0x5100  # the session ends, and live view stays
        if "--report" in args:
            Path(args[args.index("--report") + 1]).write_text(json.dumps(self.report))
        return subprocess.CompletedProcess(args, 0, "", "start\nend")

    def case(self, test: Any) -> tuple[str, str, CameraCase]:
        """Run a camera case; its outcome, the reason with the measures that differ, and the run."""
        c = CameraCase(Body(self.env, self.kept), CameraLab(self.env.link, lambda s: time.sleep(min(s, 0.01))), test.shutter)
        outcome, reason = run_camera(test.check, c, test.shares)
        wrong = {m["field"]: m["measured"] for m in c.measures if m["measured"] != m["expected"]}
        return outcome, f"{reason} {wrong}", c


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, monkeypatch)


#: The cases that look at the one stream, in the order of the file.
STREAM = [t for t in vars(webcam).values() if getattr(t, "shares", "") == "stream"]


def verdicts(world: World, tests: list[Any]) -> dict[str, str]:
    """The outcome of each camera case of a session, by name."""
    found = {t.__name__: world.case(t)[:2] for t in tests}
    print(found)
    return {name: outcome for name, (outcome, _) in found.items()}


def test_the_stream(world: World) -> None:
    assert len(STREAM) == len([c for c in testcases.cases(envs.ROOT) if c.shares == "stream"])
    assert set(verdicts(world, STREAM).values()) == {"passed"}
    assert len(world.commands) == 1  # one session for all of them


@pytest.mark.parametrize(
    ("fault", "named"),
    [
        ({"frames": [f for f in good_report()["frames"] if f[0] % 50]}, "test_full_hd test_every_frame_whole"),  # each 50th is lost
        ({"product": 0x012E}, "test_full_hd"),
        ({"restarts": [[1.0, 3.0]]}, "test_no_gap"),
        ({"frames": [(n, n / 30 - 0.2, n / 30) for n in range(900)]}, "test_no_delay"),
        ({"free_after": 4}, "test_nothing_on_the_card"),
        ({"ended": "too hot"}, "test_ends_when_asked"),
        ({"decode_errors": 3}, "test_every_frame_whole"),
    ],
)
def test_a_fault_of_the_stream_fails_its_own_case(world: World, fault: dict[str, Any], named: str) -> None:
    world.report |= fault
    found = verdicts(world, STREAM)
    assert [name for name, outcome in found.items() if outcome != "passed"] == named.split()


@pytest.mark.parametrize(
    ("opens", "wrong"),
    [
        (True, []),
        (False, ["live view at the start", "the menu at its time"]),
    ],
)
def test_the_video_of_the_screen(world: World, monkeypatch: pytest.MonkeyPatch, opens: bool, wrong: list[str]) -> None:
    """The case passes when the menu is in the video, and fails when the camera does not draw it."""
    white = struct.pack("<I", 15 << 24 | 128 << 16 | 128 << 8 | 255)

    def press(lab: CameraLab, key: str) -> None:
        if opens:
            world.camera.memory |= {camshot.PLANES: b"\1" * camshot.P8, camshot.PALETTES: bytes(4) + white * 295}

    clear = {camshot.PLANES + 2 * camshot.P8 + 2 * camshot.P4: b"\x77" * camshot.P4}
    world.camera.memory |= clear | {page: bytes([40, 128]) * (camshot.PAGE_SIZE // 2) for page in camshot.PAGES}
    monkeypatch.setattr(CameraLab, "press", press)
    monkeypatch.setattr("epm2mod.camera.FREE_LINK", 0.02)  # about 7 frames a second, as on the test rig
    outcome, why, c = world.case(api.test_a_video_of_the_screen)
    assert [m["field"] for m in c.measures if m["measured"] != m["expected"]] == wrong, why
    assert outcome == ("passed" if opens else "failed"), why


def test_a_black_live_view_after_the_webcam(world: World) -> None:
    """One value in one of the two pages is a black screen (camera 2026-12-28)."""
    start, size = camshot.MIDDLE
    world.camera.memory[camshot.PAGES[1] + start] = bytes([11, 128]) * (size // 2)
    found = verdicts(world, STREAM)
    assert [name for name, outcome in found.items() if outcome != "passed"] == ["test_ends_when_asked"]


@pytest.mark.parametrize(
    ("before", "after", "outcome"),
    [
        (range(16, 60), None, "passed"),  # a dark room: the noise of the sensor
        ([11], range(16, 60), "failed"),  # black until live view opens again
        ([11], [11], "not run"),  # a lens cap
    ],
)
def test_live_view_behind_the_icons(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, before: Any, after: Any, outcome: str
) -> None:
    """A black live view fails, and a room with no light does not. The failed case leaves a screenshot, which is not in git."""

    def shows(values: Any) -> None:
        line = bytes(x for y in values for x in (y, 128))
        page = (line * (camshot.PAGE_SIZE // len(line) + 1))[: camshot.PAGE_SIZE]
        world.camera.memory = {k: v for k, v in world.camera.memory.items() if k not in (*camshot.PAGES, *started)}
        world.camera.memory |= dict.fromkeys(camshot.PAGES, page)

    started = [page + camshot.MIDDLE[0] for page in camshot.PAGES]
    white = (15 << 24 | 0x8080FF).to_bytes(4, "little")
    world.camera.memory |= {camshot.PLANES: bytes(camshot.PLANES_SIZE), camshot.PALETTES: white * 296}
    shows(before)
    live = camprim.live

    def opened(link: Any, parameter: int) -> int:
        if after:
            shows(after)
        return live(link, parameter)

    test = screen.test_picture_behind_the_icons
    with monkeypatch.context() as patch:
        patch.setattr(screen.camprim, "live", opened)
        got, why, c = world.case(test)
    assert got == outcome, why
    kept = [f.name for f in (tmp_path / "cases").glob("screen-*.png")] if (tmp_path / "cases").exists() else []
    assert kept == ([c.notes["the screen when it failed"]] if outcome == "failed" else [])


#: A real session, as ``epm2mod camera webcam --report`` wrote it.
SESSION = Path(__file__).parents[1] / "golden" / "webcam-session.json"


@pytest.mark.parametrize("lost", [0, 20], ids=["whole", "with a hole"])
def test_a_real_session(world: World, lost: int) -> None:
    """The frames that were lost before the first read are no fault; the same number in the stream is."""
    world.report = json.loads(SESSION.read_text())
    del world.report["frames"][500 : 500 + lost]
    failed = {name for name, outcome in verdicts(world, STREAM).items() if outcome != "passed"}
    assert ("test_full_hd" in failed) == bool(lost) and (lost or not failed)


def test_no_stream_at_all(world: World) -> None:
    """The first case fails with what the command said; the others say that there is nothing to judge."""
    world.report["frames"] = []
    found = verdicts(world, STREAM)
    assert found.pop("test_full_hd") == "failed" and set(found.values()) == {"not run"}


@pytest.mark.parametrize(("test", "setting"), [(webcam.test_movie_button_on_magnify, 48), (webcam.test_motion_jpeg, 45)])
def test_my_own_settings(world: World, test: Any, setting: int) -> None:
    world.camera.count, world.camera.unsaved = 100, 2  # the restart before the session loses two shots of the count
    outcome, why, _ = world.case(test)
    assert outcome == "passed", why
    assert world.camera.settings[setting] == [0, 0]  # put back after the case


@pytest.mark.parametrize("fault", ["a movie", "nothing"])
def test_the_button_after_the_webcam(world: World, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    """The camera restarts before the session; a press after it that records a movie, or does nothing, fails the case."""
    restarts, restart, act = [], world.camera.restart, world.camera.menu_key
    monkeypatch.setattr(world.camera, "restart", lambda: restarts.append(len(world.commands)) or restart())

    def press(code: int) -> None:
        if code != 4617:
            act(code)
        elif fault == "a movie":
            recording = world.camera.gui == 0x5301
            world.camera.gui = 0x5100 if recording else 0x5301
            if recording:
                world.camera.card["PC140022.MOV"] = b"m" * 900
                world.camera.free -= 900

    monkeypatch.setattr(world.camera, "menu_key", press)
    outcome, why, _ = world.case(webcam.test_movie_button_on_magnify)
    assert outcome == "failed" and restarts == [0], why
    assert ("GUI state 0x5301" if fault == "a movie" else "does nothing") in why
    assert sorted(world.camera.card) == ["P1010001.JPG"]  # the movie is off the card


@pytest.mark.parametrize("shot", ["none", "before the restart", "after it"])
def test_a_restart_in_the_stream(world: World, monkeypatch: pytest.MonkeyPatch, shot: str) -> None:
    """The restart loses 11 shots of the count that no power-off saved; a shot that the case did not ask for still fails it.
    It also brings the settings back from the flash, where the end of a session or a full reset left the owner's (camera,
    2026-12-27)."""
    rebooted: list[Any] = []
    camera = world.camera
    camera.count, camera.unsaved = 100, 11
    camera.settings |= {10: [5, 5], 22: [1, 1], 291: [0, 0], 672: [1, 1]}
    camera.flash = {info: values[0] for info, values in camera.settings.items()}
    # the first case of a session writes the start state itself, so a setting of it that changes shows only in a later one
    before: Any = SimpleNamespace(check=lambda c: c.measure("it ran", True, True), shutter=0, shares="")
    assert world.case(before)[0] == "passed"

    def session(open_recorder: Any, *_: Any, session: Any, **__: Any) -> None:
        """A session that connects again after the restart."""
        report, stop = _[2], _[3]
        session.recorder = open_recorder()
        report.frames = [(1, 0.9, 1.0)]
        camera.count += shot == "before the restart"
        while not rebooted and not stop.wait(0.01):
            pass
        session.recorder = open_recorder()
        report.reconnects.append([2.0, 12.0])
        report.frames.append((2, 12.9, 13.0))
        stop.wait(20)

    def reboot(link: Any) -> None:
        """The camera restarts in place of an answer (camera, 2026-12-26)."""
        rebooted.append(link)
        camera.count, camera.unsaved = camera.count - camera.unsaved, 0
        camera.settings |= {info: [value, value] for info, value in camera.flash.items()}
        raise UnavailableError("the camera's shell got no answer")

    monkeypatch.setattr(camprim, "file_reboot", reboot)
    monkeypatch.setattr(threading.Event, "wait", quick(threading.Event.wait))
    monkeypatch.setattr(camwebcam, "run", session)
    monkeypatch.setattr(camwebcam, "Decoder", lambda width: None)
    monkeypatch.setattr(cammovie, "open_recorder", lambda open_link, *a, **k: open_link())
    count = Body.shutter_count

    def counted(self: Body, link: Any) -> int:
        """The count; the camera takes a photo right after the first one that follows the restart."""
        now = count(self, link)
        camera.count += shot == "after it" and len(rebooted) == 1 and not rebooted.append(link)
        return now

    monkeypatch.setattr(Body, "shutter_count", counted)
    outcome, why, c = world.case(webcam.test_back_after_the_camera_left)
    assert not [x for x in c.notes["the last lines"] if "webcam steps" in x], c.notes
    assert rebooted and outcome == ("passed" if shot == "none" else "failed"), why
    assert ("'shutter count': 1" in why) == (shot != "none"), why


def quick(wait: Any) -> Any:
    """``Event.wait`` that waits at most 0.05 s."""
    return lambda self, timeout=None: wait(self, None if timeout is None else min(timeout, 0.05))


class Tether:
    """Tethered shooting that writes each photo of the made-up camera. ``camera`` and ``link`` are the class's, set by
    ``tethers``."""

    camera: FakeCamera

    def __init__(self, open_link: Callable[[], Any], folder: Path, say: Any, stream: Any = None) -> None:
        self.open_link, self.stream, self.status, self.error = open_link, stream, camtether.WAITING, None
        self.report, self.ended, self.first = camtether.Report(0.0), threading.Event(), self.camera.number

    def shoot(self) -> None:
        self.stream.photo()
        self.report.shots.append({"latency_s": 2.0})

    def run(self, count: int) -> None:
        link = self.open_link()
        self.status = camtether.CONNECTED
        while len(self.report.completed) < count and not self.ended.wait(0.01):
            new = self.camera.number - self.first
            if new > len(self.report.completed) and not camprim.media_writing(link):
                name = f"P101{self.camera.number:04d}"
                self.report.files += [{"name": f"{name}.{x}", "size": 1, "written": 1} for x in ("JPG", "ORF")]
                self.report.completed.append(name)

    def stop(self) -> None:
        self.ended.set()


@pytest.fixture
def tethers(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Tether, "camera", world.camera, raising=False)
    monkeypatch.setattr(camtether, "Tether", Tether)


def test_card_files(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(card.camcard, "can_write", lambda peek: True)
    assert set(verdicts(world, [card.test_write, card.test_remove]).values()) == {"passed"}


def test_a_script_on_the_card_is_not_touched(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(card.camcard, "can_write", lambda peek: True)
    world.camera.card[card.FILE] = b"the user's"
    outcome, why, _ = world.case(card.test_write)
    assert outcome == "not run" and card.FILE in why
    assert world.camera.card[card.FILE] == b"the user's"


class Backlight:
    """The screen of the made-up camera: a press lights it for ``LIT`` s, and each change is a Debug Log record."""

    LIT = 0.3

    def __init__(self, world: World, patch: pytest.MonkeyPatch) -> None:
        self.until, self.live, self.began = 0.0, 0, time.monotonic()
        self.pending: list[tuple[float, int, int]] = []
        self.log: list[dict[str, Any]] = []
        self.dead = False
        press = camprim.ui_key

        def key(link: Any, k: camprim.Key, level: Any) -> str:
            if k == camprim.Key.SHUTTER_HALF and level == 0 and not self.dead:
                self.light(11 if self.live == 2 else 2)
            return press(link, k, level)

        patch.setattr(camprim, "ui_key", key)
        patch.setattr(webcamlab.camscreen, "read_light", lambda link: (int(not self.lit()), int(self.lit())))
        idle = SimpleNamespace(poll=lambda: [], lost=0)  # the case's own reader, which has a dictionary
        patch.setattr(camrun, "Rings", lambda link, words: idle if words else self)
        patch.setattr(webcamlab.ScreenWatch, "EVERY", 0.02)
        patch.setattr(webcamlab.ScreenWatch, "LOG_EVERY", 0.05)
        patch.setattr(webcamlab, "SCREEN_START", 0.1)
        self.seen, self.lost, self.taken = [0, 0], 0, 0
        self.record(1)

    def record(self, action: int) -> None:
        """A usb_screen record now. Its time runs 25 times as fast, so ``LIT`` reads as 7.5 s."""
        at = round((time.monotonic() - self.began) * 25e6)
        what = {"action": action, "live_on": int(self.live > 0)}
        self.log.append({"event": "usb_screen", "time_us": at, "args": {"what": what}})

    def lit(self) -> bool:
        """Whether it is lit; the first look after its time writes the record of the off."""
        now = time.monotonic()
        if self.until and now >= self.until:
            self.until = 0.0
            self.record(3 if self.live == 2 else 1)
        return bool(self.until)

    def light(self, action: int) -> None:
        self.record(action)
        self.until = time.monotonic() + self.LIT

    def poll(self) -> list[dict[str, Any]]:
        """The records since the last poll (camrun.Rings)."""
        new, self.taken = self.log[self.taken :], len(self.log)
        return new


@pytest.fixture
def backlight(world: World, monkeypatch: pytest.MonkeyPatch) -> Iterator[Backlight]:
    for module in (screen, webcamlab):
        monkeypatch.setattr(module, "event_words", lambda build: None)
    yield Backlight(world, monkeypatch)
    assert not [t for t in threading.enumerate() if "ScreenWatch" in repr(t)]


NO_SESSION = [screen.test_dark_after_my_time, screen.test_a_press_lights_it, screen.test_the_backlight_follows]


def test_the_screen_with_no_session(world: World, backlight: Backlight) -> None:
    assert set(verdicts(world, NO_SESSION).values()) == {"passed"}


def test_a_screen_that_a_press_does_not_light_fails(world: World, backlight: Backlight) -> None:
    backlight.dead = True
    found = verdicts(world, NO_SESSION)
    assert found["test_a_press_lights_it"] == "failed"


def test_the_screen_while_tethering(world: World, backlight: Backlight, tethers: None) -> None:
    """Tethering's session feeds four cases; the photos leave the card."""

    def run(self: Tether, count: int, real: Any = Tether.run) -> None:
        backlight.live = 1
        backlight.log.append({"event": "usb_live_start", "time_us": 0, "args": {"what": {"parameter": 1}}})
        backlight.light(9)
        real(self, count)
        backlight.live = 0

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Tether, "run", run)
        tests = [
            tethering.test_photos_land, screen.test_tethering_starts_lit, screen.test_a_press_while_tethering,
            screen.test_the_backlight_follows_while_tethering,
        ]  # fmt: skip
        found = verdicts(world, tests)
    assert set(found.values()) == {"passed"}, found
    assert sorted(world.camera.card) == ["P1010001.JPG"]


def test_a_photo_in_a_webcam_session(
    world: World, backlight: Backlight, tethers: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def session(open_recorder: Any, *_: Any, session: Any, **__: Any) -> None:
        """A session that streams until it is stopped and takes the photo it is asked for."""
        report, stop = _[2], _[3]
        session.recorder = SimpleNamespace(link=open_recorder())
        backlight.live = 2
        backlight.until = 0.0
        backlight.record(3)
        while not stop.wait(0.01):
            if session.asked.is_set():
                backlight.dead = True  # the computer's photo lights nothing (the camera, 2026-12-26)
                camrecipes.take_photo(camrecipes.Cam(session.recorder.link, say=lambda _: None))
                backlight.dead = False
                report.photos.append((1.0, 6.2, True))
                session.asked.clear()
        backlight.record(4)
        backlight.live = 0

    monkeypatch.setattr(camwebcam, "run", session)
    monkeypatch.setattr(camwebcam, "Decoder", lambda width: None)
    monkeypatch.setattr(cammovie, "open_recorder", lambda open_link, *a, **k: open_link())
    first, why, _ = world.case(webcam.test_photo_lands)
    # the made-up photo may turn the shutter counter or not; the files and the session decide
    assert first == "passed" or set(why.split("'")[1:2]) == {"shutter count"}, why
    _, _, back = world.case(webcam.test_picture_back_after_a_photo)
    assert back.notes["known issue W13, the picture back within 5 s: seconds"] == [5.2]
    tests = [
        webcam.test_picture_back_after_a_photo, screen.test_dark_in_a_webcam_session,
        screen.test_the_backlight_is_off_in_a_webcam_session, screen.test_no_timer_in_a_webcam_session,
    ]  # fmt: skip
    found = verdicts(world, tests)
    assert set(found.values()) == {"passed"}, found
    assert sorted(world.camera.card) == ["P1010001.JPG"]


def test_a_low_battery_is_no_failure(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    power = camrecipes.read_power(world.env.cam)
    monkeypatch.setattr(camrecipes, "read_power", lambda cam: dataclasses.replace(power, level=50))
    outcome, why, _ = world.case(webcam.test_full_hd)
    assert outcome == "not run" and "battery level: 50 %" in why and not world.commands


def test_a_warm_camera_is_not_a_low_battery(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """2026-12-25: a floor on the temperature reading stopped a session at 117 with the battery level at 100."""
    power = camrecipes.read_power(world.env.cam)
    monkeypatch.setattr(camrecipes, "read_power", lambda cam: dataclasses.replace(power, level=75, ch13=90))
    outcome, why, c = world.case(webcam.test_full_hd)
    assert outcome == "passed", why
    assert c.notes["temperature"]["start"]["body"] == 4 * 90


def test_the_run_writes_a_record_that_counts(world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """From the fixture of a camera case to its state: a pass counts, a failure is kept, and what did not run leaves none."""
    import conftest

    add, case = testcases.add, next(c for c in testcases.cases(envs.ROOT) if c.id == "webcam.full_hd")
    hold = testcases.hold
    monkeypatch.setattr(testcases, "add", lambda _, attempt, why: add(tmp_path, attempt))  # the session's end: test_put_back_faults.py
    monkeypatch.setattr(featurecases, "CameraCase", lambda body, lab, n: CameraCase(body, fast(lab), n))
    reads, cases = [], testcases.cases
    monkeypatch.setattr(testcases, "cases", lambda root: reads.append(root) or cases(root))
    options = SimpleNamespace(getoption=lambda name: {"--sha256": "ab" * 32}.get(name, ""), stash={})
    run = conftest.camera_case._get_wrapped_function()(options, {"camera": world.env}, lambda *_: None)

    def state() -> tuple[str, str]:
        doc, code = testcases.load(tmp_path, case.id), codedeps.Code(envs.ROOT)
        assert testcases.record_problems(doc) == []
        image = testcases.specs(envs.ROOT, "webcam-17")
        return testcases.state(case, doc, image, testcases.depends(code, case), testcases.owners(envs.ROOT), lambda a: a["image"] == "ab" * 32)

    check = webcam.test_full_hd.check
    monkeypatch.setattr(camrecipes, "read_power", low := lambda cam: dataclasses.replace(power(cam), level=1))
    with pytest.raises(pytest.skip.Exception, match="battery level"):
        run(case.id, check, 0, case.shares)
    options.stash.clear()  # another session
    assert low and state()[0] == "due"
    monkeypatch.setattr(camrecipes, "read_power", power)
    run(case.id, check, 0, case.shares)
    options.stash.clear()  # another session
    assert state()[0] == "passed"
    hold(tmp_path, case.id, "its session did not end")
    assert state() == ("due", "its last pass does not count: its session did not end")
    hold(tmp_path, case.id, "")
    assert state()[0] == "passed" and "open" not in testcases.load(tmp_path, case.id)
    world.report["frames"] = [f for f in good_report()["frames"] if f[0] % 50]
    with pytest.raises(AssertionError, match="the stream"):
        run(case.id, check, 0, case.shares)
    options.stash.clear()  # another session
    options.stash.clear()
    assert state()[0] == "failed"
    (attempt, bad) = testcases.load(tmp_path, case.id)["attempts"]
    assert attempt["image"] == "ab" * 32 and bad["measures"][-1]["field"] == "card" and bad["measures"][-1]["other"]
    world.report = good_report()
    run(case.id, check, 0, case.shares)
    options.stash.clear()  # another session
    assert state()[0] == "flaky"  # nothing changed between the failure and this pass
    reads.clear()
    for _ in range(2):
        run(case.id, check, 0, case.shares)
    assert reads == [envs.ROOT], "one session reads the cases once"


power = camrecipes.read_power


def fast(lab: CameraLab) -> CameraLab:
    """The same camera with short waits."""
    lab.wait = lambda s: time.sleep(min(s, 0.01))
    return lab


@pytest.mark.parametrize(
    ("time", "outcome"),
    [
        ("2026:12:26 10:00:05", "passed"),  # the RAW that the case took
        ("2026:12:20 09:00:00", "failed"),  # another RAW on the card, with the same films
    ],
)
@pytest.mark.parametrize("test", [raw_edit.test_bracket_names, raw_edit.test_custom1_name])
def test_the_raw_that_the_camera_develops(world: World, monkeypatch: pytest.MonkeyPatch, test: Any, time: str, outcome: str) -> None:
    """The films are right in both, and only the time says of which RAW the JPEGs are."""
    camera, step = world.camera, world.camera.step
    camera.settings |= {i: [0, 0] for i in (6, 111, 363, 509, 511, 527, *raw_edit.ART_ENTRIES)}
    names = [featurecases.NO_FILM, "One"]
    monkeypatch.setattr(CameraCase, "film", lambda self, mode: {raw_edit.PIN_HOLE: names[1], 100: names[1]}[mode])

    def step_with_time() -> None:
        """A RAW on the card has the time of its shot, as the camera writes it."""
        step()
        for name, data in camera.card.items():
            if name.endswith(".ORF") and b"2026:" not in data:
                camera.card[name] = b"2026:12:26 10:00:05\0" + data[20:]

    def develop(_: Any, row: str) -> int:
        """The JPEGs of one row."""
        count = 2 if row == "ART BKT" else 1
        for n in range(count):
            camera.number += 1
            film = names[n if test is raw_edit.test_bracket_names else 1]
            data = f"{time}\0{film}\0".encode().ljust(3000)
            camera.card[f"P101{camera.number:04d}.JPG"] = data
            camera.free -= len(data)
        return count

    def exif(path: Path) -> dict[str, Any]:
        """The two values of the made-up JPEG that this case reads."""
        when, film, _ = path.read_bytes().split(b"\0")
        return {"taken": when.decode(), "film": film.decode()}

    monkeypatch.setattr(camera, "step", step_with_time)
    monkeypatch.setattr(camdevelop, "develop", develop)
    monkeypatch.setattr(featurecases, "exif", exif)
    monkeypatch.setattr(camera_module.camphoto, "read", lambda data: SimpleNamespace(taken=data.split(b"\0")[0].decode()))
    found, why, case = world.case(test)
    assert found == outcome, why
    film, *others = [m for m in case.measures if m["measured"] != m["expected"]] or [None]
    assert not others and (film is None or "the time of my RAW" in film["field"]), why
    assert sorted(camera.card) == ["P1010001.JPG"]


#: A lens as the camera's memory has it, up to where its serial number starts.
LENS = {camera_module.LENS_READY + 0x40000000: b"\1\0", camera_module.LENS_ID + 0x40000000: bytes([0, 1, 0x22, 0, 0, 0]) + b"M.17mm F1.8".ljust(32, b"\0"),
        camera_module.LENS_FOCAL + 0x40000000: b"\x11\0\x11\0"}  # fmt: skip


@pytest.mark.parametrize("wrong", [{}, {"part": 8}, {"lens": "Another"}, {"iso": 200}], ids=str)
def test_the_photo_of_the_camera_api(world: World, monkeypatch: pytest.MonkeyPatch, wrong: dict[str, Any]) -> None:
    """The case passes with a photo as the made-up camera set it, and fails with another exposure or lens."""
    camera = world.camera
    camera.memory |= LENS
    camera.settings |= {i: [0, 0] for i in (2, 4, 6)}
    step = camera.step

    def saved() -> None:
        """The save, with a real JPEG."""
        before = set(camera.card)
        step()
        for name in set(camera.card) - before:
            exif = Image.Exif()
            exif[0x010E] = "OLYMPUS DIGITAL CAMERA"
            exif.get_ifd(0x8769).update({
                api.EXPOSURE_TIME: IFDRational(1, wrong.get("part", 60)), api.F_NUMBER: IFDRational(28, 10), api.ISO_SPEED: wrong.get("iso", camera.settings[6][0] and 800),
                api.TAKEN: camera.clock.replace("/", ":"), api.COMPENSATION: IFDRational(7, 10), api.LENS_NAME: wrong.get("lens", "M.17mm F1.8"),
            })  # fmt: skip
            out = io.BytesIO()
            Image.new("L", (64, 48)).save(out, "JPEG", exif=exif)
            camera.free += len(camera.card[name]) - len(out.getvalue())
            camera.card[name] = out.getvalue()

    monkeypatch.setattr(camera, "step", saved)
    outcome, why, _ = world.case(api.test_a_photo)
    assert outcome == ("failed" if wrong else "passed"), why
    assert set(camera.card) == {"P1010001.JPG"} and camera.clock.startswith("2026/12/25 12")


@pytest.mark.parametrize("forgets", [False, True])
def test_the_restart_of_the_camera_api(world: World, monkeypatch: pytest.MonkeyPatch, forgets: bool) -> None:
    """The case passes when the camera restarts and the program's changes are put back, and fails when one is not."""
    camera, dial = world.camera, [1]
    camera.settings[2] = [0, 0]
    camera.flash = {i: v[0] for i, v in camera.settings.items()}
    monkeypatch.setattr(camlink, "connect", lambda allow, mode, restart=True: camera.open(mode))
    monkeypatch.setattr(camlink, "connect_any", lambda allow: ("mtp", camera.open("mtp")))
    monkeypatch.setattr(camconnect, "USB_POLL", 0)
    monkeypatch.setattr(camconnect, "usb_mode", lambda *_: camera.usb)
    camera.memory[cammovie.LABEL] = "2027.02.15".encode("utf-16-le")
    monkeypatch.setattr(camprim, "nolimit", lambda _: camlink.OK)
    monkeypatch.setattr(camera_module.Camera, "mode", lambda self, name: dial.__setitem__(0, camera_module.DIALS[name]))
    monkeypatch.setattr(camera_module.Camera, "dial", lambda self: dial[0])
    records = iter([[{"event": "gui_state", "time_us": 9e6, "cpu": 0, "seq": 1, "args": {}}], [{"event": "boot", "time_us": 2e6, "cpu": 0, "seq": 2, "args": {}}]])
    monkeypatch.setattr(camera_module.Camera, "log", lambda *_, **__: (next(records), (0, 0), 0))
    restore = camera_module.Camera.restore

    def put_back(self: Any, *args: Any) -> Any:
        dial[0] = 1
        done = restore(self, *args)
        if forgets:
            camera.settings[2] = [170, 170]
        return done

    monkeypatch.setattr(camera_module.Camera, "restore", put_back)
    outcome, why, _ = world.case(api.test_a_restart)
    assert outcome == ("failed" if forgets else "passed"), why


def test_the_backlight_of_the_camera_api(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(CameraLab, "press", lambda *_: None)  # the made-up camera has no menu data
    light = iter([1, 1, 0, 0, *[1] * 999])
    monkeypatch.setattr(camscreen, "read_light", lambda _: (0, next(light)))
    outcome, why, _ = world.case(api.test_the_backlight)
    assert outcome == "passed", why
    monkeypatch.setattr(camscreen, "read_light", lambda _: (0, 1))
    assert world.case(api.test_the_backlight)[0] == "failed"
