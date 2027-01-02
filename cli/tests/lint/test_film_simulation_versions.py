"""No text for users speaks of versions of a film simulation: revisions stay inside the tools (owner, 2026-12-31).
The one exception is the installer's question whether to update the list on the SD card (owner, 2027-01-01).

Read: the texts of the installer and the website, the README and the user guides, and the strings of the command line. The look
file, the data, the developer documents, the JSON output, and the Debug Log may name revisions."""

from __future__ import annotations

import ast
import re
import unittest
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILM = re.compile(r"film simulation|look pack", re.IGNORECASE)
VERSION = re.compile(r"\b(versions?|revisions?|newest|outdated)\b", re.IGNORECASE)
OLD = re.compile(
    r"\b(old|older|new|newer|latest) film simulation|film simulations? (is|are) (too )?(old|new)",
    re.IGNORECASE,
)
#: The version of the firmware may stand beside film simulations.
FIRMWARE = re.compile(
    r"\bfirmware versions?\b|\bversion of (the|your) (camera's )?firmware\b|EPM2Mod version",
    re.IGNORECASE,
)

#: The texts of the installer's question: (file, a part of the text). A line without its text fails.
ALLOWED = {
    (
        "web/apps/local/src/App.tsx",
        "Some film simulations on your SD card have newer versions",
    ),
    (
        "web/apps/local/src/App.tsx",
        "The look pack on your SD card has the newest versions",
    ),
    ("docs/guide/film-looks.md", "When a film simulation has a newer version"),
}


def breaks(sentence: str) -> bool:
    """Say whether a sentence speaks of a version of a film simulation."""
    rest = FIRMWARE.sub("", sentence)
    return bool(OLD.search(rest) or FILM.search(rest) and VERSION.search(rest))


def sentences(text: str) -> Iterator[str]:
    """The sentences of a text, on one line each."""
    for part in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n\s*[-|]", text):
        yield " ".join(part.split())


def of_web(source: str) -> Iterator[str]:
    """The sentences in a TypeScript file: its comments are out, and code ends a text."""
    source = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", source, flags=re.DOTALL)
    source = source.replace("&apos;", "\u2019").replace("{' '}", " ")
    for text in re.split(r"[<>{}\"`;=()]|(?<![a-zA-Z])'|'(?![a-zA-Z])", source):
        yield from sentences(text)


def of_python(source: str) -> Iterator[str]:
    """The sentences in the strings of a Python file, without its docstrings and the keys of its JSON documents."""
    tree = ast.parse(source)
    skip = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):  # what each key of the JSON output means
            skip |= {id(value) for value in node.values}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skip
        ):
            yield from sentences(node.value)


def texts() -> Iterator[tuple[str, str]]:
    """Each (file, sentence) that a user can read."""
    for folder in ("web/apps/local/src", "web/apps/site/src", "web/packages/ui/src"):
        for path in sorted((ROOT / folder).rglob("*.ts*")):
            if ".test." not in path.name:
                for text in of_web(path.read_text()):
                    yield path.relative_to(ROOT).as_posix(), text
    for path in [ROOT / "README.md", *sorted((ROOT / "docs/guide").glob("*.md"))]:
        for text in sentences(path.read_text()):
            yield path.relative_to(ROOT).as_posix(), text
    for name in ("cli.py", "camera_steps.py", "catalogue.py", "serve.py"):
        path = ROOT / "cli/src/epm2mod" / name
        for text in of_python(path.read_text()):
            yield path.relative_to(ROOT).as_posix(), text


class FilmSimulationVersions(unittest.TestCase):
    """The rule, and that the check sees a text that breaks it."""

    def test_no_text_speaks_of_versions_of_film_simulations(self) -> None:
        """Only the texts in ``ALLOWED`` do, and each of them is still there."""
        found = [(file, text) for file, text in texts() if breaks(text)]
        new = [
            f for f in found if not any(f[0] == p[0] and p[1] in f[1] for p in ALLOWED)
        ]
        self.assertEqual(new, [], "do not speak of versions of film simulations")
        gone = [
            p for p in ALLOWED if not any(f[0] == p[0] and p[1] in f[1] for f in found)
        ]
        self.assertEqual(gone, [], "gone: take these out of ALLOWED")

    def test_the_check_sees_a_text_that_breaks_the_rule(self) -> None:
        """A text over two lines is found, and one about the firmware is not."""
        bad = "<p>\n  5 film simulations get a\n  new version.\n</p>"
        good = "<p>Update EPM2Mod to use Positive Film.</p> // film simulation version"
        self.assertTrue(any(map(breaks, of_web(bad))))
        self.assertFalse(any(map(breaks, of_web(good))))
        self.assertTrue(breaks("Your old film simulations stay."))
        self.assertFalse(breaks("Select the firmware version, then film simulations."))


if __name__ == "__main__":
    unittest.main()
