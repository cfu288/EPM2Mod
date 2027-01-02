"""Reads the file of the first release run with a page, whose pytest plugin wrote other events than ``rig.Run`` reads.

Its lines: {"t", "case", "phase": "start" | "setup" | "call" | "teardown" | "finish", "took", "outcome"}. They have neither the
list of cases nor the end of the run nor a lock. The list comes from ``plan``, a file that pytest's own selection made.
"""

from __future__ import annotations

from typing import Any

Event = dict[str, Any]


class WaitLog:
    """Turns the plugin's lines into the events of ``rig.Run``, for one file."""

    def __init__(self, plan: Event) -> None:
        """``plan``: {"file": the number of the run file it belongs to, "title", "cases"}."""
        self.plan = plan
        self.outcomes: dict[str, str] = {}
        self.seconds = 0.0

    def events(self, line: Event) -> list[Event]:
        """The events of one line, as ``rig.Run.apply`` takes them."""
        if line.get("e") == "alive":
            return [line]
        phase, case = line.get("phase"), line.get("case")
        if phase == "start":
            self.outcomes, self.seconds = {}, 0.0
            return [{"e": "start", "t": line["t"], "id": case}]
        if phase == "finish":
            found = set(self.outcomes.values())
            verdict = "FAIL" if "failed" in found else "SKIP" if "skipped" in found else "PASS"
            return [{"e": "case", "t": line["t"], "id": case, "verdict": verdict, "seconds": self.seconds}]
        if phase:
            self.outcomes[phase] = line["outcome"]
            self.seconds += line["took"]
        return []

    def opening(self, file: str) -> list[Event]:
        """The plan, when it belongs to this file."""
        return [{"e": "plan", **self.plan}] if self.plan.get("file") == file else []
