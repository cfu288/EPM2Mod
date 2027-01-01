"""The test cases of each feature: where each can run, what it last measured there, and whether that still counts.

A case is one behavior of one feature: a test function of ``cli/tests`` with the decorator ``@case(FEATURE, on=...)``
(featurecases.py). ``cases`` reads the files, so the tests are the only list. A result belongs to one environment:

- computer: no result is kept. CI runs all of them on each commit, and the release workflow on the commit it releases.
- emulator: a release needs each of them on its build (``record_emulator``).
- camera: a release needs each of them, except the kinds in ``ASKED``. Each run adds a sealed attempt to the case's own file in
  ``docs/camera-runs/cases/``. A failed attempt stays there.

``state`` decides whether a camera case counts for a build:

- Its last attempt passed, on an image of the build: the session names the image's sha256, and it is one of the build's
  two. Nothing proves that these bytes were in the camera, which gives only its label. An attempt on another build counts when every spec that differs
  between the two belongs to a feature that the case does not use (features.json); a spec that belongs to no single
  feature counts as used by all.
- The code it ran is unchanged (``codedeps.reach``).
- Its session put the camera back at its end: else the file's ``open`` says why the attempt does not count (``hold``).
- No failure in its history is unexplained. A pass after a failure counts only when the file's ``fixes`` give the cause,
  and one of the later passes has what settles it: the code or the firmware that the case uses changed after the failure,
  or that pass checks the named precondition that was wrong. Else the case is flaky, and it does not count. For a failure whose cause nobody
  found, the owner can accept that one attempt: ``accepted`` has the day, and the test report names the failure.

The module needs only the standard library, so CI can import it without the package's dependencies.
"""

from __future__ import annotations

import ast
import functools
import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeGuard

from . import codedeps
from .errors import Epm2ModError, UnavailableError
from .runchecks import digest, seal

Record = dict[str, Any]
SCHEMA = "epm2-case/1"
TESTS = Path("cli/tests")
FEATURES = Path("cli/tests/settings/features.json")
#: Where a test can run (``on``): on this computer alone, in the emulator, on a camera.
ENVIRONMENTS = COMPUTER, EMULATOR, CAMERA = "computer", "emulator", "camera"
#: A release needs a pass in every place that a case names (``on``). These kinds (``when``) are the exception. They run only
#: when they are asked for by name: hours on the camera, hours in the emulator, and a test that needs a person.
SOAK, SLOW, PERSON = "soak", "slow", "person"
ASKED = (SOAK, SLOW, PERSON)
#: The word of ``--when`` for what a release needs. No case carries it.
RELEASE = "release"
#: A release needs it too, but the cable changes what it looks at. A card script runs it with the cable out, and
#: ``cli/tests/cardcase.py`` judges the files on the card. No run of pytest takes it.
CARD = "card"
#: How long the emulator cases of a release may take on the desktop (min). The camera cases have no limit together.
EMULATOR_LIMIT = 10
#: The start and the end of a camera session (s): 4 and 12 on 2026-12-25, and the checks of the card and the settings since.
SESSION = 30
#: The feature that every camera case uses: it reads the log.
LOG = "Debug Log"
#: The definitions of the log's events, one for each key.
EVENTS = "data/logdict/definitions.json"
#: The states of a case that let a release go on: its recorded result counts, or the release workflow runs it.
GOOD, IN_CI = "passed", "in CI"
#: What the last release did in each emulator case, and which build that was.
BASELINE = Path("docs/release-tests/baseline.json")


