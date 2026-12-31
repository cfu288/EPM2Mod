"""The program that judges a card script's run (cardcase.py), on made-up files."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cardcase
import cardexample
import cardrun
import pytest
from envs import ROOT

from epm2mod import camscript, scriptlab, testcases
from epm2mod.errors import Epm2ModError
from epm2mod.fileio import read_json
from epm2mod.paths import RepoPaths

#: No case of the suite has ``CARD`` now, so an example stands for one: Light Box.two_photos as a card script ran it until
#: 2026-12-30 (cardexample.py).
ID = cardexample.CASE.id
STANDARD, NO_STABILIZER = "a" * 64, "b" * 64
CASE = cardexample.CASE
SOURCE = cardexample.SCRIPT.read_text()
PATHS = RepoPaths(ROOT)
FORM = camscript.Format.load(read_json(PATHS.location("script_tables")))
TEST = camscript.parse(SOURCE, FORM)
BUILD = PATHS.build(TEST.build)
DUMPS = ["EPM2S1A.BIN", "EPM2S1B.BIN", "EPM2S1E.BIN", "EPM2S1F.BIN"]
SETTINGS = {"26": [3] * 4, "257": [0] * 4, "27": [5] * 4}


@pytest.fixture(autouse=True)
def example(monkeypatch: pytest.MonkeyPatch) -> None:
    """The suite has the example."""
    cardexample.add(monkeypatch)


def records(source: str = SOURCE, box: int = 11, error: str = "0x19000C02") -> list[dict[str, Any]]:
    """The log of a run of the Disable IBIS image: ``box`` is the display that INFO reaches."""
    seed = scriptlab.stamp_seed(PATHS, BUILD, True)
    data, at = camscript.compile_test(camscript.parse(source, FORM), seed, FORM)
    rows: list[tuple[str, dict[str, Any]]] = [("cmd_start", {"stamp": hex(int.from_bytes(data[4:8], "little"))})]
    values = {43: [3, 3], 257: [1], 27: [0, box]}
    for offset, n in at.items():
        rows.append(("cmd_op", {"op": offset, "at": 0x5100}))
        op = TEST.ops[n]
        if op.kind == "get":
            rows.append(("cmd_val", {"op": offset, "value": values[op.args[0]].pop(0)}))
        elif op.kind == "shell":
            rows.append(("cmd_val", {"op": offset, "value": 0}))
    rows += [("fw_error", {"code": error}), ("cmd_end", {"end": 0, "state": 0x5100})]
    rows.append(("fw_error", {"code": "0x12345678"}))  # after the script
    return [{"seq": n, "session": 1, "time_us": n * 1_000_000, "event": e, "args": a} for n, (e, a) in enumerate(rows)]


@pytest.fixture
def card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    """A card's folder with this log and two pictures on the display, and the camera's settings before and after."""
    monkeypatch.setattr(testcases, "images", lambda root, build: (STANDARD, NO_STABILIZER))
    monkeypatch.setattr(testcases, "record_path", lambda root, name: tmp_path / "record.json")

    def snapshot(name: str, **changes: Any) -> None:
        saved = {"settings": SETTINGS, "serial": "XYZ000243", "label": BUILD.label, "clock": f"2026/12/27 0{len(name)}:00:00"}
        (tmp_path / f"{name}.json").write_text(json.dumps({**saved, "dial": 1, "mysets": None, **changes}))

    def make(log: list[dict[str, Any]], pictures: list[bool] | None = None, **changes: Any) -> Path:
        (tmp_path / "EPM2LOG.BIN").write_text(json.dumps(log))
        for name in DUMPS:
            (tmp_path / name).write_bytes(b"")
        monkeypatch.setattr(cardrun, "decode", lambda data, words: json.loads(data))
        monkeypatch.setattr(cardexample, "PICTURES", pictures or [True, True])
        snapshot("old", **changes)
        snapshot("after")
        snapshot("changed", settings={**SETTINGS, "257": [1] * 4})
        return tmp_path

    return make


def judge(folder: Path, build: str = TEST.build, sha256: str = NO_STABILIZER) -> dict[str, Any]:
    """The record after a run is judged."""
    doc: dict[str, Any] = json.loads(cardcase.judge(ID, folder, folder / "old.json", build, sha256).read_text())
    return doc


def test_a_pass_counts_after_the_restore_is_confirmed(card: Callable[..., Path]) -> None:
    folder = card(records())
    doc = judge(folder)
    (one,) = doc["attempts"]
    assert testcases.passed(one) and one["outcome"] == "passed" and testcases.record_problems(doc) == []
    assert one["ran by"].startswith("card script card_example.src, sha256 ") and one["camera"] == "243"
    held = {one["sha256"]: cardcase.UNCONFIRMED}
    assert doc["open"] == held
    with pytest.raises(Epm2ModError, match="not the snapshot of the last attempt"):
        cardcase.confirm(ID, folder / "after.json", folder / "after.json")
    with pytest.raises(Epm2ModError, match="not from after it"):
        cardcase.confirm(ID, folder / "old.json", folder / "old.json")
    assert testcases.load(ROOT, ID)["open"] == held
    assert cardcase.confirm(ID, folder / "old.json", folder / "changed.json")
    assert "257" in testcases.load(ROOT, ID)["open"][one["sha256"]]
    assert cardcase.confirm(ID, folder / "old.json", folder / "after.json") == []
    assert "open" not in testcases.load(ROOT, ID)


@pytest.mark.parametrize(
    ("log", "pictures", "field"),
    [
        (records(box=8), None, "INFO shows the Light Box"),
        (records(), [True, False], "a picture on the left and on the right"),
        (records(error="0x12010002"), None, "firmware errors in the Debug Log"),
        (records()[:-2], None, "the script's end status"),
    ],
)
def test_a_failed_run_is_kept(card: Callable[..., Path], log: Any, pictures: Any, field: str) -> None:
    (one,) = judge(card(log, pictures))["attempts"]
    assert one["outcome"] == "failed" and not testcases.passed(one)
    assert field in [m["field"] for m in one["measures"] if m["measured"] != m["expected"]]


def test_what_is_refused_leaves_no_record(card: Callable[..., Path]) -> None:
    folder = card(records())
    for more, why in (
        ({"sha256": "c" * 64}, "is no image of"),
        ({"build": "webcam-16"}, "the camera had the build label"),
        ({"sha256": STANDARD}, "another script or image"),  # the log is of the other image
    ):
        with pytest.raises(Epm2ModError, match=why):
            judge(folder, **more)
    with pytest.raises(Epm2ModError, match="the camera had the build label 2026.01.01"):
        judge(card(records(), label="2026.01.01"))
    with pytest.raises(Epm2ModError, match="another script or image"):
        judge(card(records(SOURCE.replace("key LEFT", "key RIGHT"))))
    with pytest.raises(Epm2ModError, match="no case that a card script runs"):
        cardcase.card_case("Light Box.info_reaches_the_light_box")
    assert not (folder / "record.json").exists()


def test_a_file_that_is_not_copied_yet_leaves_no_record(card: Callable[..., Path]) -> None:
    """On 2026-12-28 a run was recorded as failed because its picture was still on the card."""
    folder = card(records())
    (folder / "EPM2S1E.BIN").unlink()
    with pytest.raises(Epm2ModError, match="copy these files from the card first: EPM2S1E.BIN"):
        judge(folder)
    assert not (folder / "record.json").exists()


def test_one_run_is_one_attempt(card: Callable[..., Path]) -> None:
    judge(folder := card(records()))
    with pytest.raises(Epm2ModError, match="has this log already"):
        judge(folder)


def test_new_reading_code_judges_the_last_run_again(
    card: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """On 2026-12-29 a new log event made the Light Box case due, though nothing that ran on the camera changed."""
    judge(folder := card(records()))
    depends = testcases.depends
    monkeypatch.setattr(testcases, "depends", lambda *a: {**depends(*a), "log": "new"})
    judge(folder)
    first, again = testcases.load(ROOT, CASE)["attempts"][-2:]
    assert again["outcome"] == "passed" and again["notes"]["judged again, the run of"] == first["day"]
    with pytest.raises(Epm2ModError, match="has this log already"):  # the same code gives nothing new
        judge(folder)
