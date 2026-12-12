"""movexec.py run OUT | card OUT: the camera probe of ENCODER-DIRECT.md section 7, a recording started below the GUI.

    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py run OUT
    (unplug the cable and plug it in again: the camera lists the files of a session only after a reconnect)
    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py card OUT

macOS, camera in USB mode MTP, firmware usb-tools-5 (movie card writes off), card in, through the launch agent
(`macptp.open_mtp`), with the CLI of feat/usb-live-view. Run it with the camera just switched on.

run: lists the card through PTP; sends live (1) and waits for live view; reads the state words (``WORDS``, `mov
through`, the GUI state) before; sends `mov exec 1` (MOV_CMD_RECORD_START straight to the movie task); finds the
encoder's samples and reads frames with ``camh264.Samples`` for 30 s, reading the words again at 15 s; sends `mov
exec 2`; checks that the encoder stopped and that free space did not change; reads the words after; ends the session
(live 0x200). No shutter or half press is sent. On any error it stops at once: after `mov exec 1` it sends `mov exec
2` once first, so no recording is left running. Writes OUT/movexec.json and OUT/movexec.log.

card: lists the card again and judges it against the list of `run`: the new MOV files are all 0 bytes, or there are
none, and nothing else changed.

Every shell line goes through ``camshell.Guard``. Boot lab (results/movlab.txt): `mov exec 1` reaches MOV_TASK's
RECORD_START 0x7E6C3F85, and the shell then waits for the movie task's answer with no time limit (0x7E506A9A), which
never came in the lab (no live view). The shell line runs inside the camera's PTP handler (0x902B sub-op 15
0x7F08433A calls the parser 0x7E503CB7 at 0x7F0843DC before it answers), so while it waits the camera answers no
other operation, peek included (V code; I that no other task serves PTP), and this script's link holds its lock for
the whole exchange. So `mov exec 1` is sent from a thread and the main thread only prints the time each second; it
sends nothing while the line is pending. If no answer comes within ``START_WAIT`` seconds the script says so and
exits at once (the camera then needs a battery pull). Every line starts with the seconds since the start.
Research code: one PASS or FAIL line per check; exit status = the number of FAILs.
"""

from __future__ import annotations

import json
import os
import threading
import struct
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camh264, camlink, camshell, macptp

ROOT = Path(__file__).resolve().parents[3]
START, STOP = "mov exec 1", "mov exec 2"
#: (name, uncached address, bytes) read before, during and after.
WORDS = [
    ("MOV_TASK command mask 0x605B03D4", 0xA05B03D4, 4),
    ("MOVREC state 0x605B1F48", 0xA05B1F48, 4),
    ("pool id 89 {address, size} 0x605B25A4", 0xA05B25A4, 8),
    ("frame limit (40) 0x605B1D44", camh264.LIMIT, 4),
    ("media state, override 0x602B1FA0/A4", camh264.MEDIA_STATE, 8),
    ("card-write switch", camlink.WRITES_OFF_WORD, 4),
]
SECONDS = 30.0
#: How long `mov exec 1` may take before the script gives up (the movie key starts a recording in about 0.1 s,
#: boot lab: 122 ms from the press to RECORD_START).
START_WAIT = 15.0
T0 = time.monotonic()
FAILS: list[str] = []
LOG: list[str] = []


def say(text: str) -> None:
    """Print a line and keep it for the log."""
    line = f"{time.monotonic() - T0:7.1f} s  {text}"
    print(line, flush=True)
    LOG.append(line)


def verdict(name: str, passed: bool, text: str) -> None:
    """One PASS or FAIL line."""
    say(f"{'PASS' if passed else 'FAIL'} {name}: {text}")
    if not passed:
        FAILS.append(name)


def words(link: camlink.Transport, when: str) -> dict[str, Any]:
    """The state words, `mov through` and the GUI state, said and returned."""
    got: dict[str, Any] = {}
    for name, address, length in WORDS:
        got[name] = link.peek(address & ~1, length).hex()
    got["mov through"] = link.shell("mov through").strip()
    got["GUI state"] = (
        f"0x{struct.unpack('<H', link.peek(camh264.GUI_STATE, 2))[0]:04X}"
    )
    say(f"words {when}: {json.dumps(got)}")
    return got


