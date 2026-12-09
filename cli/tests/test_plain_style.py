"""Tests of .githooks/plain_style.py: each rule finds its own example of the fault and passes its plain form."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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
