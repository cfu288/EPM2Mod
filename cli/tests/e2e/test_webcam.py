"""The webcam and the camera's own movies over the cable, through the shipped code paths. The webcam runs on macOS only
(``serve.make_webcam``), so its checks skip elsewhere; the normal movie needs only the cable.

Wear: none of these presses the shutter or needs a replug. The soak is the one long run (live view up to 2 h, at pin
time); the crash checks stream about a minute each; the normal movie records 20 s and leaves its file on the card.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import pytest

import envs
import support
from checks import Measure
from envs import REPORTS, ROOT, Env

from epm2mod import (
    camdevice,
    camempty,
    camflash,
    camlink,
    cammovie,
    camprim,
    camrecipes,
    camrun,
    camscreen,
    camshell,
    camtether,
    camwebcam,
    errors,
    hashing,
    testplan,
)

WEBCAM = pytest.mark.skipif(
    sys.platform != "darwin", reason="the webcam runs on macOS only"
)


def _free_port() -> int:
    """A port no program listens on now: the menu bar app holds the webcam's own 8484 (camera task 050)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


#: The webcam's stream port in these checks (a free one, so the menu bar app may keep 8484), and the app's port.
PORT, APP_PORT = _free_port(), 8899
#: How long the normal movie records (s).
MOVIE_S = 20.0
#: The longest wait for a webcam session to start (s): the first start of the app also installs PyAV.
START_WAIT = 180.0
#: The tethered session: its length (s) and the photos taken from the computer during the stream.
TETHER_S, TETHER_SHOTS = 120, 2
#: W13 (the stream is back within 5 s of each photo) failed at 5.07-5.50 s on webcam-5 and webcam-6; the owner
#: accepted it as a known issue on 2026-12-15 (the release test plan's section Known issues).
PAUSE_KNOWN = "known issue accepted by the owner on 2026-12-15: the stream comes back 5.07-5.50 s after a photo"


def _say(lines: list[str]) -> Any:
    """A ``say`` that keeps each line with its time."""
    return lambda text: lines.append(f"{time.monotonic():.1f} {text}")


def _as_marks(env: Env, samples: list[dict[str, Any]], wall0: float) -> None:
    """The webcam report's samples as the side-effect fixture's snapshots, for the report's graphs."""
    for s in samples:
        env.marks.append(
            {
                "t": wall0 + s["at"],
                "event": "" if s.get("event") == "interval" else s.get("event", ""),
                "temperature": {
                    "body_raw": s["body"],
                    "sensor_raw": s["sensor"],
                    "level": s["level"],
                    "state": s["state"],
                },
                "battery": {"level": s.get("battery_level")},
                "heap": s.get("heap") or {},
            }
        )


def _save(name: str, record: dict[str, Any]) -> dict[str, Any]:
    """Write a check's raw record and read it back: every verdict is computed from the saved file."""
    path = REPORTS / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, default=str))
    saved: dict[str, Any] = json.loads(path.read_text())
    return saved


def plan_lines(name: str, checks: list[tuple[str, bool, str]]) -> dict[str, bool]:
    """Write the checks' PASS and FAIL lines for ``epm2mod release record --read`` (REPORTS/NAME.read).

    Returns:
        {criterion: passed}, the value the check measures.
    """
    path = REPORTS / f"{name}.read"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(testplan.verdict_lines(checks)) + "\n")
    return {cid: passed for cid, passed, _ in checks}


def soak_checks(
    report: dict[str, Any], stop: dict[str, Any] | None = None
) -> list[tuple[str, bool, str]]:
    """The release test plan's soak criteria of a saved soak report: W2-W9 and W14 (``camwebcam.verdicts``), RULE.

    RULE is judged on the samples that the stop decision read (``stop``: the judge's decision as saved, with its
    sample count and elapsed time); the samples the session adds after the stop are kept but do not change it (Mac
    run 024: the end samples turned a pass into "continue"). With no decision, on all the samples.
    """
    samples = report["samples"]
    rule = (
        camwebcam.stop_rule(samples[: stop["samples"]], stop["elapsed"])
        if stop
        else camwebcam.stop_rule(samples, samples[-1]["at"] if samples else 0.0)
    )
    return [v for v in camwebcam.verdicts(report) if v[0] != "W13"] + [
        ("RULE", rule[0] == "pass", rule[1])
    ]


def _sync(link: Any) -> None:
    """Trust an inventory only after an idle card and a successful refresh."""
    answer = camrecipes.sync_objects(camrecipes.Cam(link))
    if answer != camlink.OK:
        raise RuntimeError(f"cannot refresh the card inventory: {answer:#06x}")


def empty_movies(link: Any) -> list[camempty.Movie]:
    """The 0-byte MOV files on the card, from objsync's own scan of it. The MTP list, which this read before, leaves
    out every file of size 0 that came since the camera was plugged in, so it passed with such files on the card
    (camera 2026-12-25)."""
    found = camempty.scan(camrecipes.Cam(link))
    if found is None:
        raise RuntimeError("the camera did not scan its card")
    return found


def noted_movies(link: Any) -> list[camempty.Movie]:
    """The empty movies of this camera's sessions that the first start after a new connection deletes."""
    from epm2mod import macptp

    return camempty.noted(macptp.JOURNAL, camprim.camera_serial(link))


def stray_movies(link: Any, before: list[camempty.Movie]) -> list[str]:
    """The empty movies that came since ``before`` and that no later start would delete."""
    known = [*before, *noted_movies(link)]
    return [m[0] for m in empty_movies(link) if m not in known]


#: How often the soak restarts the camera for a battery level word that disagrees with the voltage.
RECOVERIES = 2


