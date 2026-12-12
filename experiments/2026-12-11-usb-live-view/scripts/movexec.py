"""movexec.py suite OUT [--no-pull] | card OUT: the camera tests of recording with `mov exec` (ENCODER-DIRECT.md
section 7 on exp/usb-live-view), in one run with the movie card writes off.

    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py suite OUT
    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py suite OUT --no-pull   # then replug, and:
    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py card OUT
    uv run python experiments/2026-12-11-usb-live-view/scripts/movexec.py --fake /tmp/card suite OUT --no-pull

macOS, camera in USB mode MTP, firmware usb-tools-5 or later, card in, through the launch agent (`macptp.open_mtp`).
Run it with the camera just switched on, facing something that moves. Steps, in order:

1. preflight: the card through PTP; live 0x101 (shooting, movie card writes off); the card-write switch reads 1;
   live view runs; the state words (``WORDS``, `mov through`, GUI state) and the recorder's frame limit.
2. session: `mov exec 1` (its answer names MOV_CMD_RECORD_START), then 60 s of frames from the encoder's samples.
3. quick restart: `mov exec 2`; the time until the encoder stops and until MOV_TASK is ready again (state 2,
   ``camh264.MOV_STATE``); then `mov exec 1` at once: how soon frames come again.
4. photo: the photo lines (half, full, release) while recording; whether the encoder keeps running, the longest gap,
   the GUI state after; if it stopped, `mov exec 1` starts it again.
5. half press, then MENU twice (open and close), each while recording: whether the encoder keeps running.
6. cable pull (skipped with --no-pull): the owner pulls the cable when the line says so and plugs it in again; the
   script opens the camera again, says whether the recording still runs, and stops it with `mov exec 2`.
7. end: `mov exec 2`, the encoder stops, the writes the camera skipped, live 0x200; the card again (after step 6 its
   object list is new): new MOV files all 0 bytes, the photo's JPEG there.

Every shell line goes through ``camshell.Guard`` and is sent from a thread while the main thread prints the time each
second; nothing else is sent while it is pending, because the camera runs a shell line inside its PTP handler
(0x902B sub-op 15 0x7F08433A calls the parser at 0x7F0843DC) and answers nothing else meanwhile. A line with no
answer in ``LINE_WAIT`` s ends the script at once (the camera then needs a battery pull). Any other failure stops at
the first error: a recording that runs is stopped with `mov exec 2` first, then live 0x200 ends the session. Every
line starts with the seconds since the start. Writes OUT/movexec.json and OUT/movexec.log. Research code: one PASS,
FAIL or NOTE line per check (NOTE: an answer, not a criterion); exit status = the number of FAILs, 3 for a hang.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Any

from epm2mod import camh264, camlink, camlive, camshell, macptp

ROOT = Path(__file__).resolve().parents[3]
START, STOP = (
    camh264.DIRECT["start"],
    camh264.DIRECT["stop"],
)  # (line, the name its answer prints)
MENU = ("ui key skey 137 0", "ui key skey 137 1")
#: (name, uncached address, bytes) read before and during.
WORDS = [
    ("MOV_TASK command mask 0x605B03D4", 0xA05B03D4, 4),
    ("MOV_TASK state function 0x605B03CC", camh264.MOV_CONTEXT, 4),
    ("MOV_TASK state number 0x605B03D0", camh264.MOV_STATE, 4),
    ("MOVREC state 0x605B1F48", 0xA05B1F48, 4),
    ("pool id 89 {address, size} 0x605B25A4", 0xA05B25A4, 8),
    ("frame limit (40) 0x605B1D44", camh264.LIMIT, 4),
    ("media state, override 0x602B1FA0/A4", camh264.MEDIA_STATE, 8),
    ("card-write switch", camlink.WRITES_OFF_WORD, 4),
]
#: How long a shell line may take (`mov exec` answered at once on the camera, 2026-12-12).
LINE_WAIT = 15.0
T0 = time.monotonic()
FAILS: list[str] = []
LOG: list[str] = []
OUT: list[Path] = []
DOC: dict[str, Any] = {}


class Stop(Exception):
    """The first error: the suite stops cleanly."""


def say(text: str) -> None:
    """Print a line with the seconds since the start, and keep it for the log."""
    line = f"{time.monotonic() - T0:7.1f} s  {text}"
    print(line, flush=True)
    LOG.append(line)


def save() -> None:
    """Write the log and the results so far."""
    out = OUT[0]
    out.mkdir(parents=True, exist_ok=True)
    (out / "movexec.log").write_text("\n".join(LOG) + "\n")
    (out / "movexec.json").write_text(json.dumps({**DOC, "fails": FAILS}, indent=1))


def verdict(name: str, passed: bool, text: str) -> None:
    """One PASS line, or a FAIL line that stops the suite."""
    say(f"{'PASS' if passed else 'FAIL'} {name}: {text}")
    if not passed:
        FAILS.append(name)
        raise Stop(name)


def note(name: str, text: str) -> None:
    """One NOTE line: an answer the suite records."""
    say(f"NOTE {name}: {text}")
    DOC.setdefault("notes", {})[name] = text


class Cam:
    """The camera over MTP: shell lines one at a time with a time limit, peeks, the encoder's frames."""

    def __init__(self, allow: camshell.AllowList) -> None:
        """Open the camera."""
        self.allow = allow
        self.link = macptp.open_mtp(allow)
        self.recording = False
        self.first = 0

    def shell(self, line: str) -> str:
        """Send one line from a thread, print the time each second while it is pending, return its answer.

        A line with no answer in ``LINE_WAIT`` s ends the process at once (exit 3); nothing else is sent.
        """
        result: dict[str, Any] = {}

        def send() -> None:
            try:
                result["answer"] = self.link.shell(line)
            except Exception as error:  # noqa: BLE001 - handed to the main thread
                result["error"] = error

        worker = threading.Thread(target=send, daemon=True)
        started = time.monotonic()
        worker.start()
        while worker.is_alive() and time.monotonic() - started < LINE_WAIT:
            worker.join(1.0)
            if worker.is_alive():
                say(f"  {line!r} pending for {time.monotonic() - started:.0f} s")
        if worker.is_alive():
            say(
                f"no answer to {line!r} in {LINE_WAIT:.0f} s: the camera's shell is blocked, so it answers no USB "
                "operation. Nothing more is sent. Pull the camera's battery, then put it back"
            )
            save()
            os._exit(3)
        if "error" in result:
            raise Stop(f"{line!r} failed: {result['error']}")
        answer = str(result["answer"])
        say(
            f"> {line} -> {answer.strip().replace(chr(10), ' | ')!r} ({time.monotonic() - started:.1f} s)"
        )
        return answer

    def word(self, address: int) -> int:
        """One u32 of camera RAM."""
        value: int = struct.unpack("<I", self.link.peek(address, 4))[0]
        return value

    def gui(self) -> str:
        """The GUI state word."""
        return f"0x{struct.unpack('<H', self.link.peek(camh264.GUI_STATE, 2))[0]:04X}"

    def words(self, when: str) -> dict[str, Any]:
        """The state words, `mov through` and the GUI state, said and returned."""
        got: dict[str, Any] = {
            name: self.link.peek(a & ~1, n).hex() for name, a, n in WORDS
        }
        got["mov through"] = self.shell("mov through").strip()
        got["GUI state"] = self.gui()
        say(f"words {when}: {json.dumps(got)}")
        DOC.setdefault("words", {})[when] = got
        return got

    def state(self) -> int:
        """MOV_TASK's state number."""
        return self.word(camh264.MOV_STATE)

    def until_state(
        self, want: int, wait_for: float = camh264.MOV_READY_WAIT
    ) -> float | None:
        """The seconds until MOV_TASK's state is ``want``, or None within ``wait_for`` (looked at every 50 ms)."""
        start = time.monotonic()
        # both words: the state number alone can read 2 or 1 while the function is another (camh264.MOV_FN_READY)
        fn = {
            camh264.MOV_READY: camh264.MOV_FN_READY,
            camh264.MOV_RECORDING: camh264.MOV_FN_RECORDING,
        }.get(want)
        while self.state() != want or (
            fn is not None and self.word(camh264.MOV_CONTEXT) != fn
        ):
            if time.monotonic() - start > wait_for:
                return None
            time.sleep(0.05)
        return time.monotonic() - start

    def command(self, which: tuple[str, str]) -> str:
        """Send `mov exec 1` (only in MOV_TASK state 2) or `2` (only in state 6, after state 5 has passed); stop
        unless its answer names the command. In other states the camera drops the command and the line never
        answers (camh264.MOV_STATE)."""
        line, name = which
        if which == START and self.until_state(camh264.MOV_READY) is None:
            raise Stop(
                f"MOV_TASK stayed in state {self.state()}, not 2 (ready): {line!r} not sent"
            )
        if which == START and self.word(camh264.MOV_CONTEXT) != camh264.MOV_FN_READY:
            raise Stop(
                f"MOV_TASK's function is not 0x{camh264.MOV_FN_READY:08X}: {line!r} not sent"
            )
        if which == STOP:
            end = time.monotonic() + camh264.MOV_READY_WAIT
            while self.state() == camh264.MOV_STARTING and time.monotonic() < end:
                time.sleep(0.05)
            if (
                self.state() != camh264.MOV_RECORDING
                or self.word(camh264.MOV_CONTEXT) != camh264.MOV_FN_RECORDING
            ):
                raise Stop(
                    f"MOV_TASK is in state {self.state()}, not 6 (recording): {line!r} not sent"
                )
        answer = self.shell(line)
        if name not in answer:
            raise Stop(f"{line!r} answered without {name}: {answer.strip()!r}")
        self.recording = which == START
        if which == START:
            return answer
        if which == STOP:
            # the stock stop's second end (camh264.MOV_ENDED): only once MOV_TASK waits for it, never while the
            # first end's wait 0x7E6C5542 runs (it would take that answer); then state 2
            start = time.monotonic()
            while (
                at := self.word(camh264.MOV_CONTEXT)
            ) != camh264.MOV_ENDED or self.state() != 10:
                if time.monotonic() - start > camh264.MOV_READY_WAIT:
                    raise Stop(
                        f"MOV_TASK's state function stayed 0x{at:08X}: the second end not sent"
                    )
                time.sleep(0.05)
            note("first end done", f"{time.monotonic() - start:.2f} s after its answer")
            if name not in (answer := self.shell(line)):
                raise Stop(
                    f"the second {line!r} answered without {name}: {answer.strip()!r}"
                )
            if self.until_state(camh264.MOV_READY) is None:
                raise Stop(
                    f"MOV_TASK stayed in state {self.state()} after the second end"
                )
        return answer

    def find(self) -> None:
        """Find the samples of the recording that just started (up to 5 s)."""
        self.first = 0
        for _ in range(10):
            try:
                self.first = camh264.find_samples(self.link.peek)
                return
            except camh264.UnavailableError:
                time.sleep(0.5)
        raise Stop(
            "the encoder's samples did not appear within 5 s: the recording did not start"
        )

    def table(self) -> bytes:
        """The 60 video samples, read once."""
        return self.link.peek(self.first, camh264.VIDEO_SAMPLES * camh264.SAMPLE_SIZE)

    def runs(self, within: float = 1.0) -> bool:
        """True when the samples change within ``within`` s."""
        before, end = self.table(), time.monotonic() + within
        while time.monotonic() < end:
            time.sleep(0.1)
            if self.table() != before:
                return True
        return False

    def stopped(self) -> bool:
        """True when the samples stay the same for 2 s, within 10 s."""
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if not self.runs(2.0):
                return True
        return False

    def frames(self, seconds: float, name: str) -> dict[str, Any]:
        """Read frames with ``camh264.Samples`` for ``seconds``; say and return the count, rate, gaps and misses."""
        samples = camh264.Samples(self.link.peek, self.first)
        count, idr, size, last, gap = 0, 0, 0, time.monotonic(), 0.0
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = samples.poll()
            now = time.monotonic()
            if got:
                gap, last = max(gap, now - last), now
            for unit in got:
                count += 1
                size += len(unit)
                idr += 5 in camh264.nal_types(unit)
            time.sleep(0.05)
        gap = max(gap, time.monotonic() - last)
        stats = {
            "frames": count,
            "fps": round(count / seconds, 2),
            "idr": idr,
            "missed": samples.missed,
            "bytes": size,
            "longest_gap_s": round(gap, 2),
        }
        say(f"{name}: {json.dumps(stats)}")
        DOC.setdefault("frames", {})[name] = stats
        return stats

    def until_frames(self, within: float) -> float | None:
        """The seconds until the samples change, or None within ``within``."""
        start = time.monotonic()
        return time.monotonic() - start if self.runs(within) else None

    def resume(self, why: str) -> None:
        """Start again after the encoder stopped by itself (``why``): first what is left of the stock end (MOV_TASK
        still in 6, or waiting in camh264.MOV_ENDED); a start that MOVREC refuses (camh264.STILL_RECORDING, it still
        runs the old recording: movx4) is followed by both ends and one more start. Stops unless frames come in 3 s.
        """
        state, at = self.state(), self.word(camh264.MOV_CONTEXT)
        words = {n: f"0x{self.word(a):X}" for n, (a, _) in camh264.STOP_WORDS.items()}
        note(
            f"{why}: encoder",
            f"stopped by itself; MOV_TASK state {state}, function 0x{at:08X}; {words}",
        )
        cause = self.word(0xA02ADFF4) & 0xFF
        if cause in (3, 4):
            raise Stop(
                f"the recorder stopped with an error (cause {cause}): nothing more is sent"
            )
        if state == camh264.MOV_RECORDING:
            self.command(STOP)
        elif at == camh264.MOV_ENDED:
            if (
                STOP[1] not in self.shell(STOP[0])
                or self.until_state(camh264.MOV_READY) is None
            ):
                raise Stop("the second end did not bring MOV_TASK to state 2")
        self.recording = False
        answer = self.command(START)
        if camh264.STILL_RECORDING in answer:
            note(
                f"{why}: recorder",
                "still ran the old recording: ending it, then starting again",
            )
            self.command(STOP)
            self.command(START)
        self.find()
        took = self.until_frames(3.0)
        verdict(f"{why}: started again", took is not None, f"frames after {took} s")

    def watch(self, why: str, seconds: float) -> None:
        """While recording: whether the encoder keeps running for ``seconds``; resume it if it stopped."""
        stats = self.frames(seconds, why)
        if stats["longest_gap_s"] >= 2.0 or stats["frames"] == 0:
            self.resume(why)
        else:
            note(
                f"{why}: encoder",
                f"kept running, longest gap {stats['longest_gap_s']} s, GUI state {self.gui()}",
            )

    def keys(self, lines: tuple[str, ...]) -> None:
        """Send key lines, 0.3 s apart."""
        for line in lines:
            self.shell(line)
            time.sleep(0.3)


