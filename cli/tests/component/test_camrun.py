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


def source(body: str) -> camscript.Test:
    """A parsed script with ``body`` as its one step."""
    return camscript.parse('test t\ncriteria A\nstep "s"\n' + body, FORM)


def test_keys_settings_and_gets_reach_the_camera() -> None:
    """A key, a set and a get go to the camera as the shell lines a hand and a menu would cause."""
    camera = FakeCamera()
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
    link = FakeCamera().link()
    test = source("  set 447 7\n  expect get 447 == 7 [A]\n")
    run, notes = camrun.run(link, test, FORM, WORDS, wait=lambda _: None)
    assert run.status == camrun.REFUSED and "allow-list refused" in notes.stopped
    assert not any(x[1].startswith("app Set_Camera") for x in link.log if x[0] == "shell")


def test_log_records_of_a_step_reach_its_expect() -> None:
    """A record the firmware writes during a step is matched by that step's ``expect event``."""
    camera = FakeCamera()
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
    camera = FakeCamera()
    camera.memory[camrun.RINGS[0]] = ring([])
    link = camera.link()
    rings = camrun.Rings(link, WORDS)
    head = camrun.RING_MAGIC + struct.pack("<I", camrun.RING_RECORDS + 10)
    camera.memory[camrun.RINGS[0]] = head + ring([])[8:]
    rings.poll()
    assert rings.lost == 10
