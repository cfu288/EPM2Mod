"""Compare the stage model of hsl.py with camera JPEGs: the patches of the calibration round of 2026-11-20.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camerafit.py [CALIBRATION]

CALIBRATION: experiments/2026-11-20-model-calibration of a checkout that has its out/readings/ (not in git). ART 1 there has
no table and ART 2 to 5 have one each, so the pair of a patch is the stage's input and output. ART 6 is left out: Pin Hole
develops with another white balance. Patches brighter than luma 205 are listed apart. Prints the size of the change
in 8-bit YCbCr codes and what the model leaves of it (rms), with the window position whole and exact.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import hsl
import tables as T

HERE = Path(__file__).resolve().parents[2] / "2026-11-20-model-calibration"
TABLES = {2: "natural-a", 3: "portra-400", 4: "velvia", 5: "ektachrome"}


def main(folder: Path) -> None:
    print("%-6s %-12s %-9s %8s %8s %8s %8s" % ("film", "table", "luma", "patches", "change", "whole", "exact"))
    for film in ("f1", "f2", "f3", "f4"):
        for art, name in TABLES.items():
            table = T.decode((folder / "tables" / f"{name}.bin").read_bytes())
            pairs = []
            for raw in "TA":
                a, b = (np.load(folder / "out" / "readings" / film / f"{raw}_ART{n}.npz") for n in (1, art))
                good = np.isfinite(a["jpg"]).all(1) & np.isfinite(b["jpg"]).all(1) & (a["spread"] < 3) & (b["spread"] < 3)
                before, after = a["jpg"][good & (a["kind"] != 0)], b["jpg"][good & (a["kind"] != 0)]
                inside = np.all([(x > 5) & (x < 250) for x in (before, after)], axis=(0, 2))
                pairs.append((hsl.ycc(before[inside].T), hsl.ycc(after[inside].T)))
            x, y = (np.concatenate(p, 1) for p in zip(*pairs))
            for what, part in (("under 205", x[0] < 205), ("above", x[0] >= 205)):
                part &= np.abs(y - x).max(0) > 1.5
                errors = [y - x, *(np.array(hsl.stage(table, *x, whole)) - y for whole in (True, False))]
                rms = [np.sqrt(np.square(e[:, part]).mean()) for e in errors]
                print("%-6s %-12s %-9s %8d %8.2f %8.2f %8.2f" % (film, name, what, part.sum(), *rms))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
