"""The suite's options and shared fixtures. cli/tests holds the helpers that the tests import (support.py, fakecam.py, envs.py,
the fakes, golden/), so it is on the import path of every test.

The decorator ``@case`` (featurecases.py) says on a test where it can run and when; ``on`` and ``when`` are its marks. A test
without them runs on the computer. The options select by them:

    uv run pytest                                                # on the computer
    uv run pytest --on emulator --build NAME -n auto             # what can run on the firmware in the emulator
    uv run pytest --on camera --when release --due --build NAME --sha256 HEX  # what the camera still has to run
    uv run pytest --on emulator --feature mysets                 # one feature

Only ``--on camera`` opens the camera's USB link; any other session fails when a test tries.

A check's docstring's first line is its scenario. It measures with ``measure(field, measured, expected)``, which asserts
and keeps both values, or keeps values as ``measured`` properties. The terminal shows one line per check: its name, the
scenario, the verdict and the seconds. ``-v`` adds what it measured, and ``--checks-json FILE`` writes all of it.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import functools
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Generator, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from envs import (  # noqa: E402
    ROOT,
    CameraEnv,
    EmulatorEnv,
    Env,
    after_a_kill,
    pinned,
    webcam_movies,
)

from epm2mod import camconnect, camflash, camshell, macptp, testcases  # noqa: E402
from epm2mod.builds import NO_STABILIZER  # noqa: E402
from epm2mod.errors import UnavailableError  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from epm2mod.testcases import (  # noqa: E402
    ASKED,
    CAMERA,
    CARD,
    COMPUTER,
    EMULATOR,
    ENVIRONMENTS,
    PERSON,
    RELEASE,
)

if TYPE_CHECKING:
    from featurecases import Bench

RESULTS = pytest.StashKey[list[dict[str, Any]]]()
MAIN = pytest.StashKey[pytest.TestReport]()
#: The seconds of a test's setup, call and teardown so far.
SECONDS = pytest.StashKey[float]()
#: What the session left changed on the camera, one line each.
LEFT = pytest.StashKey[list[str]]()
#: The files that stay on the card, one line each (envs.CameraEnv.strays).
STRAYS = pytest.StashKey[list[str]]()
#: What the camera cases of this session share (featurecases.CameraCase.once).
SHARED = pytest.StashKey[dict[str, Any]]()
#: The source files of the checkout, which the records' hashes come from (epm2mod.codedeps.Code).
SOURCES = pytest.StashKey[Any]()
#: The cases of the checkout by id, read once for the session as its sources are: on a Raspberry Pi that takes seconds.
CASES = pytest.StashKey[dict[str, testcases.Case]]()
#: Why no other camera case of this session may run.
STOPPED = pytest.StashKey[str]()
#: The reason of each camera case of this session that did not run, "" for one that ran.
REASONS = pytest.StashKey[list[str]]()
#: What the owner should know of the camera session, and the cases whose attempts count only after a good end of it.
TOLD = pytest.StashKey[list[str]]()
OPEN = pytest.StashKey[list[str]]()
#: How long the start and the end of the camera session took (s).
TOOK = pytest.StashKey[dict[str, float]]()
#: The build under test, as the session's environment resolved it.
BUILD = pytest.StashKey[str]()


def words(known: Collection[str]) -> Callable[[str], list[str]]:
    """The type of an option that takes a comma list of ``known`` words."""

    def read(text: str) -> list[str]:
        found = [x.strip() for x in text.split(",")]
        if wrong := [x for x in found if x not in known]:
            names = ", ".join(known)
            raise argparse.ArgumentTypeError(f"{', '.join(wrong)}: choose from {names}")
        return found

    return read


def pytest_addoption(parser: pytest.Parser) -> None:
    """The options that select tests, then those of a run."""
    group = parser.getgroup("epm2mod")
    group.addoption(
        "--on",
        default=[COMPUTER],
        type=words(ENVIRONMENTS),
        metavar="WHERE",
        help="run the tests that can run there, there: computer (the default), emulator, camera, or a comma list",
    )
    group.addoption(
        "--when",
        default="",
        choices=[RELEASE, *ASKED],
        help="release: every case, except those with a word of their own. soak, slow, person: only these, "
        "which no other run takes",
    )
    group.addoption(
        "--feature",
        default=[],
        type=words(json.loads((ROOT / testcases.FEATURES).read_text())["features"]),
        metavar="NAME",
        help="only the cases of this feature, or of a comma list",
    )
    group.addoption(
        "--starts",
        default="few",
        choices=["one", "few", "all"],
        help="the start settings in the emulator: one camera's (CI); a few; all, for a risky change. With --when "
        "release, the features that changed since the last release run from all",
    )
    group.addoption(
        "--due",
        action="store_true",
        help="of the camera cases, only those that do not count for --build now: what never ran first, then the shortest",
    )
    group.addoption(
        "--build",
        default="",
        help="the build under test; default: the pinned build. The camera cases need it",
    )
    group.addoption(
        "--sha256",
        default="",
        metavar="HEX",
        help="the sha256 of the file that was flashed, as the camera log names it. The camera cases need it and --build: a "
        "result counts for the image it ran on",
    )
    group.addoption(
        "--write-baseline",
        action="store_true",
        help="keep what the emulator cases measured on --build, the last release's build, as docs/release-tests/baseline.json",
    )
    group.addoption(
        "--record-cases",
        action="store_true",
        help="keep in docs/release-tests/BUILD.json which emulator cases passed from every start of --when release",
    )
    group.addoption(
        "--checks-json",
        default="",
        help="write each check's result and side effects to this file",
    )


_CONFIG: pytest.Config | None = None


def no_usb(*_: object, **__: object) -> Any:
    """In place of what opens the camera's USB link, in a session without the camera."""
    pytest.fail("this session is not --on camera, and a test opened the USB link")


