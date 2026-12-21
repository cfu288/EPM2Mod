"""``epm2mod camera log``: the Debug Log rings read from a cursor, judged by ``--expect``, with no agent restart.

The ring is rebuilt from camera run 054 (.local/camera-queue/done/054-screen-baseline.log, webcam-13, CPU 0): its
last records, ending with usb_screen action 1 at t=25.3 s. The run's baseline read consumed that record, and check 1
then read "new since the last read" and printed a false CHECK FAIL.
"""

from __future__ import annotations

import contextlib
import io
import json
import struct
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakecam import FakeCamera  # noqa: E402

from epm2mod import camlink, cammovie, camrun, cli, paths, scriptlab  # noqa: E402
from epm2mod.eventlog import TIMER_MASK, load_dictionary  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
REPO = paths.RepoPaths(ROOT)
BUILD = "webcam-11"  # usb-screen-2, the spec of 054's usb_screen records
WORDS = load_dictionary(scriptlab.build_events(REPO, REPO.build(BUILD)))
SCREEN, LCD = 3861, 3848


def screen(action: int, gui: int = 0x6005, live_on: int = 0) -> tuple[int, int, int]:
    """A usb_screen record's event id and arguments."""
    return SCREEN, gui | action << 16 | live_on << 24, 0


def lcd(action: int, gui: int = 0x6005) -> tuple[int, int, int]:
    """A usb_lcd record's event id and arguments."""
    return LCD, gui | action << 16, 0


#: 054's records 17264-17272 (seq, time in s, record).
RUN_054 = [
    (17264, 5.1, lcd(1)),
    (17265, 5.1, lcd(2)),
    (17266, 5.1, lcd(2)),
    (17267, 5.4, lcd(2)),
    (17268, 5.4, lcd(2)),
    (17269, 5.4, lcd(2)),
    (17270, 13.3, screen(1)),
    (17271, 17.3, screen(9)),
    (17272, 25.3, screen(1)),
]


def ring(records: list[tuple[int, float, tuple[int, int, int]]]) -> bytes:
    """A RAM ring whose last records are ``records``, as log_put writes them (the timer counts down)."""
    slots = bytearray(camrun.RING_RECORDS * 16)
    for seq, seconds, (eid, a0, a1) in records:
        timer = (TIMER_MASK - int(seconds * 1e6)) & TIMER_MASK
        struct.pack_into("<HHIII", slots, (seq % camrun.RING_RECORDS) * 16, eid, seq & 0xFFFF, timer, a0, a1)
    written = records[-1][0] + 1 if records else 0
    return camrun.RING_MAGIC + struct.pack("<I", written) + bytes(24) + bytes(slots)


def camera(records: list[tuple[int, float, tuple[int, int, int]]]) -> FakeCamera:
    """The fake camera on webcam-11's label, its CPU 0 ring holding ``records``."""
    cam = FakeCamera()
    cam.usb = "mtp"
    cam.memory[cammovie.LABEL] = REPO.build(BUILD).label.encode("utf-16-le")  # type: ignore[union-attr]
    cam.memory[camrun.RINGS[0]] = ring(records)
    return cam


def run_cli(cam: FakeCamera, *argv: str) -> tuple[int, str, list[bool]]:
    """``camera log ARGV`` on ``cam``; the status, stdout, and the ``restart`` flag of each connect."""
    out, restarts = io.StringIO(), []

    def connect(allow: object, mode: str, restart: bool = True) -> object:
        restarts.append(restart)
        return cam.open(mode)

    with mock.patch.object(camlink, "connect", connect), contextlib.redirect_stdout(out), contextlib.redirect_stderr(
        io.StringIO()
    ):
        status = cli.main(["--project", str(ROOT), "camera", "log", *argv])
    return status, out.getvalue(), restarts


def test_a_check_from_its_cursor_sees_a_record_an_earlier_read_already_showed() -> None:
    """054 check 1: the baseline read showed action 1 at 25.3 s. The check from the cursor before it still passes,
    every time it is read: a read consumes nothing."""
    cam = camera(RUN_054)
    status, out, _ = run_cli(cam)  # the baseline
    assert status == 0 and "cursor: 17273:0" in out
    for _ in range(2):
        status, out, _ = run_cli(cam, "--since", "17272:0", "--expect", "usb_screen:1")
        assert status == 0, out
        assert "CHECK PASS: usb_screen:1 x1, 0 error records" in out
    # from the baseline's own cursor nothing is new: the check fails, as it should
    status, out, _ = run_cli(cam, "--since", "17273:0", "--expect", "usb_screen:1")
    assert status == cli.DIFFERS and "CHECK FAIL" in out


def test_expect_matches_the_action_and_fails_on_an_error_record() -> None:
    """Action 9 is there and action 3 is not (054 check 4 had only usb_lcd records); an error record fails it."""
    cam = camera(RUN_054)
    assert run_cli(cam, "--expect", "usb_screen:9")[0] == 0
    status, out, _ = run_cli(cam, "--expect", "usb_screen:3")
    assert status == cli.DIFFERS and "x0" in out
    error = next(i for i, e in WORDS.events.items() if e.level == "error")
    cam.memory[camrun.RINGS[0]] = ring(RUN_054 + [(17273, 26.0, (error, 0, 0))])
    status, out, _ = run_cli(cam, "--since", "17272:0", "--expect", "usb_screen:1", "--json")
    doc = json.loads(out)
    assert status == cli.DIFFERS and doc["check"] == "fail" and doc["cursor"] == "17274:0"


def test_a_ring_that_started_again_is_read_whole() -> None:
    """A cursor past the ring's count (RAM was clear at a start) reads every record the ring holds."""
    started = [(n, 0.8 + n, record) for n, (_, _, record) in enumerate(RUN_054[:3])]
    records, cursor, lost = camrun.read_log(camera(started).link(), WORDS, (17273, 0))
    assert [r["seq"] for r in records] == [0, 1, 2] and (cursor, lost) == ((3, 0), 0)


def test_the_read_never_restarts_the_agent_and_only_peeks() -> None:
    """054 check 4: the read restarted the agent during a webcam session. ``camera log`` connects with restart off
    and sends no shell line, live or read."""
    cam = camera(RUN_054)
    status, _, restarts = run_cli(cam, "--build", BUILD)
    assert status == 0 and restarts == [False]
    assert cam.connected is not None
    assert not [e for e in cam.connected.log if e[0] in ("shell", "live", "read")]