def _restart_camera(env: Env, lines: list[str]) -> str:
    """Restart the camera with the cable in (``camrecipes.restart_camera``); the battery before and after."""
    from epm2mod import camrecipes

    cam = camrecipes.Cam(env.opener("mtp"), say=lines.append)  # type: ignore[attr-defined]
    camrecipes.open_session(cam)
    before = camrecipes.read_battery(cam)
    link = camrecipes.restart_camera(cam, "mtp", env.opener)  # type: ignore[attr-defined]
    assert link is not None
    after = camrecipes.read_battery(camrecipes.Cam(link))
    link.close()
    return f"{before} -> {after}"


def to_usb_screen(env: Env, say: Any) -> int:
    """Restart the camera with the cable in (``camrecipes.restart_camera``): with USB Mode MTP it comes back at its
    USB screen, the only screens the flash uploads from (``camrecipes.PC_SCREENS``). Live 0x200 alone leaves live
    view up after a webcam session (camera tasks 054-056). Our session is not opened again after the restart: live 1
    leaves the USB screen (``camrun``), and the flash reads the screen without it.

    Returns:
        The GUI state after the restart.

    Raises:
        pytest.fail: the camera is not at a PC screen.
    """
    cam = camrecipes.Cam(env.opener("mtp"), say=say)  # type: ignore[attr-defined]
    camrecipes.open_session(cam)
    back: list[Any] = []

    def reopen(mode: str) -> None:
        """The new link, kept here: a None answer stops ``restart_camera`` from opening our session on it."""
        back.append(env.opener(mode))  # type: ignore[attr-defined]

    camrecipes.restart_camera(cam, "mtp", reopen)
    link = back[-1]
    state = camprim.gui_state(link)
    link.close()
    if state not in camrecipes.PC_SCREENS:
        pytest.fail(
            f"after the restart the camera shows GUI state 0x{state:04X}, not its USB screen (0x6003 to 0x6005): "
            "the flash would refuse it, so nothing was flashed"
        )
    return state


@WEBCAM
@pytest.mark.slow
def test_soak(env: Env, measure: Measure) -> None:
    """I stream the camera as a webcam until its temperature is flat after two table wraps, within 2 hours."""
    from epm2mod import macptp

    env.need("cam")
    before = env.snapshot()
    report, latest, stop = camwebcam.Report(), camwebcam.Latest(), threading.Event()
    lines: list[str] = []
    counts: dict[str, int] = {}
    restarts: list[str] = []

    def open_link() -> Any:
        """The camera over MTP, as the CLI opens it; its USB product id goes into the report."""
        link = macptp.open_mtp(env.allow)  # type: ignore[attr-defined]
        report.product = link.product
        return link

    decision: dict[str, Any] = {}

    def judge(began: float) -> None:
        """The stop rule on the report's samples, once a minute: end the session when it decides, and keep the
        decision with the samples it read (``soak_checks`` judges RULE on them)."""
        while not stop.wait(60):
            samples, elapsed = list(report.samples), time.monotonic() - began
            verdict, why = camwebcam.stop_rule(samples, elapsed)
            if verdict != "continue":
                decision.update(
                    verdict=verdict, why=why, samples=len(samples), elapsed=elapsed
                )
                stop.set()

    empties = empty_movies(env.link)  # type: ignore[attr-defined]
    ram_before = _list_ram(env.link)  # type: ignore[attr-defined]
    wall0 = time.time()
    with env.released():  # type: ignore[attr-defined]
        server = camwebcam.serve(latest, report, PORT)
        url = f"http://127.0.0.1:{PORT}/stream.mjpg"
        threading.Thread(
            target=support.read_stream, args=(url, stop, counts), daemon=True
        ).start()
        threading.Thread(target=judge, args=(time.monotonic(),), daemon=True).start()
        try:
            for _ in range(RECOVERIES + 1):
                try:
                    camwebcam.run(
                        lambda: cammovie.open_recorder(
                            open_link, _say(lines), journal=macptp.JOURNAL
                        ),
                        camwebcam.Decoder(1920),
                        latest,
                        report,
                        stop,
                        seconds=camwebcam.STOP_CAP
                        + 120,  # the rule fails at its cap first
                        say=_say(lines),
                    )
                    break
                except cammovie.BatteryLevelWrong:
                    # the firmware latched its level word; a cable-in restart clears it and the soak goes on
                    restarts.append(_restart_camera(env, lines))
        finally:
            stop.set()
            server.shutdown()
    saved = _save(
        "soak",
        {
            "report": report.__dict__,
            "lines": lines,
            "restarts": restarts,
            "stop": decision,
        },
    )
    _as_marks(env, saved["report"]["samples"], wall0)
    got = plan_lines("soak", soak_checks(saved["report"], saved["stop"]))
    measure("W2-W9, W14 and RULE", got, {cid: True for cid in got})
    if saved["report"]["cuts"].get(
        "listed"
    ):  # a firmware with the frame list (usb-lcd-frames, webcam-8)
        fl = camwebcam.frame_checks(saved["report"]) + [list_ram_check(ram_before, _list_ram(env.link))]  # type: ignore[attr-defined]
        got = plan_lines("frames", fl)
        measure("FL1-FL6", got, {cid: True for cid in got})
    measure("empty movie files that no later start deletes", stray_movies(env.link, empties), [])  # type: ignore[attr-defined]
    worn = envs.budget(
        envs.BUDGETS["soak"],
        before,
        env.snapshot(),
    )
    measure("wear over budget", worn, [])


#: The frame list's RAM and the bytes around it that no other code may write (the list is 0xBE4F7200-0xBE4F7408).
LIST_RAM, LIST, LIST_END = (0xBE4F7198, 0xBE4F9000), 0xBE4F7200, 0xBE4F7408


def _list_ram(link: Any) -> bytes:
    """The frame list's RAM and its neighbours, by peek."""
    lo, hi = LIST_RAM
    return b"".join(
        camprim.peek(link, a, min(0x800, hi - a)) for a in range(lo, hi, 0x800)
    )