@dataclass(frozen=True)
class Case:
    """One test case.

    Attributes:
        feature: the feature, a key of features.json.
        name: the test function without ``test_``.
        sentence: what the photographer does and gets, in one sentence.
        on: where it can run (``ENVIRONMENTS``).
        when: ``CARD``, one of ``ASKED``, or "".
        seconds: what a camera case may take; 0 when it shares the work of another one (``shares``).
        shares: the name of what it shares with other camera cases, or "".
        uses: the other features it needs.
        covers: the transitions of the feature's state chart that it checks, for the reader only.
        file: the file of the test.
        specs: ``SPECS`` of its file: the specs, without their version, that a build with the feature can lack.
    """

    feature: str
    name: str
    sentence: str
    on: tuple[str, ...]
    when: str
    seconds: int
    shares: str
    uses: tuple[str, ...]
    covers: tuple[str, ...]
    file: Path
    specs: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        """``FEATURE.NAME``."""
        return f"{self.feature}.{self.name}"


def is_case(node: ast.expr) -> TypeGuard[ast.Call]:
    """Whether a decorator is ``@case(...)``."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "case"
    )


def _functions(tree: ast.Module) -> list[ast.FunctionDef]:
    """The test functions of a module and of its classes."""
    out = []
    for node in tree.body:
        body = node.body if isinstance(node, ast.ClassDef) else [node]
        out += [n for n in body if isinstance(n, ast.FunctionDef)]
    return [n for n in out if n.name.startswith("test_")]


def cases(root: Path) -> list[Case]:
    """The cases of the checkout, read from the decorators ``@case`` of its tests."""
    words = {w.upper(): w for w in (*ENVIRONMENTS, CARD, *ASKED)}
    found = []
    for file in sorted((root / TESTS).glob("*/test_*.py")):
        text = file.read_text(encoding="utf-8")
        if "@case(" not in text:
            continue
        tree = ast.parse(text)
        names = {
            t.id: n.value
            for n in tree.body
            if isinstance(n, ast.Assign)
            for t in n.targets
            if isinstance(t, ast.Name)
        }

        def value(node: ast.expr, names: dict[str, ast.expr] = names) -> Any:
            """A literal, or what a name of the module or of ``words`` stands for."""
            if isinstance(node, ast.Tuple):
                return tuple(value(n, names) for n in node.elts)
            if isinstance(node, ast.Name):
                return words.get(node.id) or value(names[node.id], names)
            return ast.literal_eval(node)

        for node in _functions(tree):
            mark = next((d for d in node.decorator_list if is_case(d)), None)
            if mark is None:
                continue
            read = ("on", "when", "seconds", "uses", "shares", "covers")
            more = {k.arg: value(k.value) for k in mark.keywords if k.arg in read}
            on = more.get("on", COMPUTER)
            doc = (ast.get_docstring(node) or "").split("\n\n")[0]
            sentence = value(mark.args[1]) if len(mark.args) > 1 else doc
            found.append(
                Case(
                    value(mark.args[0]),
                    node.name.removeprefix("test_"),
                    " ".join(sentence.split()),
                    (on,) if isinstance(on, str) else on,
                    more.get("when", ""),
                    more.get("seconds", 0),
                    more.get("shares", ""),
                    more.get("uses", ()),
                    tuple(more.get("covers", ())),
                    file,
                    value(names["SPECS"]) if "SPECS" in names else (),
                )
            )
    return found


def card_script(case: Case) -> Path:
    """The source of the card script that runs a case with ``CARD``, beside its test."""
    feature = case.file.stem.removeprefix("test_")
    return case.file.with_name(f"{feature}_{case.name}.src")


#: The end of a session. No case's verdict comes from it: a case puts the camera back itself (``CameraCase.finish``), and that
#: code counts for each case. The cases of ``PUT_BACK`` depend on the session's end too, and a release needs them.
AFTER = frozenset({"CameraEnv.close", "CameraEnv.back"})
PUT_BACK = "camera restore"


def reached(code: codedeps.Code, case: Case) -> dict[str, str]:
    """Each definition and data file that a camera case can use: {``FILE:NAME`` or file: hash}. The soak costs two
    hours of camera, so it counts until the product code that it runs changes, its own function or what that names (its
    limits)."""
    tests = code.root / "cli" / "tests"
    if case.when == SOAK:
        own = codedeps.near(code, (case.file, f"test_{case.name}"))
        return codedeps.reach(code, own, outside=tests)
    if case.when == CARD:
        source = card_script(case)
        judge = [(case.file, f"test_{case.name}"), (tests / "cardrun.py", "measured")]
        name = source.relative_to(code.root).as_posix()
        return {**codedeps.reach(code, judge), name: code.hashed(source)}
    return codedeps.reach(
        code,
        [
            (case.file, f"test_{case.name}"),
            (tests / "envs.py", "CameraEnv"),
            *(
                (tests / "featurecases.py", name)
                for name in (
                    "CameraCase",
                    "Body",
                    "run_camera",
                    *(["on_the_camera"] if EMULATOR in case.on else []),
                )
            ),
            (tests / "cameralab.py", "CameraLab"),
        ],
        frozenset() if case.feature == PUT_BACK else AFTER,
    )


def depends(code: codedeps.Code, case: Case) -> dict[str, str]:
    """The code that a camera case runs, as its record keeps it: {file: one hash of what the case uses of it}."""
    files: dict[str, list[str]] = {}
    for name, value in reached(code, case).items():
        files.setdefault(name.split(":")[0], []).append(f"{name} {value}")
    return {file: _one_hash(used) for file, used in sorted(files.items())}


def _one_hash(used: list[str]) -> str:
    """The hash that a record keeps of what a case uses of one file: a line ``NAME HASH`` for each."""
    return hashlib.sha256("\n".join(used).encode()).hexdigest()[:12]


@functools.lru_cache(maxsize=None)
def events_kept(root: Path, file: str, recorded: str) -> bool:
    """Whether ``file`` is the list of the log's event definitions, and has every definition of the version whose hash
    a record has, unchanged. A definition that came later cannot change a run from before it. An event that changes gets
    a new key and a changed spec, which ``changed_for`` finds. The old version comes from the history in git.

    Raises:
        UnavailableError: the checkout does not have the whole history, so nobody can say which results count.
    """
    if file != EVENTS:
        return False
    now = json.loads((root / file).read_text(encoding="utf-8"))

    def git(*args: str) -> bytes:
        """What git says, or nothing."""
        try:
            return subprocess.run(["git", *args], cwd=root, capture_output=True).stdout
        except OSError:  # no git on this computer
            return b""

    commits = git("log", "--format=%H", "--", file).decode().split()
    for commit in commits:
        old = git("show", f"{commit}:{file}")
        if _one_hash([f"{file} {codedeps.digest_of(old)}"]) == recorded:
            return all(now.get(k) == v for k, v in json.loads(old).items())
    if git("rev-parse", "--is-shallow-repository").strip() != b"false" or not commits:
        raise UnavailableError(
            f"no result of an earlier build can be judged, because the git history of {EVENTS} is not here. In a checkout "
            "with the whole history, list the cases that are due (pytest --on camera --when release --due --build NAME "
            "--collect-only -q), then name them here in place of --due"
        )
    return False


def _features(root: Path) -> Record:
    """The features and their specs."""
    doc: Record = json.loads((root / FEATURES).read_text(encoding="utf-8"))
    return doc


def specs(root: Path, build: str) -> dict[str, str]:
    """{spec: hash of its patches} of a build's Disable IBIS image, with the parts of the description that make bytes."""
    description = json.loads(
        (root / "data" / "builds" / f"{build}.json").read_text(encoding="utf-8")
    )
    out = {"stock": str(description["stock"])}
    if description.get("first_code"):
        out["first_code"] = "true"
    for path in [
        *description["specs"],
        *description.get("no_stabilizer", {}).get("specs", []),
    ]:
        spec = json.loads((root / path).read_text(encoding="utf-8"))
        # what makes bytes of the image: a key with "_" is a note
        ops = [
            {k: v for k, v in op.items() if not k.startswith("_")} for op in spec["ops"]
        ]
        out[Path(path).stem] = hashlib.sha256(
            json.dumps(ops, sort_keys=True).encode()
        ).hexdigest()[:12]
    return out


