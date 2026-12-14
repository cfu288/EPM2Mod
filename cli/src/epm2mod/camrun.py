"""The cable runner: run a camera script (``camscript``) over the USB cable in USB mode MTP, with no card file and no
power cycle, and judge it as the card runner's log is judged.

The card runner (a developer tool in the firmware) runs a compiled script from the card after a start. The cable
runner runs the same operations from the computer while our MTP session holds live view: keys and the shutter halves
by ``ui key skey``, settings by ``app Set_Camera(User)Info``, reads by ``app Get_CameraInfo`` and the GUI state by
peek. It reads the Debug Log from the camera's RAM rings after each operation, so the ``expect event`` lines see the
same records as on the card. ``camscript.verdicts`` then gives the verdict per criterion.

The precondition of a card script, still live view (GUI state 0x5100), holds with the cable in: in our session with
shooting from the computer (live 1) the camera read 0x5100, and MENU over ``ui key skey`` opened the menu (0x5701)
and closed it (camera 2026-12-14, webcam-5).

What the cable runner cannot do as the card runner does: a ``set`` or ``shell`` line that the camera shell's
allow-list refuses (``data/cam/allow.json``) ends the run with ``REFUSED`` and the line; ``expect ret`` has no value
comes from the status a ``file`` line prints, and has no value for other lines (NO RECORD).
"""

from __future__ import annotations

import re
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import camprim
from .camlink import Transport
from .camscript import Format, Result, Run, Test
from .eventlog import Dictionary, decode

#: The Debug Log's two RAM rings, one per processor: a 32-byte header (+0 "EPL1", +4 the records written since the
#: ring started), then 512 records of 16 bytes (gen/log-menu/mkspec_log.py, RING0 and RING1, uncached view).
RINGS = (0xBE4F9000, 0xBE4FB020)
RING_RECORDS = 512
RING_MAGIC = b"EPL1"
#: The card runner's default wait after each key (camscript: ``pace``), seconds.
PACE = 0.3
#: The time a key is held down, seconds (the recipes' KEY_GAP is the same order).
HOLD = 0.1
#: The status of a run that the cable runner stopped: a refused line or a lost link (the card runner's 0 is a run
#: that ended).
REFUSED = 1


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


@dataclass
class Transcript:
    """What the cable runner did: one line per operation, and the reason it stopped early."""

    lines: list[str] = field(default_factory=list)
    stopped: str = ""


def run(
    link: Transport,
    test: Test,
    form: Format,
    words: Dictionary,
    wait: Callable[[float], None] = time.sleep,
    on_op: Callable[[int], None] = lambda _: None,
) -> tuple[Run, Transcript]:
    """Run the script ``test`` over the cable; return the run's records (for ``camscript.verdicts``) and a transcript.

    Args:
        link: An open MTP link whose session holds live view (``camrecipes.start_shooting``).
        test: The parsed source (``camscript.parse``).
        form: The script tables, for the key names in the transcript.
        words: The event dictionary of the build on the camera, to decode the rings.
        wait: Sleeps; a test passes a fake.
        on_op: Called with each operation's number before it runs (the side-effect samples mark the phases).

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
    step = -1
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
                key = camprim.Key(op.args[0])
                camprim.ui_key(link, key, 0)
                wait(HOLD)
                camprim.ui_key(link, key, 1)
                wait(pace)
            elif op.kind in ("down", "up"):
                camprim.ui_key(
                    link, camprim.Key(op.args[0]), 0 if op.kind == "down" else 1
                )
            elif op.kind in ("set", "setc"):
                info, value = op.args
                if op.kind == "set":
                    camprim.set_setting(link, info, value, stored=True)
                camprim.set_setting(link, info, value, stored=False)
            elif op.kind == "get":
                result.value = camprim.get_setting(link, op.args[0], stored=False)
            elif op.kind == "shell":
                result.answer = camprim.shell(link, op.args[0])
                # the card runner's return value of a line; over the cable, the status a `file` line prints
                # (inferred: `file memdump` answers "status = 0x0000" when it wrote the dump)
                status = re.search(r"status = 0x([0-9A-Fa-f]+)", result.answer)
                result.ret = int(status.group(1), 16) if status else None
        except PermissionError as error:
            notes.stopped = (
                f"line {op.line}: the camera shell's allow-list refused it ({error})"
            )
            out.status = REFUSED
            out.events[step] += rings.poll()
            return out, notes
        what = (
            names.get(op.args[0], op.args[0])
            if op.kind in ("key", "down", "up")
            else op.args
        )
        notes.lines.append(f"{i} {op.kind} {what} state 0x{result.state:04x}")
        out.events[step] += rings.poll()
    out.end_state = camprim.gui_state(link)
    out.status = 0
    if rings.lost:
        out.notes.append(
            f"{rings.lost} Debug Log records were overwritten before a read"
        )
    return out, notes
