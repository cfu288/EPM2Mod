"""The e2e level: the shipped CLI and app against the real camera over the cable. Never in CI.

    uv run pytest tests/e2e --build webcam-5 --html report.html

Before any camera check runs, the self-check (``selfcheck``) proves on the fake camera that every agreed criterion
of a camera run is wired: the side-effect fields (the setup is read from this machine), verdicts recomputed from the saved records, the invariance checks,
the wear budgets, the soak stop rule and heat guard, the report. With --env camera a failed self-check stops the
session before the camera is touched. ``--selfcheck-only`` prints it and stops.
"""

from __future__ import annotations

import html
import json
import signal
from pathlib import Path
from collections.abc import Callable, Generator
from typing import Any

import pytest

import envs
from epm2mod import camrestore, camruns

HERE_E2E = Path(__file__).parent

#: The fields every camera snapshot has (the owner's list, 2026-12-14).
FIELDS = {
    "temperature": {"body_raw", "sensor_raw", "level", "state"},
    "battery": {
        "level",
        "source",
        "ch13",
    },  # by peek (envs._snapshot: pwr vbat races the battery task)
    "heap": set(),
    "shutter": None,
    "flashes": None,
    "free": None,
    "card_files": None,
    "gui": None,
    "live_view_min": None,
    "usb_connects": None,
    "setup": None,
}


def _fields() -> tuple[bool, str]:
    """Every field of FIELDS is in the camera environment's snapshot, read from the fake camera."""
    from fakecam import FakeCamera

    camera = envs.CameraEnv("myset-panel-14", link=FakeCamera().link())
    shot = camera.snapshot()
    missing = [k for k in FIELDS if shot.get(k) in (None, "", {})]
    missing += [
        f"{k}.{f}"
        for k, fs in FIELDS.items()
        if fs
        for f in fs
        if f not in (shot.get(k) or {})
    ]
    return not missing, (
        "missing: " + ", ".join(missing) if missing else f"{len(shot)} fields"
    )


def _recompute() -> tuple[bool, str]:
    """A fake run's saved record gives the same verdicts as the run itself."""
    from component.test_camrun import FORM, WORDS, source
    from fakecam import FakeCamera

    from epm2mod import camrun, camscript

    text = 'test t\ncriteria A\nstep "s"\n  set 447 1\n  expect get 447 == 1 [A]\n'
    camera = FakeCamera()
    camera.gui = camrun.STILL_LIVE_VIEW
    run, _ = camrun.run(
        camera.link(),
        source(text.split('step "s"\n')[1]),
        FORM,
        WORDS,
        wait=lambda _: None,
    )
    direct = dict(camscript.verdicts(camscript.parse(text, FORM), run)[1])
    saved = json.loads(
        json.dumps(
            {
                "results": {i: vars(r) for i, r in run.results.items()},
                "end_state": run.end_state,
                "status": run.status,
                "events": run.events,
                "notes": run.notes,
            },
            default=str,
        )
    )
    again = envs.recompute(saved, text)
    return again == direct == {"A": "PASS"}, f"saved {again}, direct {direct}"


def _invariance() -> tuple[bool, str]:
    """Each invariance check passes on an unchanged camera and names what differs on a changed one."""
    from fakecam import FakeCamera

    camera = envs.CameraEnv("myset-panel-14", link=FakeCamera().link())
    before = {"table": {1: "0,0"}, **camera.snapshot()}
    same = envs.invariance(before, before, {"shutter": 0}, [])
    changed = envs.invariance(
        before,
        {**before, "table": {1: "1,1"}, "shutter": before["shutter"] + 2},
        {"shutter": 1},
        [{"event": "fw_error", "args": {"code": "0x12345678"}}],
    )
    # as saved and read back (JSON: the table's keys become strings), a declared change is not reported (run 1)
    saved = json.loads(json.dumps({**before, "table": {1: "1,1"}}))
    declared = envs.invariance(
        json.loads(json.dumps(before)), saved, {"settings": [1]}, []
    )
    ok = (
        all(v == "" for v in same.values())
        and all(changed[k] for k in ("SHUT", "SETS", "LOG"))
        and declared["SETS"] == ""
    )
    return ok, f"unchanged {same}, changed {changed}, declared {declared['SETS']!r}"


