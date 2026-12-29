"""The cable runner: run a camera script (``camscript``) over the USB cable in USB mode MTP, with no card file and no
power cycle, and judge it as the card runner's log is judged.

The card runner (a developer tool in the firmware) runs a compiled script from the card after a start. The cable
runner runs the same operations from the computer while our MTP session holds live view: keys and the shutter halves
by ``ui key skey``, settings by ``app Set_Camera(User)Info``, reads by ``app Get_CameraInfo`` and the GUI state by
peek. It reads the Debug Log from the camera's RAM rings after each operation, so the ``expect event`` lines see the
same records as on the card. ``camscript.verdicts`` then gives the verdict per criterion.

The card runner's own conditions are kept: it starts only in still live view (GUI state 0x51xx, waiting at most
120 s: ``LIVE_WAIT``, status 5 otherwise), and it ends by pressing MENU until still live view (at most
``MENU_PRESSES``; gen/card-runner/runner.s and end.s). Over the cable a run may start where an earlier one stopped, so
``to_live_view`` does both before the first operation and after the last (or after a stop): it waits while a shot is
under way (0x51xx other than 0x5100), leaves playback (0x3xxx) with ``live 1`` (``leave_playback``), gives our session
back with ``live 1`` on the USB screen (0x6005), and presses MENU on any other screen. A ``set`` writes the current value,
then the stored one, as the card runner does (0x7E67F882, then 0x7E67FC78).

A screen grab (``file memdump EPM2S...``) is written over MTP as on the card (the guard allows it on an MTP link).
The camera's MTP object list holds no file of the card's root, not even after objsync (e2e camera run 2, 2026-12-14:
the free bytes dropped by the grabs' size, the list kept its 29 objects, and EPM2LOOK.BIN, which Load Looks applied,
was never in it), so the runner reads each grab's range with peek after its memdump (``Transcript.grabs``).
The playback key (``ui key skey 135``) opens playback over the cable, but the camera puts its print screen ("Cannot
Print", Cancel, PC/Custom Print) over it: the screen copies of webcam-7, webcam-15 and webcam-17 show it at every
playback stop, and stock 1.6 does the same in the emulator. The GUI state stays 0x3000. INFO, a playback press and a half
press do nothing there (lut camera-check run 2; the Mac, 018 and 028, 2026-12-15: 127 s of half presses), LEFT opens
``REMOVE_CABLE`` and OK the USB screen. So a script cannot see playback's displays over the cable; the card runner, with
no cable in, can. ``live 1`` goes to still live view. So every playback press that a line sends
while the camera is in playback is sent as ``live 1`` instead. When our session drops to the USB screen (0x6005),
``live 1`` gives it back (2026-12-14): the runner does that after any operation that lands there. When the operation started on
another screen than still live view and was not that leave (e2e run 2: OK in playback), the script's screen is
gone: the run ends there with ``REFUSED``, so its next keys do not change settings in live view. Any line that the
allow-list refuses ends the run with ``REFUSED`` and the line. A ``walk`` line takes its menu path (``camrecipes.WALKS``): RAW Data Edit
by the Playback Menu, as OK in playback opens the USB screen; a screen that is not the menu's ends the run too.
``expect ret`` comes from the status a ``file`` line prints, and has no value for other lines (NO RECORD).
After each shutter release the runner waits until the shot is recorded (``recording``, at most ``SHOT_WAIT``): a
fixed wait in the script went out of step on a long shot (run 061b, 2026-12-23).
"""

from __future__ import annotations

import re
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import camprim, camrecipes
from .camlink import PEEK_MAX, Transport
from .camscript import Format, Result, Run, Test
from .eventlog import Dictionary, decode

