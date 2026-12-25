"""The suite's shared set-up. cli/tests holds the helpers every level imports (support.py, fakecam.py, envs.py, the
fakes, golden/), so it is on the import path of every test.

Levels are folders, each with its marker: unit, component, integration, e2e (and tests/lint, the doc and writing
checks that CI's lint step runs). Each test is marked with its folder's level. The environment of a check (the fake
camera, the emulator, the camera) is the ``env`` fixture, chosen by ``--env`` or else by the level (envs.DEFAULT).

A check's docstring's first line is its scenario. It measures with ``measure(field, measured, expected)``, which
asserts and keeps both values; ``side_effects`` snapshots the environment before, every SAMPLE_S seconds during
(more often under ``slow``), and after each test that uses ``env``. Both go into the test's report entry
(``--junitxml`` properties and ``--checks-json FILE``), and the terminal shows one line per check.

    uv run pytest                                            # unit and component
    uv run pytest tests/e2e --build webcam-5 --html r.html   # the E-PM2 over the cable
    uv run pytest tests/e2e --collect-only -q                # list the checks; -k ID runs one
    uv run pytest tests/e2e --build webcam-5 -m slow         # the long runs, which the e2e level leaves out
    uv run pytest tests/e2e --build webcam-5 -m person       # the tests that need a person, which it leaves out too
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from collections.abc import Callable, Generator, Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from envs import DEFAULT, ENVS, MINUTES, RUN_MINUTES, CameraEnv, Env  # noqa: E402

LEVELS = ("unit", "component", "integration", "e2e")
#: Seconds between two side-effect snapshots while a check runs.
SAMPLE_S = 60.0
#: Seconds between two snapshots in the heavy phases: every camera check (the stream, peaking, ART BKT develops).
HEAVY_S = 30.0
RESULTS = pytest.StashKey[list[dict[str, Any]]]()
MAIN = pytest.StashKey[pytest.TestReport]()
#: The seconds of a test's setup, call and teardown so far.
SECONDS = pytest.StashKey[float]()
#: {node id: passed, failed, skipped or xfailed} of each test that ran; {node id or module: why} of each left out.
RAN = pytest.StashKey[dict[str, str]]()
LEFT_OUT = pytest.StashKey[dict[str, str]]()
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
        "--record",
        default="",
        metavar="NAME",
        help="write the sealed record docs/camera-runs/YYYY-MM-DD-NAME.json (a release or pin run needs one)",
    )
    group.addoption(
        "--sha256",
        default="",
        metavar="HEX",
        help="with --record: the sha256 of the flashed file, as the camera log names it (default: the build's own)",
    )
    group.addoption(
        "--install",
        action="store_true",
        help="with test_usb_update alone: the camera runs another build, and the test installs --build",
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
    config.stash[LEFT_OUT] = {}


def pytest_deselected(items: list[pytest.Item]) -> None:
    """Keep each test that ``-m``, ``-k`` or ``--deselect`` left out, for the record (``camruns.session_problems``)."""
    if _CONFIG is not None:
        _CONFIG.stash[LEFT_OUT].update({i.nodeid: "deselected" for i in items})


def pytest_collection_finish(session: pytest.Session) -> None:
    """Keep each e2e test module the session did not collect (a run of one file), and each node it named."""
    seen = {Path(str(i.fspath)).name for i in session.items} | {
        Path(n.split("::", 1)[0]).name for n in session.config.stash[LEFT_OUT]
    }
    left = session.config.stash[LEFT_OUT]
    if any(Path(str(i.fspath)).parent.name == "e2e" for i in session.items):
        for module in sorted((HERE / "e2e").glob("test_*.py")):
            if module.name not in seen:
                left[f"tests/e2e/{module.name}"] = "not collected"
    for arg in session.config.args:
        if "::" in arg:
            left[f"{arg} (named)"] = "run alone"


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
    """Mark each test with the level of its folder; refuse a lab test without its xdist group (``ungrouped``)."""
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


def _pinned() -> str:
    """The pinned build's name."""
    pin = json.loads((HERE.parents[1] / "data" / "pinned-build.json").read_text())
    return Path(pin["build"]).stem


@pytest.fixture(scope="session")
def _envs(pytestconfig: pytest.Config) -> Iterator[dict[str, Env]]:
    """The open environments of this session, by name."""
    made: dict[str, Env] = {}
    yield made
    for e in made.values():
        e.close()


