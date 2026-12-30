"""The cable runner (epm2mod.camrun) against the fake camera: the operations it sends, the log records it reads from
the RAM rings, and the verdicts camscript gives them."""

from __future__ import annotations

import struct

import pytest
from fakecam import FakeCamera

from epm2mod import camprim, camrun, camscript, paths, scriptlab
from epm2mod.eventlog import load_dictionary
from epm2mod.fileio import read_json

ROOT = paths.RepoPaths(paths.find_root())
FORM = camscript.Format.load(read_json(ROOT.location("script_tables")))
PINNED = ROOT.build(read_json(ROOT.root / "data" / "pinned-build.json")["build"].split("/")[-1][:-5])
WORDS = load_dictionary(scriptlab.build_events(ROOT, PINNED))


def ring(records: list[tuple[int, int, int]]) -> bytes:
    """A RAM ring that holds ``records`` (event id, arg0, arg1), as log_put writes them."""
    body = b"".join(
        struct.pack("<HHIII", eid, n, 1000 - n, a0, a1)
        for n, (eid, a0, a1) in enumerate(records)
    )
    head = camrun.RING_MAGIC + struct.pack("<I", len(records)) + bytes(24)
    return (head + body).ljust(32 + camrun.RING_RECORDS * 16, b"\0")


def still() -> FakeCamera:
    """The fake camera in still live view, as webcam-6 read in our session (camera 2026-12-14)."""
    camera = FakeCamera()
    camera.gui = camrun.STILL_LIVE_VIEW
    return camera


def source(body: str) -> camscript.Test:
    """A parsed script with ``body`` as its one step."""
    return camscript.parse('test t\ncriteria A\nstep "s"\n' + body, FORM)


def test_keys_settings_and_gets_reach_the_camera() -> None:
    """A key, a set and a get go to the camera as the shell lines a hand and a menu would cause."""
    camera = still()
    link = camera.link()
    test = source("  key MENU\n  set 447 1\n  expect get 447 == 1 [A]\n")
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    sent = [x[1] for x in link.log if x[0] == "shell"]
    assert sent[:2] == ["ui key skey 137 0", "ui key skey 137 1"]
    assert "app Set_CameraUserInfo 447 1" in sent and "app Set_CameraInfo 447 1" in sent
    assert run.status == 0 and notes.stopped == ""
    _, per = camscript.verdicts(test, run)
    assert per == {"A": camscript.PASS}


def test_a_refused_value_stops_the_run() -> None:
    """A set of a value the allow-list does not list sends nothing and ends the run with REFUSED."""
    link = still().link()
    test = source("  set 447 7\n  expect get 447 == 7 [A]\n")
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.REFUSED and "allow-list refused" in notes.stopped
    assert not any(x[1].startswith("app Set_Camera") for x in link.log if x[0] == "shell")


def test_log_records_of_a_step_reach_its_expect() -> None:
    """A record the firmware writes during a step is matched by that step's ``expect event``."""
    camera = still()
    eid = next(i for i, e in WORDS.events.items() if e.name == "myset_press")
    camera.memory[camrun.RINGS[0]] = ring([])
    link = camera.link()
    test = source("  key FN\n  expect event myset_press [A]\n")
    original = link.shell

    def shell(line: str) -> str:
        if line == "ui key skey 11 1":  # the press writes its record
            camera.memory[camrun.RINGS[0]] = ring([(eid, 0, 0)])
        return original(line)

    link.shell = shell  # type: ignore[method-assign]
    run, _ = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    _, per = camscript.verdicts(test, run)
    assert per == {"A": camscript.PASS}
    assert [e["event"] for e in run.events[test.ops[0].step]] == ["myset_press"]


def test_records_overwritten_between_reads_are_counted() -> None:
    """A ring that wrapped past the last read reports how many records it lost."""
    camera = still()
    camera.memory[camrun.RINGS[0]] = ring([])
    link = camera.link()
    rings = camrun.Rings(link, WORDS)
    head = camrun.RING_MAGIC + struct.pack("<I", camrun.RING_RECORDS + 10)
    camera.memory[camrun.RINGS[0]] = head + ring([])[8:]
    rings.poll()
    assert rings.lost == 10


