"""The camera cases need nobody at the camera (the owner's rule, 2026-12-25): no case that ``-m e2e`` selects
can ask a person something or wait for one. This reads the source: from each selected test it follows the names it
uses, through the test helpers and into epm2mod, and stops at anything that asks or waits. A test that must do so is no
case: it goes to tests/on_request."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from conftest import HERE

from epm2mod import regression

SRC = HERE.parent / "src" / "epm2mod"
#: The test helpers. A name in one of them may be any definition of that name in all of them (``env.taps``).
CASES = [f for d in ("regression", "on_request") for f in sorted((HERE / d).glob("*.py"))]
HELPERS = [HERE / f"{n}.py" for n in ("conftest", "envs", "support", "webcamlab", "featurecases", "cameralab")] + CASES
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


def asks(case: regression.Case) -> str:
    """How a camera case can reach a person, or ''."""
    start = (case.file, f"test_{case.name}")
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


CAMERA = [c for c in regression.cases(HERE.parents[1]) if c.level == "camera"]


def test_the_camera_cases_need_nobody() -> None:
    """Release runs 056 and 064 waited for a person: 30 min for a cable pull, and 10.8 h for one answer."""
    found = {c.id: way for c in CAMERA if (way := asks(c))}
    assert not found, "let a program decide, or move these to tests/on_request: " + "; ".join(f"{t}: {w}" for t, w in found.items())


def test_a_test_that_needs_a_person_is_found() -> None:
    """The search finds the test that does ask, so an empty answer above means something."""
    apart = regression.cases(HERE.parents[1], regression.ON_REQUEST)
    assert {c.id for c in apart if asks(c)} == {"USB update.install", "Mysets by Lens.two_lenses"}