def timed_start(link: camlink.Transport, out: Path) -> str:
    """Send ``START`` from a thread; print the time each second while it is pending; return its answer.

    Exits the process (status 3) when no answer comes within ``START_WAIT`` or the line fails: nothing else is sent,
    because the camera cannot answer while its shell waits.
    """
    result: dict[str, Any] = {}

    def send() -> None:
        try:
            result["answer"] = link.shell(START)
        except Exception as error:  # noqa: BLE001 - handed to the main thread
            result["error"] = error

    worker = threading.Thread(target=send, daemon=True)
    started = time.monotonic()
    say(f"> {START} sent")
    worker.start()
    while worker.is_alive() and time.monotonic() - started < START_WAIT:
        worker.join(1.0)
        if worker.is_alive():
            say(f"  {START} pending for {time.monotonic() - started:.0f} s")
    if worker.is_alive() or "error" in result:
        if worker.is_alive():
            say(
                f"no answer to {START} in {START_WAIT:.0f} s: the camera's shell is blocked, so it answers no USB "
                "operation"
            )
        else:
            say(f"{START} failed: {result['error']}")
        say(
            "nothing more is sent (the camera may still be in the line). Pull the camera's battery, then put it back"
        )
        out.mkdir(parents=True, exist_ok=True)
        (out / "movexec.log").write_text("\n".join(LOG) + "\n")
        os._exit(3)
    say(f"> {START} answered after {time.monotonic() - started:.1f} s")
    return str(result["answer"])


def stopped(link: camlink.Transport, first: int) -> bool:
    """True when the samples do not change over 1 s, five times in a row within 10 s."""
    still = 0
    for _ in range(10):
        before = link.peek(first, camh264.VIDEO_SAMPLES * camh264.SAMPLE_SIZE)
        time.sleep(1.0)
        still = (
            still + 1
            if link.peek(first, camh264.VIDEO_SAMPLES * camh264.SAMPLE_SIZE) == before
            else 0
        )
        if still >= 5:
            return True
    return False