SHOT = "  down HALF\n  wait 1\n  down FULL\n  wait 1\n  up FULL\n  up HALF\n  wait 1\n  key MENU\n  expect state == 0x5701 [A]\n"


def test_the_key_after_a_long_shot_waits_until_the_shot_is_recorded() -> None:
    """Run 061b: regression-lss's MENU presses ran while a 60" shot still showed 0x5101, and the walk chose A, not P.
    The runner waits after the shutter's release until the GUI leaves capture and the save ends."""
    camera = still()
    camera.capture_reads, camera.writing_reads = 40, 10
    link = camera.link()
    original, seen = link.shell, []

    def shell(line: str) -> str:
        if line == "ui key skey 137 0":  # MENU down
            seen.append((camera.capturing, camera.writing_left, len(camera.card)))
        return original(line)

    link.shell = shell  # type: ignore[method-assign]
    run, notes = camrun.run(link, source(SHOT), FORM, WORDS, wait=lambda _: None)
    assert run.status == 0, notes.stopped
    assert seen[0] == (0, 0, 2)
    assert any("the shot recorded after" in line for line in notes.lines)


def test_a_shot_that_never_ends_stops_the_wait_at_its_bound() -> None:
    """A camera that stays in capture holds the run for at most SHOT_WAIT s, then the script goes on."""
    camera = still()
    camera.capture_reads = 10**6
    run, notes = camrun.run(camera.link(), source(SHOT), FORM, WORDS, wait=lambda _: None)
    assert f"5 the shot recorded after {camrun.SHOT_WAIT:g} s" in notes.lines


def test_a_run_left_in_a_menu_starts_from_still_live_view() -> None:
    """e2e run 1: release-1 stopped on the mode screen (0x5701) and release-2's PRE failed there. The runner presses
    MENU back to still live view first, as the card runner's end does, so PRE sees 0x5100."""
    camera = still()
    camera.gui, camera.under_menu = 0x5701, 0x5100
    test = camscript.parse(
        'test t\ncriteria PRE\nstep "s"\n  get 447\n  expect state == 0x5100 [PRE]\n', FORM
    )
    run, notes = camrun.run(camera.link(), test, FORM, WORDS, wait=lambda _: None)
    assert notes.lines[0] == "start: 1 MENU presses, state 0x5100"
    assert camscript.verdicts(test, run)[1] == {"PRE": camscript.PASS}


