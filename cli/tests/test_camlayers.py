"""The user commands reach the camera's movie, photo and power commands only through the recipes (layers 2 and 3)."""

from __future__ import annotations

import ast
import inspect
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "epm2mod"

#: The modules behind the user commands (`camera live`, tether, snapshot and the CLI itself).
USER_MODULES = ("cli.py", "camlive.py", "camh264.py", "camtether.py")

#: The layer-1 primitives that start or end a recording, take a photo, or switch the camera off.
ACTIONS = {"mov_exec", "mov_through", "ui_key", "app_key", "app_evstat", "sdk_api", "delete_object"}

#: The link operations that touch the card, which a user command module may not name (``camrecipes.sync_objects``).
CARD_OPS = {"OBJSYNC", "DELETE_OBJECT", "WRITE_OPS"}

#: The raw command lines of those primitives.
LINES = ("mov exec", "ui key", "app key", "app evstat", "sdk api")


def direct_uses(source: str) -> list[str]:
    """Return each use of a layer-1 action primitive or of its raw line in ``source``."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in ACTIONS:
            found.append(f"line {node.lineno}: .{node.attr}")
        elif isinstance(node, ast.Attribute) and node.attr in CARD_OPS:
            found.append(f"line {node.lineno}: .{node.attr}")
        elif isinstance(node, ast.Name) and node.id in CARD_OPS:
            found.append(f"line {node.lineno}: {node.id}")
        elif isinstance(node, ast.alias) and node.name in CARD_OPS:
            found.append(f"import {node.name}")
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("camprim"):
            found += [f"line {node.lineno}: import {a.name}" for a in node.names if a.name in ACTIONS]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if any(node.value.startswith(line) for line in LINES):
                found.append(f"line {node.lineno}: {node.value!r}")
    return found


#: What the link's operations raise: a refusal by the allow-list, or a link that fails.
LINK_RAISES = {"PermissionError", "UnavailableError"}


def raised(path: Path, below: dict[str, set[str]]) -> dict[str, set[str]]:
    """Return the errors that each function of the module ``path`` can raise: its own ``raise`` statements, the
    link's operations (``LINK_RAISES``), and what the functions it calls raise (``below`` for ``camprim.NAME``)."""
    functions = {
        node.name: node
        for node in ast.parse(path.read_text("utf-8")).body
        if isinstance(node, ast.FunctionDef)
    }
    own: dict[str, set[str]] = {}
    calls: dict[str, set[str]] = {}
    for name, function in functions.items():
        errors, called = set(), set()
        caught: dict[int, set[str]] = {}  # id of a call node -> the errors a try around it handles
        for statement in function.body:
            for node in ast.walk(statement):
                if isinstance(node, ast.Try):
                    handled = {
                        h.type.id
                        for h in node.handlers
                        if isinstance(h.type, ast.Name)
                        and not any(isinstance(n, ast.Raise) for b in h.body for n in ast.walk(b))
                    }
                    for inner in (n for b in node.body for n in ast.walk(b)):
                        caught.setdefault(id(inner), set()).update(handled)
        for node in (n for statement in function.body for n in ast.walk(statement)):
            if isinstance(node, ast.Call) and id(node) in caught:
                if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                    if node.func.value.id == "camprim":
                        errors |= below.get(node.func.attr, set()) - caught[id(node)]
                        continue
            if isinstance(node, ast.Raise) and node.exc is not None:
                error = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
                if isinstance(error, (ast.Name, ast.Attribute)):
                    errors.add(error.id if isinstance(error, ast.Name) else error.attr)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                called.add(node.func.id)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                if isinstance(owner, ast.Name) and owner.id == "camprim":
                    errors |= below.get(node.func.attr, set())
                elif isinstance(owner, ast.Name) and owner.id == "camlink":
                    errors |= LINK_RAISES  # the card's object operations (``camlink.put_file``)
                elif node.func.attr in ("shell", "peek", "live", "read", "write") and not (
                    isinstance(owner, ast.Name) and owner.id == "re"
                ):
                    errors |= LINK_RAISES
        own[name], calls[name] = errors, called

    def total(name: str, seen: frozenset[str]) -> set[str]:
        """The errors of ``name`` and of the module functions it calls."""
        out = set(own[name])
        for other in calls[name] & set(functions) - seen:
            out |= total(other, seen | {name})
        return out

    return {name: total(name, frozenset()) for name in functions}


class LayerTests(unittest.TestCase):
    """A user command module never calls a movie, photo or power primitive itself."""

    def test_the_check_finds_a_direct_call(self) -> None:
        self.assertEqual(len(direct_uses("camprim.mov_exec(link, 1)\nlink.run('ui key skey 257 0')\n")), 2)
        self.assertEqual(len(direct_uses("from .camlink import OBJSYNC\nlink.read(camlink.OBJSYNC, [])\n")), 2)

    def test_user_modules_go_through_the_recipes(self) -> None:
        for name in USER_MODULES:
            with self.subTest(name):
                self.assertEqual(direct_uses((PACKAGE / name).read_text("utf-8")), [])


    def test_each_layer_function_names_the_errors_it_can_raise(self) -> None:
        from epm2mod import camprim, camrecipes, readme

        below = raised(PACKAGE / "camprim.py", {})
        for module, errors in ((camprim, below), (camrecipes, raised(PACKAGE / "camrecipes.py", below))):
            for name, function in vars(module).items():
                if name.startswith("_") or not inspect.isfunction(function) or function.__module__ != module.__name__:
                    continue
                with self.subTest(f"{module.__name__}.{name}"):
                    doc = inspect.getdoc(function) or ""
                    self.assertEqual({e for e, _ in readme._raises(doc)}, errors[name])


    def test_each_layer_function_has_every_docstring_section(self) -> None:
        from epm2mod import camprim, camrecipes, readme

        for module in (camprim, camrecipes):
            for name, function in vars(module).items():
                if name.startswith("_") or not inspect.isfunction(function) or function.__module__ != module.__name__:
                    continue
                with self.subTest(f"{module.__name__}.{name}"):
                    prose, sections = readme._sections(inspect.getdoc(function) or "")
                    self.assertTrue(prose, "no description")
                    parameters = list(inspect.signature(function).parameters)
                    args = [entry for entry, _ in readme._entries(sections.get("Args", ""))]
                    self.assertEqual(args, parameters, "Args must name each parameter, in order")
                    returns = inspect.signature(function).return_annotation not in ("None", None)
                    self.assertEqual("Returns" in sections, returns, "Returns, exactly when it returns a value")
                    for section in ("Raises", "Example", "Camera"):
                        self.assertTrue(sections.get(section, "").strip(), f"no {section}")
                    self.assertEqual(
                        [s for s in readme.SECTIONS if s in sections], list(sections), "the sections' order"
                    )

if __name__ == "__main__":
    unittest.main()