def owners(root: Path) -> dict[str, str]:
    """{spec: the one feature it belongs to} from features.json; a spec that is not there is every feature's."""
    return {
        spec: name
        for name, feature in _features(root)["features"].items()
        for spec in feature.get("specs", [])
    }


def changed_for(case: Case, before: Record, now: Record, of: dict[str, str]) -> str:
    """The specs that differ between two builds and that the case uses, or that no feature owns; "" when none."""
    differ = sorted(
        k for k in before.keys() | now.keys() if before.get(k) != now.get(k)
    )
    return ", ".join(
        k
        for k in differ
        if of.get(k) is None or of[k] in (case.feature, *case.uses, LOG)
    )


def record_path(root: Path, case_id: str) -> Path:
    """The file of a camera case's attempts."""
    return root / "docs" / "camera-runs" / "cases" / f"{case_id.replace(' ', '-')}.json"


def load(root: Path, case_id: str) -> Record:
    """A camera case's file: its ``attempts``, oldest first, and ``fixes`` ({attempt's sha256: cause and fix})."""
    path = record_path(root, case_id)
    if not path.is_file():
        return {"case": case_id, "attempts": [], "fixes": {}}
    doc: Record = json.loads(path.read_text(encoding="utf-8"))
    return doc


def _write(path: Path, doc: Record) -> None:
    """Replace a case's file in one step: a session that is killed here leaves the old file or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(doc, indent=1, default=str) + "\n", encoding="utf-8")
    new.replace(path)


def _no_home(text: str) -> str:
    """The text without the name of the home folder: the records are public."""
    return text.replace(str(Path.home()), "~")


def add(root: Path, attempt: Record, why: str = "") -> Path:
    """Seal an attempt and add it to its case's file; return the file. ``why`` it does not count yet (``hold``) goes into the
    file with it, so a killed session leaves no pass."""
    doc = load(root, attempt["case"])
    # as a file gives it back: a number that is a key becomes text there, and the seal must still match
    text = json.dumps({"schema": SCHEMA, **attempt}, default=str)
    plain = json.loads(_no_home(text))
    doc["attempts"].append(seal(plain))
    if why:
        doc.setdefault("open", {})[doc["attempts"][-1]["sha256"]] = _no_home(why)
    path = record_path(root, attempt["case"])
    _write(path, doc)
    return path


def hold(root: Path, case_id: str, why: str) -> None:
    """Say why the last attempt of a case does not count (``open`` in its file); with "" it counts again. The session that
    ran it has to put the camera back first, so an attempt starts held (``add``)."""
    doc = load(root, case_id)
    held, sha = doc.setdefault("open", {}), doc["attempts"][-1]["sha256"]
    if why:
        held[sha] = _no_home(why)
    else:
        held.pop(sha, None)
    if not held:
        del doc["open"]
    _write(record_path(root, case_id), doc)


def passed(attempt: Record) -> bool:
    """The verdict of an attempt from its measures: each as expected, at least one, and no failure's reason."""
    measures = attempt["measures"]
    return bool(measures) and not (
        attempt["reason"] or any(m["measured"] != m["expected"] for m in measures)
    )