def test_no_still_live_view_ends_the_run_with_the_card_runners_status_5() -> None:
    """A camera that never shows still live view runs no operation: status 5, as the card runner."""
    camera = FakeCamera()  # 0x5300: MENU opens and closes the mode screen, never 0x5100
    link = camera.link()
    run, notes = camrun.run(link, source("  key OK\n  expect state == 0x5100 [A]\n"), FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.NO_LIVE_VIEW and run.results == {}
    assert "no still live view" in notes.stopped
    assert sum(x == ("shell", "ui key skey 137 1") for x in link.log) == 2


def test_a_screen_grab_is_written_over_mtp_in_each_run() -> None:
    """e2e run 1: release-1 stopped at its first screen grab, so 30 criteria had NO RECORD. Over MTP the grab is sent
    as the card runner sends it, its file is on the card and its status proves GRB; the next run on the same link may
    write the same grab file again, as each card run does."""
    camera = still()
    link = camera.link()
    test = source(
        "  shell file cd /\n  shell file memdump EPM2S6A.BIN be1f4200 2150400\n  expect ret == 0 [A]\n"
    )
    for _ in range(2):
        run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
        assert run.status == 0, notes.stopped
        assert camscript.verdicts(test, run)[1] == {"A": camscript.PASS}
    assert len(camera.card["EPM2S6A.BIN"]) == 2150400


def test_playback_opens_and_live_1_leaves_it() -> None:
    """e2e run 1 stopped at the playback key. Over the cable it opens playback (0x3000); the script's second playback
    press, which left the camera in playback over the cable, is sent as live 1, which gave live view."""
    camera = still()
    link = camera.link()
    test = source(
        "  shell ui key skey 135 0\n  shell ui key skey 135 1\n  get 447\n  expect state == 0x3000 [A]\n"
        "  shell ui key skey 135 0\n  wait 0.3\n  shell ui key skey 135 1\n  get 447\n  expect state == 0x5100 [A]\n"
    )
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == 0, notes.stopped
    assert camscript.verdicts(test, run)[1] == {"A": camscript.PASS}
    sent = [x[1] for x in link.log if x[0] == "shell" and "skey" in x[1]]
    assert sent == ["ui key skey 135 0", "ui key skey 135 1"] and 1 in link.lived


def test_release_3_line_107_leaves_playback_after_info() -> None:
    """The Mac, 018 and 028 (2026-12-15), release-3 lines 70-107: the playback press opened playback (0x5100, 0x0002,
    0x3000), three INFO presses, then a playback press at 0x3000 sent as a half press left the GUI at 0x3000, and so
    did 127 s of half presses at the run's end; live 1 gave 0x5100. The fake replays those states: the press at line
    107 goes out as live 1, and the walk to RAW Data Edit starts from still live view."""
    camera = still()
    link = camera.link()
    info = "  key INFO\n  wait 2\n"
    test = source(
        "  shell ui key skey 135 0\n  wait 0.3\n  shell ui key skey 135 1\n  wait 3\n"
        + info * 3
        + "  get 447\n  shell ui key skey 135 0\n  wait 0.3\n  shell ui key skey 135 1\n  wait 2\n"
        "  get 447\n  expect state == 0x5100 [A]\n"
    )
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == 0, notes.stopped
    assert camscript.verdicts(test, run)[1] == {"A": camscript.PASS}, notes.lines
    states = [hex(run.results[i].state) for i in sorted(run.results)]
    assert states[4:12] == ["0x3000"] * 8  # INFO on the print screen, as on the camera
    sent = [x[1] for x in link.log if x[0] == "shell" and "skey" in x[1]]
    assert "ui key skey 256 0" not in sent and sent.count("ui key skey 135 0") == 1


def test_a_half_press_does_not_leave_the_fake_playback() -> None:
    """The fake keeps the camera's state: on the print screen over playback a half press leaves the GUI at 0x3000 (028),
    so a runner that went back to the half press fails here."""
    camera = still()
    link = camera.link()
    for line in ("ui key skey 135 0", "ui key skey 135 1", "ui key skey 4613 0", "ui key skey 4613 1"):
        link.shell(line)
    link.shell("ui key skey 256 0")
    link.shell("ui key skey 256 1")
    assert camera.gui == camrun.PLAYBACK_STATE
    state, presses = camrun.to_live_view(link, lambda _: None, camrun.PACE)
    assert (state, presses) == (camrun.STILL_LIVE_VIEW, 0)


def test_live_view_that_starts_gets_no_menu_press() -> None:
    """081 on the Mac: MENU within 1 s of live 1 (0x0002, 0x5000) opened a menu that the caller did not expect."""
    camera = still()
    camera.gui, camera.start_reads = camrun.USB_SCREEN, 30  # longer than the wait after live 1
    link = camera.link()
    assert camrun.to_live_view(link, lambda _: None, camrun.PACE) == (camrun.STILL_LIVE_VIEW, 0)
    assert link.lived == [1]


@pytest.mark.parametrize("depth", [0, 5])
def test_a_menu_that_closes_late_is_not_opened_again(depth: int) -> None:
    """086 on the Mac: the state still said menu after MENU had closed it, and each second press opened the menu again. An even
    number of them ended in the menu, for the rest of ``LIVE_WAIT``."""
    camera, waits = still(), []
    link = camera.link()
    camera.menu_key(camprim.Key.MENU)
    camera.menu_depth, camera.menu_reads = depth, 2
    assert camrun.to_live_view(link, waits.append, camrun.PACE) == (camrun.STILL_LIVE_VIEW, 2 if depth else 1)
    assert camera.gui == camrun.STILL_LIVE_VIEW and sum(waits) < 5


def test_the_screen_that_only_a_restart_leaves_costs_no_wait() -> None:
    camera, waits = still(), []
    camera.gui = camrun.REMOVE_CABLE
    assert camrun.to_live_view(camera.link(), waits.append, camrun.PACE) == (camrun.REMOVE_CABLE, 0)
    assert waits == []


@pytest.mark.parametrize("state", camrun.NO_MENU)
def test_a_screen_that_menu_does_not_leave_costs_one_press(state: int) -> None:
    camera, waits = still(), []
    camera.gui, camera.menu_key = state, lambda *_: None
    assert camrun.to_live_view(camera.link(), waits.append, camrun.PACE) == (state, 1)
    assert sum(waits) < 5


@pytest.mark.parametrize("state", camrun.NO_MENU)
def test_a_screen_that_the_menu_comes_back_to_costs_two_presses(state: int) -> None:
    """113 on the Pi: MENU opened the menu (0x5701) and closed it again, eight times, and then ``LIVE_WAIT`` ran out."""
    camera, waits = still(), []

    def menu(*_: object) -> None:
        camera.gui = state if camera.gui == 0x5701 else 0x5701

    camera.gui, camera.menu_key = state, menu
    assert camrun.to_live_view(camera.link(), waits.append, camrun.PACE) == (state, 2)
    assert sum(waits) < 5


def test_the_usb_screen_from_playback_ends_the_run() -> None:
    """e2e run 2, release-3: OK in playback dropped the session to the USB screen; after live 1 the script's RAW Data
    Edit keys landed in live view and changed settings. The runner gives the session back and ends the run there."""
    camera = still()
    link = camera.link()
    test = source(
        "  shell ui key skey 135 0\n  shell ui key skey 135 1\n  key OK\n  key DOWN\n  key OK\n"
        "  expect state == 0x5100 [A]\n"
    )
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.REFUSED and notes.stopped_op == 2
    assert "dropped to the USB screen from state 0x3000" in notes.stopped
    sent = [x[1] for x in link.log if x[0] == "shell" and "skey" in x[1]]
    assert "ui key skey 6 1" not in sent and sent.count("ui key skey 4 1") == 1  # no DOWN, no second OK
    assert camera.gui == camrun.STILL_LIVE_VIEW


def camera_part(body: str) -> camscript.Test:
    """A parsed script whose one step is camera-only, with ``body`` as its lines."""
    return camscript.parse('test t\ncriteria A\nstep "s"\n  camera-only "the menu path"\n' + body, FORM)


def test_a_walk_reaches_raw_data_edit_by_the_playback_menu() -> None:
    """OK in playback opens the USB screen with the cable in (LUT check dry walk 2, e2e run 2). The walk goes from live
    view by MENU, SETUP, the Playback Menu's Edit and Sel. Image to RAW Data Edit's list, from any remembered tab and
    row, and every screen on the way is the menu's."""
    from epm2mod import camrecipes

    assert set(camrecipes.WALKS) == set(camscript.WALKS)
    for tab, row in ((0, 3), (2, 4), (1, 255)):
        camera = still()
        camera.tab, camera.row = tab, row
        link = camera.link()
        test = camera_part("  walk raw-data-edit\n  expect state == 0x5701 [A]\n")
        run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
        assert run.status == 0, notes.stopped
        assert camscript.verdicts(test, run)[1] == {"A": camscript.PASS}
        assert (camera.tab, camera.row) == (2, 2)
        assert any("OK: RAW Data Edit's list" in x for x in notes.lines)
        assert 0x6005 not in [x[1] for x in link.log if x[0] == "gui"]


def test_a_walk_that_meets_another_screen_ends_the_run() -> None:
    """A menu path whose screen is not the menu's (here: the camera stays in live view) presses no further key."""
    camera = still()
    camera.menu_key = lambda code: None  # type: ignore[method-assign]
    link = camera.link()
    run, notes = camrun.run(link, camera_part("  walk raw-data-edit\n  key OK\n  expect state == 0x5100 [A]\n"), FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.REFUSED and "the menu path stopped" in notes.stopped
    assert [x[1] for x in link.log if x[0] == "shell" and "skey 4 " in x[1]] == []


def test_a_set_writes_the_current_value_then_the_stored_one() -> None:
    """The card runner's set: 0x7E67F882 (current), then 0x7E67FC78 (stored); the cable runner wrote them the other
    way round in run 1."""
    link = still().link()
    camrun.run(link, source("  set 447 1\n  expect get 447 == 1 [A]\n"), FORM, WORDS, wait=lambda _: None)
    sent = [x[1] for x in link.log if x[0] == "shell" and "Set_Camera" in x[1]]
    assert sent == ["app Set_CameraInfo 447 1", "app Set_CameraUserInfo 447 1"]


def test_a_screen_grab_is_read_back_by_peek() -> None:
    """e2e run 2: HLP and STK said "EPM2S6A/7A.BIN not read back": the grabs were on the card (the free bytes dropped)
    but the MTP list holds no root file, even after objsync. The runner reads each grab's range by peek: an uncached
    address as it is, a cached one (part B) at its uncached view, a part over peek's 2 MiB (part E) in pieces."""
    camera = still()
    a, b, e = bytes(range(256)) * 8400, b"\x07" * 1184, bytes([1, 2, 3]) * 1048576
    camera.memory = {0xBE1F4200: a, 0xA05AFAF4: b, 0xBD73E000: e}
    link = camera.link()
    test = source(
        "  shell file cd /\n"
        "  shell file memdump EPM2S6A.BIN be1f4200 2150400\n  expect ret == 0 [A]\n"
        "  shell file memdump EPM2S6B.BIN 605afaf4 1184\n  expect ret == 0 [A]\n"
        "  shell file memdump EPM2S1E.BIN bd73e000 3145728\n  expect ret == 0 [A]\n"
    )
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == 0, notes.stopped
    assert notes.grabs == {"EPM2S6A.BIN": a, "EPM2S6B.BIN": b, "EPM2S1E.BIN": e}
    link.guard.new_run()
    camera.card.clear()
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None, grabs_to_card=False)
    assert run.status == 0 and set(notes.grabs) == {"EPM2S6A.BIN", "EPM2S6B.BIN", "EPM2S1E.BIN"}
    assert not camera.card, "a grab read from RAM alone writes no card file"
    link.read(0x9489, [])  # objsync: the root's grab files stay out of the MTP list, as on the camera
    assert not {"EPM2S6A.BIN", "EPM2S6B.BIN"} & set(link.handles.values())


def ok_in_playback(source: str) -> list[int]:
    """The lines of a script that press OK while playback is open: the playback key opens it, and a half press, a
    MENU key or a walk is the script leaving it (the key pressed there again leaves it open, camera 2026-12-14)."""
    hits, playback = [], False
    for n, raw in enumerate(source.splitlines(), 1):
        line = raw.split("#")[0].split()
        if line[:5] == ["shell", "ui", "key", "skey", "135"] and line[5:] == ["1"]:
            playback = True
        elif line[:1] == ["walk"] or line == ["down", "HALF"] or (line[:1] == ["key"] and "MENU" in line):
            playback = False
        elif playback and (
            (line[:1] == ["key"] and "OK" in line) or line == ["shell", "ui", "key", "skey", "4", "1"]
        ):
            hits.append(n)
    return hits


def test_no_script_presses_ok_in_playback() -> None:
    """With the cable in, OK in playback opens the USB screen 0x6005 and the run ends there (e2e run 2: release-3,
    then regression-shipped at its line 165). A script opens RAW Data Edit by ``walk raw-data-edit`` instead."""
    assert ok_in_playback('step "s"\n  shell ui key skey 135 1\n  key INFO\n  key OK\n') == [4]
    scripts = sorted((ROOT.root / "tools").glob("*.src"))
    assert scripts
    assert {s.name: ok_in_playback(s.read_text()) for s in scripts if ok_in_playback(s.read_text())} == {}


def test_the_menu_home_puts_the_remembered_place_back_on_shooting_menu_1() -> None:
    """e2e run 2 rerun: regression-shipped's walk left the full menu at the Playback Menu's Edit, and stress-1's key
    paths then went wrong (the same in the emulator). From any remembered tab and row, ``to_menu_home`` leaves the
    place on Shooting Menu 1's tab and the camera in live view."""
    from epm2mod import camrecipes

    for tab, row in ((2, 2), (1, 4), (0, 3), (0, 255)):
        camera = still()
        camera.tab, camera.row = tab, row
        link = camera.link()
        camrecipes.to_menu_home(camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None))
        assert (camera.tab, camera.row, camera.gui) == (0, 255, camrun.STILL_LIVE_VIEW)
