"""The suite's shared set-up. cli/tests holds the helpers every level imports (support.py, fakecam.py, envs.py, the
fakes, golden/), so it is on the import path of every test.

Levels are folders, each with its marker: unit, component, integration (and tests/lint, the doc and writing checks that
CI's lint step runs). tests/regression holds the test cases of each feature, at two levels: the emulator (marked
integration) and the camera (marked e2e; see featurecases.py).

A check's docstring's first line is its scenario. It measures with ``measure(field, measured, expected)``, which asserts
and keeps both values, or keeps values as ``measured`` properties. The terminal shows one line per check: its name, the
scenario, the verdict, the seconds and what it measured. ``--checks-json FILE`` writes the same.

    uv run pytest                                                       # unit and component
    uv run pytest tests/regression --build NAME -n auto                 # each feature's cases in the emulator
    uv run pytest tests/regression -m e2e --due --build NAME            # the cases that the camera still has to run
"""

from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from envs import DEFAULT, ENVS, Env, pinned  # noqa: E402

LEVELS = ("unit", "component", "integration", "e2e")
RESULTS = pytest.StashKey[list[dict[str, Any]]]()
MAIN = pytest.StashKey[pytest.TestReport]()
#: The seconds of a test's setup, call and teardown so far.
SECONDS = pytest.StashKey[float]()
#: {node id: passed, failed, skipped or xfailed} of each test that ran.
RAN = pytest.StashKey[dict[str, str]]()
#: What the camera cases of this session share (featurecases.CameraCase.once).
SHARED = pytest.StashKey[dict[str, Any]]()
#: The source files of the checkout, which the records' hashes come from (epm2mod.codedeps.Code).
SOURCES = pytest.StashKey[Any]()
#: Why no other camera case of this session may run.
STOPPED = pytest.StashKey[str]()
#: The build under test, as the session's environment resolved it.
BUILD = pytest.StashKey[str]()


def pytest_addoption(parser: pytest.Parser) -> None:
    """--env, --build and --checks-json."""
    group = parser.getgroup("checks")
    group.addoption(
        "--env", default="", choices=["", *sorted(ENVS)], help="default: by level"
    )
    group.addoption(
        "--build",
        default="",
        help="the build under test; default: on the camera the build it reports, elsewhere the pinned build",
    )
    group.addoption(
        "--sha256",
        default="",
        metavar="HEX",
        help="the sha256 of the file that was flashed, as the camera log names it (camera cases)",
    )
    group.addoption(
        "--install",
        action="store_true",
        help="with tests/on_request/test_install_update.py alone: the camera runs another build, and the test installs --build",
    )
    group.addoption(
        "--record-cases",
        action="store_true",
        help="keep in docs/release-tests/BUILD.json which emulator cases passed from every start",
    )
    group.addoption(
        "--checks-json",
        default="",
        help="write each check's result and side effects to this file",
    )


_CONFIG: pytest.Config | None = None


def pytest_configure(config: pytest.Config) -> None:
    """The store of check results."""
    global _CONFIG
    _CONFIG = config
    config.stash[RESULTS] = []
    config.stash[RAN] = {}

    def interrupt(number: int, _: object) -> None:
        raise KeyboardInterrupt(signal.Signals(number).name)

    # SIGTERM stops a camera session as Ctrl-C does, and SIGINT also when a shell started it in the background with SIGINT
    # ignored (e2e run 1, 2026-12-14): the camera is put back then too
    if "e2e" in config.option.markexpr:
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, interrupt)


#: A test module that uses the boot lab's shared files (the build's emulator image and states in build/emu).
SHARED_LAB = re.compile(r"scriptlab|EmulatorEnv|build/emu|\benv: Env")