def preflight(cam: Cam) -> None:
    """Step 1."""
    DOC["card before"] = camlink.card_files(cam.link)
    say(
        f"card: {DOC['card before']['free']} B free, {len(DOC['card before']['files'])} files"
    )
    code = cam.link.live(1 | camlink.WRITES_OFF)
    verdict(
        "live",
        code == camlink.OK,
        f"live 0x{1 | camlink.WRITES_OFF:X} answered 0x{code:04X}",
    )
    switch = cam.word(camlink.WRITES_OFF_WORD)
    verdict(
        "writes off",
        switch == 1,
        f"card-write switch {switch} (1: on, no write skipped yet)",
    )
    verdict("live view", camh264.live_view_runs(cam.link), "a video page changes")
    cam.words("before")
    limit = cam.word(camh264.LIMIT)
    note(
        "frame limit",
        f"{limit} frames = {limit * camh264.PERIOD:.0f} s (the limit word before a recording)",
    )


def suite(out: Path, pull: bool) -> None:
    """The steps of the module text; stops at the first error."""
    OUT.append(out)
    allow = camshell.AllowList.load(
        json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
    )
    guard = camshell.Guard(allow)
    lines = [START[0], STOP[0], "mov through", *camlive.PHOTO, *MENU]
    refused = [f"{line!r}: {why}" for line in lines if (why := guard.check(line))]
    if refused:
        raise SystemExit(f"the allow list refuses {refused}: nothing was sent")
    cam = Cam(allow)
    try:
        say("1 preflight")
        preflight(cam)
        say("2 session: mov exec 1, then 60 s of frames")
        before_gui = cam.gui()
        cam.command(START)
        cam.find()
        stats = cam.frames(60.0, "session")
        verdict(
            "session",
            stats["fps"] >= 29.0
            and stats["missed"] <= stats["frames"] / 100
            and stats["idr"] >= 1,
            json.dumps(stats),
        )
        during = cam.words("during")
        note(
            "GUI state",
            f"{before_gui} before the start, {during['GUI state']} while recording",
        )
        limit = cam.word(camh264.LIMIT)
        note(
            "frame limit",
            f"{limit} frames = {limit * camh264.PERIOD:.0f} s while recording",
        )
        say("3 quick restart: mov exec 2, MOV_TASK ready again, mov exec 1")
        cam.command(STOP)
        ready = cam.until_state(camh264.MOV_READY)
        verdict("ready again", ready is not None, f"MOV_TASK state {cam.state()}")
        note(
            "end to ready",
            f"{ready:.2f} s from the second mov exec 2 answer to state 2",
        )
        verdict("stop", cam.stopped(), "the samples stopped changing")
        cam.command(START)
        cam.find()
        took = cam.until_frames(5.0)
        verdict(
            "quick restart",
            took is not None,
            f"frames {took} s after the second mov exec 1",
        )
        cam.frames(10.0, "after the restart")
        say("4 photo while recording")
        cam.keys(camlive.PHOTO)
        cam.watch("photo", 10.0)
        note("GUI state after the photo", cam.gui())
        say("5 half press, then MENU open and close, while recording")
        cam.keys(camh264.HALF)
        cam.watch("half press", 4.0)
        cam.keys(MENU)
        note("GUI state with MENU", cam.gui())
        cam.watch("MENU open", 4.0)
        cam.keys(MENU)
        note("GUI state after MENU again", cam.gui())
        cam.watch("MENU closed", 4.0)
        if pull:
            say("6 cable pull: PULL THE USB CABLE NOW, wait 5 s, then plug it in again")
            cam = replugged(cam, allow)
        say("7 end")
        if cam.recording:
            cam.command(STOP)
            verdict("final stop", cam.stopped(), "the samples stopped changing")
        skipped = cam.word(camlink.WRITES_OFF_WORD) - 1
        note(
            "writes skipped",
            f"{skipped} movie writes skipped in the session of this link",
        )
        if pull:
            judge_card(cam)
    except Stop as error:
        say(f"stopping at the first error: {error}")
        if cam.recording:
            try:
                cam.command(STOP)
            except Stop as again:
                say(
                    f"the stop failed too: {again}; press the movie button on the camera"
                )
    finally:
        try:
            say(f"live 0x200 -> 0x{cam.link.live(camlink.END_SESSION):04X}")
        finally:
            cam.link.close()
            save()
    if not pull and not FAILS:
        say("now unplug the cable, plug it in again, and run: movexec.py card OUT")


