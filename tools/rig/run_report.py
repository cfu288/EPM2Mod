"""A pytest plugin for the camera tests on the rig: write the run file that ``rig.py`` shows (``pytest -p run_report``).

``job.py`` starts pytest with the open run file. The plugin stays outside ``cli/tests``, because a change there can make camera
results due again.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest


class Report:
    """Writes the events of one session."""

    def __init__(self, fds: list[int]) -> None:
        """``fds``: the run file, and then what else holds a lock."""
        self.file = fds[0]
        for fd in fds:
            os.set_inheritable(fd, False)  # a program that a test leaves behind must not hold the locks
        self.problem = ""
        self.began = 0.0
        self.phases: list[pytest.TestReport] = []

    def put(self, event: str, **values: Any) -> None:
        """Write one event. An error here must not stop the tests."""
        try:
            line = json.dumps({"t": round(time.time(), 2), "e": event, **values}, default=str)
            os.write(self.file, line.encode() + b"\n")
        except OSError as error:
            print(f"run file: {error}", file=sys.__stderr__)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Write the cases that will run, in their order."""
        cases, planned = [], planned_seconds()
        for item in session.items:
            mark = item.get_closest_marker("case")
            feature, sentence = mark.args if mark else ("", "")
            name = getattr(item, "originalname", item.name).removeprefix("test_")
            shown = f"{feature} / {name}" if feature else name
            seconds = planned.get(f"{feature}.{name}", 0)
            cases.append({"id": item.nodeid, "name": shown, "sentence": sentence, "seconds": seconds})
        self.put("plan", cases=cases)

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        """A case begins."""
        self.began, self.phases = time.time(), []
        self.put("start", id=nodeid)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Keep the results of the set-up, the case and its end."""
        self.phases.append(report)

    def pytest_runtest_logfinish(self, nodeid: str) -> None:
        """A case ended: its verdict, and the reason unless it passed."""
        bad = [r for r in self.phases if r.failed]
        skipped = [r for r in self.phases if r.skipped]
        values: dict[str, Any] = {"verdict": "FAIL" if bad else "SKIP" if skipped else "PASS"}
        if bad or skipped:
            values["reason"] = self.reason((bad or skipped)[0])
        self.put("case", id=nodeid, seconds=round(time.time() - self.began, 1), **values)

    def reason(self, report: pytest.TestReport) -> str:
        """What was measured wrong, from the case's record. Without one, what pytest says."""
        if report.failed:
            for key, value in report.user_properties:
                if key == "case_id" and (wrong := wrong_measures(str(value), self.began)):
                    return wrong
        told: Any = report.longrepr
        if isinstance(told, tuple):
            return str(told[2])
        crash = getattr(told, "reprcrash", None)
        return str(crash.message if crash else told)[:500]

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        """Give the results the id of the case's record."""
        if mark := item.get_closest_marker("case"):
            name = getattr(item, "originalname", item.name).removeprefix("test_")
            item.user_properties.append(("case_id", f"{mark.args[0]}.{name}"))

    def pytest_keyboard_interrupt(self, excinfo: pytest.ExceptionInfo[BaseException]) -> None:
        """Ctrl-C, or a session that refused the camera (``pytest.exit``)."""
        self.problem = str(excinfo.value) or type(excinfo.value).__name__

    def pytest_unconfigure(self, config: pytest.Config) -> None:
        """The session ended, and its fixtures too: what it left on the camera and on the card."""
        ours: Any = sys.modules.get("conftest")
        left: list[str] = config.stash.get(ours.LEFT, []) if ours else []
        strays: list[str] = config.stash.get(ours.STRAYS, []) if ours else []
        self.put("tests", left=left, strays=strays, problem=self.problem)


def planned_seconds() -> dict[str, int]:
    """{case id: what it may take (s)}, from the cases of this checkout."""
    from epm2mod import testcases

    return {c.id: c.seconds for c in testcases.cases(Path(__file__).resolve().parents[2])}


def wrong_measures(case_id: str, since: float) -> str:
    """The measures of the case's last attempt that were not as expected, when this session wrote it."""
    from epm2mod import testcases

    root = Path(__file__).resolve().parents[2]
    path = testcases.record_path(root, case_id)
    if not path.is_file() or path.stat().st_mtime < since:
        return ""
    last = testcases.load(root, case_id)["attempts"][-1]
    wrong = [m for m in last["measures"] if m["measured"] != m["expected"]]
    said = [f"{m['field']}: measured {m['measured']}, expected {m['expected']}" for m in wrong]
    return "; ".join([*([last["reason"]] if last["reason"] else []), *said])[:1000]


def pytest_configure(config: pytest.Config) -> None:
    """Start the report, when ``job.py`` started pytest."""
    if fds := os.environ.pop("RIG_RUN_FDS", ""):
        config.pluginmanager.register(Report([int(x) for x in fds.split(",")]), "run-report")
