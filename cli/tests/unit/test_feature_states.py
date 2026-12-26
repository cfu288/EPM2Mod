"""The state charts of the features (tests/features/states): one row for each transition, with a permanent ID."""

from __future__ import annotations

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
STATES = TESTS / "features" / "states"
HEAD = ["ID", "From", "Event", "To", "Source"]


def rows(chart: Path) -> list[list[str]]:
    """The cells of each row of a chart's table."""
    lines = chart.read_text(encoding="utf-8").splitlines()
    cells = [
        [c.strip() for c in line.strip("|").split("|")]
        for line in lines
        if line.startswith("|")
    ]
    assert cells and cells[0] == HEAD, f"{chart.name}: the columns are not {HEAD}"
    return cells[2:]


def ids() -> list[str]:
    """The ID of each transition, from every chart."""
    return [row[0].strip("`") for f in STATES.glob("*.md") for row in rows(f)]


def covered() -> set[str]:
    """The IDs that the tests name in ``covers``."""
    return {
        ast.literal_eval(item)
        for f in TESTS.rglob("test_*.py")
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
        if isinstance(node, ast.keyword) and node.arg == "covers"
        if isinstance(node.value, (ast.List, ast.Tuple))
        for item in node.value.elts
    }


def test_each_chart_is_a_features_and_each_row_is_whole() -> None:
    for chart in STATES.glob("*.md"):
        assert (STATES.parent / f"test_{chart.stem}.py").is_file(), chart.name
        for row in rows(chart):
            assert len(row) == len(HEAD) and all(row), f"{chart.name}: {row}"
            assert row[0].startswith(f"`{chart.stem}/"), f"{chart.name}: {row[0]}"


def test_an_id_is_one_transition() -> None:
    found = ids()
    assert found, "no chart"
    assert len(found) == len(set(found)), sorted(i for i in found if found.count(i) > 1)


def test_a_test_covers_transitions_that_exist() -> None:
    assert not covered() - set(ids())