#: The Debug Log's two RAM rings, one per processor: a 32-byte header (+0 "EPL1", +4 the records written since the
#: ring started), then 512 records of 16 bytes (the log menu's spec generator, RING0 and RING1, uncached view).
RINGS = (0xBE4F9000, 0xBE4FB020)
RING_RECORDS = 512
RING_MAGIC = b"EPL1"
#: The card runner's default wait after each key (camscript: ``pace``), seconds.
PACE = 0.3
#: The time a key is held down, seconds (the recipes' KEY_GAP is the same order).
HOLD = 0.1
#: The status of a run that the cable runner stopped: a refused line, a lost link or a lost screen (the card runner's
#: 0 is a run that ended).
REFUSED = 1
#: The card runner's status when still live view did not show within ``LIVE_WAIT`` s.
NO_LIVE_VIEW = 5
#: The card runner's longest wait for still live view at the start (runner.s: 1200 times 100 ms).
LIVE_WAIT = 120.0
#: The most MENU presses back to still live view (end.s), and still live view itself.
MENU_PRESSES = 8
STILL_LIVE_VIEW = 0x5100
#: How long a menu that a MENU press closed can still show its GUI state, seconds (at most 1.33 s in 885 exits of the camera
#: runs until 2026-12-26). Another press in that time opens the menu again.
MENU_LAG = 1.5
#: How often ``to_live_view`` reads the GUI state while a shot is under way, seconds.
POLL = 0.5
#: The longest wait for still live view after ``live 1`` leaves playback, seconds (028: within 6 s).
LEAVE_WAIT = 10.0
#: The longest wait for a shot to be recorded after the shutter's release, seconds: a 60" exposure (Lowest S/S Setting
#: 60"), its Noise Reduction dark frame of the same length and the card write (run 061b, 2026-12-23: a RAW at LV -0.4
#: took 5 s, at LV 3.6 0.3 s).
SHOT_WAIT = 150.0
#: A screen grab's line (the suite reads its files back), and the playback key's.
GRAB = re.compile(r"file memdump (EPM2S[1-9][A-I]\.BIN) ([0-9a-f]{8}) (\d+)")
PLAYBACK = re.compile(r"ui key skey 135 [01]")
#: Playback's GUI state on every playback screen (lab, webcam-5; camera 2026-12-14 over the cable), and the USB
#: screen, where our session has dropped (camera 2026-12-14, after INFO in playback and a half press).
PLAYBACK_STATE, USB_SCREEN = 0x3000, 0x6005
#: The GUI states while the camera starts live view (081 on the Mac, 2026-12-26: 0x0002 or 0x5000, within 1 s of ``live 1``).
#: A MENU press then opens a menu that nobody expects.
STARTING = (0x0002, 0x5000)
#: The screen that says to remove the USB cable (Cancel on the print screen). In the firmware only the cable's removal
#: leaves it; over the cable only a restart does (074, 2026-12-26: ``prm psave 8`` and ``file reboot``).
REMOVE_CABLE = 0x600B
#: Movie mode's live view and interval shooting's wait for the shutter button. MENU does not leave them: each of five camera
#: cases waited ``LIVE_WAIT`` there (104, 2026-12-29).
NO_MENU = (0x5300, 0x5B00)


class Rings:
    """The Debug Log records of both RAM rings since ``start``: each poll adds the records written since the last."""

    def __init__(self, link: Transport, words: Dictionary) -> None:
        """Remember where each ring is now; later polls give only newer records."""
        self.link, self.words = link, words
        self.seen = [self._count(a) for a in RINGS]
        self.lost = 0

    def _count(self, address: int) -> int:
        """The ring's record count (0 when the ring has not started)."""
        head = camprim.peek(self.link, address, 8)
        return struct.unpack_from("<I", head, 4)[0] if head[:4] == RING_MAGIC else 0

    def poll(self) -> list[dict[str, Any]]:
        """The decoded records written since the last poll, both processors."""
        blocks = b""
        for cpu, address in enumerate(RINGS):
            ring = camprim.peek(self.link, address, 32 + RING_RECORDS * 16)
            written = (
                struct.unpack_from("<I", ring, 4)[0] if ring[:4] == RING_MAGIC else 0
            )
            first = max(self.seen[cpu], written - RING_RECORDS)
            self.lost += first - self.seen[cpu]  # overwritten before this poll
            records = [
                ring[32 + (n % RING_RECORDS) * 16 :][:16] for n in range(first, written)
            ]
            for i in range(
                0, len(records), 30
            ):  # the file's blocks: 30 records each (eventlog)
                chunk = records[i : i + 30]
                head = b"EPLG" + bytes([1, 16, cpu, 32]) + self.words.build_id
                head += struct.pack("<IIII", first + i, len(chunk), 0, 1)
                blocks += (head + b"".join(chunk)).ljust(512, b"\0")
            self.seen[cpu] = written
        return [r for r in decode(blocks, self.words) if "event" in r] if blocks else []


