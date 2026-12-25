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
from support import firmware_code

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


def test_the_live_view_keys_of_run_2_go_back_by_cable() -> None:
    """e2e run 2, release-3: keys in live view changed 262, 295 (10 to 45) and 694 (1 to 2), and the allow-list refused
    their write back. They go back to the values read from this camera."""
    camera = camera_with(s262=(10, 10), s295=(10, 10), s694=(1, 1))
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.settings.update({262: [45, 45], 295: [45, 45], 694: [2, 2]})
    lines = envs.restore_table(link, before)
    assert all(": restored (" in line for line in lines) and len(lines) == 3


def test_mysets_reset_by_a_run_are_saved_again_by_keys() -> None:
    """Run 1 and run 2: stress-1 reset Myset1 to Myset4 (1000 to 1007 from 1 to 0), which no Set line writes. The
    restore saves each again in Reset/Myset by keys, with Mysets for iAUTO Off for the saves and back On after."""
    camera = camera_with(s43=(3, 3), s442=(1, 1), **{f"s{i}": (0, 1) for i in range(1000, 1008)})
    camera.gui = 0x5100
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    for i in range(1000, 1008):
        camera.settings[i] = [0, 0]
    lines = envs.restore_table(link, before, lambda _: None)
    assert all(camera.settings[i] == [0, 1] for i in range(1000, 1008)) and camera.settings[442] == [1, 1]
    assert len(lines) == 8 and all("restored by the Reset/Myset keys" in x for x in lines)
    assert not any(x[1].startswith("app Set_CameraInfo 100") for x in link.log if x[0] == "shell")


def test_a_myset_saved_by_a_run_is_reset_by_keys() -> None:
    """Run 2: release-1 saved Myset4 (1003 and 1007 from 0 to 1) on a camera whose Mysets were reset: Reset again."""
    camera = camera_with(s43=(3, 3), s442=(0, 0), s1003=(0, 0), s1007=(0, 0))
    camera.gui = 0x5100
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.settings[1003], camera.settings[1007] = [0, 1], [0, 1]
    lines = envs.restore_table(link, before, lambda _: None)
    assert camera.settings[1003] == camera.settings[1007] == [0, 0]
    assert lines[0].startswith("1003: restored by the Reset/Myset keys")


def test_mysets_outside_p_a_s_m_are_named_with_their_menu_path() -> None:
    """In a mode whose mode screen has SETUP elsewhere (here iAUTO, 49) no Myset key is sent: the line says how by
    hand and why."""
    camera = camera_with(s43=(49, 49), s1000=(0, 1))
    camera.gui = 0x5100
    link = camera.link()
    before = envs.settings_table(camprim.app_tool_getmodeinfo(link))
    camera.settings[1000] = [0, 0]
    (line,) = envs.restore_table(link, before, lambda _: None)
    assert line.startswith("1000: restore by hand: save the Mysets again: MENU > SETUP > Shooting Menu 1 > Reset/Myset")
    assert "not P, A, S or M" in line
    keys = [x[1] for x in link.log if x[0] == "shell" and x[1].startswith("ui key skey")]
    assert keys == ["ui key skey 137 0", "ui key skey 137 1", "ui key skey 4 0", "ui key skey 4 1"]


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
    assert (tmp_path / "restore.txt").read_text() == (
        "78: restored (0,0,0,0,0 -> 1,1,1,1,0)\nmenu place: back to tab 0, row 3\n"
    )


def test_a_second_ctrl_c_waits_for_the_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run 065 got two Ctrl-Cs seconds apart: one during close() waits until the table is back and the session ended,
    then stops the run."""
    camera = camera_with(s78=(1, 1))
    link = camera.link()
    monkeypatch.setattr(envs, "REPORTS", tmp_path)
    env = envs.CameraEnv("myset-panel-14", link=link)
    camera.settings[78] = [0, 0]
    restore = env.restore

    def interrupted(table: dict[int, str]) -> list[str]:
        signal.raise_signal(signal.SIGINT)  # the second Ctrl-C, as the restore starts
        return restore(table)

    monkeypatch.setattr(env, "restore", interrupted)
    with pytest.raises(KeyboardInterrupt):
        env.close()
    assert camera.settings[78] == [1, 1]
    assert (tmp_path / "restore.txt").is_file()
    assert ("live", 0x200) in link.log  # the session ended after the restore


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
    record.write_text(json.dumps({"camera": camera.serial, "before": {"table": first}}))
    camera.settings[25] = [1, 1]
    env = _env(camera, tmp_path, monkeypatch)
    with pytest.raises(PermissionError):  # what the operator met: the old value was not read in this session
        camprim.set_setting(env.link, 25, 0, stored=True)
    env.restore_from(record)
    env.close()
    assert camera.settings[25] == [0, 0]


def test_a_record_of_another_camera_is_not_restored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A record of another camera, or one from before the records named their camera, writes nothing."""
    camera = camera_with(s25=(1, 1))
    record = tmp_path / "release-1.json"
    for named in ({"camera": "ABC000002"}, {}):
        record.write_text(json.dumps({**named, "before": {"table": {"25": "0,0,0,0,0"}}}))
        env = _env(camera, tmp_path, monkeypatch)
        with pytest.raises(pytest.exit.Exception, match="not a record of the connected camera"):
            env.restore_from(record)
        assert camera.settings[25] == [1, 1]


