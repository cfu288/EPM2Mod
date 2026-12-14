"""The checks of one saved camera run: assert helpers that every level of the test suite imports.

The checks decide a run from its saved run file alone, on any target of the suite (fake, emulator or camera). A run
tool (live_webcam.py, live_movie.py, live_app.sh) or a target writes one JSON file per run (``SCHEMA``):

- ``kind`` (webcam, app or movie), ``plan`` (its key in expected.json "live"), ``build_sha256`` (the firmware the
  owner flashed), ``setup`` (mac, port: direct or dock, cable), ``ended`` ("clean", or why the session ended);
- ``reads``: the camera read at the start and at the end (phase), each with its time ``at`` (s), shutter count,
  settings table, battery, temperature (raw body thermistor, sensor reading and level, the firmware's state SAFE,
  WARNING or LOCK, the sensor's warn and lock thresholds), card files (name: size), free bytes, build label and the
  decoded Debug Log events;
- ``samples``: the snapshots during the run (temperature, battery, frame rate and longest gap since the last), each
  with its ``trigger``: "interval" (every expected.json "live" "snapshots" "every" s, 60 by default) or the event
  that took it (table_reset, photo, restart, reconnect, temperature_state, midpoint, stop_rule, phase_start,
  phase_end), and ``phase``, the heavy phase it falls in, if any; the rows `tools/webcam-report/graph.py` draws;
- ``phases``: the heavy phases of the run as the run tool measured them (name, from, to: s), such as focus peaking,
  an ART BKT or RAW Data Edit develop, or the webcam stream;
- ``usb``: the attach and detach events of the camera that the Mac's USB registry showed during the run;
- ``live_view_s``, and the raw measurements of the run's own result: ``stream`` (each served frame's time, the
  frame size) or ``movie`` (size, seconds recorded, bytes read back, the first 16 bytes, the offset of "moov");
- ``sha256``: the sha256 of the file's JSON without this field (``seal``), so an edited file fails SEAL.

The checks recompute every verdict from these values; a run tool's own PASS lines are never read. In a test:

    from epm2mod import runchecks
    runchecks.assert_run(doc, plan, sha256)          # every check; AssertionError lists each failure
    runchecks.assert_check("HEAT", doc, plan, sha256)  # one check

The fixtures ``run_doc``, ``run_plan`` and ``build_sha256`` (cli/tests/conftest.py) give a test the saved run of
``--run-file`` and its plan; cli/tests/e2e/test_run_file.py asserts each check on it. The module needs only the
standard library.

SEAL   the file is sealed, its schema is SCHEMA, it holds a start and an end read, and its build_sha256 is SHA256
SHUT   the shutter count rose by expected.json's "shutter" from the start read to the end read
SETS   every settings id that differs from the start read to the end read is in "settings"
CARD   no card file was deleted, and every file added or changed matches a pattern of "card"
LOG    the sessions new in the end read's Debug Log number "log" "sessions", and their firmware errors are the stock
       DMA codes or in "log" "errors"
WEAR   the USB attach events, the shutter rise and the build label changes (a flash) are within "budget"
HEAT   every read has a temperature, no read or sample has the state LOCK, and the session ended clean
SNAP   every sample has a trigger of the plan's "snapshots" "triggers" (or "interval"); from the start read to the
       end read no two snapshots are more than "every" + 30 s apart; every heavy phase is one the plan's "snapshots"
       "phases" declares, each sample inside it carries its name, and inside it no two snapshots (or its start or end
       and a snapshot) are more than the phase's "every" + 30 s apart
RATE, GAP, SPAN, SIZE (stream): served frames a second, the longest gap between two, the time from the first to the
       last, and the frame size, against "stream"
MOVIE  (movie): at least 1 MB a second, every byte read back, "ftyp" at bytes 4 to 8, a "moov" box
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from pathlib import Path
from typing import Any

#: A run file, a read, a snapshot or a plan: JSON objects.
Run = dict[str, Any]

SCHEMA = "epm2-run/1"
STOCK_ERRORS = {
    "0x19000C02",
    "0x19000C03",
}  # DMA copy with cached addresses: stock, every start
MOVIE_BYTES_PER_S = (
    1_000_000  # a 1080p movie is about 2.5 MB/s (cammovie.MOVIE_BYTES_PER_S)
)
SLACK = 30.0  # a snapshot may come this much later than its interval: a slow read
LONG_RUN = 600.0  # runs longer than this get the trend graph


def digest(doc: Run) -> str:
    """The sha256 of a run file's JSON without its ``sha256`` field."""
    body = {k: v for k, v in doc.items() if k != "sha256"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def seal(doc: Run) -> Run:
    """Return ``doc`` with its ``sha256``."""
    return dict(doc, sha256=digest(doc))


def phase(doc: Run, name: str) -> Run | None:
    """The read of ``name`` (start or end), or None."""
    return next((r for r in doc.get("reads", []) if r.get("phase") == name), None)


def changed_files(a: Run, b: Run) -> tuple[list[str], list[str]]:
    """(deleted, added or changed) card file names from read ``a`` to read ``b``."""
    before, after = a.get("card", {}), b.get("card", {})
    return sorted(set(before) - set(after)), sorted(
        n for n in after if before.get(n) != after[n]
    )


def changed_settings(a: Run, b: Run) -> list[str]:
    """The settings ids whose values differ from read ``a`` to read ``b``."""
    x, y = a.get("settings", {}), b.get("settings", {})
    return sorted((i for i in set(x) | set(y) if x.get(i) != y.get(i)), key=int)


def new_sessions(a: Run, b: Run) -> dict[Any, list[Run]]:
    """{session: its events} of the Debug Log sessions in read ``b`` that read ``a`` does not hold."""
    old = {e.get("session") for e in a.get("log", [])}
    out: dict[Any, list[Run]] = {}
    for e in b.get("log", []):
        if "session" in e and e["session"] not in old:
            out.setdefault(e["session"], []).append(e)
    return out


def wear(doc: Run) -> dict[str, int]:
    """The measured wear of a run: USB attaches, shutter rise, flashes (build label changes between reads)."""
    reads = doc.get("reads", [])
    labels = [r.get("label") for r in reads]
    return {
        "connects": sum(1 for e in doc.get("usb", []) if e.get("event") == "attach"),
        "shutter": reads[-1]["shutter"] - reads[0]["shutter"] if len(reads) > 1 else 0,
        "flashes": sum(1 for a, b in zip(labels, labels[1:]) if a != b),
    }


def check(doc: Run, want: Run, sha256: str) -> list[tuple[str, str]]:
    """Decide a run file: [(criterion, reason or '')]. ``want`` is its entry of expected.json "live"."""
    if doc.get("schema") != SCHEMA or doc.get("sha256") != digest(doc):
        return [
            (
                "SEAL",
                "the file is not a sealed %s run file (edited after the run, or another format)"
                % SCHEMA,
            )
        ]
    start, end = phase(doc, "start"), phase(doc, "end")
    why = []
    if start is None or end is None:
        why.append("no start or no end read")
    if doc.get("build_sha256") != sha256:
        why.append("build_sha256 %s, expected %s" % (doc.get("build_sha256"), sha256))
    if why or start is None or end is None:
        return [("SEAL", "; ".join(why))]
    out = [("SEAL", "")]

    rise = end["shutter"] - start["shutter"]
    out.append(
        (
            "SHUT",
            (
                ""
                if rise == want["shutter"]
                else "the shutter count rose by %d (%d to %d), expected %d"
                % (rise, start["shutter"], end["shutter"], want["shutter"])
            ),
        )
    )

    extra = [i for i in changed_settings(start, end) if int(i) not in want["settings"]]
    out.append(
        (
            "SETS",
            (
                "changed and not declared: %s"
                % ", ".join(
                    "%s (%s -> %s)"
                    % (i, start["settings"].get(i), end["settings"].get(i))
                    for i in extra
                )
                if extra
                else ""
            ),
        )
    )

    gone, touched = changed_files(start, end)
    other = [n for n in touched if not any(fnmatch.fnmatch(n, p) for p in want["card"])]
    out.append(
        (
            "CARD",
            "; ".join(
                filter(
                    None,
                    [
                        "deleted: %s" % gone if gone else "",
                        "written and not declared: %s" % other if other else "",
                    ],
                )
            ),
        )
    )

    sessions = new_sessions(start, end)
    errors = sorted(
        {
            e.get("args", {}).get("code")
            for evs in sessions.values()
            for e in evs
            if e.get("event") == "fw_error"
        }
        - STOCK_ERRORS
        - set(want["log"]["errors"])
    )
    out.append(
        (
            "LOG",
            "; ".join(
                filter(
                    None,
                    [
                        (
                            "%d new Debug Log sessions, expected %d"
                            % (len(sessions), want["log"]["sessions"])
                            if len(sessions) != want["log"]["sessions"]
                            else ""
                        ),
                        "firmware errors not declared: %s" % errors if errors else "",
                    ],
                )
            ),
        )
    )

    used, budget = wear(doc), want["budget"]
    over = [
        "%s %d over the budget of %d" % (k, used[k], budget[k])
        for k in ("connects", "shutter", "flashes")
        if used[k] > budget[k]
    ]
    out.append(("WEAR", "; ".join(over)))

    out.append(("HEAT", heat(doc)))
    out.append(("SNAP", snap(doc, start, end, want["snapshots"])))
    if "stream" in want:
        out += stream(doc.get("stream", {}), want["stream"])
    if "movie" in want:
        out.append(("MOVIE", movie(doc.get("movie", {}))))
    return out


def heat(doc: Run) -> str:
    """HEAT: the reason, or ''."""
    reads = doc.get("reads", [])
    why = []
    if any(not r.get("temperature") for r in reads):
        why.append("a read has no temperature")
    states = [r.get("temperature", {}).get("state") for r in reads] + [
        s.get("state") for s in doc.get("samples", [])
    ]
    if "LOCK" in states:
        why.append("the camera reached LOCK (its heat shutdown)")
    if doc.get("ended") != "clean":
        why.append("the session did not end clean: %s" % doc.get("ended"))
    return "; ".join(why)


def snap(doc: Run, start: Run, end: Run, plan: Run) -> str:
    """SNAP: the reason, or ''. ``plan`` is the "snapshots" of expected.json "live": every (s) and triggers."""
    samples = doc.get("samples", [])
    why = []
    bad = sorted(
        {str(s.get("trigger")) for s in samples} - {"interval"} - set(plan["triggers"])
    )
    if bad:
        why.append("snapshots with a trigger the plan does not declare: %s" % bad)
    times = [start["at"]] + sorted(s["at"] for s in samples) + [end["at"]]
    gap = max(b - a for a, b in zip(times, times[1:]))
    if gap > plan["every"] + SLACK:
        why.append(
            "%.0f s without a snapshot (at most %.0f s)" % (gap, plan["every"] + SLACK)
        )
    for p in doc.get("phases", []):
        name, first, last = p["name"], p["from"], p["to"]
        if name not in plan["phases"]:
            why.append("heavy phase %r is not declared in the plan" % name)
            continue
        inside = sorted(s["at"] for s in samples if first <= s["at"] <= last)
        untagged = [
            s["at"]
            for s in samples
            if first <= s["at"] <= last and s.get("phase") != name
        ]
        if untagged:
            why.append(
                "snapshots in phase %r without its name, at %s s" % (name, untagged[:3])
            )
        every = plan["phases"][name]["every"] + SLACK
        times = [first] + inside + [last]
        gap = max(b - a for a, b in zip(times, times[1:]))
        if gap > every:
            why.append(
                "phase %r: %.0f s without a snapshot (at most %.0f s)"
                % (name, gap, every)
            )
    return "; ".join(why)


def stream(raw: Run, want: Run) -> list[tuple[str, str]]:
    """RATE, GAP, SPAN and SIZE of a stream from its served frame times."""
    served = raw.get("served", [])
    span = served[-1] - served[0] if len(served) > 1 else 0.0
    fps = (len(served) - 1) / span if span else 0.0
    gap = max((b - a for a, b in zip(served, served[1:])), default=0.0)
    size = [raw.get("width"), raw.get("height")]
    return [
        (
            "RATE",
            (
                ""
                if fps >= want["fps_min"]
                else "%.2f frames a second, at least %s" % (fps, want["fps_min"])
            ),
        ),
        (
            "GAP",
            (
                ""
                if served and gap <= want["gap_max"]
                else "longest gap %.3f s, at most %s" % (gap, want["gap_max"])
            ),
        ),
        (
            "SPAN",
            (
                ""
                if span >= want["seconds"]
                else "%.0f s streamed, at least %s" % (span, want["seconds"])
            ),
        ),
        (
            "SIZE",
            (
                ""
                if size == want["size"]
                else "frames %s, expected %s" % (size, want["size"])
            ),
        ),
    ]


def movie(raw: Run) -> str:
    """MOVIE: the reason, or ''."""
    size, seconds = raw.get("size", 0), raw.get("seconds", 0)
    rate = size / seconds if seconds else 0.0
    return "; ".join(
        filter(
            None,
            [
                (
                    ""
                    if rate >= MOVIE_BYTES_PER_S
                    else "%d B in %.1f s = %.2f MB/s, at least 1"
                    % (size, seconds, rate / 1e6)
                ),
                (
                    ""
                    if raw.get("read") == size
                    else "%s of %d B read back" % (raw.get("read"), size)
                ),
                (
                    ""
                    if raw.get("head", "")[8:16] == b"ftyp".hex()
                    else "no ftyp at bytes 4 to 8: %s" % raw.get("head")
                ),
                "" if raw.get("moov", -1) >= 0 else "no moov box",
            ],
        )
    )


def summary(doc: Run) -> list[str]:
    """The run's side effects as lines, for the report next to its verdicts."""
    out = ["setup: %s" % doc.get("setup"), "ended: %s" % doc.get("ended")]
    for r in doc.get("reads", []):
        t, b = r.get("temperature", {}), r.get("battery", {})
        out.append(
            "%s at %.0f s: temperature %s (body 0x%X, sensor 0x%X), battery %s %% (vbat16 0x%X), shutter %d, "
            "free %s B, label %s"
            % (
                r.get("phase"),
                r.get("at", 0),
                t.get("state"),
                t.get("body", 0),
                t.get("sensor", 0),
                b.get("level"),
                b.get("vbat16", 0),
                r.get("shutter", 0),
                r.get("free"),
                r.get("label"),
            )
        )
    start, end = phase(doc, "start"), phase(doc, "end")
    if start and end:
        out.append("settings changed: %s" % (changed_settings(start, end) or "none"))
        gone, touched = changed_files(start, end)
        out.append(
            "card: deleted %s, added or changed %s"
            % (gone or "none", touched or "none")
        )
        if end["at"] - start["at"] > LONG_RUN:
            out.append(
                "trend graph: uv run tools/webcam-report/graph.py RUN.json OUT.png"
            )
    out.append(
        "wear: %s, live view %.1f min, %d samples"
        % (wear(doc), doc.get("live_view_s", 0) / 60, len(doc.get("samples", [])))
    )
    return out


def plan_of(doc: Run, expected: Path) -> Run:
    """The entry of expected.json "live" that the run file names (``plan``)."""
    plans = json.loads(expected.read_text())["live"]
    if doc.get("plan") not in plans:
        raise AssertionError('expected.json "live" has no plan %r' % doc.get("plan"))
    plan: Run = plans[doc["plan"]]
    return plan


def assert_check(cid: str, doc: Run, plan: Run, sha256: str) -> None:
    """Assert that the check ``cid`` passes; its reason is the message. A check the plan does not ask for passes."""
    why = dict(check(doc, plan, sha256)).get(cid, "")
    assert not why, "%s: %s" % (cid, why)


def assert_run(doc: Run, plan: Run, sha256: str) -> None:
    """Assert that every check passes; the message lists each failure and the run's side effects."""
    failed = [(cid, why) for cid, why in check(doc, plan, sha256) if why]
    assert not failed, "\n".join(["%s: %s" % f for f in failed] + summary(doc))