def ungrouped(items: list[pytest.Item]) -> list[str]:
    """The integration tests of a module that uses the shared lab (``SHARED_LAB``) without an ``xdist_group`` mark:
    with ``-n``, two workers would build into the same files (82 failures on the desktop, 2026-12-14).
    """
    out, sources = [], {}
    for item in items:
        path = Path(str(item.fspath))
        if "integration" not in path.parts:
            continue
        if path not in sources:
            sources[path] = path.read_text()
        if (
            SHARED_LAB.search(sources[path])
            and item.get_closest_marker("xdist_group") is None
        ):
            out.append(item.nodeid)
    return out


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Mark each test with the level of its folder; refuse a lab test without its xdist group (``ungrouped``). What needs
    the camera runs only with ``-m e2e``."""
    if "e2e" not in config.option.markexpr:
        camera = [i for i in items if i.get_closest_marker("e2e")]
        if camera:
            config.hook.pytest_deselected(items=camera)
            items[:] = [i for i in items if i not in camera]
    for item in items:
        parts = Path(str(item.fspath)).resolve().relative_to(HERE).parts
        if parts[0] in LEVELS:
            item.add_marker(parts[0])
    bad = ungrouped(items)
    if bad:
        raise pytest.UsageError(
            "these tests are in a module that uses the boot lab's shared files: give the module "
            'pytestmark = pytest.mark.xdist_group("emulator"): ' + ", ".join(bad[:5])
        )


@pytest.fixture(scope="session")
def _envs(pytestconfig: pytest.Config) -> Iterator[dict[str, Env]]:
    """The open environments of this session, by name."""
    made: dict[str, Env] = {}
    yield made
    for e in made.values():
        e.close()


@pytest.fixture
def env(request: pytest.FixtureRequest, _envs: dict[str, Env]) -> Iterator[Env]:
    """The environment of this check."""
    config = request.config
    level = next(
        (m.name for m in request.node.iter_markers() if m.name in LEVELS), "component"
    )
    name = config.getoption("env") or DEFAULT.get(level, "fake")
    if name not in _envs:
        _envs[name] = ENVS[name](config.getoption("build") or pinned())
    yield _envs[name]


@pytest.fixture
def camera_case(
    pytestconfig: pytest.Config,
    _envs: dict[str, Any],
    record_property: Callable[[str, object], None],
) -> Callable[..., None]:
    """Run one camera case on the camera and add its sealed attempt to its file (epm2mod.regression)."""
    options = pytestconfig.getoption
    if why := pytestconfig.stash.get(STOPPED, ""):
        pytest.skip(f"not run: the session stopped: {why}")

    def run(case_id: str, check: Any, shutter: int, shares: str = "") -> None:
        from cameralab import CameraLab
        from envs import ROOT, CameraEnv
        from featurecases import Body, CameraCase, attempt, run_camera

        from epm2mod import camprim, codedeps, regression
        from epm2mod.paths import RepoPaths

        env = _envs.get("camera")
        if env is None or not env.alive():  # a link that an earlier case lost
            if env is not None:
                env.abandon()
            installs, build = options("--install"), options("--build")
            env = _envs["camera"] = CameraEnv("" if installs else build)
            env.installs = RepoPaths(ROOT).build(build) if installs else None
        # reading the sources takes seconds: once for the session, and before the camera waits
        sources = pytestconfig.stash.setdefault(SOURCES, codedeps.Code(ROOT))
        started = time.monotonic()
        body = Body(env, pytestconfig.stash.setdefault(SHARED, {}))
        case = CameraCase(body, CameraLab(env.link), shutter)
        outcome = run_camera(check, case, shares)
        seconds = time.monotonic() - started
        for m in case.measures:
            record_property("measured", f"{m['field']}={m['measured']!r}")
        # the later cases must not run on a camera that is not as it was, or that may switch off
        left = [
            f"{m['field']}: {m['measured']}, was {m['expected']}"
            for m in case.measures
            if m["field"] in ("settings not put back", "card")
            and m["measured"] != m["expected"]
        ]
        if left:
            pytestconfig.stash[STOPPED] = f"{case_id} left the camera changed: {left}"
        if outcome[0] == "not run":
            if outcome[1].startswith("battery"):
                pytestconfig.stash[STOPPED] = outcome[1]
            pytest.skip(f"not run: {outcome[1]}")
        known = [
            *regression.cases(ROOT),
            *regression.cases(ROOT, regression.ON_REQUEST),
        ]
        found = next(c for c in known if c.id == case_id)
        head = ["git", "-C", str(ROOT), "rev-parse", "HEAD"]
        ran = env.installs.name if env.installs else env.build
        about = {
            "build": ran,
            "image": options("--sha256"),
            # the end of the serial number tells the two test cameras apart
            "camera": camprim.camera_serial(env.link)[-3:],
            "commit": subprocess.run(
                head, capture_output=True, text=True
            ).stdout.strip(),
            "specs": regression.specs(ROOT, ran),
            "code": regression.depends(sources, found),
        }
        file = regression.add(ROOT, attempt(case_id, case, outcome, seconds, about))
        wrong = [m for m in case.measures if m["measured"] != m["expected"]]
        other = [f"{m['field']}: {m['measured']}" for m in wrong if m.get("other")]
        behaves = not outcome[1] and all(m.get("other") for m in wrong)
        record_property("something else", "; ".join(other) if behaves else "")
        assert outcome[0] == "passed", f"{outcome[1]} {wrong} ({file.name})"

    return run


@pytest.fixture
def measure(request: pytest.FixtureRequest) -> Callable[[str, Any, Any], None]:
    """``measure(field, measured, expected)``: assert they are equal and keep both for the report."""

    def check(field: str, measured: Any, expected: Any) -> None:
        request.node.user_properties.append(
            ("measured", f"{field}={measured!r} (expected {expected!r})")
        )
        request.node.user_properties.append(
            (
                "measure",
                json.dumps(
                    {"field": field, "measured": measured, "expected": expected},
                    default=str,
                ),
            )
        )
        assert (
            measured == expected
        ), f"{field}: measured {measured!r}, expected {expected!r}"

    return check


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, Any, None]:
    """At each check's teardown (after its side effects): keep its id, scenario, outcome and measured values."""
    outcome = yield
    report: pytest.TestReport = outcome.get_result()
    item.stash[SECONDS] = item.stash.get(SECONDS, 0.0) + report.duration
    if report.when != "teardown":
        if report.when == "call" or report.outcome != "passed":
            item.stash[MAIN] = report
        return
    props = dict(item.user_properties)
    feature = getattr(getattr(item, "obj", None), "feature", "")
    if case := item.get_closest_marker("case"):  # a regression case on the computer
        feature, props["scenario"] = case.args
    if "measured" not in props and "scenario" not in props and not feature:
        return  # not a check: an ordinary test
    main = item.stash.get(MAIN, report)
    doc = (getattr(item, "obj", None).__doc__ or "").strip().splitlines()
    reason = ""
    if main.failed and hasattr(main.longrepr, "reprcrash"):
        reason = str(main.longrepr.reprcrash.message)  # type: ignore[union-attr]
    elif main.skipped and hasattr(main, "wasxfail"):
        reason = f"xfail: {main.wasxfail}"  # an accepted known issue failed as expected
    elif main.skipped and isinstance(main.longrepr, tuple):
        reason = str(main.longrepr[2])
    result = {
        "feature": feature,
        "starts": props.get("starts", 1),
        # what else changed: a result of its own, beside the one of the case's behavior
        "something else": props.get("something else", ""),
        "baseline": props.get("baseline", ""),
        "id": item.name.removeprefix("test_"),
        "scenario": str(props.get("scenario", doc[0] if doc else "")),
        "outcome": main.outcome,
        "measured": [v for k, v in item.user_properties if k == "measured"],
        "measures": [
            json.loads(str(v)) for k, v in item.user_properties if k == "measure"
        ],
        "reason": reason,
        "seconds": round(float(item.stash[SECONDS]), 1),
    }
    # in the report, so the result reaches the controlling process when pytest-xdist runs the checks
    report.user_properties.append(("check", json.dumps(result, default=str)))


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Keep each check's result and each test's outcome, in the process that writes the report."""
    if _CONFIG is not None and (report.when == "call" or not report.passed):
        outcome = "xfailed" if hasattr(report, "wasxfail") else report.outcome
        if _CONFIG.stash[RAN].get(report.nodeid) in (None, "passed", "xfailed"):
            _CONFIG.stash[RAN][report.nodeid] = outcome
    for key, value in report.user_properties:
        if key == "check" and _CONFIG is not None:
            _CONFIG.stash[RESULTS].append(json.loads(str(value)))


#: How the reason of a case begins whose set-up broke.
NOT_RUN = "not run: "


def behavior(result: dict[str, Any]) -> str:
    """The verdict of a case's own behavior: ``PASS``, ``FAIL`` or ``SKIP`` (it did not run). When only something else
    changed, the behavior passed."""
    if result["outcome"] == "passed" or result["something else"]:
        return "PASS"
    # a set-up that broke in the emulator is an error of the run, and still no verdict on the behavior
    stopped = result["outcome"] == "skipped" or result["reason"].startswith(NOT_RUN)
    return "SKIP" if stopped else "FAIL"


def report_lines(results: list[dict[str, Any]]) -> list[str]:
    """The report: under each feature a line for each of its cases, and then each other check. A case that ran from many
    start settings is one line, with the starts that failed or did not run. What else changed has its own line.
    """
    out: list[str] = []
    cases: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in results:
        name = r["id"].split("[")[0] if r["feature"] else r["id"]
        cases.setdefault(r["feature"], {}).setdefault(name, []).append(r)
    for feature, found in sorted(cases.items(), key=lambda x: (not x[0], x[0])):
        out.append(feature or "other checks")
        for name, runs in found.items():
            states = {behavior(r) for r in runs}
            state = next(s for s in ("FAIL", "SKIP", "PASS") if s in states)
            seconds = sum(r["seconds"] for r in runs)
            many = f", {len(runs)} starts" if len(runs) > 1 else ""
            scenario = runs[0]["scenario"]
            out.append(f"  {state}  {name}: {scenario} ({seconds:.0f} s{many})")
            bad = [r for r in runs if behavior(r) != "PASS"]
            for r in bad[:5]:
                out.append(f"        {r['id']}: {r['reason'][:400]}")
            if not bad:
                out += [f"        {m[:300]}" for m in runs[0]["measured"][:12]]
            else_ = [r for r in runs if r["something else"]]
            if else_:
                out.append(f"  FAIL  {name}, something else changed")
            for r in else_[:5]:
                out.append(f"        {r['id']}: {r['something else'][:400]}")
    return out


def pytest_terminal_summary(
    terminalreporter: Any, exitstatus: int, config: pytest.Config
) -> None:
    """The report of the checks, then the files that were asked for."""
    results = config.stash[RESULTS]
    if not results:
        return
    terminalreporter.section("checks")
    for line in report_lines(results):
        terminalreporter.line(line)
    runs: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        if r["feature"]:
            runs.setdefault(f"{r['feature']}.{r['id'].split('[')[0]}", []).append(r)
    if config.getoption("write_baseline", False):
        terminalreporter.line(write_baseline(runs, config.getoption("build")))
    if config.getoption("record_cases"):
        from epm2mod import regression

        whole = {
            name: len(got)
            for name, got in runs.items()
            if len(got) == got[0]["starts"]
            and all(
                r["outcome"] == "passed" or r["reason"].startswith("xfail") for r in got
            )
        }
        minutes = (time.time() - terminalreporter._session_start.time) / 60
        path = regression.record_emulator(
            HERE.parents[1], config.getoption("build"), whole, round(minutes, 1)
        )
        terminalreporter.line(f"recorded {len(whole)} of {len(runs)} cases in {path}")
    if config.getoption("checks_json"):
        Path(config.getoption("checks_json")).write_text(
            json.dumps(results, indent=1, default=str)
        )


def write_baseline(runs: dict[str, list[dict[str, Any]]], build: str) -> str:
    """Keep what each emulator case measured and left on the last release's build; the cases that did not run stay."""
    path = HERE.parents[1] / "docs" / "release-tests" / "baseline.json"
    doc = json.loads(path.read_text()) if path.is_file() else {}
    if doc.get("build") != build:
        doc = {"build": build, "cases": {}}
    kept = 0
    for name, got in runs.items():
        for r in got:
            if r["baseline"]:
                measured, end = json.loads(r["baseline"])
                start = r["id"].split("[")[1].rstrip("]")
                doc["cases"].setdefault(name, {})[start] = {
                    "measured": measured,
                    "end": end,
                }
                kept += 1
    doc["cases"] = {
        name: {start: starts[start] for start in sorted(starts)}
        for name, starts in sorted(doc["cases"].items())
    }
    # one line for each start: a change of the baseline shows in a diff
    rows = ",\n".join(
        f"  {json.dumps(name)}: {{\n"
        + ",\n".join(
            f"   {json.dumps(start)}: {json.dumps(value)}"
            for start, value in starts.items()
        )
        + "\n  }"
        for name, starts in doc["cases"].items()
    )
    path.write_text(
        f'{{\n "build": {json.dumps(build)},\n "cases": {{\n{rows}\n }}\n}}\n'
    )
    return f"baseline: {kept} results of {build} in {path}"
