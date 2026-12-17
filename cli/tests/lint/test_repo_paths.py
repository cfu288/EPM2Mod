"""No two files of the repository differ only in letter case: a Mac's disk does not tell them apart.

On the case-insensitive disk of a Mac, ``import './Webcam'`` found webcam.ts instead of Webcam.tsx and the app page did
not build (Mac run 020, 2026-12-15). Two paths collide when they are equal ignoring case, or when two script modules in
one folder have names that differ only in case (an import names a module without its extension).
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import PurePosixPath

from support import ROOT

#: The extensions an import may leave out (vite and TypeScript resolve them in turn).
MODULES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"}


def collisions(paths: list[str]) -> list[tuple[str, str]]:
    """The pairs of ``paths`` that a case-insensitive disk or an import cannot tell apart; folders count too."""
    seen: dict[str, str] = {}
    found: list[tuple[str, str]] = []
    keys: list[tuple[str, str]] = []
    for path in paths:
        parts = PurePosixPath(path).parts
        keys += [("/".join(parts[: i + 1]), "/".join(parts[: i + 1])) for i in range(len(parts) - 1)]
        keys.append((path, path))
        p = PurePosixPath(path)
        if p.suffix in MODULES:
            keys.append((str(p.with_suffix("")) + " (module)", path))
    for key, path in keys:
        other = seen.setdefault(key.lower(), key)
        if other != key and (other, key) not in found:
            found.append((other, key))
    return found


class CasePaths(unittest.TestCase):
    """The tracked paths, with ``collisions``."""

    def test_no_case_collisions(self) -> None:
        """No pair of tracked paths differs only in letter case."""
        paths = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.splitlines()
        self.assertEqual(collisions(paths), [])

    def test_the_check_finds_each_kind(self) -> None:
        """A file pair, a folder pair and a module pair are found; one module and its stylesheet are not."""
        self.assertEqual(collisions(["a/B.md", "a/b.md"]), [("a/B.md", "a/b.md")])
        self.assertEqual(collisions(["X/1", "x/2"]), [("X", "x")])
        self.assertEqual(
            collisions(["s/Webcam.tsx", "s/webcam.ts"]),
            [("s/Webcam (module)", "s/webcam (module)")],
        )
        self.assertEqual(collisions(["s/Drawing.tsx", "s/drawing.css"]), [])


if __name__ == "__main__":
    unittest.main()