def replugged(cam: Cam, allow: camshell.AllowList) -> Cam:
    """Step 6: wait for the link to drop (60 s) and come back (120 s); open it again; stop a recording that runs."""
    end = time.monotonic() + 60
    while True:
        try:
            cam.link.peek(camlink.WRITES_OFF_WORD, 4)
        except Exception:  # noqa: BLE001 - the pull
            say("the link dropped")
            break
        if time.monotonic() > end:
            raise Stop("the cable was not pulled within 60 s")
        time.sleep(0.5)
    first = cam.first
    with_ignored = cam.link
    try:
        with_ignored.close()
    except Exception:  # noqa: BLE001 - the link is gone
        pass
    end = time.monotonic() + 120
    while True:
        try:
            new = Cam(allow)
            break
        except Exception as error:  # noqa: BLE001 - not back yet
            if time.monotonic() > end:
                raise Stop(
                    f"the camera did not come back within 120 s: {error}"
                ) from None
            time.sleep(2.0)
    say("the camera is back")
    code = new.link.live(1 | camlink.WRITES_OFF)
    verdict("live after the pull", code == camlink.OK, f"0x{code:04X}")
    new.first = first
    try:
        running = new.runs(2.0)
    except camh264.UnavailableError:
        running = False
    note(
        "after the pull",
        f"the recording {'still runs' if running else 'had stopped'}; GUI state {new.gui()}",
    )
    new.recording = running
    if running:
        new.command(STOP)
        verdict("stop after the pull", new.stopped(), "the samples stopped changing")
    return new


