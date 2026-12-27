"""What a card script that ran a camera case (``when=CARD``) left on the card, and the case's measures of it.

A result of such a case depends on this module and not on cardcase.py, which records it.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from envs import ROOT, STOCK_ERRORS
from featurelab import event_words

from epm2mod import camscript, scriptlab, testcases
from epm2mod.errors import Epm2ModError
from epm2mod.eventlog import decode
from epm2mod.fileio import read_bytes, read_json
from epm2mod.paths import RepoPaths

LOG = "EPM2LOG.BIN"


class CardRun:
    """One run of a case's card script: the values that it read, the files that it wrote, and what the case measures."""

    def __init__(
        self, folder: Path, test: camscript.Test, run: camscript.Run
    ) -> None:
        self.folder, self.test, self.run = folder, test, run
        self.preconditions: dict[str, str] = {}
        self.measures: list[dict[str, Any]] = []
        self.notes: dict[str, Any] = {}

    def measure(
        self, field: str, measured: Any, expected: Any, other: bool = False
    ) -> None:
        """As ``CameraCase.measure``."""
        kept = {"field": field, "measured": measured, "expected": expected}
        self.measures.append({**kept, "other": True} if other else kept)

    def value(self, info: int) -> int | None:
        """The last value that the script read of a setting; None when it read none."""
        read = [
            self.run.results[n].value
            for n, op in enumerate(self.test.ops)
            if op.kind == "get" and op.args[0] == info and n in self.run.results
        ]
        return read[-1] if read else None

    def file(self, name: str) -> bytes:
        """A file that the script wrote, or nothing when it is missing: a run that stopped early is a failed one."""
        path = self.folder / name
        return path.read_bytes() if path.is_file() else b""


def measured(
    case: testcases.Case, folder: Path, build: str, sha256: str
) -> tuple[CardRun, float]:
    """The measures of the run in the card's log, and how long it took (s). A result depends on this code.

    Raises:
        Epm2ModError: the log is of another build, image or script.
    """
    paths, source = RepoPaths(ROOT), testcases.card_script(case)
    form = camscript.Format.load(read_json(paths.location("script_tables")))
    test = camscript.parse(source.read_text(encoding="utf-8"), form)
    if test.build != build:
        raise Epm2ModError(f"{source.name} is for the build {test.build}, not {build}")
    # the second image is the one for a broken stabilizer, and a script's stamp is another one there
    second = testcases.images(ROOT, build).index(sha256) == 1
    seed = scriptlab.stamp_seed(paths, paths.build(build), second)
    data, at = camscript.compile_test(test, seed, form)
    log = read_bytes(folder / LOG)
    events = camscript.last_run(list(decode(log, event_words(build))), form)
    # what the camera did after the script is not the case's
    ends = [n for n, e in enumerate(events) if e["event"] == "cmd_end"]
    events = events[: ends[0] + 1] if ends else events
    run = camscript.run_of(test, events, at, form)
    if run.stamp != int.from_bytes(data[4:8], "little"):
        raise Epm2ModError(f"the log is of another script or image than {source.name}")

    c = CardRun(folder, test, run)
    module = importlib.import_module(f"features.{case.file.stem}")
    getattr(module, f"test_{case.name}").check(c)
    found = camscript.verdicts(test, run)[1]
    c.measure("the script's criteria", found, dict.fromkeys(found, camscript.PASS))
    c.measure("the script's end status", run.status, 0)
    codes = [e["args"]["code"] for e in events if e["event"] == "fw_error"]
    errors = [x for x in codes if int(str(x), 0) not in STOCK_ERRORS]
    c.measure("firmware errors in the Debug Log", errors, [], True)
    return c, (events[-1]["time_us"] - events[0]["time_us"]) / 1e6