def stop_on_signals() -> None:
    """SIGTERM stops a camera session as Ctrl-C does, and SIGINT also when a shell started it in the background with SIGINT
    ignored (camera run 1, 2026-12-14): the camera is put back then too. Another signal after the first one changes nothing,
    because the session is putting the camera back."""

    def again(*_: object) -> None:
        print("the session ends: it puts the camera back first", file=sys.__stderr__)

    def interrupt(number: int, _: object) -> None:
        for each in (signal.SIGINT, signal.SIGTERM):
            signal.signal(each, again)
        raise KeyboardInterrupt(signal.Signals(number).name)

    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, interrupt)


def pytest_configure(config: pytest.Config) -> None:
    """The store of check results; without ``--on camera`` no USB link, with it the signals that end a session."""
    global _CONFIG
    _CONFIG = config
    config.stash[RESULTS] = []
    config.stash[LEFT] = []
    config.stash[TOLD] = []
    config.stash[STRAYS] = []
    config.stash[OPEN] = []
    config.stash[TOOK] = {}
    if CAMERA not in config.getoption("on"):
        # the ways to a real camera: pyusb, and on a Mac the agent (a test's own has another socket) and the helper that
        # macptp starts when no agent answers
        with contextlib.suppress(ImportError):
            import usb.core

            usb.core.find = no_usb
        # films set and look pack look for a camera by themselves: here there is none
        real = camconnect.camera_label
        camconnect.camera_label = functools.wraps(real)(lambda data: None)
        opened, start, helper = (
            macptp._open_mtp,
            macptp.start_helper,
            macptp.helper_binary,
        )
        macptp.start_helper = (
            lambda: (  # a test that puts another helper in its place is no camera
                no_usb() if macptp.helper_binary is helper else start()
            )
        )
        macptp._open_mtp = lambda allow, sock: (
            no_usb() if sock == macptp.SOCKET else opened(allow, sock)
        )
        return
    if getattr(config.option, "numprocesses", None):
        raise pytest.UsageError("--on camera runs one test at a time: leave out -n")
    stop_on_signals()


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


def mark(item: pytest.Item, name: str, default: Any = "") -> Any:
    """The first argument of an item's closest mark of this name."""
    found = item.get_closest_marker(name)
    return found.args[0] if found else default


def where(item: pytest.Item) -> tuple[str, ...]:
    """Where a collected test runs. A case for the emulator and the camera is collected for each."""
    found = item.get_closest_marker("on")
    return found.args if found else (COMPUTER,)