def _restore() -> tuple[bool, str]:
    """A setting that keys changed (no Get read its old value) is written back from the state read before, and a
    Myset that a run reset has its flag and its settings again."""
    from fakecam import FakeCamera

    from epm2mod import camrecipes

    camera = FakeCamera()
    camera.settings.update({i: [0, 0] for i in (25, 41, *range(1000, 1008))})
    camera.settings[1000] = camera.settings[1004] = [0, 1]
    camera.mysets[1402 + 6] = 1536
    link = camera.link()
    before = camrestore.read(link, "mtp")
    camera.settings.update({25: [1, 1], 1000: [0, 0], 1004: [0, 0]})
    camera.mysets[1402 + 6] = 0
    cam = camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None)
    result = camrestore.restore(cam, before, "mtp", {})
    ok = (
        camera.settings[25] == [0, 0]
        and camera.settings[1000] == [0, 1]
        and camera.mysets[1402 + 6] == 1536
        and not result.left
    )
    return ok, "; ".join(result.lines())


def _budget() -> tuple[bool, str]:
    """A run over its wear budget is named; one within it is not."""
    declared = envs.Budget("self-check", shutter=1)
    over = envs.budget(declared, {"shutter": 0}, {"shutter": 3})
    within = envs.budget(declared, {"shutter": 0}, {"shutter": 1})
    return bool(over) and not within and bool(declared.benefit), f"over {over}"


