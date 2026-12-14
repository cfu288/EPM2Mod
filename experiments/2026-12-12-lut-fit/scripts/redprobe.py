"""Can the camera's stages bring bright saturated warm colours and red clipping closer to a LUT?

Fits the saturated test LUTs with the bright warm patches weighted ever more (hardWeight) and with the gamut-edge
patches at full weight, and prints natural, skin, bright warm and red clip for each. If no weight lowers bright warm
or red clip, the stages cannot follow those colours; if one does at a natural or skin cost, the rule decides.

    uv run python experiments/2026-12-12-lut-fit/scripts/redprobe.py STOCK.BIN LUT...
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from epm2mod import container, lutcmd, lutfit

ROOT = Path(__file__).resolve().parents[3]
MODEL = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
CONFIGS = [
    ("base", {}, 0.25),
    ("hard 2", {"hardWeight": 2}, 0.25),
    ("hard 5", {"hardWeight": 5}, 0.25),
    ("hard 20", {"hardWeight": 20}, 0.25),
    ("edge 1, hard 5", {"hardWeight": 5}, 1.0),
]


def one(args: tuple[str, str, dict, float, dict]) -> tuple[str, str, dict]:
    lut, name, over, edge, tables = args
    cube = lutfit.read_lut(Path(lut).name, Path(lut).read_text(errors="replace"))[0]
    fit = lutfit.fit_lut(MODEL, tables, cube, {**lutcmd.OFF, **over}, edge_weight=edge)
    jpg = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3)
    rgb = lutfit.target_rgb(cube, jpg)
    lab = np.stack(lutfit.srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2]), 1)
    return Path(lut).name, name, lutcmd.metrics(fit, lab, MODEL["patches"]["kind"], rgb)


def main() -> None:
    tables = lutfit.firmware_tables(container.parse(Path(sys.argv[1]).read_bytes()).blocks[0].payload)
    work = [(lut, n, o, e, tables) for lut in sys.argv[2:] for n, o, e in CONFIGS]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(one, work))
    print("| LUT | Configuration | Natural | Skin | Bright warm | Red clip % |")
    print("|---|---|---|---|---|---|")
    for lut, name, m in rows:
        print(f"| {lut} | {name} | {m['natural']:.2f} | {m['skin']:.2f} | {m['bright warm']:.2f} | {m['red clip']:.1f} |")


if __name__ == "__main__":
    main()
