"""No string, docstring or comment of the package ``epm2mod`` names a folder or a file of the project.

The manifest of the project gives the package each location, so a moved folder changes one file. The commit hook runs
this file when a commit changes the package.
"""

from __future__ import annotations

import re
import tokenize
import unittest
from collections.abc import Iterator
from pathlib import Path

from support import ROOT

from epm2mod.paths import MANIFEST

#: The names of the project's folders and files, as the source could write them: a folder followed by a slash, a
#: file name with the suffix of a project file, or a name that an earlier layout used.
PROJECT_NAME = re.compile(
    r"\b(?:data|specs|films|logdict|builds|patches|looks|logs|build|firmware|docs|tools|emulator|release|web|src|app"
    r"|card|stock|guide|map)/"
    r"|\b[\w.-]+\.(?:json|md|py|ts|tsx|sh|ps1|bat|command|txt|yml|yaml|tsv|npz)\b"
    r"|\bEPM2MOD_ROOT\b|\bLICENSE\b|__file__"
)
#: What the scan allows: the project manifest's own name, which is how a project is found, and the package's own
#: pinned PyAV list, which ships beside the modules, and the webcam's restore file and its notes of empty movies, which the
#: package writes in the user's folder.
#: The modules that read the checkout's own test files, so they name them.
OF_THE_CHECKOUT = {"testcases.py", "codedeps.py"}
ALLOWED = {MANIFEST, "webcam-requirements.txt", "camera-restore.json", "empty-movies.json"}


def source_text(path: Path) -> Iterator[tuple[int, str]]:
    """Yield the line number and the text of each string, docstring and comment of a module."""
    with path.open("rb") as source:
        for token in tokenize.tokenize(source.readline):
            if token.type in (tokenize.STRING, tokenize.COMMENT) or (
                token.type == getattr(tokenize, "FSTRING_MIDDLE", -1)
            ):
                yield token.start[0], token.string


class SourceTests(unittest.TestCase):
    def test_the_package_holds_no_folder_or_file_name_of_the_project(self) -> None:
        found = []
        package = ROOT / "cli" / "src" / "epm2mod"
        for path in sorted(package.rglob("*.py")):
            module = path.relative_to(package).as_posix()
            if module in OF_THE_CHECKOUT:
                continue
            for number, text in source_text(path):
                for match in PROJECT_NAME.finditer(text):
                    name = match.group(0)
                    if name not in ALLOWED:
                        found.append(f"{module}:{number}: {name}")
        self.assertEqual(found, [])

    def test_the_scan_reads_every_module(self) -> None:
        package = ROOT / "cli" / "src" / "epm2mod"
        modules = {p.relative_to(package).as_posix() for p in package.rglob("*.py")}
        self.assertIn("cli.py", modules)
        self.assertIn("looks/records.py", modules)
        self.assertTrue(all(any(source_text(package / m)) for m in modules))

    def test_the_scan_sees_each_kind_of_name(self) -> None:
        for text in (
            "data/specs/a.json",
            "data/films/films.json",
            "patches/a.json",
            "looks/films.json",
            "README.md",
            "tools/freespace.py",
            "pinned-build.json",
            "release.json",
            "EPM2MOD_ROOT",
            "Path(__file__)",
        ):
            with self.subTest(text=text):
                self.assertTrue(PROJECT_NAME.search(text))
        for text in (
            "DCOLYMP",
            "E1019999.BIN",
            "EPM2LOOK.BIN",
            "EPM2LOG.BIN",
            MANIFEST,
        ):
            with self.subTest(text=text):
                found = [m.group(0) for m in PROJECT_NAME.finditer(text)]
                self.assertLessEqual(set(found), ALLOWED)


if __name__ == "__main__":
    unittest.main()
