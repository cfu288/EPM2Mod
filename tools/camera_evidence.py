#!/usr/bin/env python3
"""Refuse a change that claims camera work when the repository holds no camera record that proves it.

    uv run python tools/camera_evidence.py [--base REV]

The check reads only the files that the change adds or edits since the merge base with REV (default: CI_BASE, else
origin/main), so the dated records of older work never need a rewrite. Each rule names what it reads:

1. A build description in data/builds/ with `camera_tested` (a pinned or tested build) needs a row of a camera log
   entry (docs/camera-log/*.md) that names its sha256 (or its first and last 8 digits around an ellipsis), and its Disable IBIS sha256 when it has one, with a result
   that starts with OK, Pass or Works. The rule also reads every tested build that lists a changed spec, and the
   build that a changed data/pinned-build.json points at. A proposed build (no `camera_tested`) passes.
2. A camera script (tools/release-test/**/*.src), a cable script (tools/release-test/host/*.txt) or a release test
   plan (docs/release-tests/*.md) needs a `Tested: PATH SHA256 PASS` line in a camera record (docs/camera-log/*.md
   or docs/release-tests/*.md), where SHA256 is the sha256 of the file as the change leaves it.
3. An added line of a document that cites a camera proof (`| Proof | Camera...` or `Proof: camera...`) must name a
   camera record: a link to a file of docs/camera-log/ or docs/release-tests/, or a build name in backticks with a
   record of that name. Each criterion that the line names must be in one of those records.
4. A record of a camera run (docs/camera-runs/*.json) that the change adds or edits must keep its seal, and each
   verdict and the wear in it must be what its stored measures and snapshots give (epm2mod.camruns). A change of
   data/pinned-build.json needs a passing record of a camera run of the build it pins, with its sha256.

Exit status 1 when a rule fails; each failure is printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LOG = "docs/camera-log"
PLANS = "docs/release-tests"
CAMERA_FILE = re.compile(r"^(tools/release-test/.*\.src|tools/release-test/host/[^/]+\.txt|docs/release-tests/[^/]+\.md)$")
TESTED = re.compile(r"^\s*(?:[-*]\s+)?Tested:\s+`?([^\s`]+)`?\s+`?([0-9a-f]{64})`?\s+(PASS|FAIL)\b")
PASS = re.compile(r"^\**\s*(OK|Pass|Passed|Works)\b(?! in part)")
CLAIM = re.compile(r"^\s*(\|\s*Proof\s*\|\s*Camera\b|Proof:\s*camera\b)", re.IGNORECASE)
LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
NAME = re.compile(r"`([A-Za-z0-9][A-Za-z0-9._-]*)`")
CRITERIA = re.compile(r"criteri(?:on|a)\s+([A-Z][A-Z0-9]*(?:(?:,\s*|\s+and\s+)[A-Z][A-Z0-9]*)*)")
NOT_CLAIMS = (LOG + "/", PLANS + "/", "experiments/")
RUNS = "docs/camera-runs"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cli" / "src"))
from epm2mod import camruns, testplan  # noqa: E402  (standard library only: CI runs this script without the package installed)


def records(root: Path, folder: str) -> dict[str, str]:
    """Return the Markdown files of one record folder: repository path -> text."""
    return {f"{folder}/{p.name}": p.read_text(encoding="utf-8") for p in sorted((root / folder).glob("*.md"))}


def passing_rows(log: dict[str, str]) -> list[str]:
    """Return the table rows of the camera log whose last cell (the result) is a pass."""
    rows = []
    for text in log.values():
        for line in text.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if line.lstrip().startswith("|") and len(cells) >= 4 and PASS.match(cells[-1]):
                rows.append(line)
    return rows


def check_builds(root: Path, changed: list[str]) -> list[str]:
    """Rule 1: each tested build that the change touches has a passing camera log row for each of its sha256."""
    builds = {p for p in changed if re.fullmatch(r"data/builds/[^/]+\.json", p)}
    if "data/pinned-build.json" in changed:
        builds.add(json.loads((root / "data/pinned-build.json").read_text(encoding="utf-8"))["build"])
    specs = {p for p in changed if p.startswith("data/specs/")}
    if specs:
        for path in sorted((root / "data/builds").glob("*.json")):
            build = json.loads(path.read_text(encoding="utf-8"))
            if specs & set(build.get("specs", []) + build.get("no_stabilizer", {}).get("specs", [])):
                builds.add(f"data/builds/{path.name}")
    rows = passing_rows(records(root, LOG))
    problems = []
    for name in sorted(builds):
        build = json.loads((root / name).read_text(encoding="utf-8"))
        if not build.get("camera_tested"):
            continue
        shas = [build.get("sha256"), build.get("no_stabilizer", {}).get("sha256", "")]
        if not shas[0]:
            problems.append(f"{name}: camera_tested is set, but the build has no sha256")
        for sha in filter(None, shas):
            # Older entries shorten a sha256 to its first and last 8 digits.
            if not any(sha in row or f"{sha[:8]}\u2026{sha[-8:]}" in row for row in rows):
                problems.append(f"{name}: camera_tested is set, but no row of {LOG}/ names {sha} with a pass result")
    return problems


def check_camera_files(root: Path, changed: list[str]) -> list[str]:
    """Rule 2: each camera script, cable script and test plan that the change touches has a passing Tested line."""
    passed = set()
    for text in {**records(root, LOG), **records(root, PLANS)}.values():
        for line in text.splitlines():
            m = TESTED.match(line)
            if m and m.group(3) == "PASS":
                passed.add((m.group(1), m.group(2)))
    problems = []
    for name in sorted(p for p in changed if CAMERA_FILE.match(p) and (root / p).is_file()):
        sha = hashlib.sha256((root / name).read_bytes()).hexdigest()
        if (name, sha) not in passed:
            problems.append(
                f"{name}: no camera record has the line 'Tested: {name} {sha} PASS'"
                f" (a camera run of this exact file; see {LOG}/README.md)"
            )
    return problems


def check_claims(root: Path, added: dict[str, list[str]]) -> list[str]:
    """Rule 3: each added camera proof line of a document names a camera record that exists."""
    problems = []
    for doc, lines in sorted(added.items()):
        if doc.startswith(NOT_CLAIMS) or not doc.endswith(".md"):
            continue
        for line in lines:
            if not CLAIM.match(line):
                continue
            cited = []
            for target in LINK.findall(line):
                path = os.path.normpath(os.path.join(os.path.dirname(doc), target))
                if path.startswith(NOT_CLAIMS[:2]) and (root / path).is_file():
                    cited.append(root / path)
            for name in NAME.findall(line):
                cited += [p for p in [root / PLANS / f"{name}.md"] if p.is_file()]
                cited += [p for p in (root / LOG).glob(f"*-{name}.md") if re.fullmatch(r"\d{4}-\d\d-\d\d-" + re.escape(name), p.stem)]
            short = line.strip()[:120]
            if not cited:
                problems.append(f"{doc}: a camera proof names no record of {LOG}/ or {PLANS}/: {short}")
                continue
            text = "\n".join(p.read_text(encoding="utf-8") for p in cited)
            for group in CRITERIA.findall(line):
                for criterion in re.findall(r"[A-Z][A-Z0-9]*", group):
                    if not re.search(rf"\b{criterion}\b", text):
                        problems.append(f"{doc}: criterion {criterion} is in none of the cited records: {short}")
    return problems


def check_runs(root: Path, changed: list[str]) -> list[str]:
    """Rule 4: each changed record of a camera run holds; a changed pin has a passing record of its build."""
    problems = []
    for name in sorted(p for p in changed if re.fullmatch(RUNS + r"/[^/]+\.json", p)):
        problems += [f"{name}: {why}" for why in camruns.problems(json.loads((root / name).read_text(encoding="utf-8")))]
    if "data/pinned-build.json" in changed:
        pinned = json.loads((root / "data/pinned-build.json").read_text(encoding="utf-8"))["build"]
        build = json.loads((root / pinned).read_text(encoding="utf-8"))
        shas = [s for s in (build.get("sha256"), build.get("no_stabilizer", {}).get("sha256")) if s]
        plan = root / "docs" / "release-tests" / f"{Path(pinned).stem}.md"
        covered = testplan.covered_elsewhere(plan.read_text(encoding="utf-8")) if plan.is_file() else {}
        problems += [f"{pinned}: {why}" for why in camruns.release_problems(root / RUNS, Path(pinned).stem, shas, covered)]
    return problems


def check(root: Path, changed: list[str], added: dict[str, list[str]]) -> list[str]:
    """Run the four rules on the changed files (paths of the repository) and the lines added to them."""
    return (
        check_builds(root, changed) + check_camera_files(root, changed) + check_claims(root, added) + check_runs(root, changed)
    )


def git(root: Path, *args: str) -> str:
    """Run git in the repository and return its output."""
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def diff(root: Path, base: str) -> tuple[list[str], dict[str, list[str]]]:
    """Return the files that HEAD adds or edits since base, and the lines it adds to its Markdown files."""
    changed = git(root, "diff", "--name-only", "--no-renames", "--diff-filter=AM", base, "HEAD").split()
    added: dict[str, list[str]] = {}
    doc = ""
    for line in git(root, "diff", "-U0", "--no-color", "--no-renames", "--diff-filter=AM", base, "HEAD", "--", "*.md").splitlines():
        if line.startswith("+++ b/"):
            doc = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            added.setdefault(doc, []).append(line[1:])
    return changed, added


def main() -> int:
    """Check the change since the merge base; return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default=os.environ.get("CI_BASE") or "origin/main")
    args = parser.parse_args()
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    try:
        base = git(root, "merge-base", args.base, "HEAD").strip()
    except subprocess.CalledProcessError:
        print(f"camera_evidence: the base {args.base} is not a commit of this clone", file=sys.stderr)
        return 1
    problems = check(root, *diff(root, base))
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"camera evidence: {len(problems)} problem(s) in the change since {base[:12]}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
