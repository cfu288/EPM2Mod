"""Tests of .githooks/plain_style.py: each rule finds its own example of the fault and passes its plain form."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("plain_style", ROOT / ".githooks" / "plain_style.py")
assert spec and spec.loader
plain_style = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plain_style)


class RuleTests(unittest.TestCase):
    def test_each_rule_finds_its_fault_and_passes_its_plain_form(self) -> None:
        for kind, _pattern, _fix, bad, good in plain_style.RULES:
            with self.subTest(bad=bad):
                self.assertTrue(any(f": {kind}: " in m for m in plain_style.problems(bad)), bad)
                self.assertEqual(plain_style.problems(good), [], good)

    def test_the_two_texts_that_started_the_rules_are_found(self) -> None:
        title = "feat: install the firmware with one-press Mysets and each picture's own film simulation name"
        kinds = {m.split(": ")[1] for m in plain_style.problems(title)}
        self.assertEqual(kinds, {"compound", "possessive"})
        sentence = "Three sections may follow, each only when it has something to say."
        kinds = {m.split(": ")[1] for m in plain_style.problems(sentence)}
        self.assertEqual(kinds, {"circumlocution", "personification", "hedge"})

    def test_plain_text_code_and_quotes_pass(self) -> None:
        for text in (
            "The owner decides. We were able to do this by adding a row.",
            "A command-line tool reads the look pack.",
            "Run `x --one-press` and read \"it seems to work\".",
            "This kind of row is new. Do not know it.",
        ):
            with self.subTest(text=text):
                self.assertEqual(plain_style.problems(text), [])

    def test_the_owners_release_notes_pass_without_a_refusal(self) -> None:
        notes = ROOT / "release" / "examples" / "release-notes-2026.12.11.md"
        hard = [m for _line, h, m in plain_style.sentence_problems(notes.read_text(encoding="utf-8")) if h]
        self.assertEqual(hard, [])

    def test_a_colon_inside_a_sentence_gets_a_question(self) -> None:
        found = plain_style.colon_problems("Do not merge yet: the screen is unclear.")
        self.assertEqual(len(found), 1)
        self.assertIn("is a colon the best way to write this?", found[0])
        for text in (
            "feat(web): add the LUT tool",
            "The steps are:\n\n- one\n- two",
            "It ran at 12:30 with a 3:2 picture and `a: b`.",
            "See [the notes](https://example.com/a).",
        ):
            with self.subTest(text=text):
                self.assertEqual(plain_style.colon_problems(text), [])
        self.assertEqual(len(plain_style.colon_problems("feat: add a row: the first")), 1)

    def test_a_message_names_the_line_and_gives_an_example(self) -> None:
        found = plain_style.problems("Plain.\n\nRun it in order to check.")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("line 3: circumlocution: 'in order to': write 'to' (not "), found[0])


if __name__ == "__main__":
    unittest.main()


class SentenceTest(unittest.TestCase):
    """A sentence fails over 45 words and warns over 35; commas and lists are normal English and pass."""

    def test_lists_and_clauses_with_commas_pass(self) -> None:
        for text in (
            "Write a file that lists the keys to press, the settings to read, and the pictures to take.",
            "The computer compiles it, the camera runs it, and the log is the result.",
            "We read the long report, which took a whole day for both of us, and sent it.",
        ):
            self.assertEqual(plain_style.sentence_problems(text), [], text)

    def test_length(self) -> None:
        def kinds(words: int) -> list[bool]:
            return [hard for _line, hard, _m in plain_style.sentence_problems(" ".join(["word"] * words) + ".")]

        self.assertEqual([kinds(35), kinds(36), kinds(45), kinds(46)], [[], [False], [False], [True]])

    def test_markdown_that_is_not_prose_does_not_count(self) -> None:
        many = " ".join(["word"] * 50)
        text = f"# {many}\n\n| {many} |\n\n```\n{many}\n```\n\nPress **{many}** with `{many}`.\n"
        self.assertEqual(plain_style.sentence_problems(text), [])
        found = plain_style.sentence_problems(f"# T\n\nSee [{many}](u).\n")  # the link text stays prose
        self.assertEqual([line for line, _hard, _m in found], [3])

    def test_list_items_are_separate_sentences(self) -> None:
        item = "- " + " ".join(["word"] * 30) + "\n"
        self.assertEqual(plain_style.sentence_problems(item * 2), [])
