"""The e2e suite's camera environment (envs.CameraEnv) against the fake camera: settings written back after a check,
a run and the session, the build the camera reports, and the signals that stop a session. Each test reproduces a
fault of e2e run 1 (experiments/2026-12-14-e2e-camera-run-1)."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path

import pytest
from fakecam import FakeCamera

import envs
from epm2mod import cammovie, camprim

pytestmark = pytest.mark.filterwarnings("ignore")


def camera_with(**settings: tuple[int, int]) -> FakeCamera:
    """A fake camera that also holds ``settings`` (id: (stored, current)), as the ids 25 and 1000 of run 1."""
    camera = FakeCamera()
    for key, (stored, current) in settings.items():
        camera.settings[int(key.lstrip("s"))] = [stored, current]
    return camera


def test_a_setting_changed_by_keys_goes_back() -> None:
    """Run 1: 25 and 1034 changed by menu keys stayed changed. A table read before is written back after."""
    camera = camera_with(s25=(0, 0), s1034=(0, 0))
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.settings[25] = [1, 1]  # a menu changed both values: the guard never read the old ones by a Get
    camera.settings[1034] = [0, 2]
    lines = envs.restore_table(link, before)
    assert camera.settings[25] == [0, 0] and camera.settings[1034] == [0, 0]
    assert lines == ["25: restored (1,1,1,1,0 -> 0,0,0,0,0)", "1034: restored (2,0,0,0,0 -> 0,0,0,0,0)"]


def test_a_setting_no_cable_line_writes_is_named_with_its_menu_path() -> None:
    """Run 1: 1000 to 1007 (the Myset banks' state) cannot be written over the cable: the line says how by hand."""
    camera = camera_with(s1000=(0, 1))
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.settings[1000] = [0, 0]
    (line,) = envs.restore_table(link, before)
    assert line.startswith("1000: restore by hand: save the Mysets again: MENU > SETUP > Shooting Menu 1 > Reset/Myset")
    assert not any(x[1].startswith("app Set_CameraInfo 1000") for x in link.log if x[0] == "shell")


def test_flash_copies_alone_are_reported_not_written() -> None:
    """Run 1: setting 3 differed in column 4 only, a flash copy no cable line writes: reported, nothing sent."""
    camera = camera_with(s25=(0, 0))
    camera.banks[25] = (0, 1)
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.banks[25] = (0, 0)
    (line,) = envs.restore_table(link, before)
    assert "flash copies differ" in line
    assert not any(x[1].startswith("app Set_Camera") for x in link.log if x[0] == "shell")


def test_nothing_changed_sends_no_write() -> None:
    """An unchanged camera gets no Set line, and the restore says nothing."""
    link = FakeCamera().link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    assert envs.restore_table(link, before) == []
    assert not any(x[1].startswith("app Set_Camera") for x in link.log if x[0] == "shell")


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
    assert (tmp_path / "restore.txt").read_text() == "78: restored (0,0,0,0,0 -> 1,1,1,1,0)\n"


def test_each_check_writes_back_what_it_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The env fixture's restore after a check: the table read before it comes back."""
    camera = camera_with(s25=(0, 0))
    env = _env(camera, tmp_path, monkeypatch)
    table = env.table()
    camera.settings[25] = [2, 2]
    assert env.restore(table) == ["25: restored (2,2,2,2,0 -> 0,0,0,0,0)"]


def test_a_saved_record_restores_on_a_new_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The operator's case: a new session has read no old value, so the guard refused 25; the saved record's table
    (read from this camera by the run) lets it write them back."""
    camera = camera_with(s25=(0, 0))
    first = envs.settings_table(camprim.app_tool_getmodeinfo(camera.link()))
    record = tmp_path / "release-1.json"
    record.write_text(json.dumps({"before": {"table": first}}))
    camera.settings[25] = [1, 1]
    env = _env(camera, tmp_path, monkeypatch)
    with pytest.raises(PermissionError):  # what the operator met: the old value was not read in this session
        camprim.set_setting(env.link, 25, 0, stored=True)
    env.restore_from(record)
    env.close()
    assert camera.settings[25] == [0, 0]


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


def test_sigint_stops_a_session_started_with_sigint_ignored() -> None:
    """Run 1: SIGINT did not stop the suite. A shell starts a background command with SIGINT ignored; the e2e
    conftest's handler raises KeyboardInterrupt all the same (and SIGTERM too), so pytest tears down and restores."""
    from e2e.conftest import stop_on_signals

    old = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        for sig in old:
            signal.signal(sig, signal.SIG_IGN)
            stop_on_signals()
            with pytest.raises(KeyboardInterrupt):
                os.kill(os.getpid(), sig)
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


def _record(body: str) -> dict[str, object]:
    """The saved record of a cable run of a one-step script ``body`` on the fake camera in still live view."""
    from component.test_camrun import FORM, WORDS, still

    from epm2mod import camrun, camscript

    text = 'test t\ncriteria A B\nstep "s"\n' + body
    run, notes = camrun.run(still().link(), camscript.parse(text, FORM), FORM, WORDS, wait=lambda _: None)
    return json.loads(
        json.dumps(
            {
                "source": text,
                "results": {i: vars(r) for i, r in run.results.items()},
                "end_state": run.end_state,
                "status": run.status,
                "events": run.events,
                "notes": run.notes,
                "cable": {"stopped": notes.stopped, "stopped_op": notes.stopped_op, "skipped": notes.skipped,
                          "card_only": notes.card_only},
            },
            default=str,
        )
    )


def test_criteria_of_a_skipped_grab_are_left_to_the_card_runner() -> None:
    """Run 1's GRB criteria had NO RECORD and failed; a grab's criterion is now a SKIP with the reason, and a
    criterion proved by the lines after the grab is judged as usual."""
    record = _record(
        "  shell file cd /\n  shell file memdump EPM2S6A.BIN be1f4200 2150400\n  expect ret == 0 [A]\n"
        "  set 447 1\n  expect get 447 == 1 [B]\n"
    )
    assert envs.card_only(record) == {"A": envs.GRAB_SKIP}
    assert envs.recompute(record, str(record["source"]))["B"] == "PASS"


def test_criteria_after_the_playback_key_are_left_to_the_card_runner_and_a_fail_stays() -> None:
    """Run 1's release-3 RAW and END had NO RECORD after the playback key. They are SKIP with the reason; a criterion
    that failed before the stop still fails."""
    record = _record(
        "  get 447\n  expect get 447 == 1 [B]\n  shell ui key skey 135 0\n  expect get 447 == 0 [A B]\n"
    )
    from epm2mod import camrun

    assert envs.card_only(record) == {"A": camrun.CARD_ONLY}
