"""Tests of ``tools/camera_evidence.py``, the check that a change claiming camera work has a camera record."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import camera_evidence as ce  # noqa: E402

from epm2mod import regression  # noqa: E402

SHA = "a" * 64
IBIS = "b" * 64
ROW = "| 2026-12-10 | `data/builds/x.json` | `{sha}` | {result} |\n"
SCRIPT = b"key MENU MENU\n"
SCRIPT_SHA = hashlib.sha256(SCRIPT).hexdigest()


class Repo:
    """A temporary folder laid out as the repository, with files written by the test."""

    def __init__(self) -> None:
        """Create the empty record folders."""
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for folder in ("docs/camera-log", "docs/release-tests", "data/builds", "data/specs"):
            (self.root / folder).mkdir(parents=True)

    def write(self, path: str, content: str | bytes) -> str:
        """Write one file and return its repository path."""
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")
        return path

    def build(self, name: str, **fields: object) -> str:
        """Write a build description with the given fields."""
        return self.write(f"data/builds/{name}.json", json.dumps({"specs": ["data/specs/s.json"], **fields}))


class BuildRule(unittest.TestCase):
    """Rule 1: a tested build needs a passing camera log row for each sha256."""

    def setUp(self) -> None:
        """Make an empty repository."""
        self.repo = Repo()
        self.addCleanup(self.repo.tmp.cleanup)

    def check(self, changed: list[str]) -> list[str]:
        """Run the build rule on the changed files."""
        return ce.check_builds(self.repo.root, changed)

    def test_a_proposed_build_passes(self) -> None:
        """A build without camera_tested needs no record."""
        self.assertEqual(self.check([self.repo.build("x")]), [])

    def test_a_tested_build_with_a_passing_row_passes(self) -> None:
        """OK, Pass and Works results count, in bold or not, and a shortened sha256 counts."""
        build = self.repo.build("x", camera_tested="2026-12-10", sha256=SHA)
        for result in ("**OK.** Owner: works", "Pass, pinned 2026-12-11", "**Works on the camera**"):
            self.repo.write("docs/camera-log/2026-12-10-x.md", ROW.format(sha=SHA, result=result))
            self.assertEqual(self.check([build]), [], result)
        self.repo.write("docs/camera-log/2026-12-10-x.md", ROW.format(sha=f"{SHA[:8]}…{SHA[-8:]}", result="**OK.**"))
        self.assertEqual(self.check([build]), [])

    def test_a_tested_build_without_a_pass_fails(self) -> None:
        """No row, a candidate row, a failed row and a partial result all fail."""
        build = self.repo.build("x", camera_tested="2026-12-10", sha256=SHA)
        self.assertEqual(len(self.check([build])), 1)
        for result in ("**Candidate, not flashed.**", "**Failed**", "**Works in part**"):
            self.repo.write("docs/camera-log/2026-12-10-x.md", ROW.format(sha=SHA, result=result))
            self.assertEqual(len(self.check([build])), 1, result)

    def test_the_disable_ibis_sha256_needs_its_own_row(self) -> None:
        """A recorded Disable IBIS sha256 needs a passing row too."""
        build = self.repo.build("x", camera_tested="2026-12-10", sha256=SHA, no_stabilizer={"sha256": IBIS})
        self.repo.write("docs/camera-log/2026-12-10-x.md", ROW.format(sha=SHA, result="Pass"))
        self.assertIn(IBIS, self.check([build])[0])

    def test_a_changed_spec_checks_the_tested_builds_that_use_it(self) -> None:
        """A spec change reads the tested builds that list it, and the pinned pointer reads its build."""
        self.repo.build("x", camera_tested="2026-12-10", sha256=SHA)
        self.assertEqual(len(self.check(["data/specs/s.json"])), 1)
        self.assertEqual(self.check(["data/specs/other.json"]), [])
        self.repo.write("data/pinned-build.json", json.dumps({"build": "data/builds/x.json"}))
        self.assertEqual(len(self.check(["data/pinned-build.json"])), 1)


class CameraFileRule(unittest.TestCase):
    """Rule 2: a test plan needs a Tested line with its sha256."""

    def setUp(self) -> None:
        """Make a repository with one plan."""
        self.repo = Repo()
        self.addCleanup(self.repo.tmp.cleanup)
        self.plan = self.repo.write("docs/release-tests/demo-1.md", SCRIPT)

    def check(self, changed: list[str]) -> list[str]:
        """Run the camera file rule on the changed files."""
        return ce.check_camera_files(self.repo.root, changed)

    def test_an_untested_plan_fails(self) -> None:
        """A new test plan fails with no record."""
        self.assertEqual(len(self.check([self.plan])), 1)

    def test_a_tested_line_with_the_file_sha256_passes(self) -> None:
        """A Tested line in a camera log entry or a test record passes, plain or as a list item with code spans."""
        for folder, line in (
            ("docs/camera-log/2026-12-12-x.md", f"Tested: {self.plan} {SCRIPT_SHA} PASS\n"),
            ("docs/release-tests/x.md", f"- Tested: `{self.plan}` `{SCRIPT_SHA}` PASS, run 1\n"),
        ):
            path = self.repo.write(folder, line)
            self.assertEqual(self.check([self.plan]), [], line)
            (self.repo.root / path).unlink()

    def test_a_changed_plan_or_a_failed_run_fails(self) -> None:
        """The record names the old content, or the run failed."""
        self.repo.write("docs/camera-log/2026-12-12-x.md", f"Tested: {self.plan} {SCRIPT_SHA} FAIL\n")
        self.assertEqual(len(self.check([self.plan])), 1)
        self.repo.write("docs/camera-log/2026-12-12-x.md", f"Tested: {self.plan} {SCRIPT_SHA} PASS\n")
        self.repo.write(self.plan, SCRIPT + b"wait 1\n")
        self.assertEqual(len(self.check([self.plan])), 1)

    def test_other_files_need_no_record(self) -> None:
        self.assertEqual(self.check([self.repo.write("docs/release-tests/x.json", "{}")]), [])


class ClaimRule(unittest.TestCase):
    """Rule 3: an added camera proof line names a record that exists and holds its criteria."""

    def setUp(self) -> None:
        """Make a repository with one release test record and one camera log entry."""
        self.repo = Repo()
        self.addCleanup(self.repo.tmp.cleanup)
        self.repo.write("docs/release-tests/myset-panel-14.md", "| C2 | saved |\n| ROWS | rows |\n")
        self.repo.write("docs/camera-log/2026-12-09-iso-low-5a.md", "| M | series |\n")

    def check(self, line: str, doc: str = "docs/dev/recipes.md") -> list[str]:
        """Run the claim rule on one added line."""
        return ce.check_claims(self.repo.root, {doc: [line]})

    def test_a_claim_that_names_a_record_passes(self) -> None:
        """A build name in backticks or a link to a record passes."""
        self.assertEqual(self.check("| Proof | Camera: criteria C2 and ROWS of the `myset-panel-14` release test |"), [])
        self.assertEqual(self.check("| Proof | Camera: `iso-low-5a` on 2026-12-09 |"), [])
        self.assertEqual(self.check("| Proof | Camera: run 1 ([record](../release-tests/myset-panel-14.md)) |"), [])

    def test_a_claim_without_a_record_fails(self) -> None:
        """No record, a record that does not exist, or a criterion the record lacks fail."""
        self.assertEqual(len(self.check("| Proof | Camera: every release run |")), 1)
        self.assertEqual(len(self.check("Proof: camera, 2026-12-11.")), 1)
        self.assertEqual(len(self.check("| Proof | Camera: `stress-1` run |")), 1)
        problems = self.check("| Proof | Camera: criteria C2, FN and MOV of the `myset-panel-14` release test |")
        self.assertEqual([p.split(" is ")[0][-3:] for p in problems], [" FN", "MOV"])

    def test_other_lines_and_records_are_not_claims(self) -> None:
        """Emulator proofs and lines in records or experiments are not read."""
        self.assertEqual(self.check("| Proof | Emulator: `stress-1` (not yet camera-tested) |"), [])
        self.assertEqual(self.check("| Proof | Camera: every run |", "experiments/x/NOTES.md"), [])
        self.assertEqual(self.check("| Proof | Camera: every run |", "docs/camera-log/2026-12-12-x.md"), [])


class RunRule(unittest.TestCase):
    """Rule 4: a changed camera run record holds, and every regression case counts for a changed pin."""

    def setUp(self) -> None:
        """Make an empty repository."""
        self.repo = Repo()
        self.addCleanup(self.repo.tmp.cleanup)
        self.runs = self.repo.root / ce.RUNS

    def test_a_record_that_holds_passes_and_a_tampered_one_fails(self) -> None:
        from support import write_camera_run

        path = write_camera_run(self.runs, "x", SHA)
        name = path.relative_to(self.repo.root).as_posix()
        self.assertEqual(ce.check_runs(self.repo.root, [name]), [])
        doc = json.loads(path.read_text())
        doc["checks"][0]["measures"][0]["measured"] = 3
        path.write_text(json.dumps(doc))
        self.assertEqual(
            ce.check_runs(self.repo.root, [name]), [f"{name}: the seal does not match: the record was edited after the run"]
        )

    def test_an_edited_attempt_of_a_case_fails(self) -> None:
        attempt = {"case": "mysets.fn", "measures": [{"field": "x", "measured": 1, "expected": 1}], "reason": ""}
        path = regression.add(self.repo.root, attempt)
        name = path.relative_to(self.repo.root).as_posix()
        self.assertEqual(ce.check_runs(self.repo.root, [name]), [])
        path.write_text(path.read_text().replace('"expected": 1', '"expected": 2'))
        (why,) = ce.check_runs(self.repo.root, [name])
        self.assertIn("the seal does not match", why)

    def test_a_pin_needs_every_case(self) -> None:
        self.repo.build("x", sha256=SHA, camera_tested="2026-11-10")
        pin = self.repo.write("data/pinned-build.json", '{"build": "data/builds/x.json"}')
        with mock.patch.object(regression, "problems", return_value=["mysets.fn (camera): due"]):
            self.assertEqual(ce.check_runs(self.repo.root, [pin]), ["data/builds/x.json: mysets.fn (camera): due"])


class CommandLine(unittest.TestCase):
    """The script reads the change from git, against the merge base."""

    def test_the_change_since_the_base(self) -> None:
        """An added camera script fails until its Tested line is committed; older files are not read."""
        repo = Repo()
        self.addCleanup(repo.tmp.cleanup)

        def git(*args: str) -> None:
            subprocess.run(["git", "-C", str(repo.root), *args], check=True, capture_output=True)

        def run() -> int:
            command = [sys.executable, str(ROOT / "tools" / "camera_evidence.py"), "--base", "base"]
            return subprocess.run(command, cwd=repo.root, capture_output=True).returncode

        git("init", "-q", "-b", "main")
        git("config", "user.email", "test@example.com")
        git("config", "user.name", "test")
        repo.write("docs/release-tests/old.md", b"key OK\n")
        repo.write("docs/dev/recipes.md", "| Proof | Camera: every release run |\n")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        git("tag", "base")
        self.assertEqual(run(), 0)
        script = repo.write("docs/release-tests/demo-1.md", SCRIPT)
        git("add", ".")
        git("commit", "-q", "-m", "add")
        self.assertEqual(run(), 1)
        repo.write("docs/camera-log/2026-12-12-stress.md", f"Tested: {script} {SCRIPT_SHA} PASS\n")
        git("add", ".")
        git("commit", "-q", "-m", "record")
        self.assertEqual(run(), 0)


if __name__ == "__main__":
    unittest.main()