@pytest.fixture
def env(request: pytest.FixtureRequest, _envs: dict[str, Env]) -> Iterator[Env]:
    """The environment of this check, with its side effects recorded."""
    config = request.config
    level = next(
        (m.name for m in request.node.iter_markers() if m.name in LEVELS), "component"
    )
    name = config.getoption("env") or DEFAULT.get(level, "fake")
    if name not in _envs:
        # the camera's default is the build it reports (envs.build_of_label); the others' is the pinned build
        build = config.getoption("build") or ("" if name == "camera" else _pinned())
        installs = config.getoption("install")
        _envs[name] = ENVS[name]("" if installs else build)
        # the camera's own when --build is not given; with --install the build that the test writes
        config.stash[BUILD] = build if installs else _envs[name].build
    made = _envs[name]
    if isinstance(made, CameraEnv):
        made.check_battery()
    # a failure stopped the session (envs.CameraEnv.taps): every later check skips with its reason
    if getattr(made, "halted", ""):
        pytest.skip(made.halted)  # type: ignore[attr-defined]
    record: dict[str, Any] = {"env": name, "before": made.snapshot(), "samples": []}
    waited = made.owner_s()
    state = made.state()  # every setting the check changed is written back after it
    first_mark = len(made.marks)
    stop = threading.Event()
    period = (
        HEAVY_S if name == "camera" else SAMPLE_S
    )  # the camera checks drive it hard throughout

    def sample() -> None:
        while not stop.wait(period):
            record["samples"].append({"t": time.time(), **made.snapshot()})

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        yield made
    finally:
        stop.set()
        thread.join()
        record["restored"] = made.restore(state)
    record["samples"] = sorted(
        record["samples"] + made.marks[first_mark:], key=lambda s: s["t"]
    )
    record["after"] = made.snapshot()
    record["changed"] = sorted(
        k for k in record["after"] if record["after"][k] != record["before"].get(k)
    )
    request.node.user_properties.append(
        ("side_effects", json.dumps(record, default=str))
    )
    request.node.user_properties.append(("owner_s", made.owner_s() - waited))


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
    if "side_effects" not in props and "measured" not in props:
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
        "id": item.name.removeprefix("test_").upper(),
        "scenario": str(props.get("scenario", doc[0] if doc else "")),
        "outcome": main.outcome,
        "measured": [v for k, v in item.user_properties if k == "measured"],
        "measures": [
            json.loads(str(v)) for k, v in item.user_properties if k == "measure"
        ],
        # whose wear budget the check spends (envs.BUDGETS): its camera script, else the test's name
        "unit": str(
            getattr(getattr(item, "callspec", None), "params", {}).get(
                "script", getattr(item, "originalname", item.name)
            )
        ).removeprefix("test_"),
        "reason": reason,
        "status": props.get(
            "status"
        ),  # a camera script's end status (tests/e2e/test_camera_scripts.py)
        # the time an e2e test took without the owner's (time_report), and whether the run's budget leaves it out
        "minutes": (
            (item.stash[SECONDS] - float(props.get("owner_s", 0.0))) / 60  # type: ignore[arg-type]
            if item.get_closest_marker("e2e")
            else None
        ),
        "asked_for": any(item.get_closest_marker(m) for m in ("slow", "person")),
        "side_effects": (
            json.loads(str(props["side_effects"])) if "side_effects" in props else None
        ),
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


def time_report(results: list[dict[str, Any]]) -> list[str]:
    """The minutes of each e2e unit beside its declared time (envs.MINUTES), the total of the fast ones, and a
    warning when that total is over envs.RUN_MINUTES; empty without an e2e test. The fast ones are those that a plain
    run holds: no ``slow`` and no ``person`` test."""
    spent: dict[str, float] = {}
    extra = {r["unit"] for r in results if r.get("asked_for")}
    for r in results:
        if r.get("minutes") is not None:
            spent[r["unit"]] = spent.get(r["unit"], 0.0) + r["minutes"]
    if not spent:
        return []
    lines = [
        f"{unit:<20} {minutes:6.1f} min  "
        + (
            "(not in the budget)"
            if unit in extra
            else f"(declared {MINUTES.get(unit, 0.0):g})"
        )
        for unit, minutes in spent.items()
    ]
    fast = sum(m for unit, m in spent.items() if unit not in extra)
    lines.append(f"{'total of the run':<20} {fast:6.1f} min  (budget {RUN_MINUTES:g})")
    if fast > RUN_MINUTES:
        lines.append(
            f"WARNING: the run took {fast - RUN_MINUTES:.1f} min more than its budget of {RUN_MINUTES:g} min. "
            "The record is not affected."
        )
    return lines