def list_ram_check(before: bytes, after: bytes) -> tuple[str, bool, str]:
    """FL6: no word outside the list changed between the two reads, and the list's magic word is set."""
    lo = LIST_RAM[0]
    outside = [
        hex(lo + i)
        for i in range(0, len(after), 4)
        if after[i : i + 4] != before[i : i + 4] and not LIST <= lo + i < LIST_END
    ]
    magic = int.from_bytes(after[LIST - lo : LIST - lo + 4], "little")
    return (
        "FL6",
        not outside and magic == cammovie.FRAME_LIST_MAGIC,
        f"words changed outside the list: {len(outside)} {outside[:4]}; magic 0x{magic:08X}",
    )


TETHER_CHECKS = {
    "complete files",
    "no duplicates",
    "no photo from before",
    "all shots landed",
    "latency at most 10 s",
}


def _tether_checks(saved: dict[str, Any], measure: Measure) -> None:
    """Require the complete tether verdict. Only the separately measured W13 may fail."""
    lines = re.findall(r"^(PASS|FAIL)\s+(.+?)\s*$", saved["stdout"], re.M)
    assert saved["report"] is not None, "missing session report"
    assert saved["status"] == 0 or (
        saved["status"] == errors.DIFFERS and ("FAIL", "W13") in lines
    )
    checks = {name: verdict for verdict, name in lines if name != "W13"}
    measure("tether checks", checks, {name: "PASS" for name in TETHER_CHECKS})


@WEBCAM
def test_tether(env: Env, measure: Measure) -> None:
    """During a webcam session I take 2 photos from the computer: each lands in my folder, whole and once."""
    env.need("cam")
    folder = REPORTS / "tether"
    report = REPORTS / "tether-session.json"
    report.unlink(missing_ok=True)
    card = _card(env.link)  # type: ignore[attr-defined]
    empties = empty_movies(env.link)  # type: ignore[attr-defined]
    cli = ["uv", "run", "epm2mod", "camera", "webcam", "--port", str(PORT)]
    cli += ["--seconds", str(TETHER_S), "--tether", str(folder)]
    cli += ["--shoot", str(TETHER_SHOTS), "--report", str(report)]
    with env.released():  # type: ignore[attr-defined]
        done = subprocess.run(
            cli, cwd=ROOT, capture_output=True, text=True, timeout=TETHER_S + 600
        )
    saved = _save(
        "tether",
        {
            "status": done.returncode,
            "stdout": done.stdout,
            "stderr": done.stderr[-20000:],
            "report": json.loads(report.read_text()) if report.exists() else None,
        },
    )
    # before any check can fail: the session's photos leave the card whatever the verdict
    empty = stray_movies(env.link, empties)  # type: ignore[attr-defined]
    clear_new_files(env.link, set(card), folder)  # type: ignore[attr-defined]
    changed = card_changes(card, _card(env.link))  # type: ignore[attr-defined]
    # the session's own PASS and FAIL lines are the tether checks; W13 is test_photo_pause's
    _tether_checks(saved, measure)
    measure("empty movie files that no later start deletes", empty, [])
    measure("changes to the card after the session", changed, [])


def _pause(name: str, measure: Measure) -> None:
    """W13 of the session that the check ``name`` saved (REPORTS/NAME.json), with its plan line."""
    path = REPORTS / f"{name}.json"
    if not path.exists():
        pytest.skip(
            f"no saved session {path.name}: run its check first, in the same session"
        )
    session = json.loads(path.read_text())["report"]
    if session:
        session["requested_photos"] = TETHER_SHOTS if name == "tether" else STEPS_SHOTS
    w13 = [v for v in camwebcam.verdicts(session) if v[0] == "W13"] if session else []
    if not w13:
        w13 = [("W13", False, "the session took no photo")]
    plan_lines(name, w13)
    measure("W13", "PASS" if w13[0][1] else w13[0][2], "PASS")


@WEBCAM
@pytest.mark.xfail(reason=PAUSE_KNOWN, strict=False)
def test_photo_pause(measure: Measure) -> None:
    """After each photo of test_tether, my stream comes back within 5 s (W13)."""
    _pause("tether", measure)


#: The photo-step session: its length (s) and its photos (the webcam-6 notes' run, 021 and 025).
STEPS_S, STEPS_SHOTS = 90, 3


@WEBCAM
def test_photo_steps(env: Env, measure: Measure) -> None:
    """I take 3 photos from the computer during a webcam session; each photo's steps are timed (``photo_steps``)."""
    env.need("cam")
    folder = REPORTS / "photo-steps"
    report = REPORTS / "photo-steps-session.json"
    report.unlink(missing_ok=True)
    card = _card(env.link)  # type: ignore[attr-defined]
    empties = empty_movies(env.link)  # type: ignore[attr-defined]
    cli = ["uv", "run", "python", str(Path(__file__).with_name("photo_steps.py"))]
    cli += ["--port", str(PORT), "--seconds", str(STEPS_S), "--tether", str(folder)]
    cli += ["--shoot", str(STEPS_SHOTS), "--report", str(report)]
    with env.released():  # type: ignore[attr-defined]
        done = subprocess.run(
            cli, cwd=ROOT, capture_output=True, text=True, timeout=STEPS_S + 600
        )
    steps = re.findall(r"^STEP +(-?[\d.]+) +(-?[\d.]+) (.+)$", done.stderr, re.M)
    saved = _save(
        "photo-steps",
        {
            "status": done.returncode,
            "stdout": done.stdout,
            "stderr": done.stderr[-20000:],
            "steps": [(float(a), float(b), name) for a, b, name in steps],
            "report": json.loads(report.read_text()) if report.exists() else None,
        },
    )
    # before any check can fail: the session's photos leave the card whatever the verdict
    empty = stray_movies(env.link, empties)  # type: ignore[attr-defined]
    clear_new_files(env.link, set(card), folder)  # type: ignore[attr-defined]
    changed = card_changes(card, _card(env.link))  # type: ignore[attr-defined]
    _tether_checks(saved, measure)
    whole = [s for s in saved["steps"] if s[2] == "recorder.photo (whole)"]
    measure("photos with their steps timed", len(whole), STEPS_SHOTS)
    measure("tracebacks", saved["stderr"].count("Traceback"), 0)
    measure("empty movie files that no later start deletes", empty, [])
    measure("changes to the card after the session", changed, [])


