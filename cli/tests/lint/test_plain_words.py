"""Tests of the rules that keep project text out of a pull request's title and body (``.githooks/plain_words.py``).

uv run --directory cli pytest tests/lint/test_plain_words.py
"""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "plain_words", ROOT / ".githooks" / "plain_words.py"
)
assert SPEC and SPEC.loader
plain_words = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plain_words)

# Real pull requests and bodies written for the test: the good ones passed a reader without context.
CORPUS = json.loads(
    (Path(__file__).parents[1] / "pr_text_corpus.json").read_text(encoding="utf-8")
)

# For each text: the start of each expected message (none: the text passes).
BODIES: list[tuple[str, list[str]]] = [
    ("Let a computer read the camera's settings over USB.", []),
    # files and folders: one may stay, a link's target is free, a link's text is not
    ("When you need the details, read `docs/dev/camera-shell.md`.", []),
    ("Read `docs/a.md` and `docs/b.md`.", ["2 file or folder names"]),
    ("Read TODO.md and the files under gen/.", ["2 file or folder names"]),
    ("Read [the notes](docs/a.md) and [the log](docs/camera-log/b.md).", []),
    ("Read [docs/a.md](docs/a.md) and [docs/b.md](docs/b.md).", ["2 file or folder"]),
    ("Read and/or write the card. See https://example.com/a/b.html.", []),
    ("Read `docs/guide` and `gen/x`.", ["2 file or folder names"]),
    # flags
    ("Run the comparison with --check.", ["command flags (--check)"]),
    ("Use `tools/ci.sh quick NAME` -- it takes 20 seconds.", []),
    # code spans
    ("Use `a`, `b` and `c`.", []),
    ("Use `a`, `b`, `c` and `d`.", ["4 code spans"]),
    # ids and checksums; a date and a count are neither
    ("The build 83e7c3d6 passed.", ["ids or checksums (83e7c3d6)"]),
    ("The table is at 0x1F40.", ["ids or checksums (0x1F40)"]),
    ("On 2026-12-08 the checks took 1234567 ms on a decade-old machine.", []),
    # section numbers
    ("See section 4.2 of the notes and §5.", ["section numbers (section 4.2, §5)"]),
    ("This section of the site is new.", []),
    # project words
    ("Each spec is rebuilt.", ["'spec' is a project word"]),
    ("Each spec (a patch file for the firmware) is rebuilt. A spec can fail.", []),
    ("Each spec, which is a patch file, is rebuilt.", []),
    (
        "Check the allowlist, the allow list and the Handler-Slots.",
        ["'allow-list'", "'handler slot'"],
    ),
    ("Be specific about each regenerated file. Run `spec`.", []),
    # comments and code fences are read as the page shows them
    ("<!-- gen/a.py gen/b.py -->\nPlain.", []),
    ("```\nuv run x --check\n```", ["command flags"]),
]

# The title: no file name and no code span at all; the type and the scope are free.
TITLES: list[tuple[str, list[str]]] = [
    ("fix(patch/movie-limit): raise the cap", []),
    ("ci(hooks): warn when a pull request body is over 500 words", []),
    ("docs: update TODO.md", ["1 file or folder names"]),
    ("feat(cli): add `cam`", ["1 code spans"]),
    ("chore(gen): add a generator for the ISO LOW specs", ["'spec'", "'generator'"]),
]


class RuleTests(unittest.TestCase):
    def check(self, cases: list[tuple[str, list[str]]], title: bool) -> None:
        rule = plain_words.title_problems if title else plain_words.body_problems
        for text, expected in cases:
            with self.subTest(text=text):
                found = rule(text)
                self.assertEqual(len(found), len(expected), found)
                for message, start in zip(found, expected):
                    self.assertTrue(message.startswith(start), message)

    def test_bodies(self) -> None:
        self.check(BODIES, title=False)

    def test_titles(self) -> None:
        self.check(TITLES, title=True)

    def test_each_project_word_says_what_to_write(self) -> None:
        words = plain_words.project_words()
        self.assertIn("spec", words)
        self.assertTrue(all(words.values()))


OPENING = (
    "This PR adds a row. This was an issue because the camera had none. "
    "These changes enable a user to switch it on. We were able to do this by adding one menu entry."
)


class FormatTests(unittest.TestCase):
    def test_the_template_form_passes_with_and_without_sections(self) -> None:
        self.assertEqual(plain_words.format_problems(OPENING), [])
        self.assertEqual(
            plain_words.format_problems(
                OPENING + "\n\n## Things to know\n\nOne limit."
            ),
            [],
        )
        self.assertEqual(
            plain_words.format_problems(OPENING + "\n\n## Demo\n\nNo user-visible change."),
            [],
        )
        self.assertEqual(plain_words.format_problems(""), [])

    def test_a_missing_or_misplaced_sentence_and_an_unknown_section_are_named(
        self,
    ) -> None:
        self.assertEqual(len(plain_words.format_problems("Add a row.")), 4)
        late = plain_words.format_problems("Hello. " + OPENING)
        self.assertEqual(len(late), 1, late)
        self.assertIn("'This PR ...'", late[0])
        no_reason = plain_words.format_problems(
            OPENING.replace("This was an issue because", "The issue was that")
        )
        self.assertEqual(len(no_reason), 1, no_reason)
        heading = plain_words.format_problems(OPENING + "\n\n## Summary\n\nText.")
        self.assertIn("'## Summary' is not a section", heading[0])


class CorpusTests(unittest.TestCase):
    def test_good_text_passes_and_bad_text_fails(self) -> None:
        self.assertEqual(sum(case["good"] for case in CORPUS), 6)
        for case in CORPUS:
            with self.subTest(case=case["name"]):
                found = plain_words.title_problems(
                    case["title"]
                ) + plain_words.body_problems(case["body"])
                self.assertEqual(not found, case["good"], found)


if __name__ == "__main__":
    unittest.main()
