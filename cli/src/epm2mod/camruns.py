"""The sealed record of a whole camera session, as the test suite wrote it until 2026-12-25: one JSON file in the project's
camera runs folder. The records stay as evidence; the regression cases have their own (``regression``).

A record (``SCHEMA``) holds:

- ``name``, ``day``, ``env`` (camera), ``build`` (name), ``label`` and ``build_sha256`` (the files that may have been flashed);
- ``setup``: the computer and the camera's USB bus and port;
- ``checks``: each with its ``outcome``, ``verdict``, ``reason``, ``measures`` (``field``, ``measured``, ``expected``) and
  side effects;
- ``before`` and ``after``: the first and the last snapshot; ``wear``: ``used`` and ``budget``, for each of ``COUNTERS``;
- ``left_out``: each test that the run left out, with what covers it;
- ``sha256``: the seal (``runchecks.digest``), so an edited record fails.

``problems`` recomputes every verdict from the measures and the wear from the snapshots. The module needs only the standard
library, so a check without the package's dependencies can import it.
"""

from __future__ import annotations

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
    left_out: dict[str, str] | None = None,
) -> Run:
    """The sealed record of a session's check results (the test suite's), with the wear ``budget`` it declared and
    the tests it ``left_out``, each with what covers it."""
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
        **({"left_out": left_out} if left_out else {}),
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
