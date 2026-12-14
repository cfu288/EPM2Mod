"""The webcam and the camera's own movies over the cable, through the shipped code paths. The webcam runs on macOS only
(``serve.make_webcam``), so its checks skip elsewhere; the normal movie needs only the cable.

Wear: none of these presses the shutter or needs a replug. The soak is the one long run (live view up to 2 h, at pin
time); the crash checks stream about a minute each; the normal movie records 20 s and leaves its file on the card.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import envs
from checks import Measure
from envs import REPORTS, ROOT, Env

from epm2mod import cammovie, camprim, camrecipes, camwebcam

WEBCAM = pytest.mark.skipif(
    sys.platform != "darwin", reason="the webcam runs on macOS only"
)
#: The webcam's stream port in these checks, and the app's port.
PORT, APP_PORT = 8484, 8899
#: How long the normal movie records (s).
MOVIE_S = 20.0
#: The longest wait for a webcam session to start (s): the first start of the app also installs PyAV.
START_WAIT = 180.0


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
                "battery": {"vbat16": s["vbat16"]},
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

    def open_link() -> Any:
        """The camera over MTP, as the CLI opens it; its USB product id goes into the report."""
        link = macptp.open_mtp(env.allow)  # type: ignore[attr-defined]
        report.product = link.product
        return link

    def judge(began: float) -> None:
        """The stop rule on the report's samples, once a minute: end the session when it decides."""
        while not stop.wait(60):
            if camwebcam.stop_rule(report.samples, time.monotonic() - began)[0] != (
                "continue"
            ):
                stop.set()

    wall0 = time.time()
    with env.released():  # type: ignore[attr-defined]
        server = camwebcam.serve(latest, report, PORT)
        url = f"http://127.0.0.1:{PORT}/stream.mjpg"
        threading.Thread(
            target=camwebcam.read_stream, args=(url, stop, counts), daemon=True
        ).start()
        threading.Thread(target=judge, args=(time.monotonic(),), daemon=True).start()
        try:
            camwebcam.run(
                lambda: cammovie.open_recorder(
                    open_link, _say(lines), {}, journal=macptp.JOURNAL
                ),
                camwebcam.Decoder(1920),
                latest,
                report,
                stop,
                seconds=camwebcam.STOP_CAP + 120,  # the rule fails at its cap first
                say=_say(lines),
            )
        finally:
            stop.set()
            server.shutdown()
    saved = _save("soak", {"report": report.__dict__, "lines": lines})
    _as_marks(env, saved["report"]["samples"], wall0)
    samples = saved["report"]["samples"]
    rule = camwebcam.stop_rule(samples, samples[-1]["at"] if samples else 0.0)
    measure("stop rule", rule, ("pass", rule[1]))
    failed = [v for v in camwebcam.verdicts(saved["report"]) if not v[1]]
    measure("webcam requirements that failed", failed, [])
    worn = envs.budget(
        envs.Budget(
            "proves the webcam runs past the table wraps until the heat is flat",
            live_view_min=125,
        ),
        before,
        env.snapshot(),
    )
    measure("wear over budget", worn, [])


def _movies(link: Any) -> dict[str, tuple[int, int]]:
    """The card's MOV files over MTP: name -> (handle, size)."""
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
    env.mark("movie start")
    recorder._press_start("start (a normal movie)")
    began = time.monotonic()
    time.sleep(MOVIE_S)
    recorder._press("stop (a normal movie)")
    took = time.monotonic() - began
    env.mark("movie stop")
    camrecipes.wait_card_idle(cam, 30.0)
    time.sleep(3.0)  # the camera closes the file after the stop
    camprim.objsync(link)
    new = {n: v for n, v in _movies(link).items() if n not in before}
    record: dict[str, Any] = {"new": new, "seconds": took}
    if len(new) == 1:
        name, (handle, size) = next(iter(new.items()))
        (REPORTS / name).parent.mkdir(parents=True, exist_ok=True)
        (REPORTS / name).write_bytes(camprim.read_object(link, handle, size))
        record.update(name=name, size=size)
    saved = _save("normal-movie", record)
    measure("new movie files", len(saved["new"]), 1)
    data = (REPORTS / saved["name"]).read_bytes()
    failed = [
        v
        for v in cammovie.movie_verdicts(saved["size"], saved["seconds"], data)
        if not v[1]
    ]
    measure("movie checks that failed", failed, [])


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
        """Start the webcam and wait until it streams; the last status."""
        self.api("POST", {"action": "start", "width": 1920})
        end, status = time.monotonic() + START_WAIT, ""
        while time.monotonic() < end and status not in ("streaming", "error"):
            time.sleep(1)
            status = str(self.api("GET").get("status"))
        return status


def _kill(proc: subprocess.Popen[bytes]) -> None:
    """Kill the process and its children at once, as a crash or a power loss of the computer would."""
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


@WEBCAM
@pytest.mark.parametrize("start", ["cli", "app"])
def test_crash_restore(env: Env, measure: Measure, start: str) -> None:
    """After the webcam is killed mid-stream, my next start (the CLI, or the app opened again) writes my Debug Log,
    brightness and Rec View back, one log line each, and removes the restore file."""
    from epm2mod import macptp

    env.need("cam")
    journal = macptp.JOURNAL
    if journal.exists():
        pytest.skip(
            f"{journal} waits from an earlier session: start the webcam once, so it restores the settings"
        )
    link = env.link  # type: ignore[attr-defined]
    mine = {
        name: camprim.get_setting(link, info, True)
        for name, info in cammovie.JOURNAL_SETTINGS.items()
    }
    logs = [REPORTS / f"crash-{start}-{n}.log" for n in (1, 2)]
    logs[0].parent.mkdir(parents=True, exist_ok=True)
    cli = ["uv", "run", "epm2mod", "camera", "webcam", "--port", str(PORT)]
    with env.released():  # type: ignore[attr-defined]
        if start == "cli":
            first = subprocess.Popen(
                cli,
                cwd=ROOT,
                stdout=logs[0].open("w"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            end = time.monotonic() + START_WAIT
            while not journal.exists() and time.monotonic() < end:
                time.sleep(1)
            time.sleep(15)  # mid-stream: the session starts in about 6 s
            _kill(first)
        else:
            app = _App(logs[0])
            status = app.streaming()
            _kill(app.proc)
            assert status == "streaming", logs[0].read_text()[-2000:]
        left = json.loads(journal.read_text()) if journal.exists() else None
        if start == "cli":
            subprocess.run(
                [*cli, "--seconds", "30"],
                cwd=ROOT,
                stdout=logs[1].open("w"),
                stderr=subprocess.STDOUT,
                timeout=600,
            )
            status = "ended"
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
            "journal_after": journal.exists(),
            "after": {
                name: camprim.get_setting(env.link, info, True)  # type: ignore[attr-defined]
                for name, info in cammovie.JOURNAL_SETTINGS.items()
            },
        },
    )
    measure("restore file at the kill", saved["journal_at_kill"], saved["before"])
    restored = re.findall(r"restore: (.+?) back to (-?\d+)", saved["log"])
    measure(
        "restore lines",
        sorted((name, int(value)) for name, value in restored),
        sorted(saved["before"].items()),
    )
    measure("restore file after the next start", saved["journal_after"], False)
    measure("settings after", saved["after"], saved["before"])