def read_log(
    link: Transport, words: Dictionary, since: tuple[int, int] = (0, 0)
) -> tuple[list[dict[str, Any]], tuple[int, int], int]:
    """Read the Debug Log records that both rings still hold from the cursor ``since`` on. Reads only, keeps nothing.

    A cursor is each ring's record count at an earlier read. Camera run 054 read "new since the last read" and lost
    check 1: the baseline read had already taken the record the check looked for. Each check reads from one cursor.
    A ring whose count is below the cursor started again (RAM was clear): it is read whole.

    Returns:
        The decoded records, the cursor at this read, and the records the rings overwrote after ``since``.
    """
    rings = Rings(link, words)
    rings.seen = [s if s <= n else 0 for s, n in zip(since, rings.seen)]
    records = rings.poll()
    return records, (rings.seen[0], rings.seen[1]), rings.lost


def parse_cursor(text: str) -> tuple[int, int]:
    """The cursor ``A:B`` that ``camera log`` prints (each ring's record count).

    Raises:
        ValueError: not two numbers joined by a colon.
    """
    first, _, second = text.partition(":")
    return int(first), int(second)


def action_of(record: dict[str, Any]) -> int | None:
    """The record's ``action`` field (``args.action``, or ``action`` in a split argument), or None."""
    for value in record.get("args", {}).values():
        if isinstance(value, dict) and "action" in value:
            return int(value["action"])
    action = record.get("args", {}).get("action")
    return None if action is None else int(action)


