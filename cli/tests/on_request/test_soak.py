"""The webcam's soak: up to two hours of streaming, after a change of the streaming code. It is no regression case: no report,
table, time limit or release check counts it.

    uv run pytest tests/on_request/test_soak.py -m e2e --build NAME --sha256 HEX
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import support
import webcamlab as web
from envs import REPORTS
from featurecases import CameraCase, camera

from epm2mod import cammovie, camwebcam


@camera("webcam", seconds=7500, mac=True)
def test_soak(c: CameraCase) -> None:
    """The webcam streams for an hour and more, past two resets of the movie's tables, until the camera's heat stays level."""
    from epm2mod import macptp

    report, latest, stop = camwebcam.Report(), camwebcam.Latest(), threading.Event()
    lines: list[str] = []
    decision: dict[str, Any] = {}
    env = c.env.env

    def judge(began: float) -> None:
        """Ask the stop rule once a minute, and keep the decision with the samples it read."""
        while not stop.wait(60):
            samples, elapsed = list(report.samples), time.monotonic() - began
            verdict, why = camwebcam.stop_rule(samples, elapsed)
            if verdict != "continue":
                decision.update(
                    verdict=verdict, why=why, samples=len(samples), elapsed=elapsed
                )
                stop.set()

    def open_link() -> Any:
        """The camera, as the command opens it; its USB product goes into the report."""
        link = macptp.open_mtp(env.allow)
        report.product = link.product
        return link

    empty, before = web.empty_movies(c.env.link), web.list_ram(c.env.link)
    with c.released():
        server = camwebcam.serve(latest, report, web.PORT)
        viewer: tuple[str, threading.Event, dict[str, int]] = (
            f"http://127.0.0.1:{web.PORT}/stream.mjpg",
            stop,
            {},
        )
        threading.Thread(target=support.read_stream, args=viewer, daemon=True).start()
        threading.Thread(target=judge, args=(time.monotonic(),), daemon=True).start()
        try:
            camwebcam.run(
                lambda: cammovie.open_recorder(
                    open_link, web.say(lines), journal=macptp.JOURNAL
                ),
                camwebcam.Decoder(1920),
                latest,
                report,
                stop,
                seconds=camwebcam.STOP_CAP + 120,  # the rule fails at its cap first
                say=web.say(lines),
            )
        finally:
            stop.set()
            server.shutdown()
    saved = report.__dict__
    (REPORTS / "cases" / "soak.json").write_text(
        json.dumps({"report": saved, "lines": lines}, default=str)
    )
    c.check("the stream", web.soak_checks(saved, decision or None))
    frames = camwebcam.frame_checks(saved)
    c.check(
        "the frame list",
        [*frames, web.list_ram_check(before, web.list_ram(c.env.link))],
    )
    c.measure(
        "empty movie files that no later start deletes",
        web.stray_movies(c.env.link, empty),
        [],
    )