def selected(
    item: pytest.Item, on: Collection[str], when: str, features: Collection[str]
) -> bool:
    """Whether the options ``--on``, ``--when`` and ``--feature`` take a test."""
    kind, feature = mark(item, "when"), mark(item, "case")
    if kind == CARD:  # a card script runs it, and cardcase.py judges it
        return False
    if not set(where(item)) & set(on) or (features and feature not in features):
        return False
    if when == RELEASE:
        return bool(feature) and kind not in ASKED
    return kind == when if when else kind not in ASKED


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """For ``--on camera`` alone, load only tests/features, which has every camera test. All the others take half of the
    memory, and a Raspberry Pi has little."""
    others = collection_path.parent == HERE and collection_path.name != "features"
    alone = config.getoption("on") == [CAMERA]
    return True if alone and others and collection_path.is_dir() else None


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Keep the tests that the options select (``selected``), with the start settings of ``--starts``, and put the camera
    cases of ``--due`` in their order. Refuse a lab test without its xdist group (``ungrouped``).
    """
    option = config.getoption
    build, when, base = option("build"), option("when"), option("write_baseline")
    if (base or option("record_cases")) and not (EMULATOR in option("on") and build):
        raise pytest.UsageError("this option needs --on emulator and --build NAME")
    if option("record_cases") and (when != RELEASE or option("starts") == "one"):
        raise pytest.UsageError("--record-cases needs --when release, from its starts")
    bad = ungrouped(items)
    if bad:
        raise pytest.UsageError(
            "these tests are in a module that uses the boot lab's shared files: give the module "
            'pytestmark = [pytest.mark.on("emulator"), pytest.mark.xdist_group("emulator")]: '
            + ", ".join(bad[:5])
        )
    keep = [i for i in items if selected(i, option("on"), when, option("feature"))]

    kinds = {"one": {"one"}, "few": {"one", "few"}}.get(
        "all" if base else option("starts"), {"one", "few", "all"}
    )
    whole: set[str] = set()
    if when == RELEASE and EMULATOR in option("on"):
        from featurecases import baseline

        if not build:
            raise pytest.UsageError("--when release needs --build NAME")
        whole = testcases.changed_features(ROOT, build, baseline()["build"])
    absent = testcases.absent_cases(ROOT, build or pinned())

    def starts(item: pytest.Item) -> bool:
        """Whether a test runs from its start settings. In the emulator, a case that the build cannot run has none."""
        kind = mark(item, "starts")
        if base and "profile" not in item.fixturenames:  # type: ignore[attr-defined]
            return False  # only what compares with the baseline
        if where(item) == (EMULATOR,) and case_id(item) in absent:
            return False
        return not kind or kind in kinds or mark(item, "case") in whole

    keep = [i for i in keep if starts(i)]
    if when == RELEASE:
        for item in keep:
            if where(item) == (EMULATOR,) and case_id(item):
                every = mark(item, "case") in whole
                needed = {n for n, k in all_starts(item) if every or k in kinds}
                item.user_properties.append(("starts", sorted(needed)))
    if option("due"):
        keep = in_turn(keep, build)
    if not config.option.collectonly and any(where(i) == (CAMERA,) for i in keep):
        if why := image_problem(build, option("sha256"), when):
            raise pytest.UsageError(why)
        if not testcases.full_record(ROOT, build):
            config.stash[TOLD].append(
                f"no full emulator run of {build} is on record: this session checked only its own cases"
            )
    left = set(items) - set(keep)
    if left:
        config.hook.pytest_deselected(items=[i for i in items if i in left])
    items[:] = keep


def case_id(item: pytest.Item) -> str:
    """The case id of a test (``testcases.Case.id``), or ""."""
    name = getattr(item, "originalname", item.name).removeprefix("test_")
    return f"{mark(item, 'case')}.{name}" if mark(item, "case") else ""


def all_starts(item: pytest.Item) -> list[tuple[str, str]]:
    """Every start setting of an emulator case with the ``--starts`` that takes it, also those that the command line leaves
    out. A case of a boot lab has one."""
    given = item.get_closest_marker("parametrize")
    if given is None:
        return [("", "one")]
    return [
        (str(p.id), str(m.args[0]))
        for p in given.args[1]
        for m in p.marks
        if m.name == "starts"
    ]


def image_problem(build: str, sha256: str, when: str) -> str:
    """Why a result of the camera would not say which firmware it is of, or "". A release needs the images that the
    emulator run recorded. Any other run takes an image whose start-up checks passed, too.
    """
    if not build or not sha256:
        return "the camera cases need --build NAME and --sha256 HEX: the file that was flashed, as the camera log names it"
    known = testcases.images(ROOT, build)
    if not known and when != RELEASE:
        passed = camflash.checks_passed(RepoPaths(ROOT), sha256)
        if passed.split(" ")[0] in (build, build + NO_STABILIZER):
            return ""
        return (
            f"this computer has no pass of the start-up checks for {build} with --sha256 {sha256[:12]}: install the build "
            f"with epm2mod camera flash, or copy {camflash.PASSED}/{sha256} from the computer that checked it"
        )
    if not known:
        return (
            f"docs/release-tests/{build}.json does not have the images of {build} as it is now: run the emulator cases first "
            f"(--on emulator --when release --build {build} --record-cases)"
        )
    if sha256 not in known:
        return f"--sha256 {sha256[:12]} is no image of {build}: {', '.join(x[:12] for x in known)}"
    return ""


def in_turn(items: list[pytest.Item], build: str) -> list[pytest.Item]:
    """The camera cases that do not count for the build: those that never ran first, then the shortest, so a session that is
    stopped has proved the most. The cases that share something stay together."""
    if not build:
        raise pytest.UsageError("--due needs --build NAME: the build on the camera")
    known = [c for c in testcases.cases(ROOT) if CAMERA in c.on]
    try:
        rows = testcases.camera_rows(ROOT, build, known)
    except UnavailableError as error:
        raise pytest.UsageError(str(error)) from None
    due = {r.case.id: r.case for r in rows if r.state != testcases.GOOD}
    longest: dict[str, int] = {}
    for c in known:
        key = c.shares or c.id
        longest[key] = max(longest.get(key, 0), c.seconds)

    def turn(item: pytest.Item) -> tuple[bool, int]:
        c = due[case_id(item)]
        ran = bool(testcases.load(ROOT, c.id)["attempts"])
        return ran, longest[c.shares or c.id]

    found = [i for i in items if where(i) == (CAMERA,) and case_id(i) in due]
    return sorted(found, key=turn)


@pytest.fixture(scope="session")
def bench(
    pytestconfig: pytest.Config, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Bench]:
    """The build under test (--build, else the pinned build) in the emulator."""
    # not at the top: it imports support.py, which changes the folder that pytest-xdist starts its workers in
    from featurecases import Bench

    build = pytestconfig.getoption("build") or pinned()
    made = Bench(build, tmp_path_factory.mktemp("bench"))
    yield made
    made.close()


@pytest.fixture(scope="session")
def _envs(pytestconfig: pytest.Config) -> Iterator[dict[str, Env]]:
    """The open environments of this session, by name."""
    made: dict[str, Env] = {}
    yield made
    stash = pytestconfig.stash
    for name, e in made.items():
        started = time.monotonic()
        left = e.close()
        stash[LEFT] += left
        if name == CAMERA:
            stash.setdefault(TOOK, {})["end"] = time.monotonic() - started
            stash[STRAYS] += e.strays  # type: ignore[attr-defined]
            stash[TOLD] += e.told + webcam_movies(e.serial)  # type: ignore[attr-defined]
            why = f"its session's end failed: {'; '.join(left)}" if left else ""
            for case_id in stash[OPEN]:
                testcases.hold(ROOT, case_id, why)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """A session that left something on a camera failed, whatever its cases say."""
    left = session.config.stash[LEFT] + session.config.stash[STRAYS]
    if left and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture
def env(pytestconfig: pytest.Config, _envs: dict[str, Env]) -> Env:
    """The emulator's tools and files for the build under test (the firmware gate and the labs of whole flows)."""
    if EMULATOR not in _envs:
        _envs[EMULATOR] = EmulatorEnv(pytestconfig.getoption("build") or pinned())
    return _envs[EMULATOR]


