"""The images under test, for the regression cases in the emulator (featurecases.py)."""

from __future__ import annotations

from collections.abc import Iterator

from typing import TYPE_CHECKING, Any

import pytest

from envs import ROOT, pinned

if TYPE_CHECKING:
    from featurecases import Bench


def pytest_addoption(parser: pytest.Parser) -> None:
    """--starts, --write-baseline and --due."""
    parser.addoption(
        "--starts",
        default="few",
        choices=["one", "few", "release", "all"],
        help="the start settings of the emulator cases: one camera's (CI); a few; for a release, a few and all of the "
        "features that changed since the last one; all, before a build is flashed",
    )
    parser.addoption(
        "--write-baseline",
        action="store_true",
        help="keep what the emulator cases measured on --build, the last release's build, as docs/release-tests/baseline.json",
    )
    parser.addoption(
        "--due",
        action="store_true",
        help="of the camera cases, run only those that do not count for --build now, the shortest first",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """With ``--due``, the camera cases that still count are left out, and the shortest
    comes first, so a session that is stopped has proved the most cases. The emulator cases run from the start settings that
    ``--starts`` names, without those of a feature that the build does not have."""
    from epm2mod import regression

    starts = config.getoption("--starts")
    whole: set[str] = set()
    build = config.getoption("--build")
    absent = regression.absent_features(ROOT, build or pinned())
    if starts == "release":
        from featurecases import baseline

        if not build:
            raise pytest.UsageError("--starts release needs --build NAME")
        whole = regression.changed_features(ROOT, build, baseline()["build"])
    kinds = {"one": {"one"}, "all": {"one", "few", "all"}}.get(starts, {"one", "few"})
    skipped = []
    if config.getoption("--write-baseline"):  # only what compares with it
        skipped = [i for i in items if "profile" not in i.fixturenames]  # type: ignore[attr-defined]
        starts = "all"
        kinds = {"one", "few", "all"}
    for item in items:
        mark = item.get_closest_marker("starts")
        feature = getattr(getattr(item, "obj", None), "feature", "")
        left_out = mark and mark.args[0] not in kinds and feature not in whole
        if left_out or (mark and feature in absent):
            skipped.append(item)
    if skipped:
        config.hook.pytest_deselected(items=skipped)
        items[:] = [i for i in items if i not in set(skipped)]
    counts: dict[str, int] = {}
    for item in items:
        counts[_case(item)] = counts.get(_case(item), 0) + 1
    for item in items:
        item.user_properties.append(("starts", counts[_case(item)]))

    if "e2e" in config.option.markexpr and config.getoption("due"):
        if not config.getoption("--build"):
            raise pytest.UsageError("--due needs --build NAME: the build on the camera")
        rows = regression.rows(ROOT, config.getoption("--build"))
        due = {r.case.id for r in rows if r.state != regression.GOOD}
        out = {i for i in items if i.get_closest_marker("e2e") and _case(i) not in due}
        config.hook.pytest_deselected(items=list(out))
        items[:] = [i for i in items if i not in out]
        longest: dict[str, int] = {}  # the cases that share something stay together
        for i in items:
            made: Any = getattr(i, "obj", None)
            key = getattr(made, "shares", "") or i.nodeid
            longest[key] = max(longest.get(key, 0), getattr(made, "seconds", 0))

        def turn(item: pytest.Item) -> tuple[bool, int]:
            """The cases that never ran first, then the shortest."""
            made: Any = getattr(item, "obj", None)
            ran = bool(regression.load(ROOT, _case(item))["attempts"])
            return ran, longest[getattr(made, "shares", "") or item.nodeid]

        items.sort(key=turn)


def _case(item: pytest.Item) -> str:
    """The case id of a test of this folder, or ""."""
    made: Any = getattr(item, "obj", None)
    feature = getattr(made, "feature", "")
    return f"{feature}.{made.__name__.removeprefix('test_')}" if feature else ""


@pytest.fixture(scope="session")
def bench(
    pytestconfig: pytest.Config, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Bench]:
    """The build under test (--build, else the pinned build)."""
    # not at the top: it imports support.py, which changes the folder that pytest-xdist starts its workers in
    from featurecases import open_bench

    made = open_bench(pytestconfig, tmp_path_factory)
    yield made
    made.close()
