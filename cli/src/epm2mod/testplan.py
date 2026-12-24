"""The release test plan: one camera run that checks every firmware change since the last release.

A plan is the Markdown file BUILD in the folder of the manifest key ``release_tests``, written before the run.
Its table has one row per spec that the build adds or changes since the last final release (``changes``):

    | Spec | For the photographer | Criterion | Success | Other evidence |
    |---|---|---|---|---|
    | `iso-low` | ISO LOW below 200 | ISO | get 2 == ... and the frame's iso_frame ... | |

A row names the criterion ids of the camera script that check it (as ``script read`` prints them), or other
evidence (a camera-log link) when the script cannot check it. Its Success cell says what a program decides.
``epm2mod release record`` writes the section ``## Result``: the firmware's sha256 and the summary lines of
``script read``; a section ``## Carry-over`` lets a build that only adds specs keep runs of the tested build
(``carry_over``). ``epm2mod release check`` refuses a release whose plan is missing or does not cover every change,
and a final release whose result is missing, not all PASS, or for other firmware (``problems``). A section
``## Known issues`` lists the criteria that the owner accepted as failing (``known_issues``): their FAIL does not
refuse the release, but the run must still give them a PASS or FAIL line.
A section ``## Covered elsewhere`` lists the e2e tests that the release run leaves out (the soak, at pin time), each
with the record that covers it (``covered_elsewhere``); the suite's ``--record`` refuses any other left-out test.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from .builds import BuildDescription
from .errors import BuildError
from .paths import RepoPaths

#: The tags of final releases, as git globs: a day's release, and a second one of that day.
FINAL_TAGS = ("v????.??.??", "v????.??.??.*")

COLUMNS = (
    "| Spec | For the photographer | Criterion | Success | Deterministic | Other evidence |\n"
    "|---|---|---|---|---|---|\n"
)
_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|(.*)\|\s*$")
_ID = re.compile(r"\b[A-Z][A-Z0-9]*\b")
_SINCE = re.compile(r"^Since: `([^`]*)`", re.M)
_SUMMARY = re.compile(
    r"^(PASS|FAIL|NO RECORD)\s+(\S+)\s*$|^the run ended with status (\d+)\s*$"
    r"|^(the run has no end record\b.*?)\s*$",
    re.M,
)
_SHA = re.compile(r"^Firmware sha256: `([0-9a-f]{64})`", re.M)
RESULT = "## Result"
#: A build that only adds specs to a camera-tested build reruns the added specs' criteria and the invariance criteria
#: on its own runs. Its other runs carry over from the tested build, with only the criteria this section lists:
#:     ## Carry-over
#:     | Run | From build | Criteria |
#:     | 2 | myset-panel-10 | PRE ROWS LOOK |
CARRY = "## Carry-over"
_CARRY_ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([A-Za-z0-9._-]+)\s*\|([^|]*)\|\s*$", re.M)
#: The criteria that every plan has in its section Invariance: what must not change in the run. SHUT: the shutter count
#: rises by the number of pictures taken. SETS: only the settings the script writes change. CARD: only the expected
#: files are written. LOG: no firmware error, one start, no gap.
INVARIANTS = ("SHUT", "SETS", "CARD", "LOG")
_INVARIANT = re.compile(r"^\|\s*([A-Z][A-Z0-9]*)\s*\|", re.M)
#: The criteria that the owner accepted as failing, with who accepted them, when, and the measured values:
#:     ## Known issues
#:     | Criterion | Accepted | Measured |
#:     | W13 | owner, 2026-12-15 | 5.07-5.50 s against 5 s on webcam-5 and webcam-6 |
KNOWN = "## Known issues"
_KNOWN_ROW = re.compile(r"^\|\s*([A-Z][A-Z0-9]*)\s*\|([^|]*)\|([^|]*)\|\s*$", re.M)
_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
#: The e2e tests that the release run leaves out (``-m "not slow"``, ``--deselect``), each with the evidence that
#: covers it instead: the name of its own sealed record (the pin-time soak), or a camera-log link:
#:     ## Covered elsewhere
#:     | Test | Record | Criteria |
#:     | test_soak | webcam-15-soak | W2 W3 W4 W5 W7 W8 W9 W14 RULE FL1 FL2 FL3 FL4 FL5 FL6 |
COVERED = "## Covered elsewhere"
_COVERED_ROW = re.compile(r"^\|\s*(test_\w+)\s*\|([^|]*)\|([^|]*)\|\s*$", re.M)


def covered_elsewhere(text: str) -> dict[str, str]:
    """Return {test function: the record or evidence that covers it} of the plan's section Covered elsewhere."""
    if COVERED not in text:
        return {}
    section = text.split(RESULT, 1)[0].split(COVERED, 1)[1].split("\n## ", 1)[0]
    return {m.group(1): m.group(2).strip() for m in _COVERED_ROW.finditer(section)}