def test_a_latched_battery_level_is_cleared_by_a_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mac run 020: the level word read 1 with vbat8 0xD6 and every start was refused for 1 h 45 min. The session
    restarts the camera with the cable in (prm psave 8, file reboot) and marks both readings."""
    camera = camera_with(s82=(4, 4))
    camera.flash[82], camera.usb = 4, "mtp"
    camera.battery_level, camera.vbat8 = 1, 0xD6
    monkeypatch.setattr(envs.CameraEnv, "opener", lambda self, mode: camera.open(mode))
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
    monkeypatch.setattr(envs.CameraEnv, "opener", lambda self, mode: camera.open(mode))
    env = _env(camera, tmp_path, monkeypatch)
    with camrecipes.settings_for(env.cam, {camrecipes.DEBUG_LOG: 1}) as restored:  # type: ignore[arg-type]
        assert camera.settings[camrecipes.DEBUG_LOG] == [1, 1]
        with env.released():
            pass
    assert camera.settings[camrecipes.DEBUG_LOG] == [0, 0]
    assert [r.ok for r in restored] == [True]


def test_the_session_sends_no_unlocked_battery_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The session's start and its snapshots read the battery and the body by peek: no pwr vbat or pwr tmp, whose
    A/D reads skip the battery task's semaphore 5 (Mac run 020)."""
    camera = FakeCamera()
    env = _env(camera, tmp_path, monkeypatch)
    env.snapshot()
    env.mark("check")
    sent = [x[1] for x in env.link.log if x[0] == "shell"]
    assert "pwr vbat" not in sent and "pwr tmp" not in sent
    assert env.snapshot()["battery"] == {"level": 100, "source": 0x200, "ch13": 0x78}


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


def test_a_run_must_read_back_both_parts_of_each_compared_grab() -> None:
    """HLP and STK on the camera: the grab files are read back with their lengths and sha256 (the comparison with the
    emulator is the step after, tests/integration/test_screen_copies.py)."""
    a = {"name": "EPM2S6A.BIN", "size": 2150400, "sha256": "x"}
    b = {"name": "EPM2S6B.BIN", "size": 1184, "sha256": "y"}
    assert envs.grabs_saved({"photos": [a, b]}, 6) == ""
    assert envs.grabs_saved({"photos": [a]}, 6) == "EPM2S6B.BIN not read back"
    assert "has 10 bytes" in envs.grabs_saved({"photos": [a, {**b, "size": 10}]}, 6)


def test_a_run_saves_its_grabs_and_lists_the_root_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e2e run 2: HLP failed with "EPM2S6A.BIN not read back" and the card list had no EPM2LOOK.BIN, as no root file
    is in the MTP list. The record holds each grab read by peek, with its sha256, and the root's files by
    ``file ls -l``."""
    camera = FakeCamera({"EPM2LOOK.BIN": b"pack", "P1010001.JPG": b"x"})
    camera.gui = 0x5100
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "grab.src").write_text(
        'test grab\ncriteria A\nstep "s"\n  shell file cd /\n'
        "  shell file memdump EPM2S6A.BIN be1f4200 2150400\n  expect ret == 0 [A]\n"
        "  shell file memdump EPM2S6B.BIN 605afaf4 1184\n  expect ret == 0 [A]\n"
    )
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    env = _env(camera, tmp_path, monkeypatch)
    env.run_script("grab")
    record = json.loads((tmp_path / "grab.json").read_text())
    assert "EPM2LOOK.BIN" in record["before"]["card"]
    assert envs.grabs_saved(record, 6) == ""
    assert (tmp_path / "grab" / "EPM2S6B.BIN").read_bytes() == bytes(1184)


def test_a_script_that_declares_myset_banks_may_change_their_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """e2e run 2: release-1 (changes: Myset banks) saved Myset4 on a camera whose Mysets were reset, and SETS failed
    on 1003 and 1007 (0 to 1). A script that declares Myset banks may change 1000-1007; one that does not may not."""
    from epm2mod import camrun

    real = camrun.run

    def saving(*args: object, **kwargs: object) -> object:
        """The run, then the Myset save it would make on the camera."""
        out = real(*args, **kwargs)  # type: ignore[arg-type]
        camera.settings[1003] = [1, 1]
        return out

    monkeypatch.setattr(camrun, "run", saving)
    monkeypatch.setattr(envs, "MYSET_PACE", 0)  # the restore resets Myset4 again by keys
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    for changes, verdict in (("changes  Myset banks\n", "PASS"), ("", "FAIL: changed and not declared: 1003")):
        camera = camera_with(s43=(3, 3), s442=(0, 0), s1003=(0, 0))
        camera.gui = 0x5100
        (scripts / "save.src").write_text(f'test save\ncriteria A\n{changes}step "s"\n  wait 0.1\n  expect state == 0x5100 [A]\n')
        result = _env(camera, tmp_path, monkeypatch).run_script("save")
        assert result.verdicts["SETS"].startswith(verdict)


def test_sets_and_log_judge_what_a_run_changes() -> None:
    """e2e run 2: SETS failed on 21 ids whose flash copy (column 3) alone changed, and LOG on 0x2300023E, the hot-shoe
    poll's error at each shot over USB. A change of a current or stored value still fails SETS, another error LOG."""
    before = {"shutter": 0, "card_files": 0, "table": {10: "5,5,1,1,0", 694: "1,1,1,1,0"}}
    after = {**before, "table": {10: "5,5,5,1,0", 694: "2,2,2,1,0"}}
    stock = [{"event": "fw_error", "args": {"code": "0x2300023E"}}]
    got = envs.invariance(before, after, {}, stock)
    assert got["SETS"] == "changed and not declared: 694 (1,1,1,1,0 -> 2,2,2,1,0)"
    assert got["LOG"] == ""
    other = envs.invariance(before, before, {}, [{"event": "fw_error", "args": {"code": "0x25000A24"}}])
    assert other["SETS"] == "" and other["LOG"] == "firmware errors: ['0x25000A24']"


