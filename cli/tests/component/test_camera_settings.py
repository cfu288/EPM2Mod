"""``epm2mod camera get``, ``set`` and ``restart`` on the made-up camera."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camlink, camrecipes, cli  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def camera(monkeypatch: pytest.MonkeyPatch) -> FakeCamera:
    cam = FakeCamera()
    cam.usb = "mtp"
    cam.settings.update({6: [1536, 1536], 82: [4, 4], 143: [-1, -1], 1034: [0, 7]})
    cam.flash.update({k: v[0] for k, v in cam.settings.items()})
    monkeypatch.setattr(camlink, "connect", lambda allow, mode, restart=True: cam.open(mode))
    monkeypatch.setattr(camrecipes, "SWITCH_POLL", 0.0)
    return cam


def run(*argv: str) -> int:
    return cli.main(["--project", str(ROOT), "camera", *argv])


def writes(cam: FakeCamera) -> list[str]:
    assert cam.connected is not None
    return [str(e[1]) for e in cam.connected.log if e[0] == "shell" and "Set_" in str(e[1])]


def test_get(camera: FakeCamera, capsys: pytest.CaptureFixture[str]) -> None:
    camera.settings[6] = [0, 1536]
    assert run("get", "6") == 0
    assert capsys.readouterr().out == "ISO (setting 6): 1536 (stored 0)\n"
    assert run("get", "6", "--json") == 0
    doc = json.loads(capsys.readouterr().out)
    assert (doc["id"], doc["current"], doc["stored"]) == (6, 1536, 0)
    assert run("get", "1034") == 0  # above 700 there is no stored value to read
    assert capsys.readouterr().out == "setting 1034: 7\n"
    assert run("get", "99999") == 7
    assert not writes(camera)


def test_set_writes_both_columns_and_shows_the_old_values(
    camera: FakeCamera, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("set", "6", "0", "143", "-2") == 0
    out = capsys.readouterr()
    assert "ISO (setting 6): 0, was 1536\n" in out.out and "(setting 143): -2, was -1\n" in out.out
    assert (camera.settings[6], camera.settings[143]) == ([0, 0], [-2, -2])
    assert camera.connected is not None and camera.connected.closed
    assert run("set", "6", "1536", "--json") == 0
    (row,) = json.loads(capsys.readouterr().out)["settings"]
    assert (row["current"], row["was_current"], row["was_stored"]) == (1536, 0, 0)


def test_an_old_value_that_set_cannot_write_again_is_said(
    camera: FakeCamera, capsys: pytest.CaptureFixture[str]
) -> None:
    camera.settings[6] = [5, 5]  # no ISO value of the list
    assert run("set", "6", "0") == 0
    assert "cannot put the old value back" in capsys.readouterr().err


def test_a_dry_run_writes_nothing(camera: FakeCamera, capsys: pytest.CaptureFixture[str]) -> None:
    assert run("set", "6", "0", "--dry-run") == 0
    assert capsys.readouterr().out == "ISO (setting 6): would write 0, is 1536\n"
    assert not writes(camera)


@pytest.mark.parametrize(
    ("argv", "status"),
    [
        (("6", "0", "6", "1536"), 2),
        (("6", "0", "10"), 2),
        (("6", "0", "10", "77"), 7),  # the second value is refused: the first is not written either
        (("6", "0", "1034", "7"), 7),
    ],
)
def test_a_refusal_writes_nothing(camera: FakeCamera, argv: tuple[str, ...], status: int) -> None:
    assert run("set", *argv) == status
    assert camera.settings[6] == [1536, 1536]
    assert camera.connected is None or not writes(camera)


def test_a_write_that_fails_says_every_old_value(camera: FakeCamera, capsys: pytest.CaptureFixture[str]) -> None:
    camera.stuck.add(143)
    assert run("set", "6", "0", "143", "-2") == 6
    err = capsys.readouterr().err
    assert "ISO (setting 6) was 1536" in err and "(setting 143) was -1" in err


def test_restart_saves_the_settings_and_waits_for_the_camera(
    camera: FakeCamera, capsys: pytest.CaptureFixture[str]
) -> None:
    camera.settings[6] = [0, 0]
    before = camera.battery_level = 1  # a restart sets it again
    assert run("restart", "--json") == 0
    assert json.loads(capsys.readouterr().out)["usb"] == "mtp"
    assert camera.battery_level != before and camera.settings[6] == [0, 0]
    assert camera.connected is not None and camera.connected.closed


def test_restart_does_not_leave_a_camera_that_would_not_come_back(
    camera: FakeCamera, capsys: pytest.CaptureFixture[str]
) -> None:
    camera.settings[82] = [255, 255]
    assert run("restart") == 6
    assert "camera usb-mode mtp" in capsys.readouterr().err
    assert camera.connected is not None and not camera.connected.gone


def test_restart_waits_for_the_card(camera: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(camrecipes, "wait_card_idle", lambda cam: False)
    assert run("restart") == 6
    assert camera.connected is not None and not camera.connected.gone
