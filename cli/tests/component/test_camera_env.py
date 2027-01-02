"""The camera environment (envs.CameraEnv) against the fake camera: the settings written back after a case and at the
session's end, the build that the camera reports, the flight log and the evidence files. Each test reproduces a fault of a
camera run."""

from __future__ import annotations

import json
import signal
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakecam import FakeCamera

import envs
from conftest import stop_on_signals
from epm2mod import camlink, cammovie, camprim, camrecipes, camrestore
from epm2mod.camera import Camera, File
from epm2mod.errors import Epm2ModError

pytestmark = pytest.mark.filterwarnings("ignore")


def camera_with(**settings: tuple[int, int]) -> FakeCamera:
    """A fake camera that also holds ``settings`` (id: (stored, current)), as the ids 25 and 1000 of run 1."""
    camera = FakeCamera()
    for key, (stored, current) in settings.items():
        camera.settings[int(key.lstrip("s"))] = [stored, current]
    return camera


def _env(camera: FakeCamera, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> envs.CameraEnv:
    """The camera environment on the fake camera, its reports in ``tmp_path``."""
    monkeypatch.setattr(envs, "REPORTS", tmp_path)
    return envs.CameraEnv("myset-panel-14", link=camera.link())


def test_the_session_end_writes_back_its_start_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run 1 left 12 settings changed: close() (also reached on SIGINT) writes back the table of the session's start."""
    camera = camera_with(s78=(1, 1))
    env = _env(camera, tmp_path, monkeypatch)
    camera.settings[78] = [0, 0]
    env.close()
    assert camera.settings[78] == [1, 1]
    assert (tmp_path / "restore.txt").read_text() == (
        "back: setting 78: 0 -> 1\nmenu place: back to tab 0, row 3\n"
    )
    assert not list(tmp_path.glob("camera-state-*.json"))


def test_a_session_dims_the_screen_and_puts_it_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The screen has its lowest brightness while the cases run, and the owner's own brightness after them."""
    camera = camera_with(s31=(2, 2))
    env = _env(camera, tmp_path, monkeypatch)
    assert camera.settings[31] == [-7, -7]
    env.close()
    assert camera.settings[31] == [2, 2]


def test_a_usb_mode_that_asks_is_mtp_while_the_cases_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With USB Mode Auto, a camera that restarts waits at its USB menu for a key that only a person can press: on 2027-01-02
    that ended a release run. The session sets MTP, also when the camera is connected in MTP already, and Auto comes back."""
    camera = camera_with(s82=(255, 255))
    camera.flash[82], camera.usb = 255, "mtp"
    env = _env(camera, tmp_path, monkeypatch)
    assert (camera.settings[82], camera.flash[82]) == ([4, 4], 4)
    (file,) = tmp_path.glob("camera-state-*.json")
    assert json.loads(file.read_text())["settings"]["82"][:2] == [255, 255]  # what a killed session puts back
    assert env.close() == []
    assert (camera.settings[82], camera.flash[82]) == ([255, 255], 255)


def test_a_killed_session_leaves_the_state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The settings are in a file before the first check, so a session that was killed can still be put back."""
    camera = camera_with(s78=(1, 1))
    env = _env(camera, tmp_path, monkeypatch)
    camera.settings[78] = [0, 0]  # killed here: close() never runs
    (file,) = tmp_path.glob("camera-state-*.json")
    assert env.restore(json.loads(file.read_text())) == ["back: setting 78: 0 -> 1"]


def test_the_shooting_mode_goes_back_by_a_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The camera reads the mode dial at its start only: the restore restarts it and the session goes on."""
    camera = camera_with(s43=(5, 5), s82=(4, 4))
    camera.dial, camera.usb = 3, "mtp"
    monkeypatch.setattr(camlink, "connect", lambda allow, mode: camera.open(mode))
    monkeypatch.setenv("EPM2_RESTORE", "all")
    env = _env(camera, tmp_path, monkeypatch)
    before, link = env.state(), env.link
    camera.dial, camera.settings[43] = 1, [3, 3]
    lines = env.restore(before)
    assert (camera.dial, camera.settings[43]) == (3, [5, 5])
    assert env.link is not link and env.state()["dial"] == 3
    assert not [x for x in lines if camrestore.LEFT in x]


@pytest.fixture(params=["shell", "background"])
def session_signals(request: pytest.FixtureRequest) -> Iterator[None]:
    """The signals as a ``--on camera`` session sets them, started from a shell or with ``&``, which ignores SIGINT."""
    old = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    signal.signal(signal.SIGINT, signal.SIG_IGN if request.param == "background" else signal.default_int_handler)
    stop_on_signals()
    yield
    for number, handler in old.items():
        signal.signal(number, handler)


@pytest.mark.usefixtures("session_signals")
def test_a_second_ctrl_c_waits_for_the_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run 065 got two Ctrl-Cs seconds apart: one during close() waits until the table is back and the session ended,
    then stops the run."""
    camera = camera_with(s78=(1, 1))
    link = camera.link()
    monkeypatch.setattr(envs, "REPORTS", tmp_path)
    env = envs.CameraEnv("myset-panel-14", link=link)
    camera.settings[78] = [0, 0]
    restore = env.restore

    def interrupted(table: dict[str, Any]) -> list[str]:
        signal.raise_signal(signal.SIGINT)  # the second Ctrl-C, as the restore starts
        return restore(table)

    monkeypatch.setattr(env, "restore", interrupted)
    with pytest.raises(KeyboardInterrupt):
        env.close()
    assert camera.settings[78] == [1, 1]
    assert (tmp_path / "restore.txt").is_file()
    assert ("end",) in link.log  # the session ended after the restore


@pytest.mark.usefixtures("session_signals")
def test_two_ctrl_cs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first one stops a case, and the second comes while the session puts the camera back: it changes nothing."""
    camera = camera_with(s78=(1, 1))
    env = _env(camera, tmp_path, monkeypatch)
    camera.settings[78] = [0, 0]
    with pytest.raises(KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)
    restore = env.restore
    monkeypatch.setattr(env, "restore", lambda table: signal.raise_signal(signal.SIGINT) or restore(table))
    assert env.close() == [] and camera.settings[78] == [1, 1]


def test_each_check_writes_back_what_it_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The env fixture's restore after a check: the state read before it comes back."""
    camera = camera_with(s25=(0, 0))
    env = _env(camera, tmp_path, monkeypatch)
    state = env.state()
    camera.settings[25] = [2, 2]
    assert env.restore(state) == ["back: setting 25: 2 -> 0"]








def test_a_latched_battery_level_is_cleared_by_a_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mac run 020: the level word read 1 with vbat8 0xD6 and every start was refused for 1 h 45 min. The session
    restarts the camera with the cable in (prm psave 8, file reboot) and marks both readings."""
    camera = camera_with(s82=(4, 4))
    camera.flash[82], camera.usb = 4, "mtp"
    camera.battery_level, camera.vbat8 = 1, 0xD6
    monkeypatch.setattr(camlink, "connect", lambda allow, mode: camera.open(mode))
    env = _env(camera, tmp_path, monkeypatch)
    assert camera.battery_level == 0x64
    events = [mark["event"] for mark in env.marks]
    assert "battery level 1 with vbat8 0xD6: restart" in events
    assert any(e.startswith("battery after the restart: Power(level=100") for e in events)


def test_a_setting_set_around_a_released_link_goes_back_over_the_new_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """test_screen and test_usb_update set Debug Log around ``released``, which closes the link and opens a new one:
    the write-back at the block's end must go over the new link, not the closed one."""
    from epm2mod import camrecipes

    camera = FakeCamera()
    camera.usb = "mtp"
    monkeypatch.setattr(camlink, "connect", lambda allow, mode: camera.open(mode))
    env = _env(camera, tmp_path, monkeypatch)
    with camrecipes.settings_for(env.cam, {camrecipes.DEBUG_LOG: 1}) as restored:  # type: ignore[arg-type]
        assert camera.settings[camrecipes.DEBUG_LOG] == [1, 1]
        with env.released():
            pass
    assert camera.settings[camrecipes.DEBUG_LOG] == [0, 0]
    assert [r.ok for r in restored] == [True]




def test_a_low_battery_is_not_restarted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A level of 1 with a low voltage is a real low battery: no restart."""
    camera = FakeCamera()
    camera.battery_level, camera.vbat8 = 1, 0x90
    env = _env(camera, tmp_path, monkeypatch)
    assert camera.battery_level == 1
    assert not any("restart" in mark["event"] for mark in env.marks)


def test_the_default_build_is_the_one_the_camera_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run 1 needed --build webcam-6: with no --build the camera's label names the build; an unknown or shared label
    stops the session before the camera is used."""
    label = json.loads((envs.BUILDS / "webcam-6.json").read_text())["label"]
    assert envs.build_of_label(label) == ("webcam-6", "")
    assert envs.build_of_label(None)[1].startswith("the camera runs no EPM2Mod build")
    assert "name the one it runs with --build" in envs.build_of_label("2026.11.19")[1]
    camera = FakeCamera()
    camera.memory[cammovie.LABEL] = label.encode("utf-16-le")
    monkeypatch.setattr(envs, "REPORTS", tmp_path)
    assert envs.CameraEnv("", link=camera.link()).build == "webcam-6"
    camera.memory[cammovie.LABEL] = b"2026.11.19".decode().encode("utf-16-le")
    with pytest.raises(pytest.exit.Exception):
        envs.CameraEnv("", link=camera.link())


















def test_the_session_end_puts_the_menu_place_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e2e run 2 rerun: a walk left the full menu at the Playback Menu's Edit, where the camera's owner then finds it.
    close() puts back the place read at the session's start, and the menu-home step leaves it on Shooting Menu 1."""
    from epm2mod import camrecipes

    camera = camera_with()
    camera.tab, camera.row = 1, 4
    env = _env(camera, tmp_path, monkeypatch)
    camera.tab, camera.row = 2, 2  # as the walk to RAW Data Edit leaves it
    camrecipes.to_menu_home(env.cam)  # type: ignore[arg-type]
    assert (camera.tab, camera.row) == (0, 255)
    env.close()
    assert (camera.tab, camera.row) == (1, 4) and camera.gui in camrecipes.LIVE_VIEW_STATES
    assert "menu place: back to tab 1, row 4" in (tmp_path / "restore.txt").read_text()






def keep(link: Any, size: int, copy: Path) -> None:
    """``Camera.take_off`` for the file of the copy's name, which the camera lists with ``size`` bytes."""
    handle = next(h for h, n in link.handles.items() if n == copy.name)
    Camera(camrecipes.Cam(link)).take_off([File(handle, copy.name, size)], copy.parent)


def test_a_file_kept_for_the_record_leaves_the_card(tmp_path: Path) -> None:
    """e2e run 2: the normal movie left its 42 MB movie on the owner's card. The record keeps a whole copy, and the
    card loses the file; a short copy keeps the file on the card."""
    camera = FakeCamera()
    camera.card["PC140022.MOV"] = b"m" * 900
    link = camera.link()
    keep(link, 900, tmp_path / "PC140022.MOV")
    assert (tmp_path / "PC140022.MOV").read_bytes() == b"m" * 900
    assert "PC140022.MOV" not in camera.card
    camera.card["PC140023.MOV"] = b"m" * 900
    link = camera.link()
    with pytest.raises(Epm2ModError, match="still on the card"):  # short: kept
        keep(link, 901, tmp_path / "PC140023.MOV")
    assert "PC140023.MOV" in camera.card




def test_a_copy_that_differs_keeps_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A saved copy whose sha256 differs from the bytes read (a bad disk write) is no copy: the file stays."""
    camera = FakeCamera()
    camera.card["PC140024.MOV"] = b"m" * 900
    link = camera.link()
    monkeypatch.setattr(Path, "read_bytes", lambda _: b"x" * 900)
    with pytest.raises(Epm2ModError, match="still on the card"):
        keep(link, 900, tmp_path / "PC140024.MOV")
    assert "PC140024.MOV" in camera.card and not any(e[0] == "delete" for e in link.log)


def _flight(camera: FakeCamera, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[envs.CameraEnv, envs.FlightRecorder]:
    """The camera environment and a flight recorder on it whose thread waits: the test takes each sample."""
    from component.test_camrun import WORDS

    monkeypatch.setattr(envs.FlightRecorder, "PERIOD", 3600.0)
    env = _env(camera, tmp_path, monkeypatch)
    return env, envs.FlightRecorder(env, tmp_path / "flight.jsonl", WORDS)


def _lines(path: Path) -> list[dict[str, object]]:
    """The file's samples, read as another process would."""
    return [json.loads(x) for x in path.read_text().splitlines()]


def test_each_flight_sample_is_on_disk_when_it_is_taken(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e2e runs 2026-12-14 and 12-15: the camera left the bus, and its Debug Log was neither on the card nor in RAM
    after the power cycle. Each sample is flushed, with the words, the new log records decoded and the last command."""
    from component.test_camrun import WORDS, ring

    from epm2mod import camrun

    camera = camera_with()
    camera.gui = 0x5100
    camera.memory[camrun.RINGS[0]] = ring([])
    camera.memory[0xA051629C] = (7).to_bytes(4, "little")
    env, recorder = _flight(camera, tmp_path, monkeypatch)
    recorder.sample()
    eid = next(i for i, e in WORDS.events.items() if e.name == "myset_press")
    camera.memory[camrun.RINGS[0]] = ring([(eid, 0, 0)])
    camprim.shell(env.link, "pwr level")
    recorder.sample()
    first, second = _lines(tmp_path / "flight.jsonl")
    assert first["gui"] == "0x5100" and first["take_func_cp"] == 7 and first["log"] == []
    assert {"battery", "power", "sleep_timer", "media_writing"} <= set(first)
    assert [r["event"] for r in second["log"]] == ["myset_press"]  # type: ignore[index]
    assert second["last"]["op"] == "shell" and second["last"]["args"] == ["pwr level"]  # type: ignore[index]
    assert "ended" in second["last"]  # type: ignore[operator]
    recorder.stop()


def test_a_drop_leaves_the_last_good_sample(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A camera that leaves the bus mid-command: the file keeps the sample before, then an error line that names
    the command in flight (sent, never ended)."""
    camera = camera_with()
    camera.gui = 0x5100
    env, recorder = _flight(camera, tmp_path, monkeypatch)
    recorder.sample()
    inner = env.link.inner
    original = inner.shell

    def drop(line: str) -> str:
        recorder.sample()  # the recorder's second, while the line is on the cable
        inner.gone = True
        return original(line)

    inner.shell = drop
    with pytest.raises(Exception):
        camprim.shell(env.link, "app Set_CameraUserInfo 6 0")
    recorder.sample()
    lines = _lines(tmp_path / "flight.jsonl")
    assert lines[1]["gui"] == "0x5100" and "error" not in lines[1]
    assert lines[1]["last"]["args"] == ["app Set_CameraUserInfo 6 0"]  # type: ignore[index]
    assert "ended" not in lines[1]["last"]  # type: ignore[operator]
    assert "error" in lines[-1] and "gui" not in lines[-1]
    recorder.stop()


def test_the_flight_recorder_only_peeks_and_waits_out_a_photo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Peeks only (no shell line, so no live before one); while the camera writes a photo only the GUI state and the
    write flag; while the suite holds the link, nothing; and the cost on the fake: 8 peeks, under 17 KB."""
    import time

    camera = camera_with()
    camera.gui = 0x5100
    env, recorder = _flight(camera, tmp_path, monkeypatch)
    recorder.sample()  # the rings' first read
    inner = env.link.inner
    sizes: list[int] = []
    peek = inner.peek
    inner.peek = lambda a, n: sizes.append(n) or peek(a, n)
    before = len(inner.log)
    began = time.perf_counter()
    recorder.sample()
    spent = time.perf_counter() - began
    assert all(x[0] in ("gui", "flag") for x in inner.log[before:])
    assert len(sizes) == len(envs.FLIGHT_WORDS) + 2 and sum(sizes) < 17_000, sizes
    assert spent < 0.05, f"{spent * 1000:.1f} ms a sample"
    camera.writing_left = 5
    writing = recorder.sample()
    assert set(writing) == {"t", "last", "mark", "gui", "media_writing"}
    with env.lock:
        assert recorder.sample()["skipped"] == "link busy"
    recorder.stop()


#: The most live view (min, first to last snapshot of the session, as camruns.used) of each script's camera runs on
#: record (.local/e2e-run-2 parts 1-9 and the sealed records in docs/camera-runs, 2026-12-15).
LIVE_VIEW_RECORDED = {
    "release-1": 8.80,
    "release-2": 5.74,
    "release-3": 3.85,
    "regression-shipped": 5.78,
    "regression-lss": 2.23,
    "stress-1": 4.78,
    "stress-2": 2.02,
}










def test_evidence_collision_preserves_both_copies(tmp_path: Path) -> None:
    """An earlier file of the same size cannot stand in for this run's evidence."""
    camera = FakeCamera({"P1.JPG": b"new"})
    link = camera.link()
    old = tmp_path / "P1.JPG"
    old.write_bytes(b"old")
    with pytest.raises(Epm2ModError, match="still on the card"):
        keep(link, 3, old)
    copy = envs.evidence_path(tmp_path, old.name)
    keep(link, 3, copy)
    assert old.read_bytes() == b"old" and copy.read_bytes() == b"new"






























def test_an_unset_clock_stops_the_session_before_any_script() -> None:
    """Release run 056: after a battery pull E01 answered no date, Time Lapse Settings was gray and IV's keys turned
    Flash RC Mode On. A set clock passes."""
    unset = "DateCtrl::getCurrentDateTime, -268435455\n0000/00/00 00:00:00\nAPI_ERROR_FAIL\n"
    assert "clock is not set" in envs.clock_unset(unset) and "0000/00/00 00:00:00 / API_ERROR_FAIL" in envs.clock_unset(unset)
    assert envs.clock_unset("DateCtrl::getCurrentDateTime, 0\n2026/12/06 22:23:43\nAPI_SUCCESS\n") == ""




