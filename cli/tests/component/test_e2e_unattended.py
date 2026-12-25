"""A plain e2e run needs nobody at the camera (the owner's rule, 2026-12-25): no test that ``pytest tests/e2e`` selects
can ask a person something or wait for one. This reads the source: from each selected test it follows the names it
uses, through the test helpers and into epm2mod, and stops at anything that asks or waits. A test that must do so is
marked ``person``."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

import pytest
from component.test_e2e_time import PERSON, collected
from conftest import HERE

SRC = HERE.parent / "src" / "epm2mod"
#: The test helpers. A name in one of them may be any definition of that name in all of them (``env.taps``).
HELPERS = [HERE / "conftest.py", HERE / "envs.py", HERE / "checks.py", HERE / "support.py", *sorted((HERE / "e2e").glob("*.py"))]
#: Names that ask a person or wait for one: the terminal's question and its texts, input, the wait for the cable.
ASKS = {"ask_owner", "input", "getpass", "wait_usb", "tell", "SCREEN_QUESTION", "PRESSES"}
#: The same in a string: the terminal, a line for the owner, and the command that asks (``epm2mod camera flash``).
SAYS = re.compile(r"/dev/tty|\bOWNER\b|^flash$|\[y/N\]")

Node = tuple[Path, str]


@lru_cache(maxsize=None)
def definitions(path: Path) -> dict[str, list[ast.AST]]:
    """The functions, methods and module values that ``path`` defines, by name; a class is its ``__init__``."""
    out: dict[str, list[ast.AST]] = {}
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.setdefault(node.name, []).append(node)
        elif isinstance(node, ast.ClassDef):
            made = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in ("__init__", "__enter__", "__exit__")]
            out.setdefault(node.name, []).extend(made)
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        for t in targets:
            if isinstance(t, ast.Name):
                out.setdefault(t.id, []).append(node)
    return out


def uses(path: Path, node: ast.AST) -> Iterator[Node]:
    """The definitions that ``node`` uses: in its own file, in an epm2mod module it names, or in the test helpers."""
    docs = {id(n.body[0].value) for n in ast.walk(node) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and isinstance(n.body[0], ast.Expr)}
    for n in ast.walk(node):
        if id(n) in docs:
            continue
        if isinstance(n, ast.Attribute):
            owner = n.value.id if isinstance(n.value, ast.Name) else ""
            module = SRC / f"{owner}.py"
            if owner and module.is_file():
                yield module, n.attr
            elif path in HELPERS:
                yield from ((helper, n.attr) for helper in HELPERS)
            else:
                yield path, n.attr
        elif isinstance(n, ast.Name):
            yield path, n.id
            if path in HELPERS:
                yield from ((helper, n.id) for helper in HELPERS)
        elif isinstance(n, ast.arg) and path in HELPERS:  # a fixture
            yield HERE / "conftest.py", n.arg


def asks(test: str) -> str:
    """How the e2e test function ``test`` can reach a person, or ''."""
    start = next((p, test) for p in HELPERS if test in definitions(p))
    came: dict[Node, Node | None] = {start: None}
    queue = [start]
    while queue:
        at = queue.pop()
        for node in definitions(at[0]).get(at[1], []):
            texts = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            doc = ast.get_docstring(node, clean=False) if isinstance(node, ast.FunctionDef) else None
            said = [t for t in texts if t != doc and SAYS.search(t)]
            names = {name for _, name in uses(*[at[0], node])} & ASKS
            if said or names:
                way: list[str] = []
                step: Node | None = at
                while step:
                    way.append(f"{step[0].name}:{step[1]}")
                    step = came[step]
                return " <- ".join(way) + f" uses {sorted(names) or said}"
            for to in uses(at[0], node):
                if to not in came and to[1] in definitions(to[0]):
                    came[to] = at
                    queue.append(to)
    return ""


def functions(ids: set[str]) -> list[str]:
    """The test functions of pytest node ids."""
    return sorted({i.split("::")[1].split("[")[0] for i in ids})


def test_a_plain_e2e_run_needs_nobody() -> None:
    """Release runs 056 and 064 waited for a person: 30 min for a cable pull, and 10.8 h for one answer."""
    found = {t: way for t in functions(collected("tests/e2e")) if (way := asks(t))}
    assert not found, "mark these tests person, or let a program decide: " + "; ".join(f"{t}: {w}" for t, w in found.items())


@pytest.mark.parametrize("test", functions(PERSON))
def test_the_tests_marked_person_are_found(test: str) -> None:
    """The search finds the two tests that do ask, so an empty answer above means something."""
    assert asks(test)