def explained(failure: Record, later: Record, fix: Record | None) -> bool:
    """A failure has its cause written down, and the ``later`` attempt ran with what fixed it."""
    if not fix or not fix.get("cause"):
        return False
    if fix.get("accepted"):  # by the owner, for this one attempt
        return True
    if fix.get("precondition"):
        return (
            fix["precondition"] in later["preconditions"]
            and fix["precondition"] not in failure["preconditions"]
        )
    return bool(fix.get("commit")) and (
        failure["code"] != later["code"] or failure["specs"] != later["specs"]
    )


def record_problems(doc: Record) -> list[str]:
    """What is wrong with a case's file: an edited attempt, or a ``fixes`` entry for none of its failures."""
    out = [
        f"attempt {n + 1}: the seal does not match, it was edited after the run"
        for n, a in enumerate(doc["attempts"])
        if a.get("schema") != SCHEMA or a.get("sha256") != digest(a)
    ]
    failures = {a.get("sha256") for a in doc["attempts"] if not passed(a)}
    out += [
        f"fixes: {sha[:12]} is no failed attempt"
        for sha in doc["fixes"]
        if sha not in failures
    ]
    return out


def images(root: Path, build: str) -> tuple[str, ...]:
    """The sha256 of the build's two images, the standard one and the one for a broken image stabilizer: as the build's
    description records them once it is pinned, before that as ``--record-cases`` kept them. None when neither has them,
    or the build changed since.
    """
    of_build = json.loads(
        (root / "data" / "builds" / f"{build}.json").read_text(encoding="utf-8")
    )
    both = of_build.get("sha256"), of_build.get("no_stabilizer", {}).get("sha256")
    if both[0]:
        return tuple(x for x in both if x)
    path = root / "docs" / "release-tests" / f"{build}.json"
    kept: Record = (
        json.loads(path.read_text(encoding="utf-8")).get("images", {})
        if path.is_file()
        else {}
    )
    if not kept or kept["specs"] != specs(root, build):
        return ()
    return tuple(kept["sha256"])


