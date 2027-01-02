"""The settings read as blocks of memory (settingsblock.py) say the same as the camera's own list: what a test changed is named,
what the camera changes by itself is not, and a read that is short or old is not believed."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import conftest
import envs
from component.test_put_back_faults import MINE, case_of, made, quick  # noqa: F401
from component.test_usb_cases import World
from fakecam import FakeCamera, FakeLink, settings_store
from featurecases import DERIVED, CameraCase
from settingsblock import STORED, SettingsReader, differ, read_blocks

from epm2mod import camlink, camprim, camrestore

COPY = " in the camera's copy for another shooting mode"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return made(tmp_path / "reports", monkeypatch)


def lists(link: FakeLink) -> int:
    """How often the camera's list was read."""
    return sum(x == ("shell", "app tool getmodeinfo") for x in link.log)


def a_setting(camera: FakeCamera) -> None:
    camera.settings[45] = [7, 7]


def a_myset(camera: FakeCamera) -> None:
    camera.settings[1000] = [1, 1]
    camera.mysets[1402 + 6] = 800


def a_copy(camera: FakeCamera) -> None:
    camera.banks[3] = (28, 56)


def the_dial(camera: FakeCamera) -> None:
    camera.dial = 2


CHANGES: dict[str, tuple[Callable[[FakeCamera], None], str]] = {
    "a setting": (a_setting, "setting 45"),
    "a Myset": (a_myset, "Myset1's settings"),
    "a copy for another mode": (a_copy, f"setting 3{COPY}"),
    "the shooting mode": (the_dial, "the shooting mode (mode dial)"),
}


@pytest.mark.parametrize("change", CHANGES)
def test_a_change_has_its_name(world: World, change: str) -> None:
    """From the blocks, as from the list."""
    link, (act, name) = world.camera.link(), CHANGES[change]
    world.camera.settings[1000] = [1, 1]  # a saved Myset, whose values count
    before = read_blocks(link)
    assert differ(before, camrestore.read(link, "mtp")) == []
    act(world.camera)
    now = read_blocks(link)
    assert name in {f"{c.what}{c.where}" for c in camrestore.changes(before, now, {})}
    assert camrestore.changes(before, now, {}) == camrestore.changes(before, camrestore.read(link, "mtp"), {})