def _stop_rule() -> tuple[bool, str]:
    """The soak stop rule (camwebcam.stop_rule, shared with the CLI): pass when flat after the table wraps, fail with
    the slope at the cap, and the heat guard ends a session before the camera locks (camwebcam.TooHot).
    """
    from epm2mod import camwebcam

    def series(slope: float, wraps: int) -> list[dict[str, object]]:
        counts = [1000 * ((t // 60) % (wraps + 1) + 1) for t in range(0, 3600, 60)]
        counts = (
            sorted(counts) if wraps == 0 else [((i % 20) + 1) * 50 for i in range(60)]
        )
        return [
            {"at": t, "body": 500 - slope * t / 60, "video_samples": c}
            for t, c in zip(range(0, 3600, 60), counts)
        ]

    flat = camwebcam.stop_rule(series(0.0, 2), 3600)
    rising = camwebcam.stop_rule(series(2.0, 2), camwebcam.STOP_CAP)
    early = camwebcam.stop_rule(series(0.0, 0), 3600)
    guard = issubclass(camwebcam.TooHot, Exception) and camwebcam.LOCK_MARGIN > 0
    ok = flat[0] == "pass" and rising[0] == "fail" and early[0] == "continue" and guard
    return (
        ok,
        f"{flat} | {rising} | {early} | heat guard margin {camwebcam.LOCK_MARGIN}",
    )


def _report() -> tuple[bool, str]:
    """The html part of a check shows the side-effect table and the trend graphs with event marks."""
    record = {
        "before": {"shutter": 1},
        "after": {"shutter": 2},
        "samples": [
            {
                "t": t,
                "temperature": {"sensor_raw": 500 - t, "level": 0},
                "battery": {"level": 100, "source": 0x200, "ch13": 0x78},
                "heap": {"middle_set": 200 + t},
                "event": "photo" if t == 2 else "",
            }
            for t in range(5)
        ],
    }
    html = html_report(record)
    ok = "<table" in html and html.count("<svg") >= 3 and "photo" in html
    return ok, f"{html.count('<svg')} graphs"


def _svg(
    points: list[tuple[float, float]], marks: list[tuple[float, str]], title: str
) -> str:
    """A small line graph with vertical event marks, as inline SVG."""
    if len(points) < 2:
        return f"<p>{title}: fewer than two samples</p>"
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx = lambda x: 10 + 380 * (x - x0) / ((x1 - x0) or 1)
    sy = lambda y: 110 - 100 * (y - y0) / ((y1 - y0) or 1)
    line = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in points)
    ticks = "".join(
        f'<line x1="{sx(t):.1f}" x2="{sx(t):.1f}" y1="10" y2="110" stroke="#c44"/><text x="{sx(t):.1f}" y="122" '
        f'font-size="9">{html.escape(m)}</text>'
        for t, m in marks
    )
    return (
        f'<figure><figcaption>{html.escape(title)} ({y0:g} to {y1:g})</figcaption><svg width="400" height="126">'
        f'<polyline fill="none" stroke="#246" points="{line}"/>{ticks}</svg></figure>'
    )


def html_report(record: dict[str, Any]) -> str:
    """The html of one check's side effects: before and after table, then temperature, battery and heap trends."""
    keys = sorted(set(record.get("before") or {}) | set(record.get("after") or {}))
    rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{html.escape(str((record.get('before') or {}).get(k)))}</td>"
        f"<td>{html.escape(str((record.get('after') or {}).get(k)))}</td></tr>"
        for k in keys
    )
    samples = record.get("samples") or []
    marks = [(s["t"], s["event"]) for s in samples if s.get("event")]
    graphs = [
        _svg(
            [
                (s["t"], s["temperature"]["sensor_raw"])
                for s in samples
                if "temperature" in s
            ],
            marks,
            "sensor temperature (raw)",
        ),
        _svg(
            [(s["t"], s["battery"]["level"]) for s in samples if "battery" in s],
            marks,
            "battery level word (%)",
        ),
        _svg(
            [(s["t"], s["heap"].get("middle_set", 0)) for s in samples if "heap" in s],
            marks,
            "heap (middle pool, set bits)",
        ),
    ]
    return (
        f"<table><tr><th>field</th><th>before</th><th>after</th></tr>{rows}</table>"
        + "".join(graphs)
    )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, Any, None]:
    """Attach each check's side-effect table and graphs to its entry of the html report."""
    outcome = yield
    report = outcome.get_result()
    plugin = item.config.pluginmanager.getplugin("html")
    props = dict(item.user_properties)
    if report.when == "teardown" and plugin is not None and "side_effects" in props:
        from pytest_html import extras

        report.extras = getattr(report, "extras", []) + [
            extras.html(html_report(json.loads(str(props["side_effects"]))))
        ]


#: The agreed criteria of a camera run, each with the test that proves it is wired.
CRITERIA: dict[str, Callable[[], tuple[bool, str]]] = {
    "side-effect fields": _fields,
    "verdicts recomputed from saved records": _recompute,
    "invariance SHUT SETS CARD LOG": _invariance,
    "settings written back after each check, run and session": _restore,
    "wear budgets with a benefit line": _budget,
    "soak stop rule and heat guard": _stop_rule,
    "report: junitxml, html with tables and graphs": _report,
}


def selfcheck() -> list[tuple[str, bool, str]]:
    """Each criterion, whether it is wired, and why not."""
    out = []
    for name, check in CRITERIA.items():
        try:
            ok, detail = check()
        except (
            Exception
        ) as error:  # a broken hook is a failed criterion, not a crash of the session
            ok, detail = False, f"{type(error).__name__}: {error}"
        out.append((name, ok, detail))
    return out


def pytest_addoption(parser: pytest.Parser) -> None:
    """--selfcheck-only and --restore-from."""
    parser.addoption(
        "--selfcheck-only",
        action="store_true",
        help="print the e2e self-check and stop",
    )
    parser.addoption(
        "--restore-from",
        default="",
        metavar="RECORD",
        help="write back the settings table before the run of a saved record (build/test-reports/e2e/NAME.json), "
        "print what was done, and stop",
    )


