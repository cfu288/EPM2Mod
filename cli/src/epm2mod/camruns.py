"""The sealed record of a camera run before a release: one compact JSON file in the project's camera runs folder.

The test suite writes it when it runs on the camera with ``--record NAME``, in a file named for its day and its name. A release of
the pinned build (``epm2mod release check``) and ``epm2mod build pin`` need a record of the build's camera run that
passes ``problems``; the camera evidence check of a pull request checks every record that the change adds or edits.

A record (``SCHEMA``) holds:

- ``name``, ``day``, ``env`` (camera, or the environment that ran the checks), ``build`` (name), ``label`` and
  ``build_sha256`` (the sha256 of each file of the build that may have been flashed: the build and its Disable IBIS
  variant, or the one file the run names);
- ``setup``: the computer and the camera's USB bus and port, read from the computer;
- ``checks``: for each check its ``id``, ``scenario``, ``outcome`` (passed, failed or skipped), ``verdict``,
  ``reason``, a camera script's end ``status`` (0: it ran to its end; absent for other checks), ``measures`` (each ``field``, ``measured``, ``expected``), and its side effects (``before``,
  ``after``, ``changed``, and ``samples`` with only the keys of ``SAMPLE_KEYS``);
- ``before`` and ``after``: the first and the last snapshot of the session; ``wear``: ``used`` (``used`` of them)
  and ``budget``, each a value for each of ``COUNTERS``;
- ``sha256``: the seal (``runchecks.digest``), so an edited record fails.

The checks recompute every verdict from the measures and the wear from the snapshots; the stored verdicts are only
compared with them. The module needs only the standard library, so a check without the package's dependencies can
import it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .runchecks import digest, seal

Run = dict[str, Any]

SCHEMA = "epm2-camera-run/1"
COUNTERS = ("shutter", "flashes", "replugs", "live_view_min")
#: The snapshot keys a record keeps for each sample; the before and after snapshots keep every key.
SAMPLE_KEYS = (
    "t",
    "event",
    "temperature",
    "battery",
    "heap",
    "shutter",
    "usb_connects",
    "live_view_min",
)


def used(before: Run, after: Run) -> dict[str, float]:
    """The wear from snapshot ``before`` to snapshot ``after``, for each of ``COUNTERS``."""
    keys = {"replugs": "usb_connects"}
    return {
        k: (after.get(keys.get(k, k)) or 0) - (before.get(keys.get(k, k)) or 0)
        for k in COUNTERS
    }


def verdict(check: Run) -> str:
    """The verdict of a check from its stored values: skipped, failed (a measure differs, or a reason) or passed."""
    if check.get("outcome") == "skipped":
        return "skipped"
    differ = [m for m in check.get("measures", []) if m["measured"] != m["expected"]]
    return "failed" if differ or check.get("reason") else "passed"


def make(
    name: str,
    day: str,
    build: str,
    label: str,
    shas: list[str],
    results: list[Run],
    budget: dict[str, float],
) -> Run:
    """The sealed record of a session's check results (the test suite's), with the wear ``budget`` it declared."""
    checks, snaps = [], []
    for r in results:
        side = r.get("side_effects") or {}
        if side.get("before"):
            snaps.append(side["before"])
        if side.get("after"):
            snaps.append(side["after"])
        checks.append(
            {
                "id": r["id"],
                "scenario": r["scenario"],
                "outcome": r["outcome"],
                "reason": r["reason"],
                **({"status": r["status"]} if r.get("status") is not None else {}),
                "measures": r.get("measures", []),
                "env": side.get("env", ""),
                "before": side.get("before", {}),
                "after": side.get("after", {}),
                "changed": side.get("changed", []),
                "samples": [
                    {k: s[k] for k in SAMPLE_KEYS if k in s}
                    for s in side.get("samples", [])
                ],
            }
        )
    for c in checks:
        c["verdict"] = verdict(c)
    envs = sorted({c["env"] for c in checks if c["env"]})
    before, after = (snaps[0], snaps[-1]) if snaps else ({}, {})
    doc: Run = {
        "schema": SCHEMA,
        "name": name,
        "day": day,
        "env": envs[0] if len(envs) == 1 else ",".join(envs),
        "build": build,
        "label": label,
        "build_sha256": sorted(set(shas)),
        "setup": before.get("setup", {}),
        "checks": checks,
        "before": before,
        "after": after,
        "wear": {"used": used(before, after), "budget": budget},
    }
    return seal(doc)


def problems(doc: Run) -> list[str]:
    """What is wrong with a record: its schema or seal, a verdict or the wear that its values do not give, and a check
    that failed. A declared expected failure (pytest's xfail, as W13's accepted known issue) is stored as skipped.
    """
    if doc.get("schema") != SCHEMA:
        return [f"the schema is {doc.get('schema')!r}, not {SCHEMA}"]
    if doc.get("sha256") != digest(doc):
        return ["the seal does not match: the record was edited after the run"]
    out = []
    for c in doc["checks"]:
        if c["verdict"] != verdict(c):
            out.append(
                f"{c['id']}: the verdict is {c['verdict']}, its values give {verdict(c)}"
            )
    failed = [c["id"] for c in doc["checks"] if verdict(c) == "failed"]
    if failed:
        out.append("failed: " + ", ".join(failed))
    wear = doc["wear"]
    if wear["used"] != used(doc["before"], doc["after"]):
        out.append("the wear does not match the first and the last snapshot")
    for k in COUNTERS:
        if wear["used"].get(k, 0) > wear["budget"].get(k, 0):
            out.append(
                f"wear {k}: used {wear['used'][k]}, budget {wear['budget'].get(k, 0)}"
            )
    return out


def release_problems(folder: Path, build: str, shas: list[str]) -> list[str]:
    """Empty when ``folder`` holds a passing record of a camera run of ``build`` with one of ``shas``."""
    seen = []
    for path in sorted(folder.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("build") != build or not set(shas) & set(
            doc.get("build_sha256", [])
        ):
            continue
        why = problems(doc)
        if doc.get("env") != "camera":
            why.append(f"it ran on {doc.get('env')!r}, not the camera")
        if not doc.get("checks"):
            why.append("it holds no check")
        if not why:
            return []
        seen.append(f"{path.name}: " + "; ".join(why))
    return seen or [
        f"no record in {folder.name}/ of a camera run of {build} ({', '.join(shas)}): "
        "run the e2e suite on the camera with --record NAME"
    ]
