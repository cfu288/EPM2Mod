"""The pass rule of the menu comparison (emulator/menucheck.py), on made-up hash lists. No emulator is needed."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "emulator"))
import menucheck  # noqa: E402

BASE = {
    "tabs.00": "t0",
    "sm2.03": "s3",
    "sm2.03.00": "s30",
    "custrows00.06": "rowF",
    "custrows00.07": "rowG",
    "custrows01.00": "rowH",
}


class Check(unittest.TestCase):
    def problems(
        self, new: dict[str, str], declared: tuple[str, ...] = ()
    ) -> list[str]:
        return menucheck.check(BASE, new, declared)[0]

    def test_equal_crawls_pass(self) -> None:
        self.assertEqual(menucheck.check(BASE, dict(BASE)), ([], []))

    def test_a_screen_that_differs_is_lost_or_is_added_fails(self) -> None:
        self.assertEqual(self.problems({**BASE, "sm2.03": "other"}), ["sm2.03 differs"])
        self.assertEqual(
            self.problems({k: v for k, v in BASE.items() if k != "tabs.00"}),
            ["tabs.00 is lost"],
        )
        self.assertEqual(self.problems({**BASE, "sm2.04": "s4"}), ["sm2.04 is added"])

    def test_a_declared_screen_passes_and_only_under_its_prefix(self) -> None:
        new = {**BASE, "sm2.03": "other", "sm2.03.01": "more"}
        self.assertEqual(self.problems(new, ("sm2.03",)), [])
        self.assertEqual(
            self.problems({**new, "tabs.00": "other"}, ("sm2.03",)), ["tabs.00 differs"]
        )

    def test_a_declaration_that_nothing_uses_fails(self) -> None:
        self.assertEqual(len(self.problems(dict(BASE), ("sm2.03",))), 1)
        self.assertEqual(
            len(self.problems({**BASE, "sm2.03": "other"}, ("sm2.03", "acc."))), 1
        )

    def test_custom_menu_rows_that_one_more_row_moves_are_not_differences(self) -> None:
        # a row between F and G: G and H move on by one name, and only the new row's screen is added
        new = {
            **BASE,
            "custrows00.07": "new",
            "custrows01.00": "rowG",
            "custrows01.01": "rowH",
        }
        self.assertEqual(
            menucheck.differences(BASE, new), [("custrows00.07", "is added")]
        )
        self.assertEqual(self.problems(new, ("custrows00.07",)), [])
        self.assertEqual(self.problems(new), ["custrows00.07 is added"])

    def test_a_custom_menu_screen_with_other_content_is_lost_and_added(self) -> None:
        new = {**BASE, "custrows00.07": "other"}
        self.assertEqual(
            self.problems(new), ["custrows00.07 is added", "custrows00.07 is lost"]
        )

    def test_custom_menu_rows_that_only_change_places_fail(self) -> None:
        new = {**BASE, "custrows00.06": "rowG", "custrows00.07": "rowF"}
        self.assertEqual(
            self.problems(new), ["custrows00.06 differs", "custrows00.07 differs"]
        )


class HashLists(unittest.TestCase):
    def test_the_parts_of_a_crawl_are_read_as_one_and_compared(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            crawl, lists = Path(tmp, "crawl"), Path(tmp, "lists")
            crawl.mkdir()
            lists.mkdir()
            (crawl / "tabs.00.png").write_bytes(b"a")
            (crawl / "tabs.log.json").write_text("[]")
            self.assertEqual(
                menucheck.main(["hashes", str(crawl), str(lists / "1of2.tsv")]), 0
            )
            (lists / "2of2.tsv").write_text("sm1.00 " + "0" * 64 + "\n")
            self.assertEqual(
                sorted(menucheck.read_lists(str(lists))), ["sm1.00", "tabs.00"]
            )
            self.assertEqual(menucheck.main(["compare", str(lists), str(lists)]), 0)
            self.assertEqual(
                menucheck.main(["compare", str(lists), str(lists / "1of2.tsv")]), 1
            )
            (lists / "3of2.tsv").write_text(
                "sm1.00 " + "0" * 64 + "\n"
            )  # one screen in two parts
            self.assertEqual(menucheck.main(["compare", str(lists), str(lists)]), 2)


if __name__ == "__main__":
    unittest.main()
