"""The user commands reach the camera's movie, photo and power commands only through the recipes (layers 2 and 3)."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "epm2mod"

#: The modules behind the user commands (`camera live`, tether, snapshot and the CLI itself).
USER_MODULES = ("cli.py", "camlive.py", "camh264.py", "camtether.py")

#: The layer-1 primitives that start or end a recording, take a photo, or switch the camera off.
ACTIONS = {"mov_exec", "mov_through", "ui_key", "app_key", "app_evstat", "sdk_api"}

#: The raw command lines of those primitives.
LINES = ("mov exec", "ui key", "app key", "app evstat", "sdk api")


def direct_uses(source: str) -> list[str]:
    """Return each use of a layer-1 action primitive or of its raw line in ``source``."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in ACTIONS:
            found.append(f"line {node.lineno}: .{node.attr}")
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("camprim"):
            found += [f"line {node.lineno}: import {a.name}" for a in node.names if a.name in ACTIONS]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if any(node.value.startswith(line) for line in LINES):
                found.append(f"line {node.lineno}: {node.value!r}")
    return found


class LayerTests(unittest.TestCase):
    """A user command module never calls a movie, photo or power primitive itself."""

    def test_the_check_finds_a_direct_call(self) -> None:
        self.assertEqual(len(direct_uses("camprim.mov_exec(link, 1)\nlink.run('ui key skey 257 0')\n")), 2)

    def test_user_modules_go_through_the_recipes(self) -> None:
        for name in USER_MODULES:
            with self.subTest(name):
                self.assertEqual(direct_uses((PACKAGE / name).read_text("utf-8")), [])


if __name__ == "__main__":
    unittest.main()
