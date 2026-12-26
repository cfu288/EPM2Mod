"""A camera session that goes wrong, on the made-up camera: Ctrl-C at every step of a case, a copy that fails, a lost link,
another camera, a killed session, a setting that does not go back. The camera must be as its owner left it, or the session
must say what is left and fail."""

from __future__ import annotations

import copy
import json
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

from epm2mod import camrecipes, testcases
from epm2mod.errors import UnavailableError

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


def made(folder: Path, patch: pytest.MonkeyPatch) -> World:
    """A camera with the owner's settings, and an open session."""
    folder.mkdir(exist_ok=True)
    first = FakeCamera.__init__

    def init(self: FakeCamera, *args: Any, **kwargs: Any) -> None:
        first(self, *args, **kwargs)
        self.settings |= {i: [v, v] for i, v in MINE.items()}

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(FakeCamera, "__init__", init)
        return World(folder, patch)


def a_photo(c: CameraCase) -> None:
    """A case that changes a setting and takes a photo, which the camera saves as two files."""
    c.put({2: 170})
    c.measure("files", len(c.take(2)), 2)


def a_raw_to_use(c: CameraCase) -> None:
    """A case whose photo stays on the card until its end."""
    c.put({2: 170})
    c.measure("files", len(c.take(2, keep=True)), 2)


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
            if after != before or left or list(world.env.state_file.parent.glob("camera-state-*")):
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
    world, real, failed = made(tmp_path, monkeypatch), envs.keep_and_delete, []

    def copy_(*args: Any) -> int:
        if not failed:
            failed.append(1)
            raise OSError("no space left on device")
        return real(*args)

    for module in (envs, featurecases):
        monkeypatch.setattr(module, "keep_and_delete", copy_, raising=False)
    before = mine(world.camera)
    outcome, why, _ = world.case(case_of(a_photo))
    assert outcome == "failed" and "no space left" in why
    world.env.close()
    assert mine(world.camera) == before


class Session:
    """The fixtures of a ``--on camera`` session on the made-up camera, with the attempts in ``folder``."""

    def __init__(self, world: World, folder: Path, patch: pytest.MonkeyPatch) -> None:
        self.world, self.folder = world, folder
        add = testcases.add
        patch.setattr(testcases, "add", lambda _, attempt: add(folder, attempt))
        patch.setattr(featurecases, "CameraCase", lambda body, lab, n: CameraCase(body, fast(lab), n))
        patch.setattr(conftest, "CameraEnv", self.open)
        stash = {conftest.LEFT: []} if hasattr(conftest, "LEFT") else {}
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

    def end(self) -> list[str]:
        """The session's end; what it says is left on the camera."""
        next(self.fixture, None)
        return self.config.stash.get(getattr(conftest, "LEFT", None), [])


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
    world.report = good_report() | {"missed": 90}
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
    with pytest.raises(pytest.exit.Exception, match=f"{card.FILE}, P1010101.JPG, P1010101.ORF"):
        envs.CameraEnv("webcam-17", link=world.camera.open("mtp"))
    assert "P1010101.JPG" in world.camera.card  # nobody knows here whose it is


@case("camera restore", "A test session never removes a file of mine.", covers=["put_back/file-of-a-test"])
def test_my_own_file_stays(world: World) -> None:
    """A photo from before the case and a script of mine are never removed, whatever their names."""

    def check(c: CameraCase) -> None:
        with pytest.raises(FileExistsError):
            c.env.write_card_file(card.FILE, card.DATA)
        c.env.env.made["root"][card.FILE] = card.DATA.hex()  # as if it was swapped while the link was lost

    world.camera.card[card.FILE] = b"my script"
    before = mine(world.camera)
    outcome, why, _ = world.case(case_of(check, 0))
    assert outcome == "failed" and "other bytes" in why
    assert any(card.FILE in x for x in world.env.close())
    assert mine(world.camera) == before


def test_a_photo_that_cannot_be_removed(session: Session, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The case fails, no other case runs, and the end names the file."""
    for module in (envs, featurecases):
        monkeypatch.setattr(module, "keep_and_delete", lambda *_: 0x200F, raising=False)
    assert session.run(BUTTON, case_of(a_raw_to_use)) == "failed"
    assert "stopped" in session.run(JPEG, case_of(a_photo))
    assert any("P1010101.JPG" in x for x in session.end())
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
    """Whatever the case said before: it is recorded, and an earlier pass no longer counts."""

    def stuck(c: CameraCase) -> None:
        c.put({2: 170})
        world.camera.stuck.add(2)
        raise NotRun("light: too dark")

    assert session.run(BUTTON, case_of(lambda c: c.measure("x", 1, 1), 0)) == "passed"
    assert session.run(BUTTON, case_of(stuck, 0)) == "failed"
    assert session.attempts(BUTTON) == ["passed", "failed"]
    assert "stopped" in session.run(JPEG, case_of(a_photo))
    assert any("setting 2" in x for x in session.end())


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
    assert conftest.image_problem(build, both[1]) == ""
    assert "no image of" in conftest.image_problem(build, "ab" * 32)
    assert "--sha256 HEX" in conftest.image_problem(build, "") and "--build NAME" in conftest.image_problem("", both[0])
    ran = {"build": build, "specs": testcases.specs(envs.ROOT, build), "image": both[0]}
    assert testcases.ran_on_its_build(envs.ROOT, ran)
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "image": ""})
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "image": "ab" * 32})
    assert not testcases.ran_on_its_build(envs.ROOT, {**ran, "build": "none"})