@pytest.fixture
def camera_case(
    pytestconfig: pytest.Config,
    _envs: dict[str, Any],
    record_property: Callable[[str, object], None],
) -> Callable[..., None]:
    """Run one camera case on the camera and add its sealed attempt to its file (epm2mod.testcases)."""
    options = pytestconfig.getoption
    if why := pytestconfig.stash.get(STOPPED, ""):
        pytest.skip(f"not run: the session stopped: {why}")

    def run(case_id: str, check: Any, shutter: int, shares: str = "") -> None:
        from cameralab import CameraLab
        from featurecases import (
            HOME,
            Body,
            CameraCase,
            attempt,
            not_put_back,
            run_camera,
        )

        from epm2mod import codedeps
        from epm2mod.paths import RepoPaths

        if CASES not in pytestconfig.stash:
            pytestconfig.stash[CASES] = {c.id: c for c in testcases.cases(ROOT)}
        found = pytestconfig.stash[CASES][case_id]
        env = _envs.get(CAMERA)
        if env is None:
            # shortcut: the one test that needs a person installs --build, so the camera runs another one now; when a second
            # such test does not, @case needs an argument for it
            installs, build = found.when == PERSON, options("--build")
            started = time.monotonic()
            # Ctrl-C waits until the fixture that ends the session knows it
            with camshell.deferred_signals():
                env = _envs[CAMERA] = after_a_kill(
                    lambda: CameraEnv("" if installs else build)
                )
            pytestconfig.stash.setdefault(TOOK, {})["start"] = (
                time.monotonic() - started
            )
            env.installs = RepoPaths(ROOT).build(build) if installs else None
        elif (
            not env.alive()
        ):  # an earlier case lost the link, with what it had measured
            pytestconfig.stash[SHARED].clear()
            if left := env.recover():
                pytestconfig.stash[STOPPED] = "; ".join(left)
                pytest.skip(f"not run: {pytestconfig.stash[STOPPED]}")
        # reading the sources takes seconds: once for the session, and before the camera waits
        sources = pytestconfig.stash.setdefault(SOURCES, codedeps.Code(ROOT))
        started = time.monotonic()
        body = Body(env, pytestconfig.stash.setdefault(SHARED, {}))
        case = CameraCase(body, CameraLab(env.link), shutter)
        why_not = pytestconfig.stash.setdefault(REASONS, [])

        def reset(why: str, what: str) -> None:
            """A full reset, or the end of the session when it does not put the camera back."""
            if again := env.reset():
                pytestconfig.stash[STOPPED] = (
                    f"{why}, and the full reset did not put it back: {again}"
                )
            else:
                body.kept.pop(HOME, None)
                pytestconfig.stash[TOLD].append(
                    f"{why}; a full reset put it back{what}"
                )

        outcome = run_camera(check, case, shares)
        seconds = time.monotonic() - started
        for m in case.measures:
            record_property("measured", f"{m['field']}={m['measured']!r}")
        if outcome[0] == "not run":
            if outcome[1].startswith("battery"):
                pytestconfig.stash[STOPPED] = outcome[1]
            elif why_not.count(outcome[1]) == 1 and why_not[-1] == outcome[1]:
                # twice in a row: the camera may be stuck, so the next case gets it after a restart. Once for each reason
                reset(f"two cases did not run: {outcome[1]}", "")
            why_not.append(outcome[1])
            pytest.skip(f"not run: {outcome[1]}")
        why_not.append("")
        head = ["git", "-C", str(ROOT), "rev-parse", "HEAD"]
        ran = env.installs.name if env.installs else env.build
        about = {
            "build": ran,
            "image": options("--sha256"),
            # the end of the serial number tells the two test cameras apart
            "camera": env.serial[-3:],
            "commit": subprocess.run(
                head, capture_output=True, text=True
            ).stdout.strip(),
            "specs": testcases.specs(ROOT, ran),
            "code": testcases.depends(sources, found),
        }
        done = attempt(case_id, case, outcome, seconds, about)
        file = testcases.add(ROOT, done, "its session did not end")
        pytestconfig.stash.setdefault(OPEN, []).append(case_id)
        # the later cases must not run on a camera that is not as it was. After a lost link the next case gets the camera
        # back first (CameraEnv.recover)
        left = not_put_back(case.measures)
        if "at the end: " in outcome[1]:
            left.append(outcome[1])
        if left and env.alive():
            reset(f"{case_id} left the camera changed", f": {left}")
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
    feature = ""
    if found := item.get_closest_marker("case"):
        feature, props["scenario"] = found.args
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
        "on": where(item)[0],
        # the names of all the start settings that a release needs
        "starts": props.get("starts", []),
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
    """Keep each check's result, in the process that writes the report."""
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