def run(out: Path) -> None:
    """The probe; see the module text."""
    allow = camshell.AllowList.load(
        json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
    )
    guard = camshell.Guard(allow)
    for line in (START, STOP, "mov through"):
        why = guard.check(line)
        if why:
            raise SystemExit(
                f"{line!r} is refused by the allow list ({why}): nothing was sent"
            )
    link = macptp.open_mtp(allow)
    doc: dict[str, Any] = {}
    started = False
    try:
        doc["card before"] = camlink.card_files(link)
        say(
            f"card: {doc['card before']['free']} B free, {len(doc['card before']['files'])} files"
        )
        # live with WRITES_OFF switches the movie card writes off; plain live(1) sets the switch to 0 (gen/usb-tools/usb.s,
        # live: `writes_off` = bit 8 of the parameter). Camera 2026-12-12 (movx1): live(1) and a 22 s `mov exec`
        # recording took 37.7 MB of the card
        say(
            f"live (0x{1 | camlink.WRITES_OFF:X}) -> 0x{link.live(1 | camlink.WRITES_OFF):04X}"
        )
        switch = struct.unpack("<I", link.peek(camlink.WRITES_OFF_WORD, 4))[0]
        verdict(
            "writes off",
            switch == 1,
            f"card-write switch {switch} (1: on, no write skipped yet)",
        )
        if switch != 1:
            raise SystemExit(
                "the card writes are not off: nothing was sent to the movie task"
            )
        if not camh264.live_view_runs(link):
            raise SystemExit(
                "live view did not start within 10 s: nothing was sent to the movie task"
            )
        doc["before"] = words(link, "before")
        answer = timed_start(link, out).strip()
        started = True
        say(f"> {START} -> {answer!r}")
        # parameter 1 is `mov exec`'s return: 1 when the command was posted (0x7E6D1D1B; camera 2026-12-12)
        result = getattr(getattr(link, "shell_session", None), "result", None)
        verdict(
            "start posted",
            "MOV_CMD_RECORD_START" in answer and result == 1,
            f"result {result}",
        )
        first = 0
        for _ in range(10):
            try:
                first = camh264.find_samples(link.peek)
                break
            except camh264.UnavailableError:
                time.sleep(0.5)
        verdict(
            "samples",
            bool(first),
            f"the encoder's samples at 0x{first:08X}" if first else "no samples in 5 s",
        )
        if not first:
            raise SystemExit("the encoder did not start: stopping")
        samples = camh264.Samples(link.peek, first)
        frames, sizes, keys, t1, mid = 0, 0, 0, time.monotonic(), False
        while (elapsed := time.monotonic() - t1) < SECONDS:
            for unit in samples.poll():
                frames += 1
                sizes += len(unit)
                keys += 5 in camh264.nal_types(unit)
            if not mid and elapsed >= SECONDS / 2:
                doc["during"], mid = words(link, "during"), True
            time.sleep(0.05)
        fps = frames / SECONDS
        verdict(
            "frames",
            fps >= 29.0 and keys >= 1 and samples.missed < frames / 100,
            f"{frames} frames in {SECONDS:.0f} s ({fps:.2f} fps), {keys} IDR frames, {samples.missed} missed, "
            f"{sizes} B",
        )
        verdict(
            "GUI out of the loop",
            doc["during"]["GUI state"] == doc["before"]["GUI state"],
            f"GUI state {doc['before']['GUI state']} before, {doc['during']['GUI state']} during",
        )
        started = False
        say(f"> {STOP} -> {link.shell(STOP).strip()!r}")
        verdict(
            "encoder stopped",
            stopped(link, first),
            "the samples did not change over 5 s",
        )
        doc["after"] = words(link, "after")
        doc["card after"] = camlink.card_files(link)
        free = doc["card before"]["free"] - doc["card after"]["free"]
        verdict("no card data", free == 0, f"free space {free} B less")
        skipped = struct.unpack("<I", link.peek(camlink.WRITES_OFF_WORD, 4))[0] - 1
        verdict(
            "writes skipped",
            skipped > 0,
            f"{skipped} movie writes skipped by the camera",
        )
        doc["frames"] = {
            "count": frames,
            "fps": fps,
            "idr": keys,
            "missed": samples.missed,
            "bytes": sizes,
        }
    finally:
        if started:
            # an error after the start: stop the recording once, then give up
            try:
                say(f"error: > {STOP} -> {link.shell(STOP).strip()!r}")
            except (
                Exception
            ) as error:  # noqa: BLE001 - say why the stop failed, then stop
                say(
                    f"error: {STOP} could not be sent ({error}); press the movie button on the camera"
                )
        try:
            say(f"live (0x200) -> 0x{link.live(0x200):04X}")
        finally:
            link.close()
            out.mkdir(parents=True, exist_ok=True)
            (out / "movexec.json").write_text(
                json.dumps({**doc, "fails": FAILS}, indent=1)
            )
            (out / "movexec.log").write_text("\n".join(LOG) + "\n")
    say("now unplug the cable, plug it in again, and run: movexec.py card OUT")


def card(out: Path) -> None:
    """Judge the card after a reconnect against the list `run` saved."""
    before = json.loads((out / "movexec.json").read_text())["card before"]
    allow = camshell.AllowList.load(
        json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
    )
    link = macptp.open_mtp(allow)
    try:
        after = camlink.card_files(link)
    finally:
        link.close()
    new = {k: v for k, v in after["files"].items() if k not in before["files"]}
    movies = {k: v for k, v in new.items() if k.upper().endswith(".MOV")}
    other = sorted(k for k in new if k not in movies)
    gone = sorted(k for k in before["files"] if k not in after["files"])
    changed = sorted(
        k
        for k in before["files"]
        if k in after["files"] and after["files"][k] != before["files"][k]
    )
    verdict(
        "card",
        all(v == 0 for v in movies.values()) and not other and not gone and not changed,
        f"new MOV files {movies or 'none'}; other new {other}; removed {gone}; changed {changed}",
    )
    (out / "movexec-card.json").write_text(
        json.dumps({"after": after, "fails": FAILS}, indent=1)
    )


def main() -> int:
    """Run the step named on the command line."""
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "card"):
        print(__doc__)
        return 2
    out = Path(sys.argv[2])
    (run if sys.argv[1] == "run" else card)(out)
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
