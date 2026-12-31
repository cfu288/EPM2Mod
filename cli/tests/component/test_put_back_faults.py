"""A camera session that goes wrong, on the made-up camera: Ctrl-C at every step of a case, a copy that fails, a lost link,
another camera, a killed session, a setting that does not go back. The camera must be as its owner left it, or the session
must say what is left and fail."""

from __future__ import annotations

import copy
import json
import re
import signal
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import conftest
import envs
import featurecases
from component.test_usb_cases import World, card, fast, good_report, webcam
from cameralab import CameraLab
from fakecam import FakeCamera, FakeLink
from featurecases import CameraCase, NotRun, case

import test_raw_colors as raw_colors

from epm2mod import camcard, camempty, camflash, camlink, cammovie, camprim, camrecipes, camrestore, hashing, macptp, testcases
from epm2mod.camera import Camera
from epm2mod.errors import UnavailableError
from epm2mod.paths import RepoPaths

pytestmark = pytest.mark.filterwarnings("ignore")
#: A setting that the cases change and its owner's value: exposure compensation.
MINE = {2: 85}


def mine(camera: FakeCamera) -> tuple[Any, ...]:
    """What the owner of a camera has on it: the settings, the shooting mode, the card and the menu's place."""
    return copy.deepcopy((camera.settings, camera.dial, camera.card, camera.tab, camera.row))


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """A clock that a wait moves, and no card write check: the made-up camera has no firmware."""
    waited, sleep, real = [0.0], time.sleep, time.monotonic
    ours = {sleep: lambda s: waited.__setitem__(0, waited[0] + s), real: lambda: real() + waited[0]}
    monkeypatch.setattr(time, "sleep", ours[sleep])
    monkeypatch.setattr(time, "monotonic", ours[real])
    for made_with in (camrecipes.Cam.__init__, CameraLab.__init__):
        defaults = tuple(ours.get(d, d) if callable(d) else d for d in made_with.__defaults__ or ())
        monkeypatch.setattr(made_with, "__defaults__", defaults)
    monkeypatch.setattr(card.camcard, "can_write", lambda peek: True)
    monkeypatch.setattr(featurecases, "exif", lambda path: {})
    monkeypatch.setattr(envs, "RECONNECT", 0.2, raising=False)


#: The image quality (10) and RAW with the JPEG (22), by the files that a shot has.
RAW_AND_JPEG, RAW, JPEG_ONLY = {10: 1, 22: 1}, {10: 4, 22: 0}, {10: 1, 22: 0}


def made(folder: Path, patch: pytest.MonkeyPatch) -> World:
    """A camera with the owner's settings, and an open session."""
    folder.mkdir(exist_ok=True)
    return World(folder, patch, MINE)


def a_photo(c: CameraCase) -> None:
    """A case that changes a setting and takes a photo, which the camera saves as two files."""
    c.put({2: 170} | RAW_AND_JPEG)
    c.measure("shots", len(c.take(1)), 1)


def a_raw_to_use(c: CameraCase) -> None:
    """A case whose photo stays on the card until its end."""
    c.put({2: 170} | RAW_AND_JPEG)
    c.measure("shots", len(c.take(1, keep=True)), 1)


@pytest.mark.parametrize("quality", [RAW_AND_JPEG, RAW, JPEG_ONLY], ids=["both", "raw", "jpeg"])
@pytest.mark.parametrize("keep", [False, True])
def test_a_shot_in_each_image_quality(world: World, quality: dict[int, int], keep: bool) -> None:
    """A Myset can have another image quality than the case began with. One press gives one or two files, and all of them
    leave the card."""

    def check(c: CameraCase) -> None:
        c.put(quality)
        c.measure("shots", len(c.take(1, keep=keep)), 1)

    before = mine(world.camera)
    outcome, why, _ = world.case(case_of(check))
    assert outcome == "passed", why
    assert len(world.env.moved) == (2 if quality[22] else 1)
    assert world.env.close() == [] and mine(world.camera) == before


@case("camera restore", "A test takes its own photo off my card when an older photo in another folder has the same name.", covers=["put_back/same-name"])
@pytest.mark.parametrize("keep", [False, True])
@pytest.mark.parametrize("new_folder", [False, True], ids=["folder there", "folder made by the photo"])
def test_the_file_numbers_start_again(world: World, keep: bool, new_folder: bool) -> None:
    """Camera 2026-12-30: folder 109 began at 0001 while folder 108 had an older photo 0001."""
    old, new = "108OLYMP/PC300001.ORF", "109OLYMP/PC300001.ORF"
    folders = {"108OLYMP", "109OLYMP"}
    world.camera.folders |= folders
    world.camera.card |= {"108OLYMP": b"", old: b"mine"} | ({} if new_folder else {"109OLYMP": b""})
    world.env.close()
    world.env = envs.CameraEnv("webcam-17", link=world.camera.link())
    world.env.words = SimpleNamespace(build_id=bytes(8))

    def check(c: CameraCase) -> None:
        def act() -> None:
            world.camera.card |= {"109OLYMP": b"", new: b"a new photo"}
            world.camera.free -= len(b"a new photo")

        shots = c.env.collect(c, 1, act, keep=keep, kinds=("ORF",))
        c.measure("shots", [shot["name"] for shot in shots], ["PC300001.ORF"])

    outcome, why, _ = world.case(case_of(check, shutter=0))
    assert outcome == "passed", why
    assert world.env.moved == [new] and world.env.close() == []
    assert world.camera.card[old] == b"mine" and new not in world.camera.card


@case("camera restore", "A test that brings its own RAW takes it and its JPEGs off my card, also when it fails.", covers=["put_back/same-name"])
def test_a_raw_that_a_case_brings(world: World) -> None:
    """Camera 2026-12-31: the camera refused to delete a JPEG while the menu showed, the RAW LUTC9999.ORF was no file of the
    case, and the next six cases did not run because it stayed. After number 9999 the camera saves in a new folder."""
    old, new = "109OLYMP/PC300001.JPG", "110OLYMP/PC300001.JPG"
    world.camera.folders |= {"109OLYMP", "110OLYMP"}
    world.camera.card |= {"109OLYMP": b"", old: b"mine", "110OLYMP": b""}
    world.env.close()
    world.env = envs.CameraEnv("webcam-17", link=world.camera.link())
    world.env.words = SimpleNamespace(build_id=bytes(8))
    before = mine(world.camera)

    def develops(c: CameraCase) -> None:
        raw_colors.bring_raw(c)
        assert f"109OLYMP/{raw_colors.CARD_RAW}" in world.camera.card

        def press() -> None:
            """RAW Data Edit saved a JPEG, and its menu shows."""
            world.camera.card[new] = b"a new photo"
            world.camera.free -= len(b"a new photo")
            world.camera.gui, world.camera.under_menu = 0x5701, 0x5100

        c.measure("JPEGs", [p["name"] for p in raw_colors.take_jpegs(c, 1, press)], ["PC300001.JPG"])

    def fails(c: CameraCase) -> None:
        develops(c)
        raise ValueError("after the development")

    for check, expected in ((develops, "passed"), (fails, "failed"), (develops, "passed")):
        outcome, why, c = world.case(case_of(check, shutter=0))
        assert outcome == expected, why
        assert featurecases.not_put_back(c.measures) == []
        assert mine(world.camera)[2] == before[2]
    assert world.env.close() == []