def verdict_lines(checks: list[tuple[str, bool, str]]) -> list[str]:
    """Return the summary lines of (criterion, passed, detail) checks, in the form ``script read`` prints.

    Each check gives ``PASS      ID`` or ``FAIL      ID``, which ``with_result`` reads, then its detail indented.
    """
    out = []
    for name, passed, detail in checks:
        out += [f"{'PASS' if passed else 'FAIL':<9} {name}", f"    {detail}"]
    return out


#: A check of a sealed camera run record that gives a plan line: a camera script's criterion (``CRITERION[SCRIPT:ID]``)
#: or a check of the whole camera session (the e2e camera tests). The webcam's checks give theirs in ``.read`` files.
_RECORD_ID = re.compile(r"\[([^:\]]+):([^\]]+)\]$|^(LABEL|FLOW)$")


def record_lines(doc: dict[str, Any], build: str, sha256: str) -> str:
    """Return the summary lines of a sealed camera run record (``camruns``), as ``with_result`` reads.

    Each check's verdict is recomputed from its stored values (``camruns.verdict``); a skipped check, such as an
    accepted known issue's expected failure, gives no line. Each camera script gives the line 'the run ended with
    status N' from its checks' stored ``status``; a record without one gives no status line, which ``result_problems``
    refuses.

    Raises:
        BuildError: the record has a problem (``camruns.problems``), did not run on the camera, or is of another build
            or firmware.
    """
    from . import camruns

    why = camruns.problems(doc)
    if doc.get("env") != "camera":
        why.append(f"it ran on {doc.get('env')!r}, not the camera")
    if doc.get("build") != build:
        why.append(f"it is a run of {doc.get('build')}, not {build}")
    if sha256 not in doc.get("build_sha256", []):
        why.append(
            f"it names other firmware ({', '.join(doc.get('build_sha256', []))})"
        )
    if why:
        raise BuildError(f"the record {doc.get('name')}: " + "; ".join(why))
    checks: list[tuple[str, bool, str]] = []
    status: dict[tuple[str, int], None] = (
        {}
    )  # each script's statuses, in order: its checks share one
    for c in doc["checks"]:
        match = _RECORD_ID.search(c["id"])
        verdict = camruns.verdict(c)
        if match is None or verdict == "skipped":
            continue
        checks.append(
            (
                match.group(2) or match.group(3),
                verdict == "passed",
                c["reason"] or c["scenario"],
            )
        )
        if match.group(1) and "status" in c:
            status[(match.group(1), c["status"])] = None
    lines = verdict_lines(checks) + [
        f"the run ended with status {n}" for _, n in status
    ]
    return "\n".join([f"# {doc.get('name')}", *lines]) + "\n"


def tested_line(paths: RepoPaths, build: str, text: str) -> str:
    """Return the camera evidence line of a plan whose result passed: ``Tested: PATH SHA256 PASS`` of the plan as
    written (rule 2 of the camera evidence check)."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"Tested: {paths.relative(plan_path(paths, build))} {digest} PASS"


def invariants(text: str) -> list[str]:
    """Return the invariance criteria of a plan: ``INVARIANTS`` and any more rows its section Invariance has (FLOW)."""
    if "## Invariance" not in text:
        return list(INVARIANTS)
    section = text.split(RESULT, 1)[0].split("## Invariance", 1)[1].split("\n## ", 1)[0]
    return list(INVARIANTS) + [
        c for c in _INVARIANT.findall(section) if c not in INVARIANTS
    ]


def known_issues(text: str) -> dict[str, tuple[str, str]]:
    """Return {criterion: (accepted, measured)} of the plan's section Known issues."""
    if KNOWN not in text:
        return {}
    section = text.split(RESULT, 1)[0].split(KNOWN, 1)[1].split("\n## ", 1)[0]
    return {
        m.group(1): (m.group(2).strip(), m.group(3).strip())
        for m in _KNOWN_ROW.finditer(section)
        if m.group(1) != "Criterion"
    }