def full_record(root: Path, build: str) -> bool:
    """Whether docs/release-tests/BUILD.json has a pass of every emulator case of a release, on the build as it is now."""
    path = root / "docs" / "release-tests" / f"{build}.json"
    doc: Record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    ran = doc.get("emulator_cases", {})
    needed = {
        c.id for c in cases(root) if EMULATOR in c.on and c.when not in ASKED
    } - absent_cases(root, build)
    return ran.get("specs") == specs(root, build) and needed <= set(ran["cases"])


def ran_on_its_build(root: Path, attempt: Record) -> bool:
    """Whether the image that the attempt names is one of the build that it names, as that build is now."""
    build = str(attempt["build"])
    if not (root / "data" / "builds" / f"{build}.json").is_file():
        return False
    return attempt["specs"] == specs(root, build) and attempt.get("image") in images(
        root, build
    )


def state(
    case: Case,
    doc: Record,
    image: dict[str, str],
    code: dict[str, str],
    of: dict[str, str],
    known: Callable[[Record], bool],
    same: Callable[[str, str], bool] = lambda file, recorded: False,
) -> tuple[str, str]:
    """(state, why) of a camera case for a build: passed, due, failed or flaky.

    Args:
        case: the case.
        doc: its file (``load``).
        image: the build's ``specs``.
        code: the case's ``depends`` now.
        of: ``owners``.
        known: whether an attempt's image is one of its build (``ran_on_its_build``).
        same: whether a file that changed since it had this hash is the same for the case (``events_kept``).
    """
    if bad := record_problems(doc):
        return "failed", "; ".join(bad)
    attempts = doc["attempts"]
    if not attempts:
        return "due", "it never ran"
    last = attempts[-1]
    if not passed(last):
        wrong = [
            f"{m['field']}: {m['measured']!r}, expected {m['expected']!r}"
            for m in last["measures"]
            if m["measured"] != m["expected"]
        ]
        why = "; ".join(wrong) or last["reason"] or "it measured nothing"
        return "failed", f"{last['day']} on {last['build']}: {why}"
    if held := doc.get("open", {}).get(last["sha256"]):
        return "due", f"its last pass does not count: {held}"
    unexplained = [
        a
        for n, a in enumerate(attempts)
        if not passed(a)
        and not any(
            explained(a, b, doc["fixes"].get(a["sha256"]))
            for b in attempts[n + 1 :]
            if passed(b)
        )
    ]
    if unexplained:
        days = ", ".join(f"{a['day']} ({a['build']})" for a in unexplained)
        return "flaky", f"it failed on {days} and passed later, with no cause and fix"
    if specs_changed := changed_for(case, last["specs"], image, of):
        return "due", f"firmware changed since {last['build']}: {specs_changed}"
    names = sorted(
        k
        for k in last["code"].keys() | code.keys()
        if last["code"].get(k) != code.get(k)
        and not (k in code and same(k, last["code"].get(k, "")))
    )
    if names:
        more = f" and {len(names) - 3} more" if len(names) > 3 else ""
        return "due", f"code that it uses changed: {', '.join(names[:3])}{more}"
    if not known(last):
        return (
            "due",
            f"the image {str(last.get('image'))[:12] or '(none)'} of its run is not one of {last['build']}",
        )
    return GOOD, f"{last['day']} on {last['build']}, {last['seconds']:.0f} s"