def case_of(check: Callable[[CameraCase], None], shutter: int = 1) -> Any:
    return SimpleNamespace(check=check, shutter=shutter, shares="")


def stop_at(patch: pytest.MonkeyPatch, step: int) -> list[int]:
    """Ctrl-C after the cable's call number ``step`` from now, once; the calls so far."""
    calls = [0]
    for name in ("shell", "peek", "live", "read", "request"):

        def call(self: FakeLink, *args: Any, _real: Any = getattr(FakeLink, name), **kwargs: Any) -> Any:
            answer = _real(self, *args, **kwargs)
            calls[0] += 1
            if calls[0] == step:
                raise KeyboardInterrupt
            return answer

        patch.setattr(FakeLink, name, call)
    return calls


@case("camera restore", "When I stop a test session at any step, my camera is as I left it.", covers=["put_back/ctrl-c"])
@pytest.mark.parametrize("test", [case_of(a_photo), case_of(a_raw_to_use), card.test_write], ids=["photo", "raw", "card file"])
def test_ctrl_c_at_every_step(tmp_path: Path, test: Any) -> None:
    """After each call over the cable, Ctrl-C ends the session with the camera as it was."""
    step, wrong = 1, []
    while True:
        with pytest.MonkeyPatch.context() as patch:
            world = made(tmp_path / str(step), patch)
            before = mine(world.camera)
            calls = stop_at(patch, step)
            try:
                outcome, why, _ = world.case(test)
                stopped = False
            except KeyboardInterrupt:
                stopped = True
            calls[0] = step  # no other one
            left = world.env.close()
            after = mine(world.camera)
            if after != before or left or world.env.strays or list(world.env.state_file.parent.glob("camera-state-*")):
                settings = {i: v for i, v in after[0].items() if v != before[0][i]}
                wrong.append((step, settings, after[1], sorted(after[2]), after[3:], left))
        if not stopped:
            assert outcome == "passed", why
            break
        step += 1
    assert step > 100 and not wrong, f"{len(wrong)} of {step} steps: {wrong[:3]}"


def test_a_key_whose_release_was_stopped_counts_as_down() -> None:
    """The end of the session releases it: a held key makes the mode screen's keys go wrong."""
    sent: list[str] = []

    def shell(line: str) -> str:
        sent.append(line)
        if len(sent) == 2:
            raise KeyboardInterrupt
        return ""

    link = envs.Recorded(SimpleNamespace(shell=shell))
    link.shell("ui key skey 8 0")
    with pytest.raises(KeyboardInterrupt):
        link.shell("ui key skey 8 1")
    assert link.down == ["skey 8"]
    link.shell("ui key skey 8 1")
    assert link.down == []


def test_a_copy_that_fails_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The case fails, and its photo still leaves the card at its end, after a good copy."""
    world, real, failed = made(tmp_path, monkeypatch), Camera.take_off, []

    def copy_(*args: Any) -> list[Path]:
        if not failed:
            failed.append(1)
            raise OSError("no space left on device")
        return real(*args)

    monkeypatch.setattr(Camera, "take_off", copy_)
    before = mine(world.camera)
    outcome, why, _ = world.case(case_of(a_photo))
    assert outcome == "failed" and "no space left" in why
    world.env.close()
    assert mine(world.camera) == before


class Session:
    """The fixtures of a ``--on camera`` session on the made-up camera, with the attempts in ``folder``."""

    def __init__(self, world: World, folder: Path, patch: pytest.MonkeyPatch) -> None:
        self.world, self.folder = world, folder
        add, hold = testcases.add, getattr(testcases, "hold", None)
        patch.setattr(testcases, "add", lambda _, *what: add(folder, *what))
        patch.setattr(testcases, "hold", lambda _, *what: hold and hold(folder, *what), raising=False)
        patch.setattr(featurecases, "CameraCase", lambda body, lab, n: CameraCase(body, fast(lab), n))
        patch.setattr(conftest, "CameraEnv", self.open)
        names = [getattr(conftest, n) for n in ("LEFT", "TOLD", "OPEN", "STRAYS") if hasattr(conftest, n)]
        stash: dict[Any, Any] = {name: [] for name in names}
        self.config = SimpleNamespace(getoption=lambda name: {"--sha256": "ab" * 32}.get(name, ""), stash=stash)
        self.fixture = conftest._envs._get_wrapped_function()(self.config)
        self.envs = next(self.fixture)
        self.envs["camera"] = world.env

    def open(self, build: str) -> envs.CameraEnv:
        env = envs.CameraEnv("webcam-17", link=self.world.camera.open("mtp"))
        env.words = self.world.env.words
        return env

    def run(self, case_id: str, test: Any) -> str:
        """Run a camera case; passed, failed or the reason why it did not run."""
        try:
            case = conftest.camera_case._get_wrapped_function()(self.config, self.envs, lambda *_: None)
            case(case_id, test.check, test.shutter, test.shares)
        except AssertionError:
            return "failed"
        except pytest.skip.Exception as error:
            return str(error)
        return "passed"

    def attempts(self, case_id: str) -> list[str]:
        return [a["outcome"] for a in testcases.load(self.folder, case_id)["attempts"]]

    def held(self, case_id: str) -> str:
        """Why the last attempt of a case does not count, or ""."""
        doc = testcases.load(self.folder, case_id)
        return str(doc.get("open", {}).get(doc["attempts"][-1]["sha256"], ""))

    def end(self) -> list[str]:
        """The session's end; what it says is left on the camera, its card included."""
        next(self.fixture, None)
        return self.config.stash[conftest.LEFT] + self.config.stash[conftest.STRAYS]


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return made(tmp_path, monkeypatch)