def expect_log(
    records: list[dict[str, Any]], event: str, action: int | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Judge ``records`` for ``camera log --expect``: it passes when the first list is not empty and the second is.

    Returns:
        The records of ``event`` (with that ``action`` when given), and the error records.
    """
    hits = [
        r
        for r in records
        if r["event"] == event and (action is None or action_of(r) == action)
    ]
    return hits, [r for r in records if r.get("level") == "error"]


@dataclass
class Transcript:
    """What the cable runner did: one line per operation, and the reason it stopped early."""

    lines: list[str] = field(default_factory=list)
    stopped: str = ""
    #: the operation the run stopped at, when it stopped early
    stopped_op: int | None = None
    #: each screen grab's bytes by file name, read with peek after its memdump wrote the file
    grabs: dict[str, bytes] = field(default_factory=dict)


def read_ram(link: Transport, address: int, length: int) -> bytes:
    """The ``length`` bytes from ``address`` that ``file memdump`` writes, by peek in pieces of ``camlink.PEEK_MAX``.

    An address in the cached view (0x40000000-0x7FFFFFFF) is read at its uncached view, 0x40000000 higher, as the
    muxer's tables are (cammovie). shortcut: a line still in the data cache reads its older RAM copy; compare with the
    card file (Storage mode) if a cached part differs from the emulator's.
    """
    if 0x40000000 <= address < 0x80000000:
        address += 0x40000000
    return b"".join(
        camprim.peek(link, a, min(PEEK_MAX, address + length - a))
        for a in range(address, address + length, PEEK_MAX)
    )


def to_live_view(
    link: Transport, wait: Callable[[float], None], pace: float
) -> tuple[int, int]:
    """Bring the camera to still live view (0x5100) as the card runner's start and end do: wait while a shot is under
    way (0x51xx) or live view starts (``STARTING``), leave playback and the USB screen (``leave_playback``), press MENU
    from any other screen (at most ``MENU_PRESSES``), for at most ``LIVE_WAIT`` s of waits. From ``REMOVE_CABLE`` it
    returns at once: only a restart (``camrecipes.restart_camera``) leaves that screen. From ``NO_MENU`` it returns after
    one MENU press that changes nothing.

    Returns:
        The GUI state at the end and the MENU presses sent.
    """
    waited, presses = 0.0, 0
    while (state := camprim.gui_state(link)) != STILL_LIVE_VIEW and waited < LIVE_WAIT:
        if state == REMOVE_CABLE:
            break
        if in_playback(state) or state == USB_SCREEN:
            waited += leave_playback(link, wait)
        elif (
            state >> 8 != STILL_LIVE_VIEW >> 8
            and state not in STARTING
            and presses < MENU_PRESSES
        ):
            _press(link, camprim.Key.MENU, wait)
            presses += 1
            wait(pace)
            lag = pace
            while lag < MENU_LAG and camprim.gui_state(link) == state:
                wait(POLL)
                lag += POLL
            waited += lag + HOLD
            if state in NO_MENU and camprim.gui_state(link) == state:
                break
        else:
            wait(POLL)
            waited += POLL
    return state, presses


def in_playback(state: int) -> bool:
    """Whether the GUI state is a playback screen (0x3xxx)."""
    return state >> 12 == PLAYBACK_STATE >> 12


def leave_playback(link: Transport, wait: Callable[[float], None]) -> float:
    """Leave playback or the USB screen for still live view: ``live 1``, then wait until still live view shows (at most
    ``LEAVE_WAIT``); return the seconds waited.

    With the cable in, playback is under the camera's print screen, where a playback press, INFO and a half press do
    nothing (018 and 028 on the Mac; the reason: emulator, 2026-12-26); ``live 1`` leaves it (018, and 028's next
    script: 0x5000 at once, 0x5100 within 6 s)."""
    camprim.live(link, 1)
    waited = 0.0
    while waited < LEAVE_WAIT:
        wait(POLL)
        waited += POLL
        if camprim.gui_state(link) == STILL_LIVE_VIEW:
            break
    return waited


def recording(link: Transport) -> bool:
    """Whether a shot is still under way: the GUI shows capture (0x51xx other than still live view, 0x5101 during the
    60" shot of run 061b) or the camera writes to the card."""
    state = camprim.gui_state(link)
    capturing = state >> 8 == STILL_LIVE_VIEW >> 8 and state != STILL_LIVE_VIEW
    return capturing or camprim.media_writing(link)


def _press(link: Transport, key: camprim.Key, wait: Callable[[float], None]) -> None:
    """One press and release of ``key``."""
    camprim.ui_key(link, key, 0)
    wait(HOLD)
    camprim.ui_key(link, key, 1)


def run(
    link: Transport,
    test: Test,
    form: Format,
    words: Dictionary,
    wait: Callable[[float], None] = time.sleep,
    on_op: Callable[[int], None] = lambda _: None,
    grabs_to_card: bool = True,
) -> tuple[Run, Transcript]:
    """Run the script ``test`` over the cable; return the run's records (for ``camscript.verdicts``) and a transcript.

    Args:
        link: An open MTP link whose session holds live view (``camrecipes.start_shooting``).
        test: The parsed source (``camscript.parse``).
        form: The script tables, for the key names in the transcript.
        words: The event dictionary of the build on the camera, to decode the rings.
        wait: Sleeps; a test passes a fake.
        on_op: Called with each operation's number before it runs (the side-effect samples mark the phases).
        grabs_to_card: False: a screen grab is only read from RAM. Its card file could not be deleted over the cable.

    Returns:
        The run: a Result per operation (the GUI state before it, the value of a get, the answer of a shell line),
        the log events of each step, the end state and status 0, or ``REFUSED`` with the reason in the transcript.

    Raises:
        UnavailableError: the link failed.
    """
    names = {v: k for k, v in form.names.items()}
    out, notes = Run(), Transcript()
    rings = Rings(link, words)
    pace = PACE
    link.guard.new_run()  # each script's screen grabs and memdump, as each card run's
    state, presses = to_live_view(link, wait, pace)
    notes.lines.append(f"start: {presses} MENU presses, state 0x{state:04x}")
    if state != STILL_LIVE_VIEW:
        notes.stopped = f"no still live view (0x5100): state 0x{state:04x}"
        notes.stopped_op = 0
        out.status = NO_LIVE_VIEW
        return out, notes
    step, leaving = -1, False
    # the shutter halves held down, and whether the full press went down while they were
    held: set[int] = set()
    shot = False
    for i, op in enumerate(test.ops):
        if op.step != step:
            step = op.step
            out.events.setdefault(step, [])
        on_op(i)
        result = Result(state=camprim.gui_state(link))
        out.results[i] = result
        try:
            if op.kind == "pace":
                pace = op.args[0] / 1000
            elif op.kind == "wait":
                wait(op.args[0] / 1000)
            elif op.kind == "key":
                _press(link, camprim.Key(op.args[0]), wait)
                wait(pace)
            elif op.kind in ("down", "up"):
                camprim.ui_key(
                    link, camprim.Key(op.args[0]), 0 if op.kind == "down" else 1
                )
                if op.kind == "down":
                    held.add(op.args[0])
                    shot = shot or op.args[0] == camprim.Key.SHUTTER_FULL
                else:
                    held.discard(op.args[0])
                if shot and not held:
                    # a fixed wait went out of step on a long shot (run 061b: release-3's dark-room RAW, and
                    # regression-lss's MENU presses during a 60" shot): wait until the shot is recorded
                    shot, waited = False, 0.0
                    while recording(link) and waited < SHOT_WAIT:
                        wait(POLL)
                        waited += POLL
                        out.events[step] += rings.poll()
                    notes.lines.append(f"{i} the shot recorded after {waited:g} s")
            elif op.kind in ("set", "setc"):
                info, value = op.args
                camprim.set_setting(link, info, value, stored=False)
                if op.kind == "set":
                    camprim.set_setting(link, info, value, stored=True)
            elif op.kind == "get":
                result.value = camprim.get_setting(link, op.args[0], stored=False)
            elif op.kind == "walk":
                camrecipes.WALKS[op.args[0]](_walk_cam(link, wait, notes, i))
            elif (
                op.kind == "shell"
                and PLAYBACK.fullmatch(op.args[0])
                and (
                    leaving
                    or (in_playback(result.state or 0) and op.args[0].endswith(" 0"))
                )
            ):
                # a playback press in playback, judged at its down line (the down opens playback before the release
                # line: e2e run 2, 018): live 1 leaves instead, and the press's release line sends nothing
                if op.args[0].endswith(" 0"):
                    leave_playback(link, wait)
                    leaving = True
                    result.answer = "sent as live 1: playback key in playback"
                else:
                    leaving = False
                    result.answer = "not sent: live 1 left playback"
            elif op.kind == "shell":
                grab = GRAB.fullmatch(op.args[0])
                if grab and not grabs_to_card:
                    data = read_ram(link, int(grab[2], 16), int(grab[3]))
                    result.answer = f"read from RAM, {len(data)} bytes, no card file"
                    result.ret, notes.grabs[grab[1]] = 0, data
                    notes.lines.append(f"{i} {result.answer}")
                    continue
                result.answer = camprim.shell(link, op.args[0])
                # the card runner's return value of a line; over the cable, the status a `file` line prints
                # (inferred: `file memdump` answers "status = 0x0000" when it wrote the dump)
                status = re.search(r"status = 0x([0-9A-Fa-f]+)", result.answer)
                result.ret = int(status.group(1), 16) if status else None
                if grab and result.ret == 0:
                    notes.grabs[grab[1]] = read_ram(
                        link, int(grab[2], 16), int(grab[3])
                    )
        except (PermissionError, camrecipes.WalkError) as error:
            why = (
                "the camera shell's allow-list refused it"
                if isinstance(error, PermissionError)
                else "the menu path stopped"
            )
            notes.stopped = f"line {op.line}: {why} ({error})"
            notes.stopped_op = i
            out.status = REFUSED
            out.events[step] += rings.poll()
            _end(link, wait, pace, notes)
            return out, notes
        what = (
            names.get(op.args[0], op.args[0])
            if op.kind in ("key", "down", "up")
            else op.args
        )
        notes.lines.append(f"{i} {op.kind} {what} state 0x{result.state:04x}")
        if (
            camprim.gui_state(link) == USB_SCREEN
        ):  # our session dropped: give it back, as live 1 did on the camera
            camprim.live(link, 1)
            state, _ = to_live_view(link, wait, pace)
            notes.lines.append(f"{i} the USB screen: live 1, state 0x{state:04x}")
            if (result.state or 0) >> 8 != STILL_LIVE_VIEW >> 8 and not leaving:
                # the script's screen is gone and its next keys would land in live view (e2e run 2, release-3: OK in
                # playback dropped the session, and RAW Data Edit's keys changed settings 262, 295 and 694 there)
                notes.stopped = f"line {op.line}: the session dropped to the USB screen from state 0x{result.state or 0:04x}"
                notes.stopped_op = i
                out.status = REFUSED
                out.events[step] += rings.poll()
                _end(link, wait, pace, notes)
                return out, notes
        out.events[step] += rings.poll()
    out.end_state = camprim.gui_state(link)
    out.status = 0
    _end(link, wait, pace, notes)
    if rings.lost:
        out.notes.append(
            f"{rings.lost} Debug Log records were overwritten before a read"
        )
    return out, notes


def _walk_cam(
    link: Transport, wait: Callable[[float], None], notes: Transcript, i: int
) -> camrecipes.Cam:
    """The recipes' ``Cam`` for a walk of operation ``i``: its lines go to the transcript, and its clock counts the
    run's waits, so a test's fake wait also times the walk (the link's own time is not counted).
    """
    waited = [0.0]

    def pause(seconds: float) -> None:
        """Wait, and count it."""
        wait(seconds)
        waited[0] += seconds

    return camrecipes.Cam(
        link,
        say=lambda text: notes.lines.append(f"{i} {text}"),
        wait=pause,
        clock=lambda: waited[0],
    )


def _end(
    link: Transport, wait: Callable[[float], None], pace: float, notes: Transcript
) -> None:
    """Back to still live view after the run, as the card runner's end does; the transcript says how."""
    state, presses = to_live_view(link, wait, pace)
    notes.lines.append(f"end: {presses} MENU presses, state 0x{state:04x}")