@dataclass(frozen=True)
class Row:
    """A case in one environment, and its state there for a build."""

    case: Case
    on: str
    state: str
    why: str

    @property
    def missing(self) -> bool:
        """Whether a release waits for it."""
        return self.state not in (GOOD, IN_CI)


def camera_rows(root: Path, build: str, some: list[Case]) -> list[Row]:
    """These cases on the camera, each with its state by its attempts."""
    code, image, of = codedeps.Code(root), specs(root, build), owners(root)
    return [
        Row(
            c,
            CAMERA,
            *state(
                c,
                load(root, c.id),
                image,
                depends(code, c),
                of,
                lambda attempt: ran_on_its_build(root, attempt),
                functools.partial(events_kept, root),
            ),
        )
        for c in some
    ]


@functools.cache
def required_starts(root: Path, build: str) -> dict[str, frozenset[str]]:
    """The names of the start settings from which each emulator case must pass for a release: {FILE::TEST: names}. The tests
    say it, so pytest collects them.

    Raises:
        Epm2ModError: pytest did not collect them.
    """
    options = ["--collect-only", "-q", "--on", EMULATOR, "--when", RELEASE]
    more = ["--build", build, "-p", "no:cacheprovider"]
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *options, *more],
        cwd=root / "cli",
        capture_output=True,
        text=True,
    )
    if done.returncode:
        raise Epm2ModError(
            f"the emulator cases do not collect: {(done.stdout + done.stderr)[-600:]}"
        )
    found: dict[str, set[str]] = {}
    for line in done.stdout.splitlines():
        if "::test_" in line:
            name, _, start = line.partition("[")
            found.setdefault(name, set()).add(start.rstrip("]"))
    return {name: frozenset(starts) for name, starts in found.items()}


def _node(root: Path, case: Case) -> str:
    """The test of a case, as ``required_starts`` names it."""
    return f"{case.file.relative_to(root / 'cli').as_posix()}::test_{case.name}"


def emulator_rows(root: Path, build: str, some: list[Case]) -> list[Row]:
    """These cases in the emulator, each with its state by its recorded run."""
    code, image = codedeps.Code(root), specs(root, build)
    path = root / "docs" / "release-tests" / f"{build}.json"
    ran: Record = (
        json.loads(path.read_text(encoding="utf-8")).get("emulator_cases", {})
        if path.is_file()
        else {}
    )
    base = json.loads((root / BASELINE).read_text(encoding="utf-8"))["build"]
    needed = required_starts(root, build) if some else {}
    out = []
    for case in some:
        done = ran.get("cases", {}).get(case.id)
        if done is None:
            found = "due", "no recorded run from every start of a release"
        elif ran.get("against") != base:
            found = "due", f"its starts were not chosen against {base}"
        elif ran["specs"] != image:
            found = "due", "the build changed since its run"
        elif done["code"] != emulator_code(code, case):
            found = "due", "its code changed since its run"
        elif lacks := sorted(
            needed.get(_node(root, case), {"a start"}) - set(done["starts"])
        ):
            found = "due", f"it did not run from {', '.join(lacks)}"
        else:
            found = GOOD, f"{len(done['starts'])} start settings"
        out.append(Row(case, EMULATOR, *found))
    return out