@pytest.fixture
def session(world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Session:
    return Session(world, tmp_path, monkeypatch)


BUTTON, JPEG, STREAM = "webcam.movie_button_on_magnify", "webcam.motion_jpeg", "webcam.full_hd"


def lost(world: World, on: Callable[[], None] = lambda: None) -> Any:
    """A case that writes a setting, and then the link is gone."""

    def check(c: CameraCase) -> None:
        c.put({2: 170})
        world.camera.unplug()
        on()
        c.measure("after it", c.lab.ask("get", id=2), 170)

    return case_of(check, 0)


@case("camera restore", "When the cable comes out in a test, my settings are back before the next test.", covers=["put_back/link-lost"])
def test_a_lost_link(session: Session, world: World) -> None:
    """The settings from before the session are back before the next case, and at the end."""
    before = mine(world.camera)
    assert session.run(BUTTON, lost(world)) == "failed"
    assert session.attempts(BUTTON) == ["failed"]
    seen: list[Any] = []
    look = case_of(lambda c: seen.append(c.env.env.start_state["settings"]["2"][:2]) or c.measure("x", 1, 1), 0)
    assert session.run(JPEG, look) == "passed"
    assert seen == [[85, 85]]
    assert session.end() == []
    assert mine(world.camera) == before


def test_a_lost_link_drops_what_the_cases_shared(session: Session, world: World) -> None:
    assert session.run(STREAM, webcam.test_full_hd) == "passed"
    assert session.run(BUTTON, lost(world)) == "failed"
    world.report["frames"] = [f for f in good_report()["frames"] if f[0] % 10]  # each tenth frame is lost
    assert session.run(STREAM, webcam.test_full_hd) == "failed"  # this camera's own stream
    assert len([c for c in world.commands if "webcam" in c]) == 2


@case("camera restore", "A test session writes nothing on another camera that I plug in.", covers=["put_back/other-camera"])
def test_another_camera_comes_back(session: Session, world: World) -> None:
    """Nothing is written on it, the session stops, and it says that the first one is not as it was."""

    def swap() -> None:
        world.camera.serial = "ABC000002"

    assert session.run(BUTTON, lost(world, swap)) == "failed"
    was = mine(world.camera)
    assert "another camera" in session.run(JPEG, case_of(a_photo))
    assert "stopped" in session.run(JPEG, case_of(a_photo))
    assert any("another camera" in x for x in session.end())
    assert mine(world.camera) == was
    assert list(world.env.state_file.parent.glob("camera-state-*"))


def test_a_camera_that_does_not_come_back(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(_: Any, mode: str) -> Any:
        raise UnavailableError("no camera")

    assert session.run(BUTTON, lost(world, lambda: monkeypatch.setattr(envs.CameraEnv, "opener", gone))) == "failed"
    assert "did not come back" in session.run(JPEG, case_of(a_photo))
    left = session.end()
    assert "did not come back" in left[0] and str(world.env.state_file) in left[-1]


@case("camera restore", "After a killed test session, the next one does not start before my camera is put back.", covers=["put_back/session-killed"])
@pytest.mark.parametrize("folder", ["REPORTS", "OLD_REPORTS"])
def test_after_a_killed_session(world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str) -> None:
    """The next session on that camera does not take what is left for its owner's settings; one on another camera starts."""
    world.camera.settings[2] = [170, 170]  # killed here
    file = world.env.state_file
    if folder == "OLD_REPORTS":
        monkeypatch.setattr(envs, folder, tmp_path / "e2e", raising=False)
        envs.OLD_REPORTS.mkdir()
        file = file.rename(envs.OLD_REPORTS / file.name)
    with pytest.raises(pytest.exit.Exception, match="setting 2.*camera restore") as stopped:
        envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    assert str(file) in str(stopped.value) and file.exists()
    serial, world.camera.serial = world.camera.serial, "ABC000002"
    envs.CameraEnv("webcam-17", link=world.camera.open("mtp")).close()
    world.camera.serial, world.camera.settings[2] = serial, [85, 85]  # put back by hand
    envs.CameraEnv("webcam-17", link=world.camera.open("mtp")).close()
    assert not file.exists()


def test_a_killed_session_that_left_files(world: World) -> None:
    """The session names the photos and the file of a test that are still on the card."""

    def killed(c: CameraCase) -> None:
        c.put(RAW_AND_JPEG)
        c.env.write_card_file(card.FILE, card.DATA)
        world.camera.shoot()
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        world.case(case_of(killed))
    while world.camera.writing_left:
        world.camera.step()
    world.camera.settings = {i: list(v) for i, v in world.camera.settings.items()}
    for i, row in world.env.start_state["settings"].items():
        world.camera.settings[int(i)] = [row[1], row[0]]
    with pytest.raises(pytest.exit.Exception, match=f"back: {card.FILE}\\..*New on the card.*: P1010101.JPG, P1010101.ORF"):
        envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    del world.camera.card[card.FILE]  # as the message says; the photos may be the owner's
    env = envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    assert "P1010101.JPG, P1010101.ORF" in env.told[0]
    assert "P1010101.JPG" in world.camera.card and not world.env.state_file.exists()


@case("camera restore", "A test session never removes a file of mine.", covers=["put_back/file-of-a-test"])
def test_my_own_file_stays(world: World) -> None:
    """A photo from before the case and a script of mine are never removed, whatever their names."""

    def check(c: CameraCase) -> None:
        with pytest.raises(FileExistsError):
            c.env.write_card_file(card.FILE, card.DATA)
        # as if it was swapped after the test wrote its own
        c.env.env.made["root"][card.FILE] = {"data": card.DATA.hex(), "whole": True}

    world.camera.card[card.FILE] = b"my script"
    before = mine(world.camera)
    outcome, why, _ = world.case(case_of(check, 0))
    assert outcome == "failed" and "other bytes" in why
    assert world.env.close() == [] and any(card.FILE in x for x in world.env.strays)
    assert mine(world.camera) == before


def test_a_photo_that_cannot_be_removed(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The case fails and names the file, the next case runs, and so does the end."""
    monkeypatch.setattr(camprim, "delete_object", lambda *_: 0x200F)
    assert session.run(BUTTON, case_of(a_photo)) == "failed"
    reason = testcases.load(session.folder, BUTTON)["attempts"][-1]["reason"]
    assert "P1010101.JPG: it is still on the card (answer 0x200F)" in reason  # not a photo to judge
    assert session.run(JPEG, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert any("P1010101.JPG" in x for x in session.end())
    assert conftest.STOPPED not in session.config.stash
    ended = SimpleNamespace(config=session.config, exitstatus=pytest.ExitCode.OK)
    conftest.pytest_sessionfinish(ended)
    assert ended.exitstatus == pytest.ExitCode.TESTS_FAILED


def not_run(c: CameraCase) -> None:
    """A case that writes a setting and then finds that the room is dark."""
    c.put({2: 170})
    raise NotRun("light: too dark")


def test_what_did_not_run_and_is_put_back_leaves_no_attempt(session: Session, world: World) -> None:
    assert "too dark" in session.run(BUTTON, case_of(not_run, 0))
    assert session.attempts(BUTTON) == []
    assert world.camera.settings[2] == [0, 0] or world.camera.settings[2] == [85, 85]


@case("camera restore", "When a test cannot put my camera back, it fails and says what is left.", covers=["put_back/fails"])
def test_a_failed_put_back_is_a_failure(session: Session, world: World) -> None:
    """Whatever the case said before: it is recorded, and an earlier pass no longer counts. The full reset fails too, so the
    session stops."""

    def stuck(c: CameraCase) -> None:
        c.put({2: 170})
        world.camera.stuck.add(2)
        raise NotRun("light: too dark")

    assert session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert session.run(BUTTON, case_of(stuck, 0)) == "failed"
    assert session.attempts(BUTTON) == ["passed", "failed"]
    assert "stopped" in session.run(JPEG, case_of(a_photo))
    assert any("setting 2" in x for x in session.end())


@case(
    "camera restore",
    "When a test leaves my camera changed, the session puts it back with a restart and goes on.",
    covers=["put_back/reset"],
)
def test_a_full_reset_puts_the_camera_back(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The case failed, one restart puts all back, and the next case starts from the owner's settings."""
    before, restart, restarts = mine(world.camera), FakeCamera.restart, []

    def and_works_again(self: FakeCamera) -> None:
        restarts.append(1)
        self.stuck.clear()
        restart(self)

    def stuck(c: CameraCase) -> None:
        c.put({2: 170})
        world.camera.stuck.add(2)

    monkeypatch.setattr(FakeCamera, "restart", and_works_again)
    assert session.run(BUTTON, case_of(stuck, 0)) == "failed" and session.attempts(BUTTON) == ["failed"]
    seen: list[Any] = []
    look = case_of(lambda c: seen.append(c.state["settings"]["2"][:2]) or c.measure("x", 1, 1), 0)
    assert session.run(JPEG, look) == "passed" and seen == [[85, 85]]
    assert restarts == [1]  # one, and only for the case that needed it
    assert session.end() == [] and mine(world.camera) == before and session.held(JPEG) == ""
    assert "a full reset put it back" in " ".join(session.config.stash[conftest.TOLD])


def restarts(world: World, patch: pytest.MonkeyPatch) -> list[int]:
    """The restarts of the made-up camera from now on."""
    seen, restart = [], FakeCamera.restart
    patch.setattr(FakeCamera, "restart", lambda self: (seen.append(self.gui), restart(self)))
    return seen


def test_a_screen_that_only_a_restart_leaves(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """LEFT on the print screen: the case that ends there gets the reset at once, and the next case runs (074)."""
    before, seen = mine(world.camera), restarts(world, monkeypatch)

    def cancel(c: CameraCase) -> None:
        c.lab.key("PLAY", 500)
        c.lab.key("LEFT", 500)
        c.measure("GUI state", world.camera.gui, 0x600B)

    began = time.monotonic()
    assert session.run(BUTTON, case_of(cancel, 0)) == "failed"
    assert seen == [0x600B] and world.camera.gui == 0x5100
    assert time.monotonic() - began < 60  # no wait of LIVE_WAIT on a screen that no key leaves
    assert "screen at the end" in " ".join(session.config.stash[conftest.TOLD])
    assert session.run(JPEG, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert seen == [0x600B] and session.end() == [] and mine(world.camera) == before


def test_two_cases_that_do_not_run_for_one_reason(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second one resets the camera, so the third one runs. A reason that stays does not reset it again."""
    before, seen = mine(world.camera), restarts(world, monkeypatch)
    runs = case_of(lambda c: c.measure("x", 1, 1), 0)
    assert session.run(BUTTON, runs) == "passed"
    world.camera.gui = 0x600B
    assert "0x600B" in session.run(BUTTON, runs) and seen == []
    assert "0x600B" in session.run(JPEG, runs) and seen == [0x600B]
    assert session.run(JPEG, runs) == "passed"
    never = case_of(lambda c: c.require("two photos", False, 0), 0)
    assert ["two photos" in session.run(BUTTON, never) for _ in range(4)] == [True] * 4
    assert len(seen) == 2
    assert session.end() == [] and mine(world.camera) == before


def test_the_end_of_a_session_on_the_usb_screen(session: Session, world: World) -> None:
    """The menu is opened only after live view has started: a MENU press before it left the menu open (081)."""
    before, sent = mine(world.camera), world.env.link.log
    assert session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    world.camera.gui, world.camera.start_reads = 0x6005, 6
    began = len(sent)
    assert session.end() == [] and mine(world.camera) == before
    at = [i for i, x in enumerate(sent) if i >= began and x[0] == "gui"]
    menu = next(i for i, x in enumerate(sent) if i >= began and x == ("shell", "ui key skey 137 0"))
    assert sent[[i for i in at if i < menu][-1]] == ("gui", 0x5100)


@pytest.mark.parametrize("stays", [True, False])
def test_ready_that_breaks_after_a_write(session: Session, world: World, monkeypatch: pytest.MonkeyPatch, stays: bool) -> None:
    """The start settings of a case are half written: they go back, and when they do not, the case failed."""
    before = mine(world.camera)

    def breaks(self: CameraCase, values: Any) -> None:
        self.put({2: 170})
        world.camera.stuck |= {2} if stays else set()
        raise RuntimeError("no answer")

    monkeypatch.setattr(CameraCase, "start", breaks)
    outcome = session.run(BUTTON, case_of(a_photo))
    assert session.attempts(BUTTON) == (["failed"] if stays else [])
    assert outcome == "failed" if stays else "no answer" in outcome
    world.camera.stuck.clear()
    assert session.end() == [] and mine(world.camera) == before


def test_the_image_of_a_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A result needs the sha256 of one of the build's two images, at the run and when it is counted."""
    pin = json.loads((envs.ROOT / "data" / "pinned-build.json").read_text())["build"]
    build = Path(pin).stem
    both = testcases.images(envs.ROOT, build)
    assert len(both) == 2
    for when in ("", testcases.RELEASE):
        assert conftest.image_problem(build, both[1], when) == ""
        assert "no image of" in conftest.image_problem(build, "ab" * 32, when)
    assert "--sha256 HEX" in conftest.image_problem(build, "", "") and "--build NAME" in conftest.image_problem("", both[0], "")
    ran = {"build": build, "specs": testcases.specs(envs.ROOT, build), "image": both[0]}
    assert testcases.ran_on_its_build(envs.ROOT, ran)
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "image": ""})
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "image": "ab" * 32})
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "build": "none"})