def test_the_stress_scripts_declare_what_their_mode_changes_change() -> None:
    """e2e run 2 (2026-12-15): stress-1 changed 78, stress-2 25, 78 and 1034, by their mode changes, Myset loads and
    Preset MF presses; each is declared under the script's key in expected.json."""
    before = {"shutter": 0, "card_files": 0, "table": {"25": "0,0,0,0,0", "78": "1,1,1,0,0", "1034": "0,0,0,0,0"}}
    after = {**before, "table": {"25": "1,1,2,0,0", "78": "0,0,0,0,0", "1034": "2,0,0,0,0"}}
    for name in ("stress-1", "stress-2"):
        want = envs.EXPECTED[envs.RUN_KEYS[name]]
        moved = after if name == "stress-2" else {**before, "table": {**before["table"], "78": "0,0,0,0,0"}}
        assert envs.invariance(before, moved, want, [])["SETS"] == "", name


def test_a_cable_run_judges_the_iso_criteria_by_exif_and_a_card_run_by_the_log() -> None:
    """Over USB the ISO events are never logged (LOGON 3, e2e run 2): the cable verdict leaves their expectations out
    and the photos' EXIF judges, while the card runner's verdict of the same script still needs the event."""
    from component.test_camrun import FORM, WORDS

    from epm2mod import camrun, camscript

    text = (
        'test t\ncriteria LSS\nstep "s"\n  camera-only "c"\n  set 653 1\n  expect get 653 == 1 [LSS]\n'
        "  expect event iso_frame iso.frame >= 0x700 [LSS] camera\n"
    )
    camera = FakeCamera()
    camera.gui = camrun.STILL_LIVE_VIEW
    camera.settings[653] = [0, 0]
    t = camscript.parse(text, FORM)
    run, _ = camrun.run(camera.link(), t, FORM, WORDS, wait=lambda _: None)
    assert camscript.verdicts(t, run)[1] == {"LSS": camscript.FAIL}  # the card path: 0 iso_frame events
    saved = json.loads(json.dumps({"results": {i: vars(r) for i, r in run.results.items()}, "end_state": run.end_state,
                                   "status": run.status, "events": run.events, "notes": run.notes}, default=str))
    assert envs.recompute(saved, text) == {"LSS": camscript.PASS}
    # run 2's photos: Auto at ISO 1000 and 1/100 s, then 60" at ISO 200 and 1/20 s
    auto, slow = {"iso": 1000, "exposure": 0.01}, {"iso": 200, "exposure": 0.05}
    assert envs.PHOTO_CHECKS[("regression-lss", "LSS")]([auto, {"name": "x.ORF"}, slow]) == ""
    assert envs.PHOTO_CHECKS[("regression-shipped", "LSS")]([auto, {"iso": 200, "exposure": 0.01}]) != ""
    assert envs.PHOTO_CHECKS[("release-3", "RAW")]([{"description": envs.RAW_NAME, "iso": 200}]) == ""
    assert envs.PHOTO_CHECKS[("release-3", "RAW")]([{"description": envs.RAW_NAME, "iso": 1600}]) != ""


def test_release_2_fn_judges_the_known_leave_record_on_its_own() -> None:
    """Run 061b: the leave was right but its myset_press record said no_change. FN is judged by its other checks, and
    the leave's record alone gives "FN record", which the e2e check reports as an expected failure."""
    from component.test_camrun import FORM, WORDS

    from epm2mod import camrun, camscript

    text = (
        'test release-2\ncriteria FN\nstep "s"\n  set 111 2\n  expect get 111 == 2 [FN]\n'
        "  expect event myset_press press.myset == 1 press.outcome == off [FN]\n"
    )
    camera = FakeCamera()
    camera.gui = camrun.STILL_LIVE_VIEW
    camera.settings[111] = [0, 0]
    run, _ = camrun.run(camera.link(), camscript.parse(text, FORM), FORM, WORDS, wait=lambda _: None)
    saved = json.loads(json.dumps({"results": {i: vars(r) for i, r in run.results.items()}, "end_state": run.end_state,
                                   "status": run.status, "events": run.events, "notes": run.notes}, default=str))
    assert envs.recompute(saved, text) == {"FN": camscript.PASS, "FN record": camscript.FAIL}
    wrong = text.replace("get 111 == 2", "get 111 == 3")  # a wrong leave still fails FN
    assert envs.recompute(saved, wrong)["FN"] == camscript.FAIL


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