@WEBCAM
@pytest.mark.xfail(reason=PAUSE_KNOWN, strict=False)
def test_photo_steps_pause(measure: Measure) -> None:
    """After each photo of test_photo_steps, my stream comes back within 5 s (W13)."""
    _pause("photo-steps", measure)


def _card(link: Any) -> dict[str, tuple[int, int]]:
    """The card's files over MTP, folders left out: name -> (handle, size)."""
    _sync(link)
    out = {}
    for handle in camprim.object_handles(link):
        info = camprim.object_info(link, handle)
        if not info.folder:
            out[info.name] = (handle, info.size)
    return out


def clear_new_files(link: Any, before: set[str], folder: Path) -> list[str]:
    """Keep a verified copy of each new file before deleting it. Return any names left."""
    left = []
    for name, (handle, size) in sorted(_card(link).items()):
        if name in before:
            continue
        copy = envs.evidence_path(folder, name)
        answer = envs.keep_and_delete(link, handle, size, copy)
        if answer != camlink.OK:
            left.append(name)
    return left


def card_changes(
    before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]
) -> list[str]:
    """What a test left different on the card: each file added, gone or of another size. An empty movie of an earlier
    session may go: the webcam removes those at its start."""
    was = {name: size for name, (_, size) in before.items()}
    now = {name: size for name, (_, size) in after.items()}
    return sorted(
        [f"{n}: added, {now[n]} B" for n in now.keys() - was.keys()]
        + [
            f"{n}: gone"
            for n in was.keys() - now.keys()
            if was[n] or not n.upper().endswith(".MOV")
        ]
        + [
            f"{n}: {was[n]} B, now {now[n]} B"
            for n in was.keys() & now.keys()
            if was[n] != now[n]
        ]
    )


def _movies(link: Any) -> dict[str, tuple[int, int]]:
    """The card's MOV files over MTP: name -> (handle, size)."""
    _sync(link)
    out = {}
    for handle in camprim.object_handles(link):
        info = camprim.object_info(link, handle)
        if info.name.upper().endswith(".MOV"):
            out[info.name] = (handle, info.size)
    return out


def test_normal_movie(env: Env, measure: Measure) -> None:
    """A movie I record with the camera's movie button, with the cable in, is saved whole on the card."""
    cam = env.need("cam", "photos")
    link = env.link  # type: ignore[attr-defined]
    recorder = cammovie.MovieRecorder(link, cam)
    before = _movies(link)
    recorder._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
    # whatever this camera's ◉ Function and movie quality are
    with camrecipes.settings_for(cam, cammovie.RECORD_SETTINGS):
        env.mark("movie start")
        recorder._press_start("start (a normal movie)")
        began = time.monotonic()
        time.sleep(MOVIE_S)
        recorder._press("stop (a normal movie)")
        took = time.monotonic() - began
        env.mark("movie stop")
    camrecipes.wait_card_idle(cam, 30.0)
    time.sleep(3.0)  # the camera closes the file after the stop
    new = {n: v for n, v in _movies(link).items() if n not in before}
    record: dict[str, Any] = {"new": new, "seconds": took}
    if len(new) == 1:
        name, (handle, size) = next(iter(new.items()))
        copy = envs.evidence_path(REPORTS, name)
        deleted = envs.keep_and_delete(link, handle, size, copy)
        record["copy"] = str(copy.relative_to(REPORTS))
        record.update(name=name, size=size, deleted=deleted == camlink.OK)
    saved = _save("normal-movie", record)
    measure("new movie files", len(saved["new"]), 1)
    data = (REPORTS / saved.get("copy", saved["name"])).read_bytes()
    failed = [
        v
        for v in cammovie.movie_verdicts(saved["size"], saved["seconds"], data)
        if not v[1]
    ]
    measure("movie checks that failed", failed, [])
    measure(
        "the movie deleted from the card after its copy", saved.get("deleted"), True
    )