def test_a_build_with_no_emulator_run_on_record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The camera runs its cases when the start-up checks passed on that image of that build; a release still refuses."""
    monkeypatch.setattr(testcases, "images", lambda *_: ())
    monkeypatch.setattr(conftest, "ROOT", tmp_path)
    data, sha = RepoPaths(tmp_path), hashing.sha256_bytes(b"image")
    assert "no pass of the start-up checks" in conftest.image_problem("new-1", sha, "")
    camflash.keep_pass(data, camflash.Image("new-1-no-stabilizer", b"image", "2027.01.01"))
    assert conftest.image_problem("new-1", sha, "") == ""
    assert "no pass" in conftest.image_problem("new-2", sha, "")
    assert "no pass" in conftest.image_problem("new-1", "ab" * 32, "")
    assert "run the emulator cases first" in conftest.image_problem("new-1", sha, testcases.RELEASE)


def test_a_full_record_has_every_case_of_the_build_as_it_is_now(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """One case that is missing, or a spec that changed, and the report says that there is no full emulator run."""
    some = [SimpleNamespace(id=n, on=(testcases.EMULATOR,), when="", feature="mysets") for n in ("a", "b")]
    monkeypatch.setattr(testcases, "cases", lambda _: some)
    monkeypatch.setattr(testcases, "specs", lambda *_: {"s": "1"})
    monkeypatch.setattr(testcases, "absent_features", lambda *_: set())
    file = tmp_path / "docs" / "release-tests" / "new-1.json"
    file.parent.mkdir(parents=True)
    assert not testcases.full_record(tmp_path, "new-1")
    for specs, ran, full in (("1", "ab", True), ("1", "a", False), ("2", "ab", False)):
        file.write_text(json.dumps({"emulator_cases": {"specs": {"s": specs}, "cases": dict.fromkeys(ran, {})}}))
        assert testcases.full_record(tmp_path, "new-1") == full


# ---- whose a file is


def owner_shoots(world: World, name: str = "OWNER.JPG") -> None:
    world.camera.card[name] = b"the owner's"


def beside_a_photo(world: World) -> Any:
    """The owner takes a photo while the case waits for its own."""

    def press(c: CameraCase) -> None:
        camrecipes.take_photo(c.env.cam)
        owner_shoots(world)

    return case_of(lambda c: c.measure("shots", len(c.take(1, lambda: press(c))), 1))


def after_a_photo(world: World) -> Any:
    """The owner takes one when the case has its own already."""

    def check(c: CameraCase) -> None:
        a_photo(c)
        owner_shoots(world)

    return case_of(check)


def in_a_case_without_photos(world: World) -> Any:
    return case_of(lambda c: owner_shoots(world), 0)


def beside_a_raw(world: World) -> Any:
    """The case's RAW is on the card until its end."""

    def check(c: CameraCase) -> None:
        a_raw_to_use(c)
        owner_shoots(world)

    return case_of(check)