def judge_card(cam: Cam) -> None:
    """The card against the list before: new MOVs all 0 bytes, a JPEG for the photo, nothing removed or changed."""
    before = (
        DOC.get("card before")
        or json.loads((OUT[0] / "movexec.json").read_text())["card before"]
    )
    after = camlink.card_files(cam.link)
    DOC["card after"] = after
    new = {k: v for k, v in after["files"].items() if k not in before["files"]}
    movies = {k: v for k, v in new.items() if k.upper().endswith(".MOV")}
    jpgs = [k for k in new if k.upper().endswith(".JPG")]
    other = sorted(
        k for k in new if k not in movies and not k.upper().endswith((".JPG", ".ORF"))
    )
    gone = sorted(k for k in before["files"] if k not in after["files"])
    changed = sorted(
        k
        for k in before["files"]
        if k in after["files"] and after["files"][k] != before["files"][k]
    )
    say(f"card: free space {before['free'] - after['free']} B less; new {new}")
    verdict(
        "card",
        all(v == 0 for v in movies.values())
        and len(jpgs) == 1
        and not other
        and not gone
        and not changed,
        f"new MOVs {movies or 'none'}; JPEGs {jpgs}; other {other}; removed {gone}; "
        f"changed {changed}",
    )


def card(out: Path) -> None:
    """After a replug: the card against the list the suite saved."""
    OUT.append(out)
    DOC.update(json.loads((out / "movexec.json").read_text()))
    DOC.pop("fails", None)
    cam = Cam(
        camshell.AllowList.load(
            json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
        )
    )
    try:
        judge_card(cam)
    except Stop:
        pass
    finally:
        cam.link.close()
        save()


def fake(card_dir: Path) -> None:
    """--fake CARD: the made-up camera of fakecam.py instead of the agent (no camera; for this script's own paths)."""
    import shutil

    import fakecam

    camera = fakecam.FakeCamera(card_dir)
    macptp.open_mtp = lambda allow, sock=None: camera  # type: ignore[assignment,misc]

    def card_files(link: object) -> dict[str, Any]:
        files = {
            str(p.relative_to(card_dir)): p.stat().st_size
            for p in sorted(card_dir.rglob("*"))
            if p.is_file()
        }
        return {"free": shutil.disk_usage(card_dir).free, "files": files}

    camlink.card_files = card_files  # type: ignore[assignment]


def main() -> int:
    """Run the step named on the command line."""
    args = sys.argv[1:]
    if args[:1] == ["--fake"] and len(args) > 1:
        fake(Path(args[1]))
        args = args[2:]
    if (
        len(args) < 2
        or args[0] not in ("suite", "card")
        or args[2:] not in ([], ["--no-pull"])
        or (args[0] == "card" and args[2:])
    ):
        print(__doc__)
        return 2
    if args[0] == "suite":
        suite(Path(args[1]), pull="--no-pull" not in args)
    else:
        card(Path(args[1]))
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