def rows(root: Path, build: str) -> list[Row]:
    """What a release of the build needs: each case with its state in each environment where it must pass. Nothing here looks
    at a run on the computer: the release workflow runs those cases itself, on the commit that it releases.
    """
    every = [c for c in cases(root) if c.when not in ASKED]
    return [
        *(
            Row(c, COMPUTER, IN_CI, "not looked at here: the release workflow runs it")
            for c in every
            if COMPUTER in c.on
        ),
        *emulator_rows(root, build, [c for c in every if EMULATOR in c.on]),
        *camera_rows(root, build, [c for c in every if CAMERA in c.on]),
    ]


def changed_features(root: Path, build: str, before: str) -> set[str]:
    """The features whose specs differ between two builds: their emulator cases run from every start before a release. All
    of them when a spec that no feature owns differs, unless features.json says that it concerns USB only.
    """
    of, doc = owners(root), _features(root)
    new, old = specs(root, build), specs(root, before)
    differ = {k for k in new.keys() | old.keys() if new.get(k) != old.get(k)}
    shared = {k for k in differ if k not in of} - set(doc["usb only"])
    return set(doc["features"]) if shared else {of[k] for k in differ if k in of}


def absent_cases(root: Path, build: str) -> set[str]:
    """The ids of the cases that the build cannot run: it has no spec of the case's feature or of one that the case uses,
    or lacks one of the case's ``specs``, in any version (``usb-screen-6`` is ``usb-screen``).
    """

    def family(spec: str) -> str:
        """A spec's name without its version."""
        return re.sub(r"-\d+$", "", spec)

    have = {family(s) for s in specs(root, build)}
    absent = {
        name
        for name, feature in _features(root)["features"].items()
        if feature["specs"] and not have & {family(s) for s in feature["specs"]}
    }
    return {
        c.id
        for c in cases(root)
        if absent & {c.feature, *c.uses} or not have.issuperset(c.specs)
    }


def record_emulator(
    root: Path,
    build: str,
    runs: dict[str, dict[str, bool | None]],
    minutes: float,
    both: list[str],
) -> Path:
    """Keep the emulator cases that passed from every start that a release needs, as ``emulator_cases`` of
    docs/release-tests/BUILD.json: each with the names of its start settings, the day and the code it ran, and how long
    the session took. An earlier pass of the same build stays, unless the case failed now. The minutes of a session that ran
    everything a release needs replace the earlier ones, also when a case failed; another session never lowers them. The file
    gets the sha256 of the build's images too (``images``).

    Args:
        root: the checkout.
        build: the build that ran.
        runs: {case id: {start: whether it passed}}, with None for a start that a release needs and that did not run.
        minutes: how long the session took.
        both: the sha256 of the build's images.
    """
    path = root / "docs" / "release-tests" / f"{build}.json"
    doc: Record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    code, image = codedeps.Code(root), specs(root, build)
    doc["images"] = {"specs": image, "sha256": both}
    base = json.loads((root / BASELINE).read_text(encoding="utf-8"))["build"]
    old = doc.get("emulator_cases", {})
    same = old.get("specs") == image and old.get("against") == base
    done = dict(old["cases"]) if same else {}
    by_id = {c.id: c for c in cases(root) if EMULATOR in c.on}
    whole = all(
        runs.get(c.id, {}).get(start) is not None
        for c in by_id.values()
        for start in required_starts(root, build).get(_node(root, c), ())
    )
    before = 0 if whole or not same else old.get("minutes", 0)
    for name, starts in runs.items():
        if False in starts.values():
            done.pop(name, None)
        elif name in by_id and starts and all(starts.values()):
            done[name] = {
                "starts": sorted(starts),
                "day": time.strftime("%Y-%m-%d", time.gmtime()),
                "code": emulator_code(code, by_id[name]),
            }
    doc["emulator_cases"] = {
        "minutes": max(minutes, before),
        "against": base,
        "specs": image,
        "cases": dict(sorted(done.items())),
    }
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return path