def report_lines(results: list[dict[str, Any]], measured: bool = False) -> list[str]:
    """The report: under each feature a line for each of its cases, and then each other check. A case that ran from many
    start settings is one line, with the starts that failed or did not run. What else changed has its own line.
    ``measured``: each case that passed also has what it measured.
    """
    out: list[str] = []
    cases: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in results:
        name = r["id"].split("[")[0] if r["feature"] else r["id"]
        if r["feature"] and r["on"] == CAMERA:  # its own result, beside the emulator's
            name += " on the camera"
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
            if measured and not bad:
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
    if left := config.stash[LEFT]:
        terminalreporter.section("THE CAMERA IS NOT AS IT WAS")
        for line in left:
            terminalreporter.line(line)
    if strays := config.stash[STRAYS]:
        terminalreporter.section("FILES THAT STAY ON THE CARD")
        for line in strays:
            terminalreporter.line(line)
    for line in config.stash[TOLD]:
        terminalreporter.line(line)
    if EMULATOR in config.getoption("on"):
        build = config.getoption("build") or pinned()
        if absent := testcases.absent_cases(ROOT, build):
            of = collections.Counter(c.split(".")[0] for c in absent)
            terminalreporter.line(
                f"{build} lacks the specs of {len(absent)} cases, which do not run on it in the emulator: "
                + ", ".join(f"{name} ({n})" for name, n in sorted(of.items()))
            )
    if took := config.stash[TOOK]:
        terminalreporter.line(
            "the camera session's "
            + " and ".join(f"{what}: {s:.0f} s" for what, s in took.items())
            + f" (planned together: {testcases.SESSION} s)"
        )
    results = config.stash[RESULTS]
    if not results:
        return
    terminalreporter.section("checks")
    for line in report_lines(results, measured=config.option.verbose > 0):
        terminalreporter.line(line)
    runs: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        if r["feature"] and r["on"] == EMULATOR:
            runs.setdefault(f"{r['feature']}.{r['id'].split('[')[0]}", []).append(r)
    if config.getoption("write_baseline"):
        terminalreporter.line(write_baseline(runs, config.getoption("build")))
    if config.getoption("record_cases"):
        starts = {name: passed_starts(got) for name, got in runs.items()}
        minutes = (time.time() - terminalreporter._session_start.time) / 60
        build = config.getoption("build")
        root, images = HERE.parents[1], both_images(build)
        if os.environ.get("FANOUT_IMAGE") == "standard":
            path = testcases.record_standard(root, build, starts, images[0])
        else:
            path = testcases.record_emulator(
                root, build, starts, round(minutes, 1), images
            )
        whole = sum(all(x.values()) for x in starts.values())
        terminalreporter.line(f"recorded {whole} of {len(runs)} cases in {path}")
    if config.getoption("checks_json"):
        Path(config.getoption("checks_json")).write_text(
            json.dumps(results, indent=1, default=str)
        )


def passed_starts(got: list[dict[str, Any]]) -> dict[str, bool | None]:
    """{start: whether a case passed from it, or None when it did not run}, for each start that a release needs."""
    ran: dict[str, bool | None] = {n: None for n in got[0]["starts"]}
    for r in got:
        start = r["id"].partition("[")[2].rstrip("]")
        good = r["outcome"] == "passed" or r["reason"].startswith("xfail")
        if r["outcome"] == "skipped" and not good:
            continue
        ran[start] = good and ran.get(start) is not False
    return ran


def both_images(build: str) -> list[str]:
    """The sha256 of the build's images: the standard one, and the one for a broken image stabilizer."""
    from epm2mod.paths import RepoPaths
    from epm2mod.pipeline import build_image, load_specs
    from epm2mod.stock import read_stock

    paths = RepoPaths(ROOT)
    both = [paths.build(build)]
    if both[0].no_stabilizer is not None:
        both.append(both[0].with_no_stabilizer())
    stock = read_stock(paths, both[0].stock_firmware)
    return [build_image(b, load_specs(paths, b), stock)[1] for b in both]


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
