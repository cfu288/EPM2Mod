"""Compare models of the color stage with the JPEGs of raw-edit-probe-1 (camera run of 2026-12-30).

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/probe1fit.py OUT

OUT has the JPEGs of that run (not in git). Prints the rms difference in codes for edits 2 to 10 of the first probe, whose two
records both lie in the first group of regions. "all add" is the model before the run.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import camera_run as R
import hsl
import labcheck

EDITS = (((5, 0, 0), 0), ((0, 5, 0), 0), ((0, -5, 0), 0), ((0, 0, 5), 0), ((5, 0, 0), 1), ((0, 5, 0), 1), ((0, 0, 5), 1), ((0, 0, -5), 2), ((5, -4, 3), 1))  # fmt: skip


def main(out: Path) -> None:
    print("%-42s" % "model", *("%5d" % n for n in range(2, 11)))
    for mode, name in ((R.FILM, "ART1"), (R.NATURAL, "Natural")):
        read = [np.concatenate([R.bins(R.part(p, a), 110, 10).reshape(3, -1) for a in R.GRADIENTS], 1)
                for p in (R.load(out / f"{mode}-{n:02d}.jpg") for n in (0, *range(2, 11)))]  # fmt: skip
        base, x = R.stock_table(mode), read[0]
        for what, film_last, options in (
            ("all add", False, {"every": True}),
            ("first of a group", False, {}),
            ("first of a group, before the film's curves", True, {}),
        ):
            last = film_last and mode == R.FILM
            if film_last and not last:
                continue
            z = R.curves(x, back=True) if last else x
            for _ in range(12 * (mode == R.NATURAL)):
                z = z - (np.array(hsl.stage(hsl.T.decode(base), *z, **options)) - x)
            rest = []
            for (one, flags), y in zip(EDITS, read[1:]):
                v = np.tile(one, (8, 1))
                v[1::2] *= -1 if flags == 1 else 1
                v[[i for i in range(8) if flags == 2 and i != 5]] = 0
                q = np.array(hsl.stage(hsl.T.decode(labcheck.with_edit(base, v)), *z, **options))
                q = R.curves(q) if last else q
                good = R.in_range(x) & R.in_range(y) & R.in_range(q) & (x[0] < 205)
                rest.append(np.sqrt(np.square(y - q)[:, good].mean()))
            print("%-42s" % f"{name}: {what}"[:42], *("%5.2f" % r for r in rest))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