def test_a_passing_run_keeps_its_menu_place_and_cable_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """e2e run 2, 015: stress-1 passed, but only a failing test showed the cable's lines, so the menu-place step of a
    pass was inferred. The script's record keeps the menu-home lines, and the terminal shows every run's lines."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    camera = camera_with(s43=(3, 3))
    camera.gui = 0x5100
    camera.tab, camera.row = 2, 2
    (scripts / "ok.src").write_text('test ok\ncriteria A\nstep "s"\n  wait 0.1\n  expect state == 0x5100 [A]\n')
    result = _env(camera, tmp_path, monkeypatch).run_script("ok")
    assert result.verdicts["A"] == "PASS"
    record = json.loads((tmp_path / "ok.json").read_text())
    assert any("menu place tab 0 row 255" in x for x in record["cable"]["menu_home"])
    assert "ok: the cable's lines" in capfd.readouterr().err


def test_a_run_left_in_playback_and_its_photos_leave_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """e2e run 2, 018: regression-lss stopped at setup in the playback screen release-3 left, and the run's photos
    stayed on the card (70 files, 64 at the start). The setup leaves playback first, and each new file is copied
    into the record and deleted from the card."""
    from epm2mod import camrun

    real = camrun.run

    def shooting(*args: object, **kwargs: object) -> object:
        """The run, then a photo of the camera's own (an ORF: the fake card holds no real JPEG)."""
        out = real(*args, **kwargs)  # type: ignore[arg-type]
        camera.card["P1010101.ORF"] = b"r" * 50
        return out

    monkeypatch.setattr(camrun, "run", shooting)
    monkeypatch.setattr(envs.time, "sleep", lambda _: None)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    camera = camera_with(s43=(3, 3))
    camera.gui = camrun.STILL_LIVE_VIEW
    (scripts / "ok.src").write_text('test ok\ncriteria A\nstep "s"\n  wait 0.1\n  expect state == 0x5100 [A]\n')
    env = _env(camera, tmp_path, monkeypatch)
    camera.gui, camera.under_menu = camrun.PLAYBACK_STATE, camrun.STILL_LIVE_VIEW  # as release-3 left it
    result = env.run_script("ok")
    assert result.verdicts["A"] == "PASS"
    assert "P1010101.ORF" not in camera.card
    assert (tmp_path / "ok" / "P1010101.ORF").read_bytes() == b"r" * 50
    record = json.loads((tmp_path / "ok.json").read_text())
    assert record["photos"][0]["deleted"] and record["after"]["card_files"] == record["before"]["card_files"] + 1


def test_a_file_kept_for_the_record_leaves_the_card(tmp_path: Path) -> None:
    """e2e run 2: the normal movie left its 42 MB movie on the owner's card. The record keeps a whole copy, and the
    card loses the file; a short copy keeps the file on the card."""
    camera = FakeCamera()
    camera.card["PC140022.MOV"] = b"m" * 900
    link = camera.link()
    handle = next(h for h, n in link.handles.items() if n == "PC140022.MOV")
    assert envs.keep_and_delete(link, handle, 900, tmp_path / "PC140022.MOV") == 0x2001
    assert (tmp_path / "PC140022.MOV").read_bytes() == b"m" * 900
    assert "PC140022.MOV" not in camera.card
    camera.card["PC140023.MOV"] = b"m" * 900
    link = camera.link()
    handle = next(h for h, n in link.handles.items() if n == "PC140023.MOV")
    assert envs.keep_and_delete(link, handle, 901, tmp_path / "PC140023.MOV") == 0  # short: kept
    assert "PC140023.MOV" in camera.card