@case("camera restore", "A photo that I take while a test runs stays on my card.", covers=["put_back/not-sure"])
@pytest.mark.parametrize("how", [beside_a_photo, after_a_photo, in_a_case_without_photos, beside_a_raw])
def test_an_owners_photo_in_a_case(session: Session, world: World, how: Callable[[World], Any]) -> None:
    """The case fails and names it, the next case takes its photo beside it, and nothing removes it."""
    assert session.run(BUTTON, how(world)) == "failed"
    assert session.run(JPEG, case_of(a_photo)) == "passed"
    assert any("OWNER.JPG" in x for x in session.end())
    ended = SimpleNamespace(config=session.config, exitstatus=pytest.ExitCode.OK)
    conftest.pytest_sessionfinish(ended)
    assert ended.exitstatus == pytest.ExitCode.TESTS_FAILED
    assert session.held(JPEG) == ""
    assert world.camera.card["OWNER.JPG"] == b"the owner's" and world.camera.card["P1010001.JPG"] == b"old"


@pytest.mark.parametrize("owners", [True, False])
def test_the_movie_of_a_case(world: World, monkeypatch: pytest.MonkeyPatch, owners: bool) -> None:
    """The test takes its movie off the card, and none when there is another new one."""

    class Recorder:
        def __init__(self, *_: Any) -> None: ...

        def _wait_state(self, *_: Any) -> None: ...

        def _rearm(self) -> None: ...

        def _press_start(self, _: str) -> None: ...

        def _press(self, _: str) -> None:
            world.camera.card["PC140022.MOV"] = b"m" * 900
            world.camera.free -= 900
            if owners:
                owner_shoots(world, "PC140023.MOV")

    monkeypatch.setattr(cammovie, "MovieRecorder", Recorder)
    monkeypatch.setattr(cammovie, "movie_verdicts", lambda *_: [("M", True, "")])
    outcome, why, _ = world.case(webcam.test_normal_movie)
    left = world.env.close() + world.env.strays
    if owners:
        assert outcome == "failed" and {"PC140022.MOV", "PC140023.MOV"} <= world.camera.card.keys(), why
        assert any("PC140023.MOV" in x for x in left)
    else:
        assert outcome == "passed" and sorted(world.camera.card) == ["P1010001.JPG"] and not left, why