def pytest_terminal_summary(
    terminalreporter: Any, exitstatus: int, config: pytest.Config
) -> None:
    """One line per check, then the JSON file when asked."""
    results = config.stash[RESULTS]
    if not results:
        return
    terminalreporter.section("checks")
    for r in results:
        what = "; ".join(r["measured"]) or r["reason"]
        terminalreporter.line(
            f"{r['id']:<16} {r['scenario']:<62} {r['outcome'].upper():<7} {what}"
        )
    if times := time_report(results):
        terminalreporter.section("time")
        for line in times:
            terminalreporter.line(line, yellow=line.startswith("WARNING"))
    if config.getoption("record"):
        try:
            path = write_record(
                config.getoption("record"),
                config.stash.get(BUILD, "") or config.getoption("build") or _pinned(),
                config.getoption("sha256"),
                results,
                exitstatus=int(exitstatus),
                ran=config.stash[RAN],
                left_out=config.stash[LEFT_OUT],
            )
            terminalreporter.line(f"record: {path}")
        except ValueError as error:
            terminalreporter.line(f"record: not written, {error}")
    if config.getoption("checks_json"):
        Path(config.getoption("checks_json")).write_text(
            json.dumps(results, indent=1, default=str)
        )


def write_record(
    name: str,
    build: str,
    sha256: str,
    results: list[dict[str, Any]],
    root: Path = HERE.parents[1],
    exitstatus: int = 0,
    ran: dict[str, str] | None = None,
    left_out: dict[str, str] | None = None,
) -> Path:
    """Write the sealed record of the session's checks (epm2mod.camruns) into ``root`` and return its path.

    ``exitstatus`` is pytest's (2: interrupted); ``ran`` and ``left_out`` are the session's tests
    (``camruns.session_problems``), judged against the section Covered elsewhere of the build's release test plan
    (docs/release-tests/BUILD.md).

    Raises:
        ValueError: the record has a problem (``camruns.problems``), such as a failed check, or the session was
            interrupted or left out a test that the plan does not cover elsewhere; nothing is written.
    """
    import datetime

    from envs import BUDGETS, Budget

    from epm2mod import camruns, testplan

    if exitstatus:
        raise ValueError(
            f"the session ended with exit status {exitstatus}"
            + (" (interrupted)" if exitstatus == pytest.ExitCode.INTERRUPTED else "")
        )
    plan = root / "docs" / "release-tests" / f"{build}.md"
    covered = testplan.covered_elsewhere(plan.read_text()) if plan.is_file() else {}
    left = left_out or {}
    if why := camruns.session_problems(name, ran or {}, left, covered):
        raise ValueError("; ".join(why))
    description = json.loads((root / "data" / "builds" / f"{build}.json").read_text())
    shas = (
        [sha256]
        if sha256
        else [
            description.get("sha256"),
            description.get("no_stabilizer", {}).get("sha256"),
        ]
    )
    if not any(shas):
        raise pytest.UsageError(
            f"--record: {build} has no sha256 yet: give the flashed file's with --sha256"
        )
    budget: dict[str, float] = {k: 0 for k in camruns.COUNTERS}
    for unit in sorted({r["unit"] for r in results}):
        declared = BUDGETS.get(unit, Budget(""))
        for k in camruns.COUNTERS:
            budget[k] += getattr(declared, k)
    day = datetime.date.today().isoformat()
    doc = camruns.make(
        name,
        day,
        build,
        description.get("label", ""),
        [s for s in shas if s],
        results,
        budget,
        {n: covered[camruns.test_of(n)] for n in left if camruns.test_of(n) in covered},
    )
    if why := camruns.problems(doc):
        raise ValueError("; ".join(why))
    path = root / "docs" / "camera-runs" / f"{day}-{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, default=str) + "\n")
    return path
