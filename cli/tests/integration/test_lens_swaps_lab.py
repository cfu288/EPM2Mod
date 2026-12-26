"""The script of the camera run with two lenses (tests/on_request/test_lens_swaps.py) on the firmware in the emulator: the
lens changes come from the lab instead of a person. The lab records no movie and does not sleep: the lens change of the
movie comes in playback, and tests/unit/test_lensjudge.py gives the judges of the movie and of the sleep logs made by hand."""

from __future__ import annotations

import contextlib
import itertools
import json
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import fanout
import lensjudge as judge
import pytest
from cameralab import CameraLab
from envs import ROOT
from featurecases import Bench, CameraCase, bench, run_camera  # noqa: F401
from featurelab import Lab, event_words
from test_camera_cases import Rehearsal, SlowLink

from epm2mod import camprim
from epm2mod.errors import UnavailableError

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


def rehearse(
    bench: Bench,
    lab: Lab,
    monkeypatch: pytest.MonkeyPatch,
    person: Callable[[str], None],
) -> tuple[CameraCase, str, str]:
    """Run the script on the firmware; ``person`` does what the terminal says. Gives the case, its outcome and its reason."""
    folder = Path(tempfile.mkdtemp(dir=bench.folder))
    link = SlowLink(lab, folder, 0.0, 0.0, 0)

    def movie_swap(s: swaps.Swaps, first: int) -> None:
        s.mark()
        s.swap("6", "While the movie records", lambda lens: lens == first)
        s.c.measure("6. no Myset before it ends", any(map(judge.asks, s.records())), False)
        lab.key("PLAY", 1500)
        says = lambda log: judge.reattached(log, first, s.dial(0))  # noqa: E731
        s.step("6. after it", says, s.reads, s.myset(0))

    starts = itertools.count(1)

    def restart(_: object) -> None:
        lenses.start(lab, FIRST)
        # two starts in the lab write the same records at the same times, which no camera does: a menu tells them apart
        lab.ask("run", ms=100 * next(starts))
        lab.key("MENU", 600)
        lab.live_view()

    monkeypatch.setattr(swaps, "PERSON", 20.0)
    monkeypatch.setattr(swaps, "tell", person)
    monkeypatch.setattr(swaps, "movie_swap", movie_swap)
    monkeypatch.setattr(swaps, "asleep", lambda *_: None)
    monkeypatch.setattr(swaps, "back_with", lambda *_: None)
    monkeypatch.setattr(swaps, "restart", restart)
    body = Rehearsal(link, event_words(bench.build))
    body.env = None
    body.released = contextlib.nullcontext  # type: ignore[method-assign]
    case = CameraCase(body, CameraLab(link, link.wait, lambda: link.now))
    return case, *run_camera(swaps.test_two_lenses.check, case)


def wrong(case: CameraCase) -> list[str]:
    """What the case measured and did not expect."""
    # each start in the emulator logs the same error, which no camera has (experiments/2026-11-15-log)
    return [
        f"{m['field']}: {m['measured']}, not {m['expected']}"
        for m in case.measures
        if m["measured"] != m["expected"]
        and not (m["field"].startswith("firmware errors") and set(m["measured"]) == {BOOT})
    ]