def record_standard(
    root: Path, build: str, runs: dict[str, dict[str, bool | None]], sha256: str
) -> Path:
    """Keep which emulator cases passed on the standard image from every start of a release, as ``emulator_standard`` of
    docs/release-tests/BUILD.json. The test report counts them. A release asks only for ``emulator_cases``.
    """
    path = root / "docs" / "release-tests" / f"{build}.json"
    doc: Record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    doc["emulator_standard"] = {
        "sha256": sha256,
        "day": time.strftime("%Y-%m-%d", time.gmtime()),
        "passed": sorted(n for n, s in runs.items() if s and all(s.values())),
        "failed": sorted(n for n, s in runs.items() if False in s.values()),
    }
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return path


def emulator_code(code: codedeps.Code, case: Case) -> str:
    """One hash of the code that a case runs in the emulator."""
    tests = code.root / "cli" / "tests"
    judges = [
        (tests / "featurecases.py", n)
        for n in ("Bench", "_params", "_judge", "_judge_lines")
    ]
    found = codedeps.reach(code, [(case.file, f"test_{case.name}"), *judges])
    lab = (code.root / "emulator" / "boot" / "lab-serve.mjs").read_bytes()
    text = json.dumps(found, sort_keys=True).encode() + lab
    return hashlib.sha256(text).hexdigest()[:12]


def uncovered(root: Path, build: str, found: list[Row]) -> list[str]:
    """What has no case among ``found`` (``rows``): each feature without one below the camera (``emulator``: on the firmware
    or on the computer) or without one on the camera, and each spec of the build that no feature lists. An ``accepted``
    entry of the feature ({environment: why}) allows a missing one.
    """
    doc = _features(root)
    have = {(r.case.feature, CAMERA if r.on == CAMERA else EMULATOR) for r in found}
    out = [
        f"{name}: no {place} case"
        for name, feature in doc["features"].items()
        for place in (EMULATOR, CAMERA)
        if (name, place) not in have and place not in feature.get("accepted", {})
    ]
    known = owners(root).keys() | doc.get("shared", {}).keys()
    return out + [
        f"{spec}: this spec is in no feature of {FEATURES.name}"
        for spec in specs(root, build)
        if spec not in known and spec not in ("stock", "first_code")
    ]


def problems(root: Path, build: str) -> list[str]:
    """Why the cases do not let the build be pinned or released; empty when they do."""
    found = rows(root, build)
    return [
        f"{r.case.id} ({r.on}): {r.state}, {r.why}" for r in found if r.missing
    ] + uncovered(root, build, found)


def table(root: Path, build: str) -> list[str]:
    """The coverage table: a line for each feature, its cases with their state, what has no case, and the total."""
    found = rows(root, build)
    doc = _features(root)
    out = []
    for name, feature in doc["features"].items():
        out.append(name.upper())
        for r in found:
            if r.case.feature == name:
                out.append(f"  {r.state:<7} {r.on:<8} {r.case.name}: {r.case.sentence}")
                if r.missing:
                    out.append(f"  {'':<16} {r.why}")
        out += [
            f"  accepted: no {place} case, {why}"
            for place, why in feature.get("accepted", {}).items()
        ]
    out += [f"NOT COVERED  {x}" for x in uncovered(root, build, found)]
    missing = [r.case for r in found if r.missing and r.on == CAMERA]
    left = [c for c in missing if c.when != CARD]
    good = sum(r.state == GOOD for r in found)
    ci = sum(r.state == IN_CI for r in found)
    out.append(
        f"{good} of {len(found) - ci} cases count for {build}, and CI runs {ci} more on the computer. The camera needs {camera_seconds(root, left) / 60:.1f} min for "
        f"{len(left)} cases, and nobody beside it."
    )
    if by_hand := [c.id for c in missing if c.when == CARD]:
        out.append(f"A card script runs, with the cable out: {', '.join(by_hand)}.")
    return out


def camera_seconds(root: Path, some: list[Case]) -> int:
    """How long a session with these camera cases takes (s): those that share something, the time of the one that does it."""
    every = cases(root)
    shared = {c.shares for c in some if c.shares}
    alone = sum(c.seconds for c in some if not c.shares)
    cost = alone + sum(c.seconds for c in every if c.shares in shared)
    return cost + SESSION if some else 0