def _git(paths: RepoPaths, *args: str) -> subprocess.CompletedProcess[str]:
    """Run git in the repository; the caller reads the status."""
    return subprocess.run(
        ["git", *args], cwd=paths.root, capture_output=True, text=True, check=False
    )


def plan_path(paths: RepoPaths, build: str) -> Path:
    """Return the plan file of ``build``."""
    return paths.location("release_tests") / f"{build}.md"


def last_release(paths: RepoPaths) -> str | None:
    """Return the tag of the last final release before HEAD, or None if there is none."""
    matches = [arg for pattern in FINAL_TAGS for arg in ("--match", pattern)]
    done = _git(paths, "describe", "--tags", "--abbrev=0", *matches, "HEAD")
    return done.stdout.strip() if done.returncode == 0 else None


def _pinned_at(paths: RepoPaths, tag: str) -> tuple[str, dict[str, Any]]:
    """Return the name and the description of the build that ``tag`` pins."""
    pinned = _git(paths, "show", f"{tag}:{paths.relative(paths.pinned)}")
    if pinned.returncode:
        raise BuildError(f"{tag} has no pinned build: {pinned.stderr.strip()}")
    path = json.loads(pinned.stdout)["build"]
    build = _git(paths, "show", f"{tag}:{path}")
    if build.returncode:
        raise BuildError(
            f"{tag}: the pinned build cannot be read: {build.stderr.strip()}"
        )
    return Path(path).stem, dict(json.loads(build.stdout))


def released_in(paths: RepoPaths, name: str) -> str | None:
    """Return the tag of the last final release when it pinned the build ``name``, else None.

    The plan of such a build was checked for that release; the changes since then are none.
    """
    tag = last_release(paths)
    if tag is None:
        return None
    try:
        return tag if _pinned_at(paths, tag)[0] == name else None
    except BuildError:
        return None


def _specs_at(paths: RepoPaths, tag: str) -> list[str]:
    """Return the specs of the pinned build at ``tag``, as repository paths."""
    return list(_pinned_at(paths, tag)[1]["specs"])


def menus_path(paths: RepoPaths, build: str) -> Path:
    """Return the file of the menu screens that ``build`` changes since the last release, and of their check."""
    return plan_path(paths, build).with_suffix(".json")