def test_a_movie_that_the_camera_still_closes(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Camera 2026-12-26: right after the stop the refresh answers "done" and the list lacks the movie (MOV_TASK in state 10)."""
    states = [10] * 5 + [11]
    real = FakeLink.peek

    def peek(link: Any, address: int, length: int) -> bytes:
        if address != cammovie.MOV_STATE or not states:
            return real(link, address, length)
        if len(states) == 1:
            world.camera.card["PC140022.MOV"] = b"m" * 900
            world.camera.free -= 900
        return states.pop(0).to_bytes(4, "little")

    def check(c: CameraCase) -> None:
        c.env.expect(1, ("MOV",))
        monkeypatch.setattr(FakeLink, "peek", peek)

    session.run(BUTTON, case_of(check))
    assert session.end() == [] and not states
    assert "PC140022.MOV" in world.env.moved and sorted(world.camera.card) == ["P1010001.JPG"]


@case("camera restore", "A file that my camera lists late is named at the end of a test, not missed.", covers=["put_back/not-sure"])
@pytest.mark.parametrize("listed", [True, False])
def test_a_file_that_comes_late(session: Session, world: World, monkeypatch: pytest.MonkeyPatch, listed: bool) -> None:
    """After the last case: the camera lists it with a later refresh, or never and only the free space tells."""
    assert session.run(JPEG, case_of(a_photo)) == "passed"
    real, asked = camrecipes.sync_objects, []

    def refresh(cam: Any) -> int:
        asked.append(1)
        if len(asked) == 2 and listed:
            world.camera.card["LATE.MOV"] = b"m" * 900
        return real(cam)

    monkeypatch.setattr(camrecipes, "sync_objects", refresh)
    world.camera.free -= 900
    left = session.end()
    assert len(left) == 1 and ("LATE.MOV" if listed else "900 bytes less are free") in left[0], left


def test_the_end_names_the_photos_that_it_takes(session: Session, world: World) -> None:
    """A case that was stopped left its photo: the session's report says that it is gone and where its copy is."""

    def stopped(c: CameraCase) -> None:
        a_raw_to_use(c)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        session.run(BUTTON, case_of(stopped))
    assert session.end() == []
    told = " ".join(session.config.stash[conftest.TOLD])
    assert "P1010101.JPG, P1010101.ORF" in told and str(envs.REPORTS / "cases") in told
    assert sorted(world.camera.card) == ["P1010001.JPG"]


def another_card(world: World, *names: str) -> dict[str, bytes]:
    """The owner puts another card into the same camera."""
    world.camera.card = {name: b"on the other card" for name in names}
    return dict(world.camera.card)


@case("camera restore", "When I change the card while a test runs, nothing is removed from the new one.", covers=["put_back/not-sure"])
@pytest.mark.parametrize("count", [2, 3])
def test_another_card(session: Session, world: World, count: int) -> None:
    """Also when it has just as many files as the case makes."""
    want: list[dict[str, bytes]] = []

    def check(c: CameraCase) -> None:
        c.env.expect(2)
        want.append(another_card(world, *[f"PA01000{n}.JPG" for n in range(count)]))
        world.camera.unplug()
        c.lab.ask("get", id=2)

    assert session.run(BUTTON, case_of(check)) == "failed"
    session.run(JPEG, case_of(a_photo))
    left = session.end()
    assert any("another card" in x or "nobody knows" in x for x in left) and world.camera.card == want[0]
    assert (count == 3) or any("another card" in x for x in left)


def test_a_script_on_another_card(world: World) -> None:
    """The same bytes as the test's, on a card that is not the one of the case."""

    def check(c: CameraCase) -> None:
        c.env.write_card_file(card.FILE, card.DATA)
        world.camera.card = {card.FILE: card.DATA, "PA010001.JPG": b"x"}

    outcome, why, _ = world.case(case_of(check, 0))
    assert outcome == "failed" and "files left on the card" in why
    assert card.FILE in world.camera.card


def test_a_script_with_other_letters_is_mine(world: World) -> None:
    """The card's names have no upper and lower case: an open would replace it."""
    world.camera.card[card.FILE.lower()] = b"my script"
    with pytest.MonkeyPatch.context() as patch:  # the made-up card has names of capitals only
        patch.setattr(Camera, "root_files", lambda *_, **__: [card.FILE.lower()])
        outcome, why, _ = world.case(case_of(lambda c: c.env.write_card_file(card.FILE, card.DATA), 0))
    assert outcome == "failed" and "FileExistsError" in why


@pytest.mark.parametrize("found", [b"", b"my script"])
def test_a_script_that_reads_back_other_bytes_stays(world: World, monkeypatch: pytest.MonkeyPatch, found: bytes) -> None:
    """The write ended, so an empty file or another one is not the test's."""
    write = camcard.write_file

    def then_swapped(link: Any, name: str, data: bytes) -> None:
        write(link, name, data)
        world.camera.card[name] = found

    monkeypatch.setattr(camcard, "write_file", then_swapped)
    outcome, why, _ = world.case(card.test_write)
    assert outcome == "failed" and "other bytes" in why
    assert world.env.close() == [] and any(card.FILE in x for x in world.env.strays)
    assert world.camera.card[card.FILE] == found


def test_ctrl_c_directly_before_the_close(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The file is closed before the signal stops the session, and it is off the card at the end."""
    request, sent = FakeLink.request, []

    def stopped(self: FakeLink, code: int, params: Any, send: bytes | None = None) -> Any:
        if list(params) == [camcard.CLOSE] and not sent:
            sent.append(1)
            signal.raise_signal(signal.SIGINT)
        return request(self, code, params, send)

    monkeypatch.setattr(FakeLink, "request", stopped)
    before = signal.signal(signal.SIGINT, signal.default_int_handler)  # a run started with & ignores Ctrl-C
    try:
        with pytest.raises(KeyboardInterrupt):
            world.case(card.test_write)
    finally:
        signal.signal(signal.SIGINT, before)
    link = world.camera.connected
    assert link is not None and link.writing is None
    assert world.env.close() == [] and sorted(world.camera.card) == ["P1010001.JPG"]


# ---- which camera it is


@case(
    "camera restore",
    "When I plug in another camera while a program has the first one, nothing changes on it.",
    covers=["put_back/other-camera"],
)
@pytest.mark.parametrize("serial", ["ABC000002", ""])
def test_another_camera_after_a_released_link(session: Session, world: World, serial: str) -> None:
    """No setting, no photo and no key; also when it does not say its serial number."""
    was: list[Any] = []

    def check(c: CameraCase) -> None:
        a_raw_to_use(c)
        with c.released():
            world.camera.serial = serial
            world.camera.card = {"PA010001.JPG": b"x", "PA010002.JPG": b"y"}
            world.camera.settings = {i: [7, 7] for i in world.camera.settings}
            was.append(mine(world.camera))

    assert session.run(BUTTON, case_of(check)) == "failed"
    link = world.camera.connected
    assert link is not None and not [x for x in link.log if x[0] in ("live", "shell", "delete", "cardwrite")]
    assert "not run" in session.run(JPEG, case_of(a_photo))
    assert session.end() and mine(world.camera) == was[0]


def test_a_camera_without_a_serial_starts_no_session(world: World) -> None:
    """Without it nobody could tell this camera from another one."""
    assert world.env.close() == []
    world.camera.serial, was = "", mine(world.camera)
    with pytest.raises(pytest.exit.Exception, match="serial number"):
        envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    assert mine(world.camera) == was and not list(envs.REPORTS.glob("camera-state-*"))


def test_each_session_has_its_own_file(world: World) -> None:
    """Two sessions in the same second, also of two cameras, do not share it; its name has the end of the serial number."""
    first = world.env.state_file
    world.camera.serial = "ABC000002"
    other = envs.CameraEnv("webcam-17", link=world.camera.open("mtp")).state_file
    assert first != other and first.exists() and other.exists()
    assert "-001-" in first.name and "-002-" in other.name


def test_a_killed_session_on_an_empty_card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No file before the case is not the same as no list: what is new is named."""
    world = made(tmp_path, monkeypatch)
    world.camera.card.clear()
    world.env.link.inner.handles.clear()
    world.env.begin()
    owner_shoots(world)
    env = envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    assert "OWNER.JPG" in " ".join(getattr(env, "told", []))


# ---- the start and the end of a session


def in_storage(world: World, monkeypatch: pytest.MonkeyPatch, usb_mode: int = 0) -> Callable[[], envs.CameraEnv]:
    """A camera that is on USB as Storage, and how a session opens it."""
    from epm2mod import eventlog, scriptlab

    camera = world.camera
    camera.usb, camera.settings[82] = "storage", [usb_mode, usb_mode]
    camera.flash |= {i: v[0] for i, v in camera.settings.items()}
    camera.tab, camera.row = 1, 4
    label = json.loads((envs.BUILDS / "webcam-17.json").read_text())["label"]
    camera.memory[cammovie.LABEL] = label.encode("utf-16-le")
    monkeypatch.setattr(camlink, "connect_any", lambda allow: (camera.usb, camera.open(camera.usb)))
    monkeypatch.setattr(scriptlab, "build_events", lambda *_: None)
    monkeypatch.setattr(eventlog, "load_dictionary", lambda _: SimpleNamespace(build_id=bytes(8)))
    monkeypatch.setattr(envs, "FlightRecorder", lambda *_: SimpleNamespace(stop=lambda: None))
    return lambda: envs.CameraEnv("webcam-17")


@case("camera restore", "The USB mode that my camera had is back after a test session.", covers=["put_back/usb-mode"])
@pytest.mark.parametrize("usb_mode", [0, 255], ids=["Storage", "Auto"])
def test_a_session_from_usb_mode_storage(world: World, monkeypatch: pytest.MonkeyPatch, usb_mode: int) -> None:
    """The file has the mode and the menu's place that the camera had, not those of the session."""
    assert world.env.close() == []
    start = in_storage(world, monkeypatch, usb_mode)
    before = mine(world.camera)
    env = start()
    assert world.camera.usb == "mtp"
    saved = json.loads(env.state_file.read_text())
    assert (saved["usb"], saved["menu"], saved["settings"]["82"][:2]) == ("storage", [1, 4], [usb_mode] * 2)
    assert env.close() == [] and not env.state_file.exists()
    assert mine(world.camera) == before and world.camera.flash[82] == usb_mode
    assert world.camera.usb == ("mtp" if usb_mode else "storage")  # Auto asks at the next plug-in


def test_ctrl_c_at_every_step_of_the_start(tmp_path: Path) -> None:
    """The camera is as before, or the file is there, with what the camera had."""
    step, wrong = 1, []
    while True:
        with pytest.MonkeyPatch.context() as patch:
            world = made(tmp_path / str(step), patch)
            world.env.close()
            start = in_storage(world, patch)
            before = mine(world.camera)
            calls = stop_at(patch, step)
            try:
                env = start()
                stopped = False
            except KeyboardInterrupt:
                stopped = True
            calls[0] = step
            files = list(envs.REPORTS.glob("camera-state-*"))
            back = mine(world.camera) == before and world.camera.usb == "storage"
            saved = [json.loads(f.read_text()) for f in files]
            truth = [(x["settings"]["82"][:2], x.get("menu")) == ([0, 0], [1, 4]) for x in saved]
            if stopped and not (back and not files or truth == [True]):
                wrong.append((step, back, world.camera.usb, truth))
            if not stopped:
                env.close()
        if not stopped:
            break
        step += 1
    assert step > 20 and not wrong, f"{len(wrong)} of {step} steps: {wrong[:3]}"


def test_the_last_usb_switch_fails(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The session says so and keeps the file, from which the USB mode can go back."""
    assert world.env.close() == []
    env = in_storage(world, monkeypatch)()
    world.camera.restarts = False
    try:
        left = env.close()
    except Exception as error:
        left = [str(error)]
    assert env.state_file.exists() and any("USB mode" in x for x in left)
    world.camera.restarts = True
    with pytest.raises(pytest.exit.Exception, match="setting 82|camera restore") if world.camera.settings[82] != [0, 0] else pytest.MonkeyPatch.context():
        envs.CameraEnv("webcam-17").close()


def test_a_key_that_was_down_when_the_link_was_lost(session: Session, world: World) -> None:
    """It is released over the new link: a new link knows of no key."""

    def check(c: CameraCase) -> None:
        camprim.ui_key(c.env.link, camprim.Key.RIGHT, 0)
        world.camera.unplug()
        c.lab.ask("get", id=2)

    assert session.run(BUTTON, case_of(check, 0)) == "failed"
    assert session.run(JPEG, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    link = world.camera.connected
    assert link is not None
    keys = [x[1] for x in link.log if x[0] == "shell" and str(x[1]).startswith("ui key")]
    assert keys[:1] == [f"ui key skey {int(camprim.Key.RIGHT)} 1"]
    assert session.end() == []


@case("camera restore", "When my saved Myset differs after a session, it is put back.", covers=["put_back/session-end"])
def test_a_myset_goes_back_after_a_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = made(tmp_path / "a", monkeypatch)
    assert first.env.close() == []
    first.camera.settings |= {i: [0, 0] for i in range(1000, 1008)}
    first.camera.settings[1000] = [1, 1]
    at = 2 * (camrestore.LAST_STORED + 1) + 6
    first.camera.mysets[at] = 5
    env = envs.CameraEnv("webcam-17", link=first.camera.open("mtp"))
    first.camera.mysets[at] = 9
    assert env.close() == [] and first.camera.mysets[at] == 5


def test_the_menu_step_moves_the_magnify_frame(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The half press that leaves the menu can focus and move the Magnify frame: it goes back too."""
    first = made(tmp_path / "a", monkeypatch)
    assert first.env.close() == []
    first.camera.settings[337] = [3932220, 3932220]
    env = envs.CameraEnv("webcam-17", link=first.camera.open("mtp"))
    place = camrecipes.to_menu_place

    def and_focus(*args: Any) -> None:
        place(*args)
        first.camera.settings[337] = [0, 0]

    monkeypatch.setattr(camrecipes, "to_menu_place", and_focus)
    assert env.close() == []
    assert first.camera.settings[337] == [3932220, 3932220]


def test_a_setting_that_changes_after_the_restore(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The session's end reads the camera once more, whatever its steps said."""
    restore, ends = world.env.restore, []

    def and_a_setting(before: dict[str, Any]) -> list[str]:
        ends.append(restore(before))
        world.camera.settings[2] = [170, 170]
        return ends[-1]

    monkeypatch.setattr(world.env, "restore", and_a_setting)
    left = world.env.close()
    assert len(ends) == 2 and any("setting 2 85 -> 170" in x for x in left) and world.env.state_file.exists()


@case("camera restore", "A test session that could not put my camera back proves nothing.", covers=["put_back/fails"])
@pytest.mark.parametrize("fails", [True, False])
def test_a_pass_counts_after_a_good_end(session: Session, world: World, monkeypatch: pytest.MonkeyPatch, fails: bool) -> None:
    """Until then, and after a session whose end failed, the case is due."""
    assert session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert session.attempts(BUTTON) == ["passed"] and "did not end" in session.held(BUTTON)
    if fails:
        monkeypatch.setattr(camrecipes, "to_menu_place", lambda *_: (_ for _ in ()).throw(RuntimeError("no menu")))
    assert bool(session.end()) == fails
    assert ("no menu" in session.held(BUTTON)) == fails and bool(session.held(BUTTON)) == fails


def test_a_session_killed_at_the_record(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whenever the case's file changes and the session is killed there, the file has no pass that counts."""
    held: list[str] = []
    for name in ("write_text", "replace"):

        def then_look(self: Path, *args: Any, real: Any = getattr(Path, name), **more: Any) -> Any:
            done = real(self, *args, **more)
            changed = args[0] if isinstance(args[0], Path) else self  # the target of a replace, or the file written
            if changed.name == f"{BUTTON}.json":
                held.append(session.held(BUTTON))
            return done

        monkeypatch.setattr(Path, name, then_look)
    assert session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert held and all("did not end" in x for x in held)


def start_after_a_kill(session: Session) -> str:
    """Kill the open session and start the next one through the fixtures; why it does not start, or ""."""
    session.envs.clear()
    try:
        session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0))
    except pytest.exit.Exception as error:
        return str(error)
    return ""


@case("camera restore", "After a killed test session, I am told when my menu opens at another place.", covers=["put_back/session-killed"])
def test_a_killed_session_that_moved_the_menu(session: Session, world: World) -> None:
    file, place = world.env.state_file, (world.camera.tab, world.camera.row)
    text = file.read_text()
    world.camera.tab, world.camera.row = 2, 4  # killed here
    for _ in range(2):  # and the second start says it again
        assert f"tab {place[0]}, row {place[1]}" in start_after_a_kill(session)
        assert file.read_text() == text and [f.name for f in file.parent.glob("*camera-state-*")] == [file.name]
        assert (world.camera.tab, world.camera.row) == (2, 4)
    world.camera.tab, world.camera.row = place
    assert start_after_a_kill(session) == "" and not file.exists()


def test_a_killed_session_compared_from_storage(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """USB mode Storage gives no Mysets: they are compared once the session is in MTP."""
    assert session.end() == []
    world.camera.settings |= {n: [0, 0] for n in range(1001, 1008)} | {1000: [1, 1]}  # Myset 1 is saved
    world.camera.flash |= {n: world.camera.settings[n][0] for n in range(1000, 1008)}
    start = in_storage(world, monkeypatch)
    file, at = start().state_file, 2 * (camrestore.LAST_STORED + 1) + 6  # the session that is killed
    was = world.camera.mysets[at]

    def next_one(_: str) -> envs.CameraEnv:
        world.camera.settings[82], world.camera.flash[82], world.camera.usb = [0, 0], 0, "storage"
        world.camera.connected = None
        env = start()
        env.words = world.env.words
        return env

    monkeypatch.setattr(conftest, "CameraEnv", next_one)
    world.camera.mysets[at] = was + 1
    assert "Myset" in start_after_a_kill(session) and file.exists()
    world.camera.mysets[at] = was
    assert start_after_a_kill(session) == "" and not file.exists()


def test_a_start_that_was_killed(session: Session, world: World) -> None:
    """The copy that the start keeps is the file again at the next one."""
    file = world.env.state_file
    file.rename(file.with_name(envs.EARLIER + file.name))
    world.camera.tab += 1
    assert "the menu opened" in start_after_a_kill(session) and file.exists()


@case("camera restore", "After a webcam test, I am told which empty movies are still on my card.", covers=["put_back/webcam-movies"])
def test_the_end_names_the_empty_movies_of_the_webcam(session: Session, world: World) -> None:
    notes = macptp.JOURNAL.with_name(camempty.NOTES)
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(json.dumps({world.camera.serial: {"own": [["PC260001.MOV", 1, 1]]}, "ABC000002": {"own": [["OTHER.MOV", 1, 1]]}}))
    assert session.end() == []
    said = " ".join(session.config.stash[conftest.TOLD])
    assert "PC260001.MOV" in said and "OTHER.MOV" not in said


@case("card over USB", "A test never writes over a script on my card, also when the camera does not list it.", covers=["card_over_usb/write"])
@pytest.mark.parametrize("answer", ["stopped early", "error", "once"])
def test_a_list_of_the_root_that_is_not_whole(world: World, monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    world.camera.card[card.FILE] = b"mine"
    real, asked = FakeLink.shell, []

    def shell(self: FakeLink, line: str) -> str:
        text = real(self, line)
        if line != "file ls -l":
            return text
        asked.append(line)
        short = "".join(x for x in text.splitlines(True) if card.FILE not in x)
        if answer == "once":
            return short if len(asked) % 2 else text
        return short.replace("status = 0x0000", "" if answer == "stopped early" else "status = 0x0005")

    monkeypatch.setattr(FakeLink, "shell", shell)
    outcome, why, _ = world.case(case_of(lambda c: c.env.write_card_file(card.FILE, card.DATA), 0))
    assert outcome == "failed" and "not whole" in why, why
    assert world.camera.card[card.FILE] == b"mine"
