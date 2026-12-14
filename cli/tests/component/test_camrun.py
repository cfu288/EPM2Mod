"""The cable runner (epm2mod.camrun) against the fake camera: the operations it sends, the log records it reads from
the RAM rings, and the verdicts camscript gives them."""

from __future__ import annotations

import struct

from fakecam import FakeCamera

from epm2mod import camrun, camscript, paths, scriptlab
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
    """A camera that never shows still live view runs no operation: status 5, as the card runner after 120 s."""
    camera = FakeCamera()  # 0x5300: MENU opens and closes the mode screen, never 0x5100
    link = camera.link()
    run, notes = camrun.run(link, source("  key OK\n  expect state == 0x5100 [A]\n"), FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.NO_LIVE_VIEW and run.results == {}
    assert "no still live view" in notes.stopped
    assert sum(x == ("shell", "ui key skey 137 1") for x in link.log) == camrun.MENU_PRESSES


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


def test_playback_opens_and_a_half_press_leaves_it() -> None:
    """e2e run 1 stopped at the playback key. Over the cable it opens playback (0x3000); the script's second playback
    press, which left the camera in playback over the cable, is sent as a half press, which gave live view."""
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
    assert sent == ["ui key skey 135 0", "ui key skey 135 1", "ui key skey 256 0", "ui key skey 256 1"]


def test_the_usb_screen_after_info_in_playback_gets_live_1() -> None:
    """Camera 2026-12-14: after INFO in playback the half press dropped our session to the USB screen (0x6005); live 1
    gave it back. The runner sends live 1 there and goes on in still live view."""
    camera = still()
    link = camera.link()
    test = source(
        "  shell ui key skey 135 0\n  shell ui key skey 135 1\n  key INFO\n"
        "  shell ui key skey 135 0\n  shell ui key skey 135 1\n  get 447\n  expect state == 0x5100 [A]\n"
    )
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert camscript.verdicts(test, run)[1] == {"A": camscript.PASS}
    assert 1 in link.lived and any("the USB screen: live 1" in x for x in notes.lines)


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
    link.read(0x9489, [])  # objsync: the root's grab files stay out of the MTP list, as on the camera
    assert not {"EPM2S6A.BIN", "EPM2S6B.BIN"} & set(link.handles.values())
