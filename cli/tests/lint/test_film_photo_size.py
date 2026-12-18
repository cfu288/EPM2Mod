"""The site's film photos stay within a size budget per film simulation, so a new film cannot grow the repository more
than the ones before it.

    uv run --directory cli pytest tests/lint/test_film_photo_size.py
"""

from __future__ import annotations

import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILMS = ROOT / "web/apps/site/public/films"
#: Bytes of one film simulation's photos over all scenes. Set on 2026-12-18 from the largest film then (Crisp Winter,
#: 2.13 MB over 9 scenes) and rounded up.
LIMIT = 2_200_000


class FilmPhotoSizeTests(unittest.TestCase):
    def test_each_film_simulation_fits_the_budget(self) -> None:
        sizes: Counter[str] = Counter()
        for photo in FILMS.glob("*/*.webp"):
            if photo.stem != "thumb":
                sizes[photo.stem] += photo.stat().st_size
        self.assertTrue(sizes, f"no film photos in {FILMS}")
        over = {film: size for film, size in sizes.items() if size > LIMIT}
        self.assertEqual(
            over,
            {},
            f"film photos over {LIMIT:,} bytes per film simulation. To make smaller photos, lower quality= (now 80) "
            "or LONG_SIDE (now 1600 px) in web/scripts/film_photos.py and run it again",
        )


if __name__ == "__main__":
    unittest.main()
