"""Tests of .githooks/plain_style.py: each rule finds its own example of the fault and passes its plain form."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "plain_style", ROOT / ".githooks" / "plain_style.py"
)
assert spec and spec.loader
plain_style = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plain_style)


class RuleTests(unittest.TestCase):
    def test_each_rule_finds_its_fault_and_passes_its_plain_form(self) -> None:
        for kind, _pattern, _fix, bad, good in plain_style.RULES:
            with self.subTest(bad=bad):
                self.assertTrue(
                    any(f": {kind}: " in m for m in plain_style.problems(bad)), bad
                )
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
            'Run `x --one-press` and read "it seems to work".',
            "This kind of row is new. Do not know it.",
        ):
            with self.subTest(text=text):
                self.assertEqual(plain_style.problems(text), [])

    def test_one_comma_warns_and_two_fail(self) -> None:
        one = plain_style.sentence_problems(
            "Google publishes the guide, and each page has its link."
        )
        self.assertEqual(
            [(hard, "comma:" in message) for _line, hard, message in one],
            [(False, True)],
        )
        two = plain_style.sentence_problems(
            "We read the long report, which took a whole day for both of us, and sent it."
        )
        self.assertTrue(
            any(hard and "commas:" in message for _line, hard, message in two)
        )
        series = plain_style.sentence_problems(
            "In the installer, select EPM2Mod, open Other options, and select Disable IBIS."
        )
        self.assertEqual(
            [(hard, "list:" in message) for _line, hard, message in series],
            [(False, True)],
        )
        self.assertEqual(plain_style.sentence_problems("A sentence with no comma."), [])
        self.assertEqual(
            plain_style.sentence_problems("When the LUT is empty, show the hint."), []
        )

    def test_the_owners_release_notes_pass_without_a_refusal(self) -> None:
        notes = ROOT / "release" / "examples" / "release-notes-2026.12.11.md"
        hard = [
            m
            for _line, h, m in plain_style.sentence_problems(
                notes.read_text(encoding="utf-8")
            )
            if h
        ]
        self.assertEqual(hard, [])

    def test_a_list_without_a_comma_before_and_is_a_series(self) -> None:
        for text in (
            "With the camera connected in Storage mode, the command reads its settings, shutter count, lens and battery.",
            "The developer commands are grouped by namespace: build, repo, look, log, camera, script and release.",
        ):
            self.assertFalse(
                any(h for _l, h, _m in plain_style.sentence_problems(text)), text
            )

    def test_lists_of_noun_phrases_and_a_list_before_the_main_clause_pass(self) -> None:
        for text in (
            "- Each setting id used by the command line, the scripts, and the release test.",
            "For the shell's design, safety rules, and example responses, see the shell page.",
            "Exit statuses: 0 when every step passes, 1 when a step fails, 6 on a USB or camera error, and 7 for a bad step.",
        ):
            self.assertFalse(
                any(h for _l, h, _m in plain_style.sentence_problems(text)), text
            )
        clauses = (
            "The computer compiles it, the camera runs it, and the log is the result."
        )
        self.assertTrue(any(h for _l, h, _m in plain_style.sentence_problems(clauses)))

    def test_a_long_sentence_refuses_only_with_more_than_one_point(self) -> None:
        one_point = "When you build a look pack with the installer, it is now easier to see which Olympus art filters are in each of the twelve slots and to keep them instead of replacing them."
        self.assertFalse(
            any(h for _l, h, _m in plain_style.sentence_problems(one_point))
        )
        many = "The tool reads the card and the log from the camera, it writes a new file to the folder that the owner picked, it checks every line of the file against the list, and it stops."
        self.assertTrue(any(h for _l, h, _m in plain_style.sentence_problems(many)))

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
        self.assertEqual(
            len(plain_style.colon_problems("feat: add a row: the first")), 1
        )

    def test_a_message_names_the_line_and_gives_an_example(self) -> None:
        found = plain_style.problems("Plain.\n\nRun it in order to check.")
        self.assertEqual(len(found), 1)
        self.assertTrue(
            found[0].startswith(
                "line 3: circumlocution: 'in order to': write 'to' (not "
            ),
            found[0],
        )


if __name__ == "__main__":
    unittest.main()


class SentenceTest(unittest.TestCase):
    """Each sentence has one comma at most and 35 words at most; 26 to 35 words only warns."""

    def test_two_commas_fail(self) -> None:
        found = plain_style.sentence_problems(
            "The computer compiles it, the camera runs it, and the log is the result."
        )
        self.assertEqual(
            [(hard, m.split(": ")[1]) for _line, hard, m in found], [(True, "commas")]
        )

    def test_one_comma_and_short_sentences_pass(self) -> None:
        self.assertEqual(
            [
                p
                for p in plain_style.sentence_problems(
                    "The computer compiles it, and the camera runs it."
                )
                if p[1]
            ],
            [],
        )
        self.assertEqual(
            plain_style.sentence_problems("The file is 1,000,000 bytes long."), []
        )

    def test_length(self) -> None:
        def kinds(words: int) -> list[tuple[bool, str]]:
            found = plain_style.sentence_problems(" ".join(["word"] * words) + ".")
            return [(hard, m.split(": ")[1]) for _line, hard, m in found]

        self.assertEqual(kinds(25), [])
        self.assertEqual(kinds(30), [(False, "long")])
        self.assertEqual(
            kinds(36), [(False, "long")]
        )  # one point: the owner's release notes have such a sentence

    def test_markdown_that_is_not_prose_does_not_count(self) -> None:
        text = "# A, b, c\n\n| a, b, c |\n\n```\nx, y, z\n```\n\nPress **OK, MENU, INFO** with `a, b, c` as [x, y, z](u).\n"
        found = plain_style.sentence_problems(text)
        self.assertEqual(
            [m.split(": ")[1] for _line, _hard, m in found], ["commas"]
        )  # the link text stays prose
        self.assertEqual(found[0][0], 9)

    def test_list_items_are_separate_sentences(self) -> None:
        self.assertEqual(
            [
                p
                for p in plain_style.sentence_problems("- One, two\n- Three, four\n")
                if p[1]
            ],
            [],
        )