class _App:
    """The local app (``epm2mod serve``) started from the checkout, with its token and log."""

    def __init__(self, log: Path) -> None:
        """Start the app and read its token from its first line."""
        self.log = log
        self.proc = subprocess.Popen(
            ["uv", "run", "epm2mod", "serve", "--no-browser", "--port", str(APP_PORT)],
            cwd=ROOT,
            stdout=log.open("w"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.token = ""
        end = time.monotonic() + 120
        while not self.token and time.monotonic() < end:
            found = re.search(r"#token=(\S+)", log.read_text())
            self.token = found.group(1) if found else ""
            time.sleep(0.5)
        assert self.token, f"the app did not start: {log.read_text()[-2000:]}"

    def api(self, method: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """One call of /api/webcam; its JSON answer."""
        conn = http.client.HTTPConnection("127.0.0.1", APP_PORT, timeout=30)
        conn.request(
            method,
            "/api/webcam",
            json.dumps(body) if body else None,
            {"X-EPM2-Token": self.token, "Content-Type": "application/json"},
        )
        answer: dict[str, Any] = json.loads(conn.getresponse().read())
        return answer

    def streaming(self) -> str:
        """Start the webcam and wait until it streams; the last status, with the app's error text after an error."""
        self.api("POST", {"action": "start", "width": 1920})
        end, status, error = time.monotonic() + START_WAIT, "", ""
        while time.monotonic() < end and status not in ("streaming", "error"):
            time.sleep(1)
            answer = self.api("GET")
            status, error = str(answer.get("status")), str(answer.get("error", ""))
        return f"error: {error}" if status == "error" else status


@contextlib.contextmanager
def menubar_off(device: camdevice.Device) -> Iterator[None]:
    """The menu bar app switched off while the app from the checkout runs, and back on as it was, also after a
    failure. The menu bar app frees the webcam's address only for a server that launch.sh started (EPM2Mod.app), and
    the checkout's ``epm2mod serve`` is not one (camera task 063)."""
    if device.menubar_status() != "on":
        yield
        return
    program = str(device.program)
    login = device.run([program, "menubar", "status"]).strip()
    device.menubar(False)
    try:
        yield
    finally:
        device.menubar(True)
        if login != "on":
            device.run([program, "menubar", "login", "off"])


def _kill(proc: subprocess.Popen[bytes]) -> None:
    """Kill the process and its children at once, as a crash or a power loss of the computer would."""
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


#: The settings each start of ``test_crash_restore`` finds on the camera, as an owner may have them: ◉ Function Magnify
#: (camera 2026-12-25: the webcam did not start), and Motion JPEG 1280 x 720, which makes no H.264 frames.
OWNER_SETTINGS = {"cli": {48: 2267}, "app": {45: 3, 405: 1}}


@WEBCAM
@pytest.mark.parametrize("start", OWNER_SETTINGS)
def test_crash_restore(env: Env, measure: Measure, start: str) -> None:
    """The webcam streams whatever function my movie button has (the CLI) and whatever my movie quality is (the app).
    After it is killed mid-stream, my next start writes every setting it changed back, one log line each, and takes my
    camera out of the restore file."""
    cam = env.need("cam")
    with camrecipes.settings_for(cam, OWNER_SETTINGS[start]):
        _crash_restore(env, measure, start)


def _user_values(link: Any) -> dict[str, list[int]]:
    """The (stored, current) values of the settings a webcam session changes, by name."""
    return {
        name: [camprim.get_setting(link, info, stored) for stored in (True, False)]
        for name, (info, _) in cammovie.SESSION_SETTINGS.items()
    }


def _crash_restore(env: Env, measure: Measure, start: str) -> None:
    """``test_crash_restore`` on the settings the camera has now."""
    from epm2mod import macptp

    journal = macptp.JOURNAL
    link = env.link  # type: ignore[attr-defined]
    serial = camprim.camera_serial(link)

    def waiting() -> Any:
        """What the restore file holds of this camera; another camera's entry stays there."""
        return json.loads(journal.read_text()).get(serial) if journal.exists() else None

    if waiting():
        pytest.skip(
            f"{journal} waits from an earlier session: start the webcam once, so it restores the settings"
        )
    mine = _user_values(link)
    empties = empty_movies(link)
    logs = [REPORTS / f"crash-{start}-{n}.log" for n in (1, 2)]
    logs[0].parent.mkdir(parents=True, exist_ok=True)
    cli = ["uv", "run", "epm2mod", "camera", "webcam", "--port", str(PORT)]
    apps = camdevice.Device(Path("/Applications/EPM2Mod.app"), camdevice.mac_major())
    menubar = menubar_off(apps) if start == "app" else contextlib.nullcontext()
    with menubar, env.released():  # type: ignore[attr-defined]
        if start == "cli":
            first = subprocess.Popen(
                cli,
                cwd=ROOT,
                stdout=logs[0].open("w"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            end = time.monotonic() + START_WAIT
            while not waiting() and time.monotonic() < end:
                time.sleep(1)
            time.sleep(15)  # mid-stream: the session starts in about 6 s
            _kill(first)
        else:
            app = _App(logs[0])
            status = app.streaming()
            _kill(app.proc)
            assert status == "streaming", (status, logs[0].read_text()[-2000:])
        left = waiting()
        if start == "cli":
            done = subprocess.run(
                [*cli, "--seconds", "30"],
                cwd=ROOT,
                stdout=logs[1].open("w"),
                stderr=subprocess.STDOUT,
                timeout=600,
            )
            status = "streaming" if done.returncode == 0 else f"exit {done.returncode}"
        else:
            app = _App(logs[1])
            status = app.streaming()
            app.api("POST", {"action": "stop"})
            time.sleep(10)  # the session's end writes its settings back
            app.proc.terminate()
            app.proc.wait(60)
    saved = _save(
        f"crash-restore-{start}",
        {
            "before": mine,
            "journal_at_kill": left,
            "second_start": status,
            "log": logs[1].read_text(),
            "journal_after": waiting(),
            "after": _user_values(env.link),  # type: ignore[attr-defined]
        },
    )
    measure("the next start streamed", saved["second_start"], "streaming")
    changed = {
        name: value
        for name, value in saved["before"].items()
        if value != [cammovie.SESSION_SETTINGS[name][1]] * 2
    }
    measure("restore file at the kill", saved["journal_at_kill"], changed)
    restored = re.findall(r"restore: (.+?) back to (-?\d+)", saved["log"])
    measure(
        "restore lines",
        sorted((name, int(value)) for name, value in restored),
        sorted((name, value[0]) for name, value in changed.items()),
    )
    measure("restore file after the next start", saved["journal_after"], None)
    measure("settings after", saved["after"], saved["before"])
    measure("empty movie files that no later start deletes", stray_movies(env.link, empties), [])  # type: ignore[attr-defined]


#: The Backlit LCD time the screen check sets (s; setting 161), and how long it reads the timer after each event.
SCREEN_BACKLIT, SCREEN_WATCH = 8, 13.0
#: The webcam session of the screen check: its longest length (s), the seconds it may still light the screen by itself
#: after its start, and the seconds with no key after them.
SCREEN_SESSION, SCREEN_START, SCREEN_QUIET = 150, 10.0, 10.0
#: The longest wait for the screen to go dark: the Backlit LCD time and ``camscreen.SLACK``, and a margin that the
#: judge then fails (s).
SCREEN_DARK = 15.0


class ScreenWatch:
    """The backlight's state every ``EVERY`` s and the Debug Log's records, by phase, on whatever link is open.

    It only peeks, from its own thread; the link's lock makes each peek one whole exchange. The log's rings hold 512
    records and live view fills them in under a minute, so they are read every ``LOG_EVERY`` s.
    """

    EVERY, LOG_EVERY = 0.25, 3.0

    def __init__(self, words: Any) -> None:
        """No link and no phase yet; ``words`` decodes the Debug Log."""
        self.words = words
        self.samples: list[tuple[float, str, int, int]] = []
        self.records: dict[str, list[dict[str, Any]]] = {}
        self.presses: list[tuple[str, float | None, float | None]] = []
        self.phase, self.lost, self.error = "", 0, ""
        self.now = (0.0, 0, 0)
        self.link: Any = None
        self.seen: list[int] | None = None
        self.lock = threading.RLock()
        self.began = self.logged = time.monotonic()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self) -> None:
        """Sample until ``stop``; a link that ends drops out until ``use`` gives the next one."""
        while not self.stopped.wait(self.EVERY):
            with self.lock:
                if self.link is None:
                    continue
                try:
                    now = time.monotonic()  # when the reading started: see ``until``
                    held, lit = camscreen.read_light(self.link)
                    self.now = (now, held, lit)
                    self.samples.append(
                        (round(now - self.began, 2), self.phase, held, lit)
                    )
                    if now - self.logged >= self.LOG_EVERY:
                        self._log()
                except (
                    Exception
                ) as error:  # the session closed its link: the next phase brings one
                    self.link, self.error = None, f"{type(error).__name__}: {error}"

    def start_at(self, link: Any) -> None:
        """Count the log's records from here on: what the rings overwrote of earlier work is no loss of this test."""
        self.seen = camrun.Rings(link, self.words).seen

    def _log(self) -> None:
        """Add the records written since the last read to this phase."""
        rings = camrun.Rings(self.link, self.words)
        if self.seen is not None:
            # a count below the cursor: the ring started again, so all of it is new (as camrun.read_log)
            rings.seen = [s if s <= n else 0 for s, n in zip(self.seen, rings.seen)]
        self.records.setdefault(self.phase, []).extend(rings.poll())
        self.seen, self.logged = rings.seen, time.monotonic()
        self.lost += rings.lost

    def use(self, link: Any, phase: str = "") -> Any:
        """Read ``link`` from now on (None: none), in ``phase`` when it is given; return it."""
        with self.lock:
            if self.link is not None:
                with contextlib.suppress(Exception):
                    self._log()
            self.link, self.phase = link, phase or self.phase
        return link

    def until(self, lit: int, timeout: float) -> float | None:
        """Wait until a reading that starts after this call has the backlight ``lit`` (dark: held off too); the
        seconds it took, None after ``timeout``."""
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            read, held, now = self.now
            if read >= start and now == lit and held == 1 - lit:
                return round(time.monotonic() - start, 1)
            time.sleep(self.EVERY / 2)
        return None

    def press(self, link: Any, name: str, lit: Any = lambda: None) -> None:
        """Press the shutter button halfway over the cable, and time the light and the dark after it; ``lit`` runs
        between the two."""
        start = time.monotonic()
        with (
            camshell.deferred_signals()
        ):  # a press without its release leaves the button held
            camprim.ui_key(link, camprim.Key.SHUTTER_HALF, 0)
            time.sleep(0.25)
            camprim.ui_key(link, camprim.Key.SHUTTER_HALF, 1)
        on = self.until(1, 5.0)
        lit()
        off = None if on is None else self.until(0, SCREEN_DARK)
        if off is not None:
            off = round(time.monotonic() - start, 1)
        self.presses.append((name, on, off))

    def stop(self) -> None:
        """End the thread."""
        self.use(None)
        self.stopped.set()
        self.thread.join()


def _webcam_screen(env: Env, watch: ScreenWatch, lines: list[str]) -> bool:
    """A webcam session with a quiet start, two half presses and the computer's photo, each after the screen is dark.

    Returns:
        True when the photo was taken and the picture came back after it.
    """
    from epm2mod import macptp

    report, stop, session = camwebcam.Report(), threading.Event(), camwebcam.Session()
    links: list[Any] = []

    def open_link() -> Any:
        """The session's own link, which the watch reads too."""
        links.append(watch.use(macptp.open_mtp(env.allow), "webcam start"))  # type: ignore[attr-defined]
        return links[-1]

    def steps() -> None:
        """What the photographer does during the session; its end stops the session."""
        try:
            end = time.monotonic() + START_WAIT
            while session.quiet() and time.monotonic() < end and not stop.is_set():
                time.sleep(0.2)
            stop.wait(SCREEN_START)
            watch.use(watch.link, "webcam")
            stop.wait(SCREEN_QUIET)
            for n in (1, 2):
                watch.press(links[-1], f"webcam {n}")
            watch.use(watch.link, "photo")
            session.photo()
            end = time.monotonic() + 40
            while session.quiet() and time.monotonic() < end:
                time.sleep(0.2)
            watch.until(0, SCREEN_DARK)
        except Exception as error:  # the judge fails on what is missing
            lines.append(f"webcam steps: {type(error).__name__}: {error}")
        finally:
            stop.set()

    driver = threading.Thread(target=steps, daemon=True)
    driver.start()
    try:
        camwebcam.run(
            lambda: cammovie.open_recorder(
                open_link, _say(lines), journal=macptp.JOURNAL
            ),
            camwebcam.Decoder(1920),
            camwebcam.Latest(),
            report,
            stop,
            seconds=SCREEN_SESSION,
            say=_say(lines),
            session=session,
        )
    finally:
        stop.set()
        driver.join(60)
    return any(taken and back is not None for _, back, taken in report.photos)


def _tether_screen(env: Env, watch: ScreenWatch, folder: Path, say: Any) -> int:
    """Tethered shooting from a dark screen, as ``camera tether`` runs it: it goes dark, a half press, one photo with
    the shutter button. Returns the photos that landed in ``folder``."""
    from epm2mod import macptp

    links: list[Any] = []

    def open_link() -> Any:
        """The run's own link, which the watch reads too."""
        links.append(watch.use(macptp.open_mtp(env.allow), "tether"))  # type: ignore[attr-defined]
        return links[-1]

    tether = camtether.Tether(open_link, folder, say=say)

    def shoot() -> None:
        """The run; its error is in ``tether.error``."""
        with contextlib.suppress(Exception):
            tether.run(count=1)

    runner = threading.Thread(target=shoot, daemon=True)
    runner.start()
    try:
        end = time.monotonic() + 60
        while tether.status == camtether.WAITING and time.monotonic() < end:
            time.sleep(0.2)
        if tether.status == camtether.CONNECTED:
            watch.until(0, SCREEN_DARK)
            watch.press(links[-1], "tether")
            camrecipes.take_photo(camrecipes.Cam(links[-1]))
            runner.join(60)
    finally:
        tether.stop()
        runner.join(60)
    say(f"tether: {tether.status}, error {tether.error}")
    return len(tether.report.completed)


def screen_verdicts(saved: dict[str, Any]) -> list[tuple[str, bool, str]]:
    """LCD1-LCD3, SCR1-SCR4 and SCR6-SCR8 from the saved record of ``test_screen``."""
    records = {
        name: saved["records"].get(name, [])
        for name in (
            "plug",
            "webcam start",
            "webcam",
            "photo",
            "after",
            "tether",
            "idle",
        )
    }
    plug = camscreen.since_start(records["plug"])
    session = records["webcam start"] + records["webcam"] + records["photo"]
    after = records["after"]
    return [
        *camscreen.screen_checks(
            SCREEN_BACKLIT, saved["idle"], plug, session, saved["after"], after
        ),
        *camscreen.session_checks(
            SCREEN_BACKLIT,
            {
                "plug": plug,
                "webcam": session + after,
                "tether": records["tether"],
                "idle": records["idle"],
            },
            saved["photo"],
        ),
        camscreen.light_checks(SCREEN_BACKLIT, saved["samples"], saved["presses"]),
    ]


@WEBCAM
def test_screen(env: Env, measure: Measure) -> None:
    """Plugged in over MTP, my screen goes dark after my Backlit LCD time and lights at a button press, also while I
    tether; a webcam session keeps it dark, and a press lights it for that time (LCD1-LCD3, SCR1-SCR4, SCR6-SCR8).
    """
    from epm2mod import macptp, paths, scriptlab
    from epm2mod.eventlog import load_dictionary

    env.need("cam")
    repo = paths.RepoPaths(ROOT)
    watch = ScreenWatch(
        load_dictionary(scriptlab.build_events(repo, repo.build(env.build)))
    )
    lines: list[str] = []
    folder = REPORTS / time.strftime(
        "screen-%Y%m%d-%H%M%S"
    )  # new: an old file of the same name is not saved again
    empties, earlier = empty_movies(env.link), noted_movies(env.link)  # type: ignore[attr-defined]
    # the restart lists the empty movies that the list has not had yet: they are not the test's
    card = _card(env.link) | {m[0]: (0, 0) for m in empties}  # type: ignore[attr-defined]
    values = {camscreen.BACKLIT_LCD: SCREEN_BACKLIT, camrecipes.DEBUG_LOG: 1}
    with camrecipes.settings_for(env.cam, values):  # type: ignore[arg-type]
        with env.released():  # type: ignore[attr-defined]
            try:
                # LCD1: a cable-in restart puts the camera in MTP; then our session ends, as no app holds it
                cam = camrecipes.Cam(macptp.open_mtp(env.allow), say=lines.append)  # type: ignore[attr-defined]
                camrecipes.open_session(cam)
                watch.start_at(cam.link)  # the rings keep their count over the restart
                link = camrecipes.restart_camera(cam, "mtp", env.opener)  # type: ignore[attr-defined]
                assert link is not None
                camprim.live(link, camlink.END_SESSION)
                watch.use(link, "plug")
                idle = camscreen.watch(link, SCREEN_WATCH, time.sleep, time.monotonic)
                watch.use(None)
                link.close()
                # LCD2 and LCD3: a webcam session, then the timer from its end (live 0x200)
                photo = _webcam_screen(env, watch, lines)
                link = watch.use(macptp.open_mtp(env.allow), "after")  # type: ignore[attr-defined]
                after = camscreen.watch(link, SCREEN_WATCH, time.sleep, time.monotonic)
                watch.use(None)
                link.close()
                landed = _tether_screen(env, watch, folder, _say(lines))
                # no session of ours but for the press itself: over MTP the shell answers only inside one (live 3)
                link = watch.use(macptp.open_mtp(env.allow), "idle")  # type: ignore[attr-defined]
                watch.until(0, SCREEN_DARK)
                camrecipes.open_session(camrecipes.Cam(link, say=lines.append))
                watch.press(
                    link,
                    "no session",
                    lambda: camprim.live(link, camlink.END_SESSION),
                )
                watch.use(None)
                link.close()
            finally:
                watch.stop()
    saved = _save(
        "screen",
        {
            "idle": idle,
            "after": after,
            "records": watch.records,
            "lost": watch.lost,
            "samples": watch.samples,
            "presses": watch.presses,
            "photo": photo,
            "landed": landed,
            "lines": lines,
        },
    )
    # before any check can fail: the test's photos leave the card whatever the verdict
    made = _card(env.link).keys() - card.keys()  # type: ignore[attr-defined]
    clear_new_files(env.link, set(card), folder / "card")  # type: ignore[attr-defined]
    changed = card_changes(card, _card(env.link))  # type: ignore[attr-defined]
    stray = stray_movies(env.link, empties)  # type: ignore[attr-defined]
    left = [m[0] for m in empty_movies(env.link) if m in earlier]  # type: ignore[attr-defined]
    checks = screen_verdicts(saved)
    got = plan_lines("screen", checks)
    measure("LCD and SCR", got, {cid: True for cid in got})
    measure("Debug Log records lost", saved["lost"], 0)
    measure("photos landed while tethering", saved["landed"], 1)
    # the computer's in the webcam session, the photographer's while tethering: no half press released the shutter
    photos = {Path(n).stem for n in made if not n.upper().endswith(".MOV")}
    measure("photos the test took", len(photos), 2)
    measure(
        "empty movies the test left",
        sorted({n for n in made if n.upper().endswith(".MOV")} | set(stray)),
        [],
    )
    measure("changes to the card after the test", changed, [])
    # the restart made a new connection, so the webcam session's start had every file in its list
    measure("empty movie files of earlier sessions", left, [])


def run_shown(
    cli: list[str], stdin: Any, timeout: float
) -> subprocess.CompletedProcess[str]:
    """Run ``cli`` with its stdout and stderr as one text, each line also on the terminal as it comes: the owner
    reads the flash's steps there (the presses after the write), which a captured run hid.

    Raises:
        subprocess.TimeoutExpired: it ran longer than ``timeout`` s (it is killed).
    """
    proc = subprocess.Popen(
        cli,
        cwd=ROOT,
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: list[str] = []

    def copy() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            lines.append(line)
            print(line, end="", file=sys.__stderr__, flush=True)

    reader = threading.Thread(target=copy, daemon=True)
    reader.start()
    try:
        status = proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise
    reader.join(10)
    return subprocess.CompletedProcess(cli, status, "".join(lines), "")


#: The release run's image is the Disable IBIS one (the release test plan; every test body has a broken IBIS).
FLASH_ARGS = ["--disable-ibis"]


def flash_args(name: str, label: str, image: str) -> list[str]:
    """``camera flash``'s arguments: the build ``name``, and with ``image`` (a file made elsewhere) its ``label`` for
    ``--image-on-stdin``, which needs the name too (as ``camflash.flash_on`` sends it).
    """
    return [
        "camera",
        "flash",
        *FLASH_ARGS,
        name,
        *(["--image-on-stdin", label] if image else []),
    ]


@WEBCAM
@pytest.mark.person
def test_usb_update(env: Env, measure: Measure, pytestconfig: pytest.Config) -> None:
    """I update the camera's firmware over the cable in MTP with `epm2mod camera flash`, and it then runs the build
    I wrote (MTP1-MTP3), with the update on a lit screen (SCRUP, SCR5). With ``--install`` the camera runs another
    build before it; else it writes the image the camera runs again.
    """
    from epm2mod import macptp, paths, scriptlab
    from epm2mod.eventlog import load_dictionary

    env.need("cam")
    has = subprocess.run(
        ["uv", "run", "epm2mod", "camera", "flash", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if has.returncode != 0:
        pytest.skip("this checkout has no `epm2mod camera flash` (PR #173)")
    repo = paths.RepoPaths(ROOT)
    build = repo.build(pytestconfig.getoption("build") or env.build)
    words = load_dictionary(scriptlab.build_events(repo, build))
    # On a computer without the MN103 toolchain (the owner's Mac) the image comes made and checked from the desktop
    # runner (`build make` and the start-up checks run there): EPM2_E2E_IMAGE names its file.
    image = os.environ.get("EPM2_E2E_IMAGE", "")
    if wanted := pytestconfig.getoption("sha256"):  # the record names this file
        file = Path(image) if image else ROOT / f"build/{build.name}-no-stabilizer.BIN"
        measure("image sha256", hashing.sha256_bytes(file.read_bytes()), wanted)
    cli = ["uv", "run", "epm2mod", *flash_args(build.name, str(build.label), image)]
    with camrecipes.settings_for(env.cam, {camrecipes.DEBUG_LOG: 1}):  # type: ignore[arg-type]
        with env.released():  # type: ignore[attr-defined]
            screen = to_usb_screen(env, print)
            # the lit-screen question and the owner's presses can each wait hours: a day bounds the whole flash, and
            # the camera waits at its USB screen, so the time is not live view
            with open(image or os.devnull, "rb") as stdin, env.at_usb_screen():  # type: ignore[attr-defined]
                done = run_shown(cli, stdin, 2 * camflash.BACK_WAIT)
            link = macptp.open_mtp(env.allow)  # type: ignore[attr-defined]
            label = cammovie.firmware_label(lambda a, n: camprim.peek(link, a, n))
            rings = camrun.Rings(link, words)
            rings.seen = [0, 0]
            records = rings.poll()
            link.close()
    saved = _save(
        "usb-update",
        {
            "status": done.returncode,
            "stdout": done.stdout,
            "stderr": "",
            "image": image,
            "screen": screen,
            "label": label,
            "from": env.build,
            "events": [r.get("event") for r in records],
            "records": records,
        },
    )
    said = saved["stdout"] + saved["stderr"]
    checks = [
        (
            "MTP1",
            "update operations in USB mode MTP" in said,
            "the command found the update operations over MTP",
        ),
        (
            "MTP2",
            saved["status"] == 0 and saved["label"] == build.label,
            f"exit {saved['status']}, label {saved['label']} (build {build.label})",
        ),
        (
            "MTP3",
            "usb_fw_reg" in saved["events"]
            and "usb_fw_op" in saved["events"]
            and "usb_fw_refused" not in saved["events"],
            f"usb_fw records: {sorted({e for e in saved['events'] if str(e).startswith('usb_fw')})}",
        ),
        *camscreen.update_checks(saved["records"]),
    ]
    got = plan_lines("usb-update", checks)
    measure("MTP1-MTP3, SCRUP and SCR5", got, {cid: True for cid in got})