def test_a_new_folder_and_files_from_before_the_run_stay_on_the_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Camera run 042: the develops opened a new folder 103OLYMP, the suite sent DeleteObject on it, and the 130 JPEGs
    in it left the card. A new folder and a file that was on the card before the run (here listed again under a new
    handle) are never deleted; the run's own file is moved."""
    from epm2mod import camrun

    real = camrun.run

    def developing(*args: object, **kwargs: object) -> object:
        """The run; then the camera opens a folder, saves a file in it, and lists an old file under a new handle."""
        out = real(*args, **kwargs)  # type: ignore[arg-type]
        camera.folders.add("103OLYMP")
        camera.card["103OLYMP"] = b""
        camera.card["P1030001.ORF"] = b"r" * 50
        old = next(h for h, n in env.link.handles.items() if n == "PC140026.ORF")  # type: ignore[attr-defined]
        del env.link.handles[old]  # type: ignore[attr-defined]
        return out

    monkeypatch.setattr(camrun, "run", developing)
    monkeypatch.setattr(envs.time, "sleep", lambda _: None)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    camera = camera_with(s43=(3, 3))
    camera.card["PC140026.ORF"] = b"o" * 60
    camera.card["PC150001.ORF"] = b"o" * 60  # the highest handle, so no new object takes the old file's handle
    camera.gui = camrun.STILL_LIVE_VIEW
    (scripts / "ok.src").write_text('test ok\ncriteria A\nstep "s"\n  wait 0.1\n  expect state == 0x5100 [A]\n')
    env = _env(camera, tmp_path, monkeypatch)
    env.run_script("ok")
    record = json.loads((tmp_path / "ok.json").read_text())
    assert [p["name"] for p in record["photos"]] == ["P1030001.ORF"] and record["photos"][0]["deleted"]
    deleted = [h for kind, h, *_ in env.link.log if kind == "delete"]  # type: ignore[attr-defined]
    assert deleted == [record["photos"][0]["handle"]]
    assert camera.card["103OLYMP"] == b"" and camera.card["PC140026.ORF"] == b"o" * 60
    assert record["kept"] == ["103OLYMP: a folder", "PC140026.ORF: on the card before the run"]


def test_a_copy_that_differs_keeps_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A saved copy whose sha256 differs from the bytes read (a bad disk write) is no copy: the file stays."""
    camera = FakeCamera()
    camera.card["PC140024.MOV"] = b"m" * 900
    link = camera.link()
    handle = next(h for h, n in link.handles.items() if n == "PC140024.MOV")
    monkeypatch.setattr(Path, "read_bytes", lambda _: b"x" * 900)
    assert envs.keep_and_delete(link, handle, 900, tmp_path / "PC140024.MOV") == 0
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


@pytest.mark.parametrize("script", sorted(LIVE_VIEW_RECORDED))
def test_each_live_view_budget_covers_its_recorded_use_with_a_margin(script: str) -> None:
    assert envs.BUDGETS[script].live_view_min >= 1.2 * LIVE_VIEW_RECORDED[script]


def _verdict(check: object, env: envs.CameraEnv) -> str:
    """'' when ``check`` (checks.label or checks.flow) passes on ``env``, else its assertion."""
    import checks

    def measure(field: str, measured: object, expected: object) -> None:
        assert measured == expected, f"{field}: {measured!r}"

    try:
        check(env, measure)  # type: ignore[operator]
    except AssertionError as error:
        return str(error)
    return ""


def test_flow_counts_the_runs_pictures_and_the_settings_since_the_session_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FLOW, from the session's start to after its scripts: one picture for release-3, the declared 159 may differ,
    and an extra picture or another setting fails."""
    import checks

    camera = camera_with(s159=(0, 0), s25=(0, 0))
    env = _env(camera, tmp_path, monkeypatch)
    env.results["release-3"] = envs.ScriptResult(True, "", status=0)
    camera.number += 1  # release-3's one shot (expected.json run3)
    camera.settings[159] = [1, 1]
    assert _verdict(checks.flow, env) == ""
    camera.number += 1
    camera.settings[25] = [2, 2]
    found = _verdict(checks.flow, env)
    assert "the shutter count rose by 2, expected 1" in found and "25 (" in found


def test_label_is_the_build_descriptions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """LABEL: the label read by peek is the build's; another label fails."""
    import checks

    label = json.loads((envs.BUILDS / "myset-panel-14.json").read_text())["label"]
    camera = FakeCamera()
    camera.memory[cammovie.LABEL] = label.encode("utf-16-le")
    env = _env(camera, tmp_path, monkeypatch)
    assert _verdict(checks.label, env) == ""
    camera.memory[cammovie.LABEL] = "2026.11.19".encode("utf-16-le")
    assert "Firmware label: '2026.11.19'" in _verdict(checks.label, env)


def test_evidence_collision_preserves_both_copies(tmp_path: Path) -> None:
    """An earlier file of the same size cannot stand in for this run's evidence."""
    camera = FakeCamera({"P1.JPG": b"new"})
    link = camera.link()
    handle = next(h for h, name in link.handles.items() if name == "P1.JPG")
    old = tmp_path / "P1.JPG"
    old.write_bytes(b"old")
    assert envs.keep_and_delete(link, handle, 3, old) == 0
    copy = envs.evidence_path(tmp_path, old.name)
    assert envs.keep_and_delete(link, handle, 3, copy) == 0x2001
    assert old.read_bytes() == b"old" and copy.read_bytes() == b"new"


