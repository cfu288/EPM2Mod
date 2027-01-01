"""Write the data of the camera model that the "Bring your own LUT" page fits with (web/packages/ui/src/lib/lut/).

    uv run python web/scripts/export_lut_model.py --outputs DIR --photos PHOTOS.npz

Writes two files:
  data/films/lut-model.json  (committed) the model's constants (data/films/lut-model-calib.npz),
      the patches of the test RAW as stock Natural develops them (raw value u and JPEG color of each patch,
      DIR/mock/read_A_natural.npz), and the weight of each patch: the share of the pixels of photographs that have its
      color (the photographs of COCO val2017, PHOTOS.npz from experiments/2026-12-30-lut-score/scripts/photos.py). The
      rarest patches, which hold RARE of the pixels together, get weight 0 and are left out of the fit.
      DIR is the output folder of the film fit that made the reading.
  web/apps/site/public/lut/firmware-tables.json  (git ignores it) the stock tables the model needs (epm2mod.lutfit
      firmware_tables), read from the stock firmware's block 0. They are Olympus's data, so they are never committed;
      without the file the page asks the reader for a firmware file.

CHECKOUT is the checkout that holds the files git does not keep (build/blocks/, the experiment's out/); default: this one.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod import lutfit  # noqa: E402

BLOCK0 = Path("build/blocks/OLY_E_101_1600_0000_0000.BIN.block0.bin")
RARE = 0.005  # the share of the pixels that may stay out of the fit
TOTAL = 44624.75  # the sum of the weights, against which the fitter's smoothness terms are set


def shares(photos: Path, n: int) -> np.ndarray:
    """The weight of each of the n patches: its share of the pixels of the photographs of the first half."""
    p = np.load(photos)
    w = np.zeros(n)
    w[p["fit_index"]] = p["coco_fit"][p["half"] == 0].mean(0)
    order = np.argsort(w)
    w[order[np.cumsum(w[order]) <= RARE * w.sum()]] = 0
    return w * TOTAL / w.sum()


def rounded(a: np.ndarray, digits: int) -> list:
    return np.round(np.asarray(a, float), digits).ravel().tolist()


ap = argparse.ArgumentParser()
ap.add_argument("--outputs", type=Path, required=True)
ap.add_argument("--photos", type=Path, required=True)
args = ap.parse_args()
src = args.outputs.resolve()

calib = np.load(ROOT / "data" / "films" / "lut-model-calib.npz")
read = np.load(src / "mock" / "read_A_natural.npz")
ok = np.isfinite(read["u"][:, 0]) & np.isfinite(read["jpg"]).all(1)  # the patches fit_lut.py can use
model = {
    "source": "web/scripts/export_lut_model.py (data/films/lut-model-calib.npz, read_A_natural, the colors of COCO val2017)",
    "Xv": rounded(calib["Xv"], 10),
    "K": float(calib["K"]),
    "satPerGain": float(calib["sat_per_gain"]),
    "clamp": float(calib["clamp"]),
    "patches": {
        "u": rounded(read["u"][ok], 4),
        "jpg": rounded(read["jpg"][ok], 4),
        "kind": read["kind"][ok].astype(int).tolist(),
        "weight": rounded(shares(args.photos, int(ok.sum())), 4),
    },
}
out = ROOT / "data" / "films" / "lut-model.json"
out.write_text(json.dumps(model, separators=(",", ":")) + "\n")
print("wrote", out.relative_to(ROOT), f"({ok.sum()} patches)")

block = src / BLOCK0
if not block.exists():
    raise SystemExit(f"no {block}: the firmware tables are not written (the stock firmware 1.6 unpacked into build/blocks/)")
fw = ROOT / "web" / "apps" / "site" / "public" / "lut" / "firmware-tables.json"
fw.parent.mkdir(parents=True, exist_ok=True)
fw.write_text(json.dumps(lutfit.firmware_tables(block.read_bytes())) + "\n")
print("wrote", fw.relative_to(ROOT), "(not committed)")