@pytest.mark.slow  # three minutes: the script waits as on a camera
def test_the_camera_run(bench: Bench, lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each step of the run passes on the firmware, and the camera has its settings again and no link."""
    said = []

    def person(text: str) -> None:
        said.append(text)
        if "SAME" in text:
            lenses.attach(lab, FIRST)
        elif "movie" in text:
            lab.key("PLAY", 1500)
            for lens in (lenses.NO_LENS, FIRST):
                lenses.put_on(lab, lens)
                lenses.lens_event_elsewhere(lab)
        elif "Switch the camera off" in text:
            lenses.start(lab, SECOND)
        elif "Left" not in text:
            lenses.attach(lab, SECOND)

    case, outcome, reason = rehearse(bench, lab, monkeypatch, person)
    assert not reason and not wrong(case), f"{outcome}: {reason} {wrong(case)}"
    assert "no verdict" not in case.notes, case.notes["no verdict"]
    assert not any(judge.links(lenses.stored(lab)))
    assert "the last lens" in said[-1], said


@pytest.mark.slow  # half a minute each
@pytest.mark.parametrize("stop", ["error", "Ctrl-C", "lost cable", "cable stays out"])
def test_a_run_that_stops(bench: Bench, lab: Lab, monkeypatch: pytest.MonkeyPatch, stop: str) -> None:
    """The run stops after the first link: the link goes away, or the terminal says what is still on the camera."""
    said = []
    dead = False
    ask = camprim.gui_state

    def person(text: str) -> None:
        nonlocal dead
        said.append(text)
        if "SAME" not in text:
            return
        assert judge.links(lenses.stored(lab)) == [FIRST[0], 0, 0, 0]
        if stop == "error":
            raise ValueError("a fault in the script")
        if stop == "Ctrl-C":
            raise KeyboardInterrupt
        dead = True
        raise UnavailableError("the camera is gone")

    def gui_state(link: object) -> int:
        if dead:
            raise UnavailableError("the camera is gone")
        return ask(link)  # type: ignore[arg-type]

    def reconnect(s: swaps.Swaps) -> None:
        nonlocal dead
        if stop == "cable stays out":
            raise swaps.NotRun("nobody came")
        dead = False

    monkeypatch.setattr(swaps, "reconnect", reconnect)
    monkeypatch.setattr(camprim, "gui_state", gui_state)
    if stop == "Ctrl-C":
        with pytest.raises(KeyboardInterrupt):
            rehearse(bench, lab, monkeypatch, person)
    else:
        case, outcome, reason = rehearse(bench, lab, monkeypatch, person)
        assert outcome == "failed" and reason
    store = lenses.stored(lab)
    if stop == "cable stays out":
        assert "did not answer" in said[-1] and "Myset1 and Myset2" in said[-1]
        return
    assert not any(judge.links(store)) and store[36:40] == bytes(4)
    assert [lab.ask("get", id=1003 + n) for n in range(1, 5)] == [0] * 4
    assert "the last lens" in said[-1], said


@pytest.mark.slow
def test_a_store_that_is_not_empty(bench: Bench, lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """With a link on the camera the run does not start, and the store and the Mysets stay as they are."""
    lenses.seed(lab, {3: lenses.ZOOM}, last=FIRST[0])
    before = lenses.stored(lab)
    _, outcome, reason = rehearse(bench, lab, monkeypatch, lambda _: None)
    assert outcome == "not run" and "Myset3 is linked" in reason, reason
    assert lenses.stored(lab) == before
    assert [lab.ask("get", id=1003 + n) for n in range(1, 5)] == [0] * 4


# ---- the file of the sleep step


def _records(session: int, *records: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"cpu": 0, "seq": n, "time_us": 100 * n, "session": session, **r}
        for n, r in enumerate(records)
    ]


def test_the_start_that_slept() -> None:
    """The script finds the start with the sleeps in the card's log, and gives no verdict when records are missing."""

    def gui(state: int) -> dict[str, Any]:
        return {"event": "gui_state", "args": {"state": hex(state)}}

    boot = {"event": "boot", "args": {}}
    older = _records(4, boot, gui(judge.ASLEEP), gui(0x5100))  # a sleep of another day
    last = _records(5, boot, gui(0x5100))
    slept = _records(6, boot, gui(judge.ASLEEP), gui(0x5100))
    cable = _records(7, boot, gui(0x6000))
    gap = {"marker": "gap", "cpu": 0, "seq": 1, "lost": 30}
    file = [gap, *older, *last, *slept, *cable, gap]
    assert swaps.one_start(file, last[-1]) == (slept, "")
    assert swaps.one_start([*older, *last, *slept[:1], gap, *slept[1:], *cable], last[-1])[1]
    assert "does not reach back" in swaps.one_start([*slept, *cable], last[-1])[1]
    # no sleep: the judge gets what there is, and fails it
    assert swaps.one_start([*older, *last, *cable], last[-1]) == (cable, "")