def test_the_look_pack_goes_on_the_card_over_mtp() -> None:
    """release-2's LOOK needs the release look pack on the card, and stress-2's MISSING needs it off: over MTP the
    suite writes it, or reads it, removes it and after the run writes it back byte-exact (webcam-9's card write and
    remove), with no Storage step. A firmware without them says so and changes nothing."""
    card_files: dict[str, bytes] = {}
    card = ["P1010001.JPG"]
    pack = {"EPM2LOOK.BIN": b"EPLK pack"}

    def remove(file: str) -> bool:
        card_files.pop(file, None)
        return True

    io = (card_files.__setitem__, pack, card_files.__getitem__, remove)
    lines, restore = envs.prepare_card("release-2", card, True, io[0], io[1], io[2], io[3])
    assert card_files == pack and "EPM2LOOK.BIN" in card and restore == {}
    assert lines == ["EPM2LOOK.BIN: written over MTP (9 bytes)"]
    assert envs.prepare_card("release-2", card, True, *io) == ([], {})  # already there
    card_files["EPM2LOOK.BIN"] = b"EPLK the owner's own pack"
    lines, restore = envs.prepare_card("stress-2", card, True, *io)
    assert "EPM2LOOK.BIN" not in card and card_files == {} and "removed" in lines[0]
    back, exact = envs.restore_card(restore, card_files.__setitem__, card_files.__getitem__)
    assert exact and card_files == {"EPM2LOOK.BIN": b"EPLK the owner's own pack"} and "byte-exact" in back[0]
    _, exact = envs.restore_card(restore, lambda f, d: card_files.__setitem__(f, d[:-1]), card_files.__getitem__)
    assert not exact
    untouched = dict(card_files)
    lines, restore = envs.prepare_card("stress-2", ["EPM2LOOK.BIN"], False, *io)
    assert card_files == untouched and restore == {} and "writes no card file" in lines[0]


def test_a_run_takes_a_root_file_off_and_puts_it_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Release run 056 attempt 5: stress-2 failed with "EPM2LOOK.BIN is not on the card", as the read looked for the
    root file in the MTP list. The camera's shell reads it, the run goes without it, and it goes back byte-exact."""
    pack = bytes(range(256)) * 46 + b"tail"  # 11780 bytes: 24 sectors, the last one short
    camera = FakeCamera({"EPM2LOOK.BIN": pack, "P1010001.JPG": b"x"})
    camera.gui = 0x5100
    camera.memory.update(firmware_code(["data/specs/usb-card-write-2.json"]))
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "stress-2.src").write_text('test stress-2\ncriteria A\nstep "s"\n  wait 0.1\n  expect state == 0x5100 [A]\n')
    monkeypatch.setattr(envs, "SCRIPTS", scripts)
    (tmp_path / "EPM2LOOK.BIN").write_bytes(b"EPLK release pack")  # look_pack() is not made again
    env = _env(camera, tmp_path, monkeypatch)
    assert envs.card_file(env.link, "EPM2LOOK.BIN") == pack
    seen: list[bool] = []
    from epm2mod import camrun

    real = camrun.run

    def during(*args: object, **kwargs: object) -> object:
        seen.append("EPM2LOOK.BIN" in camera.card)
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(camrun, "run", during)
    env.run_script("stress-2")
    record = json.loads((tmp_path / "stress-2.json").read_text())
    assert seen == [False] and camera.card["EPM2LOOK.BIN"] == pack
    assert record["card_restored"] == {"files": ["EPM2LOOK.BIN"], "exact": True}
    with pytest.raises(AssertionError, match="not on the card"):
        envs.card_file(env.link, "EPM2CMD.BIN")


class Bus:
    """The product ids on the bus as the owner pulls and plugs the cable: one list per poll, the last one kept."""

    def __init__(self, *polls: list[int]) -> None:
        """The polls in order."""
        self.polls = list(polls)

    def __call__(self) -> list[int]:
        """The next poll's product ids."""
        return self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]