@pytest.mark.parametrize("blocks", [True, False], ids=["blocks", "list"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_case_that_leaves_a_change(world: World, monkeypatch: pytest.MonkeyPatch, change: str, blocks: bool) -> None:
    """The camera does not take the old value back: the case fails and says what is left. A copy for another mode starts the
    full restore, which then does not count it (envs.held_is_left). Both are the same with the list."""
    world.env.settings.trusted = blocks
    restored, restore = [], envs.CameraEnv.restore
    monkeypatch.setattr(envs.CameraEnv, "restore", lambda env, state: restored.append(1) or restore(env, state))
    act, name = CHANGES[change]
    world.camera.settings[1000] = [1, 1]
    shell = FakeLink.shell

    def deaf(self: FakeLink, line: str) -> str:
        return "" if ready and ("setval" in line or "mcon" in line or line.startswith("app Set_Camera")) else shell(self, line)

    ready: list[int] = []
    monkeypatch.setattr(FakeLink, "shell", deaf)

    def check(c: CameraCase) -> None:
        c.measure("a measure", 1, 1)
        before = lists(world.env.link.inner)
        act(world.camera)
        found = c.env.state()
        assert lists(world.env.link.inner) == before + (not blocks), "the slow list is read only without the blocks"
        assert name in {f"{x.what}{x.where}" for x in camrestore.changes(c.state or {}, found, {})}
        ready.append(1)

    outcome, why, _ = world.case(case_of(check, shutter=0))
    assert restored
    if change == "a copy for another mode":
        assert outcome == "passed", why
    else:
        assert outcome == "failed" and name in why, why


def test_what_the_camera_changes_by_itself_is_no_fault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    own = DERIVED - {82}  # the USB mode, which the session itself sets
    world = World(tmp_path, monkeypatch, MINE | dict.fromkeys(own, 1))

    def check(c: CameraCase) -> None:
        for i in own:
            world.camera.settings[i] = [9, 9]
        c.measure("a measure", 1, 1)

    outcome, why, _ = world.case(case_of(check, shutter=0))
    assert outcome == "passed", why
    assert world.env.settings.trusted


def test_a_negative_value(world: World) -> None:
    world.camera.settings[45] = [-85, -7]
    link = world.camera.link()
    assert read_blocks(link)["settings"]["45"] == camrestore.read(link, "mtp")["settings"]["45"] == [-7, -85, -85, -85, 0]


def test_a_short_read_is_not_used(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The list is read in its place, and the change is found. Nothing that was read before is in doubt."""
    env, link = world.env, world.env.link.inner
    assert env.settings.trusted
    a_setting(world.camera)
    count, peek = lists(link), FakeLink.peek

    def short(self: FakeLink, address: int, length: int) -> bytes:
        monkeypatch.setattr(FakeLink, "peek", peek)  # once
        return peek(self, address, length)[:-4]

    monkeypatch.setattr(FakeLink, "peek", short)
    assert env.state()["settings"]["45"][0] == 7 and lists(link) == count + 1
    world.camera.settings[45] = [0, 0]
    assert env.close() == [] and "bytes at 0x" in env.told[0]


@pytest.mark.parametrize("change", ["the shooting mode", "the setting written last"])
def test_an_old_read_is_not_used(world: World, change: str) -> None:
    """The list is read in its place. The passes from before it do not count, because they rest on such reads."""
    env, camera = world.env, world.camera
    camera.old_store = settings_store(camera)
    if change == "the shooting mode":
        camera.dial = 2
        assert env.state()["dial"] == 2
        camera.dial = 1
    else:
        camprim.set_setting(env.link, 45, 6, stored=False)
        assert env.state()["settings"]["45"][0] == 6
    assert not env.settings.trusted
    (line,) = env.close()[:1]
    assert "were not those of the camera" in line
    assert camera.settings[45] == [0, 0], "the camera is as it was all the same"


def test_an_old_read_that_no_case_saw(world: World) -> None:
    """A key changes a setting, and the blocks keep the old value. The comparison at the session's end finds it, and no pass
    of the session counts."""
    env = world.env
    world.camera.old_store = settings_store(world.camera)
    a_setting(world.camera)
    assert env.state()["settings"]["45"][0] == 0 and env.settings.trusted
    (line,) = env.close()[:1]
    assert "setting 45: 0, and the list has 7" in line
    assert world.camera.settings[45] == [0, 0], "the list was read for the restore"


def test_blocks_that_never_fit(world: World) -> None:
    """Another firmware has its tables elsewhere: the session reads the list, and its passes count."""
    camera = world.camera
    world.env.close()
    camera.old_store = settings_store(camera)
    tags = camera.old_store[at := camrestore.TAGS - 0x40000000]
    camera.old_store[at] = tags[: 8 * (STORED >> 4)] + bytes(8) + tags[8 * (STORED >> 4) + 8 :]
    world.env = env = envs.CameraEnv("webcam-17", link=camera.link())
    assert env.settings.trusted is False
    a_setting(camera)
    assert env.state()["settings"]["45"][0] == 7
    camera.settings[45] = [0, 0]
    assert env.close() == [] and "has no tag" in env.told[0]


def test_a_lost_link_is_no_bad_read(world: World) -> None:
    world.env.link.inner.gone = True
    with pytest.raises(camlink.UnavailableError):
        world.env.state()
    assert world.env.settings.trusted


def test_the_reader_compares_first(world: World) -> None:
    link = world.camera.link()
    reader = SettingsReader([])
    reader.read(link)
    assert lists(link) == 1 and reader.trusted
    for _ in range(3):
        reader.read(link)
    assert lists(link) == 1


def test_a_link_that_is_lost_at_the_end(world: World) -> None:
    """The comparison is done on the next link, so an old block is still found."""
    world.camera.old_store = settings_store(world.camera)
    a_setting(world.camera)
    world.env.link.inner.gone = True
    (line,) = [x for x in world.env.close() if "memory blocks" in x]
    assert "setting 45" in line


def test_a_value_that_changes_between_the_two_readings(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """No fault of the blocks: the list that is read after them has the new value too."""
    shell = FakeLink.shell

    def then_change(self: FakeLink, line: str) -> str:
        answer = shell(self, line)
        if line == "app tool getmodeinfo":
            a_setting(world.camera)
        return answer

    monkeypatch.setattr(FakeLink, "shell", then_change)
    reader = SettingsReader([])
    reader.compare(world.camera.link())
    assert reader.trusted and not reader.doubt