def screens_sha256(screens: Any) -> str:
    """Return the sha256 of the declared screens as ``jq -cS`` writes them (the menu check of the manifest key ``menu_check`` records it)."""
    text = json.dumps(
        screens, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256((text + "\n").encode("utf-8")).hexdigest()


def menu_problems(
    paths: RepoPaths, build: BuildDescription, text: str | None
) -> list[str]:
    """Return why the menu comparison since the last release has not passed for ``build``; empty if it has.

    ``text`` is the build's menu file (``menus_path``): the screens it declares, and the pass that the menu check
    (manifest key ``menu_check``) recorded with its action ``release NAME``.
    """
    where = paths.relative(menus_path(paths, build.name))
    run = f"run '{paths.relative(paths.location('menu_check'))} release {build.name}'"
    if text is None:
        return [f"no {where}: {run}"]
    tag = last_release(paths)
    if tag is None:
        return []
    raw = json.loads(text)
    passed = raw.get("passed") or {}
    base, described = _pinned_at(paths, tag)
    expected = {
        "since": tag,
        "base": base,
        "base_sha256": described.get("sha256"),
        "sha256": build.sha256,
        "screens_sha256": screens_sha256(
            (raw.get("menu_differs") or {}).get("screens")
        ),
    }
    wrong = [key for key, value in expected.items() if passed.get(key) != value]
    if wrong:
        return [
            f"the menu comparison against {base} of {tag} has not passed for this build and these declared screens "
            f"({', '.join(wrong)} differ): {run}"
        ]
    return []


def changes(paths: RepoPaths, build: BuildDescription, tag: str | None) -> list[str]:
    """Return the specs (names) that ``build`` adds, or changes in place, since the release ``tag``.

    Every spec of the build is a change when there is no release before.
    """
    if tag is None:
        return [Path(spec).stem for spec in build.specs]
    old = set(_specs_at(paths, tag))
    return [
        Path(spec).stem
        for spec in build.specs
        if spec not in old
        or _bytes_of(paths, f"{tag}:{spec}") != _bytes_of(paths, f"HEAD:{spec}")
    ]


def _bytes_of(paths: RepoPaths, blob: str) -> Any:
    """Return what a spec writes, at ``TAG:PATH``: the spec without its descriptions and notes, which name no bytes."""

    def strip(value: Any) -> Any:
        """Return ``value`` without the keys ``description`` and ``_...``, at every depth."""
        if isinstance(value, dict):
            return {
                k: strip(v)
                for k, v in value.items()
                if k != "description" and not k.startswith("_")
            }
        return [strip(v) for v in value] if isinstance(value, list) else value

    shown = _git(paths, "show", blob)
    if shown.returncode:
        raise BuildError(f"{blob} cannot be read: {shown.stderr.strip()}")
    return strip(json.loads(shown.stdout))


def skeleton(build: str, tag: str | None, specs: list[str]) -> str:
    """Return a new plan: one empty row per change, to fill in before the run."""
    rows = "".join(f"| `{spec}` | | | | | |\n" for spec in specs)
    return (
        f"# Release test plan for {build}\n\n"
        f"Build: `{build}`.\nSince: `{tag or ''}`.\n\n"
        "Fill in every row before the camera run. Criterion: the ids of the camera script's criteria that check "
        "the change. Success: what a program decides from the log, a setting read back, a picture's metadata or a "
        "screen dump. Deterministic: yes, or no (why). Other evidence: a link, when the script cannot check it.\n\n"
        f"{COLUMNS}{rows}\n## Invariance\n\n| Criterion | What must not change | Success |\n|---|---|---|\n"
        + "".join(f"| {cid} | | |\n" for cid in INVARIANTS)
    )


def rows(text: str) -> dict[str, list[str]]:
    """Return the table rows of a plan before its result: spec name to its five other cells.

    Raises:
        BuildError: a spec has two rows, so the criteria of one of them would not be required.
    """
    body = text.split(RESULT, 1)[0]
    found = {}
    for line in body.splitlines():
        match = _ROW.match(line)
        if match:
            if match.group(1) in found:
                raise BuildError(
                    f"the change {match.group(1)} has two rows: put its criteria in one"
                )
            found[match.group(1)] = [cell.strip() for cell in match.group(2).split("|")]
    return found


def criteria(cells: list[str]) -> list[str]:
    """Return the criterion ids of a row's Criterion cell."""
    return _ID.findall(cells[1]) if len(cells) > 1 else []


def coverage_problems(text: str, tag: str | None, specs: list[str]) -> list[str]:
    """Return why the plan ``text`` does not cover the changes ``specs`` since ``tag``; empty if it does."""
    problems = []
    since = _SINCE.search(text)
    if since is None or since.group(1) != (tag or ""):
        problems.append(
            f"the plan is not for the changes since {tag or 'the start'}: its line 'Since:' differs"
        )
    table = rows(text)
    for spec in specs:
        cells = table.get(spec)
        if cells is None:
            problems.append(f"the change {spec} has no row")
            continue
        cells += [""] * (5 - len(cells))
        if not cells[0]:
            problems.append(
                f"the row {spec} does not say what it does for the photographer"
            )
        if not criteria(cells) and cells[4] in ("", "—", "-"):
            problems.append(f"the row {spec} names no criterion and no other evidence")
        if criteria(cells) and not re.match(r"(yes|no \(.+\))$", cells[3]):
            problems.append(
                f"the row {spec}: Deterministic must be 'yes' or 'no (why)'"
            )
        if criteria(cells) and not cells[2]:
            problems.append(f"the row {spec} has no success criterion")
    listed = (
        _INVARIANT.findall(text.split(RESULT, 1)[0].split("## Invariance", 1)[-1])
        if "## Invariance" in text
        else []
    )
    problems += [
        f"the section Invariance has no row {cid}"
        for cid in INVARIANTS
        if cid not in listed
    ]
    problems += [
        f"the row {spec} is not a change since {tag}"
        for spec in table
        if spec not in specs
    ]
    named = {cid for cells in table.values() for cid in criteria(cells)}
    for cid, (accepted, measured) in known_issues(text).items():
        if cid not in named:
            problems.append(
                f"the known issue {cid} is not a criterion of a row (an invariance criterion cannot be one)"
            )
        if not _DAY.search(accepted):
            problems.append(
                f"the known issue {cid}: Accepted must name who and the day (YYYY-MM-DD)"
            )
        if not measured:
            problems.append(
                f"the known issue {cid}: Measured must give the measured values"
            )
    return problems


def result_problems(text: str, firmware: set[str]) -> list[str]:
    """Return why the plan's result does not show a passed run on one of the ``firmware`` sha256; empty if it does."""
    if RESULT not in text:
        return [
            "the plan has no result: run the camera test and 'epm2mod release record'"
        ]
    result = text.split(RESULT, 1)[1]
    problems = []
    sha = _SHA.search(result)
    if sha is None or sha.group(1) not in firmware:
        problems.append(
            f"the result is for other firmware ({sha.group(1) if sha else 'none named'})"
        )
    known = set(known_issues(text)) - set(invariants(text))
    passed, failed, statuses = set(), set(), []
    for match in _SUMMARY.finditer(result):
        if match.group(3) is not None:
            statuses.append(int(match.group(3)))
        elif match.group(4) is not None:
            problems.append(f"a run was cut short: {match.group(4)}")
        elif match.group(1) == "PASS":
            passed.add(match.group(2))
        elif match.group(1) == "FAIL" and match.group(2) in known:
            failed.add(match.group(2))
        else:
            problems.append(f"the criterion {match.group(2)}: {match.group(1)}")
    if not statuses or any(statuses):
        problems.append(
            f"a run did not end with status 0 (statuses: {statuses or 'none'})"
        )
    problems += [
        f"the invariance criterion {cid} has no PASS"
        for cid in invariants(text)
        if cid not in passed
    ]
    for spec, cells in rows(text).items():
        problems += [
            f"the row {spec}: the criterion {cid} has no PASS"
            + (" or FAIL (a known issue still needs its run)" if cid in known else "")
            for cid in criteria(cells)
            if cid not in passed | failed
        ]
    return problems


def problems(
    paths: RepoPaths,
    build: BuildDescription,
    text: str | None,
    firmware: set[str] | None,
) -> list[str]:
    """Return why the plan ``text`` of ``build`` does not allow the release; ``firmware`` None checks coverage only."""
    if text is None:
        return [
            f"no test plan {paths.relative(plan_path(paths, build.name))}: write it with 'epm2mod release plan'"
        ]
    tag = last_release(paths)
    try:
        found = coverage_problems(text, tag, changes(paths, build, tag))
    except BuildError as error:
        return [str(error)]
    return found + (result_problems(text, firmware) if firmware is not None else [])


def carry_over(text: str) -> dict[int, tuple[str, set[str]]]:
    """Return {run: (the tested build it comes from, its criteria)} of the plan's section Carry-over."""
    if CARRY not in text:
        return {}
    section = text.split(CARRY, 1)[1].split("\n## ", 1)[0]
    found = {}
    for match in _CARRY_ROW.finditer(section):
        ids = set(_ID.findall(match.group(3)))
        bad = ids & set(invariants(text))
        if bad:
            raise BuildError(
                f"the carry-over of run {match.group(1)} lists {', '.join(sorted(bad))}: "
                "the invariance criteria come from the new build's runs only"
            )
        found[int(match.group(1))] = (match.group(2), ids)
    return found


def with_result(
    text: str,
    sha256: str,
    reads: list[str],
    carried: list[tuple[int, str]] | None = None,
    bases: dict[str, str] | None = None,
) -> str:
    """Return the plan with its result section replaced by the summary lines of ``script read`` outputs.

    ``carried`` holds (run, output) of runs on tested builds that the plan's section Carry-over names: of those,
    only the status lines and the criteria that section lists for the run are kept. ``bases`` gives the firmware
    sha256 of each build a carried run comes from.
    """
    lines = [m.group(0).rstrip() for read in reads for m in _SUMMARY.finditer(read)]
    if not lines:
        raise BuildError(
            "the read output has no summary lines: give the output of 'epm2mod script read'"
        )
    rules = carry_over(text)
    head = f"Firmware sha256: `{sha256}`"
    for build in sorted({rules[run][0] for run, _ in carried or [] if run in rules}):
        if build not in (bases or {}):
            raise BuildError(
                f"a run carried over from {build} needs its firmware (--base-firmware {build}=FILE)"
            )
        head += (
            f"\nCarried over from {build}, firmware sha256: `{(bases or {})[build]}`"
        )
    for run, read in carried or []:
        if run not in rules:
            raise BuildError(f"run {run} is not in the plan's section Carry-over")
        build, ids = rules[run]
        lines.append(f"# run {run}, carried over from {build}")
        lines += [
            m.group(0).rstrip()
            for m in _SUMMARY.finditer(read)
            if m.group(3) is not None or m.group(4) is not None or m.group(2) in ids
        ]
    body = "\n".join(lines)
    return f"{text.split(RESULT, 1)[0].rstrip()}\n\n{RESULT}\n\n{head}\n\n```text\n{body}\n```\n"