def _taps_env(camera: FakeCamera, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> envs.CameraEnv:
    """The camera environment for the taps: the camera in MTP, reopened through ``camera.open``."""
    camera.usb = "mtp"
    monkeypatch.setattr(envs.CameraEnv, "opener", lambda self, mode: camera.open(mode))
    return _env(camera, tmp_path, monkeypatch)


def test_the_taps_wait_for_the_pull_the_go_and_the_usb_screen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Release run 056: after run 1 the owner pulls the cable for the taps. The session closes its link, shows the
    steps, waits for the bus to be empty, asks for the go only then, waits for MTP, and opens live view again only
    after it read the USB screen."""
    camera = FakeCamera()
    env = _taps_env(camera, tmp_path, monkeypatch)
    connects = env.snapshot()["usb_connects"]
    said: list[str] = []
    bus = Bus([0x012F], [0x012F], [], [], [0x012F])

    def ask(question: str) -> bool:
        """The owner's y, given while the cable is out; the camera then shows its USB screen."""
        assert bus() == [] and env.link is None and env.snapshot() == {}
        said.append(question)
        camera.gui = 0x6005
        return True

    got = env.taps(ask, said.append, bus, wait=lambda _: None)
    assert got["go"] is True and got["gui"] == 0x6005
    assert [x.split(":")[0] for x in said[:4]] == [f"OWNER (taps) step {n}" for n in range(1, 5)]
    assert said[4:] == ["taps: the cable is out", envs.TAPS_QUESTION]
    assert env.snapshot()["usb_connects"] == connects + 1 and env.link is not None
    assert env.halted == ""
    events = [m["event"] for m in env.marks]
    assert events[-4:] == ["taps: link released", "taps: cable out", "taps: cable in, GUI state 0x6005", "link back"]


def test_the_taps_leave_live_view_closed_off_the_usb_screen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A camera back in live view (0x5100), not at its USB screen: the GUI state is returned for the check to fail,
    and live view is not started on it."""
    camera = FakeCamera()
    env = _taps_env(camera, tmp_path, monkeypatch)
    camera.gui = 0x5100
    got = env.taps(lambda _: False, lambda _: None, Bus([], [0x012F]), wait=lambda _: None)
    assert got == {**got, "go": False, "gui": 0x5100}
    assert env.marks[-1]["event"] == "taps: cable in, GUI state 0x5100"


def test_the_taps_stop_when_the_cable_stays_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No pull within TAPS_WAIT: the check stops with the bus's last mode, and the owner is not asked."""
    from epm2mod.errors import UnavailableError

    camera = FakeCamera()
    env = _taps_env(camera, tmp_path, monkeypatch)
    clock = iter(range(0, 10**6, 600))
    asked: list[str] = []
    with pytest.raises(UnavailableError, match="the cable was never pulled out in 30 min, so the taps were not done"):
        env.taps(asked.append, lambda _: None, Bus([0x012F]), wait=lambda _: None, clock=lambda: next(clock))  # type: ignore[arg-type,func-returns-value]
    assert not asked


def test_the_taps_timeout_with_the_cable_in_reopens_and_halts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Release run 056 attempt 4: the owner was away, the taps timed out with the cable in, and the closed link failed
    74 later checks and skipped the session-end restore. The link is open again, ``halted`` gives the later checks
    their skip reason, and close() writes back the start table."""
    from epm2mod.errors import UnavailableError

    camera = camera_with(s78=(1, 1))
    env = _taps_env(camera, tmp_path, monkeypatch)
    camera.settings[78] = [0, 0]  # run 1 left a setting changed
    clock = iter(range(0, 10**6, 600))
    with pytest.raises(UnavailableError):
        env.taps(lambda _: True, lambda _: None, Bus([0x012F]), wait=lambda _: None, clock=lambda: next(clock))
    assert env.link is not None and env.snapshot() != {}
    assert env.halted.startswith("the session stopped at the taps: the cable was never pulled out")
    env.close()
    assert camera.settings[78] == [1, 1]
    assert "78: restored" in (tmp_path / "restore.txt").read_text()


def test_the_taps_run_right_after_run_1() -> None:
    """The e2e order: test_taps after run 1's last criterion and before run 2's first."""
    from e2e.conftest import after_run_1

    class Item:
        """A collected test with its name."""

        def __init__(self, name: str) -> None:
            """The name."""
            self.name = name

    items = [Item(n) for n in ("test_criterion[release-1:PRE]", "test_criterion[release-1:WEAR]",
                               "test_criterion[release-2:PRE]", "test_taps", "test_usb_update")]
    after_run_1(items)  # type: ignore[arg-type]
    assert [i.name for i in items][1:3] == ["test_criterion[release-1:WEAR]", "test_taps"]
    alone = [Item("test_taps"), Item("test_usb_update")]
    after_run_1(alone)  # type: ignore[arg-type]
    assert [i.name for i in alone] == ["test_taps", "test_usb_update"]


def test_photo_on_the_camera_moves_its_two_files_off_the_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PHOTO on the camera environment: one JPEG and one ORF, moved into the report folder, the card as it started, and
    the shot counted for FLOW."""
    import checks

    camera = FakeCamera()
    env = _env(camera, tmp_path, monkeypatch)
    before = env.files()
    assert _verdict(checks.photo, env) == ""
    assert env.files() == before
    assert env.shots == 1


def test_the_taps_keep_their_debug_log_read_before_live_view(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Release run 056: the suite first read the log at seq 27339, after release-2 had overwritten the taps' records.
    The taps read the rings from the cursor at the release, right after the camera is back, before live view."""
    from component.test_camrun import WORDS, ring

    from epm2mod import camrun

    camera = FakeCamera()
    press = next(i for i, e in WORDS.events.items() if e.name == "myset_press")
    camera.memory[camrun.RINGS[0]] = ring([(press, 0, 0)])  # run 1's record: before the cursor
    env = _taps_env(camera, tmp_path, monkeypatch)
    env.words = WORDS

    def ask(_: str) -> bool:
        """The owner's taps write one record while the cable is out."""
        camera.memory[camrun.RINGS[0]] = ring([(press, 0, 0), (press, 1, 0)])
        camera.gui = 0x6005
        return True

    got = env.taps(ask, lambda _: None, Bus([0x012F], [], [0x012F]), wait=lambda _: None)
    assert [(r["event"], r["seq"]) for r in got["log"]] == [("myset_press", 1)] and got["log_lost"] == 0
    saved = json.loads((tmp_path / "taps-log.json").read_text())
    assert saved["cursor"] == [1, 0] and [r["seq"] for r in saved["records"]] == [1]


def _ev(name: str, **f: int | str) -> dict[str, object]:
    """A decoded record as the taps' log gives it (release_check.py's self-test form)."""
    if name == "myset_touch":
        mode = f.pop("mode")
        return {"event": name, "seq": 0, "args": {"what": f, "touch": {"mode": mode}}}
    if name == "myset_mode":
        return {"event": name, "args": {"mode": {"dial": f["dial"], "last": f["last"]}}}
    if name == "myset_list":
        return {"event": name, "seq": 0, "args": {"list": {"mode": f["mode"], "entry": f["entry"]}}}
    return {"event": name, "args": {"what": f}}


def test_tch_passes_the_five_taps_and_names_each_fault() -> None:
    """TCH of section 9: two rows picked, each loads its own Myset; a tap on P ends in P's stock choice."""
    good = [_ev("myset_screen", kind="open", mode=16),
            _ev("myset_touch", result="picked", code=42, cell=1, rows=4, mode=17), _ev("myset_screen", kind="choice", mode=17),
            _ev("myset_mode", dial=54, last=1),
            _ev("myset_touch", result="elsewhere", code=42, cell=0, rows=0, mode=17), _ev("myset_screen", kind="choice", mode=17),
            _ev("myset_touch", result="picked", code=42, cell=3, rows=4, mode=19), _ev("myset_screen", kind="choice", mode=19),
            _ev("myset_mode", dial=56, last=54),
            _ev("myset_touch", result="other_place", code=45, cell=0, rows=0, mode=19), _ev("myset_screen", kind="open", mode=19),
            _ev("myset_touch", result="other_place", code=45, cell=0, rows=0, mode=19), _ev("myset_screen", kind="choice", mode=9),
            _ev("myset_mode", dial=1, last=56)]
    assert envs.taps_tch(good) == ""
    assert "2 or more" in envs.taps_tch(good[:4] + good[9:])
    assert "stock choice" in envs.taps_tch(good[:9])
    wrong = list(good)
    wrong[2] = _ev("myset_screen", kind="choice", mode=16)
    assert "not the choice of mode 17" in envs.taps_tch(wrong)
    assert "a mode change before" in envs.taps_tch(good[:5] + [_ev("myset_mode", dial=54, last=54)] + good[5:])
    assert "2 or more" in envs.taps_tch([]) and "stock choice" in envs.taps_tch([])


def test_list_passes_the_marks_of_the_taps_and_names_each_fault() -> None:
    """LIST of section 9: the list marks the state with the cursor elsewhere, on, left and with none on, and a row
    picked with the cursor elsewhere loads its Myset."""
    pick = _ev("myset_touch", result="picked", code=42, cell=2, rows=4, mode=18)
    ok = [_ev("myset_mode", dial=1, last=0), _ev("myset_list", mode=9, entry=6), pick,
          _ev("myset_screen", kind="choice", mode=18), _ev("myset_list", mode=18, entry=3), _ev("myset_mode", dial=55, last=1),
          _ev("myset_list", mode=18, entry=6), _ev("myset_screen", kind="choice", mode=9),
          _ev("myset_mode", dial=1, last=55), _ev("myset_list", mode=9, entry=6)]
    assert envs.taps_list(ok) == ""
    assert "the list marks mode 16" in envs.taps_list(ok + [_ev("myset_list", mode=16, entry=6)])
    assert "while a Myset is on" in envs.taps_list(ok[:5] + ok[7:])
    assert "no row picked" in envs.taps_list([ok[0], _ev("myset_list", mode=9, entry=3), pick] + ok[3:])
    assert "with no Myset on" in envs.taps_list([])


def test_an_unset_clock_stops_the_session_before_any_script() -> None:
    """Release run 056: after a battery pull E01 answered no date, Time Lapse Settings was gray and IV's keys turned
    Flash RC Mode On. A set clock passes."""
    unset = "DateCtrl::getCurrentDateTime, -268435455\n0000/00/00 00:00:00\nAPI_ERROR_FAIL\n"
    assert "clock is not set" in envs.clock_unset(unset) and "0000/00/00 00:00:00 / API_ERROR_FAIL" in envs.clock_unset(unset)
    assert envs.clock_unset("DateCtrl::getCurrentDateTime, 0\n2026/12/06 22:23:43\nAPI_SUCCESS\n") == ""


def test_photo_has_a_shutter_budget() -> None:
    """Release run 056: PHOTO's shot was outside the session's budget (used 7, budget 6)."""
    assert envs.BUDGETS["photo"].shutter == 1


def test_time_at_the_usb_screen_is_not_live_view(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Release run 064: the flash's lit-screen question waited 10.8 h with the camera at its USB screen, and the
    session clock counted it as 648 live-view minutes. The block's time is kept apart, in the snapshot as such."""
    env = _env(FakeCamera(), tmp_path, monkeypatch)
    now = [60.0]
    monkeypatch.setattr(envs.time, "monotonic", lambda: now[0])
    env.started = 0.0
    assert env.snapshot()["live_view_min"] == 1.0

    with env.at_usb_screen():
        now[0] += 600
    now[0] += 60
    snap = env.snapshot()
    assert (snap["live_view_min"], snap["usb_screen_min"]) == (2.0, 10.0)
    assert env.owner_s() == 600  # the run's time budget leaves it out too
