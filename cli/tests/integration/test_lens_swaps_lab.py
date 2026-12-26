"""The script of the camera run with two lenses (tests/on_request/test_lens_swaps.py) on the firmware in the emulator: the
lens changes come from the lab instead of a person. The lab records no movie and does not sleep: the lens change of the
movie comes in playback, and the judge of the sleep log gets logs made here."""

from __future__ import annotations

import contextlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import fanout
import pytest
from cameralab import CameraLab
from envs import ROOT
from featurecases import Bench, CameraCase, bench, run_camera  # noqa: F401
from featurelab import Lab, event_words
from test_camera_cases import Rehearsal, SlowLink

sys.path[:0] = [str(ROOT / "cli" / "tests" / d) for d in ("on_request", "regression")]
import test_lens_mysets as lenses  # noqa: E402
import test_lens_swaps as swaps  # noqa: E402

FIRST, SECOND = lenses.L17, lenses.L45
BOOT = "0x2A001001"


@pytest.fixture
def lab(bench: Bench) -> Any:
    """The build under test with the first lens attached."""
    build = (ROOT / "data" / "builds" / f"{bench.build}.json").read_text()
    if "data/specs/myset-lens.json" not in json.loads(build)["specs"]:
        pytest.skip(f"{bench.build} has no Mysets by Lens")
    start = {
        "state": bench.state(fanout.camera("second-camera")),
        "card": None,  # with its small card the lab can show Card Error over live view (2026-12-04-iso-low, 9.9)
    }
    with Lab(bench.image, texts=bench.texts, **start) as made:
        made.live_view()
        lenses.put_on(made, FIRST)
        yield made


@pytest.mark.slow  # three minutes: the script waits as on a camera
def test_the_camera_run(
    bench: Bench, lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each step of the run passes on the firmware, and the camera has its settings again and no link."""
    folder = Path(tempfile.mkdtemp(dir=bench.folder))
    link = SlowLink(lab, folder, 0.0, 0.0, 0)

    def person(text: str) -> None:
        if "SAME" in text:
            lenses.attach(lab, FIRST)
        elif "movie" in text:
            lab.key("PLAY", 1500)
            for lens in (lenses.NO_LENS, FIRST):
                lenses.put_on(lab, lens)
                lenses.lens_event_elsewhere(lab)
        elif "Switch the camera off" in text:
            lenses.start(lab, SECOND)
        else:
            lenses.attach(lab, SECOND)

    def movie_swap(s: swaps.Swaps) -> None:
        s.swap("While the movie records: attach the FIRST lens.")
        s.c.measure("no Myset before it ends", swaps.ASKED in s.rule(), False)
        lab.key("PLAY", 1500)
        s.is_on("after it: the first lens's Myset", 0)

    monkeypatch.setattr(swaps, "PERSON", 20.0)
    monkeypatch.setattr(swaps, "tell", person)
    monkeypatch.setattr(swaps, "movie_swap", movie_swap)
    monkeypatch.setattr(swaps, "asleep", lambda *_: None)
    monkeypatch.setattr(swaps, "back_with", lambda *_: None)
    monkeypatch.setattr(swaps, "restart", lambda _: lenses.start(lab, FIRST))
    body = Rehearsal(link, event_words(bench.build))
    body.env = None
    body.released = contextlib.nullcontext  # type: ignore[method-assign]
    case = CameraCase(body, CameraLab(link, link.wait, lambda: link.now))
    outcome, reason = run_camera(swaps.test_two_lenses.check, case)
    # each start in the emulator logs the same error, which no camera has (experiments/2026-11-15-log)
    wrong = [
        m
        for m in case.measures
        if m["measured"] != m["expected"]
        and not (m["field"].startswith("firmware errors") and set(m["measured"]) == {BOOT})
    ]
    assert not reason and not wrong, f"{outcome}: {reason} {wrong}"


def _gui(state: int) -> dict[str, Any]:
    return {"event": "gui_state", "args": {"state": hex(state)}}


def _rule(lens: int, what: str) -> dict[str, Any]:
    return {
        "event": "myset_lens",
        "args": {"lens": hex(lens), "at": {"what": what}},
    }


def test_the_sleep_log() -> None:
    """The judge passes the log of two sleeps that is right, and names what is wrong in others."""
    one, two, done = FIRST[0], SECOND[0], {"event": "myset_mode", "args": {}}
    sleep = [_gui(0x2001), _gui(0x5100)]
    start = [_gui(0x5100), _rule(two, "same lens as at power-off")]
    good = [*start, *sleep, _rule(two, swaps.NEW), *sleep, _rule(one, swaps.ASKED), done]
    assert all(swaps.sleep_steps(good, one, two).values())
    again = [*start, *sleep, _rule(two, swaps.ASKED), done, *sleep, _rule(one, swaps.ASKED), done]
    never = [*start, *sleep, _rule(two, swaps.NEW), *sleep, _rule(one, swaps.NO_LINK)]
    for log, wrong in (
        (again, "the same lens after sleep brings no Myset"),
        (never, "the other lens after sleep brings its Myset"),
        ([*start, _rule(one, swaps.ASKED), done], "the camera slept twice"),
    ):
        assert [k for k, ok in swaps.sleep_steps(log, one, two).items() if not ok] == [
            wrong
        ]