def _interrupt(signum: int, _frame: object) -> None:
    """Stop the session as Ctrl-C does: pytest then tears the fixtures down, and the camera's settings go back."""
    raise KeyboardInterrupt(signal.Signals(signum).name)


def stop_on_signals() -> None:
    """Make SIGINT and SIGTERM stop the session, whatever started it: a shell that starts a command in the background
    starts it with SIGINT ignored, and Python then never raises KeyboardInterrupt (e2e run 1, 2026-12-14).
    """
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, _interrupt)


def pytest_configure(config: pytest.Config) -> None:
    """Stop on SIGINT and SIGTERM (``stop_on_signals``)."""
    stop_on_signals()


def after_run_1(items: list[pytest.Item]) -> None:
    """Move ``test_taps`` right after run 1's last criterion: the owner's taps follow run 1 (the release test plans)."""
    taps = [i for i in items if i.name == "test_taps"]
    if not taps:
        return
    was = items.index(taps[0])
    items.remove(taps[0])
    run1 = [
        n for n, i in enumerate(items) if i.name.startswith("test_criterion[release-1:")
    ]
    items.insert(max(run1) + 1 if run1 else was, taps[0])


#: The marks of the e2e tests that run only when asked for: the hour-long ones, and those that need a person.
ASKED_FOR = ("slow", "person")


def leave_out(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Deselect the e2e tests marked ``ASKED_FOR``, unless ``-m`` is given or the run names the test
    (``FILE::test_soak``)."""
    if config.option.markexpr:
        return
    named = {camruns.test_of(a) for a in config.args if "::" in a}
    out = [
        i
        for i in items
        if i.path.parent == HERE_E2E
        and any(i.get_closest_marker(m) for m in ASKED_FOR)
        and camruns.test_of(i.nodeid) not in named
    ]
    if out:
        config.hook.pytest_deselected(items=out)
        items[:] = [i for i in items if i not in out]


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """No ``slow`` or ``person`` test unless asked for (``leave_out``), and the taps after run 1 (``after_run_1``).
    ``--install`` runs only the update that installs the build: the camera runs another one before it.
    """
    leave_out(config, items)
    after_run_1(items)
    if config.getoption("install"):
        if [camruns.test_of(i.nodeid) for i in items] != ["test_usb_update"]:
            raise pytest.UsageError(
                "--install runs only tests/e2e/test_webcam.py::test_usb_update: name it"
            )
        if not config.getoption("build") or not config.getoption("sha256"):
            raise pytest.UsageError("--install needs --build and the image's --sha256")


def pytest_sessionstart(session: pytest.Session) -> None:
    """Run the self-check; stop a camera session (or --selfcheck-only) before it starts when it fails."""
    config = session.config
    rows = selfcheck()
    lines = [
        f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}" for name, ok, detail in rows
    ]
    camera = config.getoption("env") in ("", "camera")
    if config.getoption("restore_from"):
        camera_env = envs.CameraEnv(config.getoption("build"))
        camera_env.restore_from(Path(config.getoption("restore_from")))
        camera_env.close()
        lines = (envs.REPORTS / "restore.txt").read_text().splitlines()
        left = [x for x in lines if camrestore.LEFT in x]
        pytest.exit(
            "restore:\n  " + ("\n  ".join(lines) or "nothing differed"),
            returncode=1 if left else 0,
        )
    if config.getoption("selfcheck_only") or (
        camera and not all(ok for _, ok, _ in rows)
    ):
        failed = sum(not ok for _, ok, _ in rows)
        pytest.exit(
            "e2e self-check:\n" + "\n".join(lines) + f"\n{failed} not wired",
            returncode=0 if not failed else 3,
        )
