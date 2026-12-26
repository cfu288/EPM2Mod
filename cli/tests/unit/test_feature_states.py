"""The state charts of the features (tests/features/states): one row for each transition, with a permanent ID."""

from __future__ import annotations

import ast
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
STATES = TESTS / "features" / "states"
HEAD = ["ID", "From", "Event", "To", "Source"]


def rows(chart: Path) -> list[list[str]]:
    """The cells of each row of a chart's table."""
    lines = [s.strip() for s in chart.read_text(encoding="utf-8").splitlines()]
    cells = [
        [c.strip() for c in s.strip("|").split("|")] for s in lines if s.startswith("|")
    ]
    assert cells[:2] == [HEAD, ["---"] * len(HEAD)], (
        f"{chart.name}: the table does not start with {HEAD} and a separator"
    )
    assert cells[2:], f"{chart.name}: no transition"
    return cells[2:]


def ids() -> list[str]:
    """The ID of each transition, from every chart."""
    return [row[0].strip("`") for f in STATES.glob("*.md") for row in rows(f)]


def covers(source: str, name: str) -> set[str]:
    """The IDs in the ``covers`` of the tests in a file, each a literal list of strings."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.keyword) and node.arg == "covers":
            items = node.value.elts if isinstance(node.value, ast.List) else [None]
            for item in items:
                assert isinstance(item, ast.Constant) and isinstance(item.value, str), (
                    f"{name}:{node.value.lineno}: write covers as a list of strings"
                )
                found.add(item.value)
    return found


def test_each_feature_has_a_chart() -> None:
    features = {f.stem.removeprefix("test_") for f in STATES.parent.glob("test_*.py")}
    assert {f.stem for f in STATES.glob("*.md")} == features


def test_each_row_is_whole() -> None:
    for chart in STATES.glob("*.md"):
        for row in rows(chart):
            assert len(row) == len(HEAD) and all(row), f"{chart.name}: {row}"
            form = rf"`{chart.stem}/[a-z0-9]+(-[a-z0-9]+)*`"
            assert re.fullmatch(form, row[0]), f"{chart.name}: the ID {row[0]}"


def test_each_link_is_defined() -> None:
    for chart in STATES.glob("*.md"):
        text = re.sub(r"```.*?```", "", chart.read_text(encoding="utf-8"), flags=re.S)
        defined = {m.lower() for m in re.findall(r"^\[(.+?)\]: ", text, re.M)}
        body = re.sub(r"^\[.+?\]: .*$", "", text, flags=re.M)
        used = re.findall(r"\[([^\]]+)\](?!\()(?:\[([^\]]+)\])?", body)
        missing = {(ref or label).lower() for label, ref in used} - defined
        assert not missing, f"{chart.name}: no link for {missing}"


def test_an_id_is_one_transition() -> None:
    found = ids()
    assert len(found) == len(set(found)), sorted(i for i in found if found.count(i) > 1)


def test_a_test_covers_transitions_that_exist() -> None:
    known = set(ids())
    for f in TESTS.rglob("test_*.py"):
        missing = covers(f.read_text(encoding="utf-8"), f.name) - known
        assert not missing, f"{f.name}: no transition {missing}"
