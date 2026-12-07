"""Write the data of the camera model that the "Bring your own LUT" page fits with (web/packages/ui/src/lib/lut/).

    uv run python web/scripts/export_lut_model.py [--source CHECKOUT]

Writes two files:
  data/films/lut-model.json  (committed) the model's constants (experiments/2026-11-09-film-portra/calib/model3.npz),
      the patches of the test RAW as stock Natural develops them (raw value u and JPEG colour of each patch,
      out/mock/read_A_natural.npz), and the second start of the fit (out/fit_film-portra-c1.npz, as fit_lut.py).
  web/apps/site/public/lut/firmware-tables.json  (git ignores it) the two stock tone tables the model needs: the base
      gamma (0x7E74E9BC) and the identity table (0x7E75B8F0), read from the stock firmware's block 0. They are
      Olympus's data, so they are never committed; without the file the page asks the reader for a firmware file.

CHECKOUT is the checkout that holds the files git does not keep (build/blocks/, the experiment's out/); default: this one.
"""

import argparse
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EXP = Path("experiments/2026-11-09-film-portra")
BLOCK0 = Path("build/blocks/OLY_E_101_1600_0000_0000.BIN.block0.bin")
BLOCK0_BASE = 0x7E421020
BASE_GAMMA, IDENTITY = 0x7E74E9BC, 0x7E75B8F0


def rounded(a: np.ndarray, digits: int) -> list:
    return np.round(np.asarray(a, float), digits).ravel().tolist()


ap = argparse.ArgumentParser()
ap.add_argument("--source", type=Path, default=ROOT)
src = ap.parse_args().source.resolve()

calib = np.load(ROOT / EXP / "calib" / "model3.npz")
read = np.load(src / EXP / "out" / "mock" / "read_A_natural.npz")
ok = np.isfinite(read["u"][:, 0]) & np.isfinite(read["jpg"]).all(1)  # the patches fit_lut.py can use
start = np.load(src / EXP / "out" / "fit_film-portra-c1.npz")
model = {
    "source": "web/scripts/export_lut_model.py; experiments/2026-11-09-film-portra (calib/model3.npz, read_A_natural, fit_film-portra-c1)",
    "Xv": rounded(calib["Xv"], 10),
    "K": float(calib["K"]),
    "satPerGain": float(calib["sat_per_gain"]),
    "clamp": float(calib["clamp"]),
    "patches": {
        "u": rounded(read["u"][ok], 4),
        "jpg": rounded(read["jpg"][ok], 4),
        "kind": read["kind"][ok].astype(int).tolist(),
        "weight": rounded(read["weight"][ok], 4),
    },
    "portraStart": {
        "note": "fit_film-portra-c1: derived from spektrafilm (CC BY-SA 4.0), the second start of fit_lut.py",
        "G": rounded(start["G"], 4),
        "gain": int(start["gain"]),
        "S": rounded(start["S"], 4),
        "H": rounded(start["H"], 4),
        "P": rounded(start["P"], 10),
        "cb": start["Cb"][1][:11].astype(float).tolist(),
        "cr": start["Cr"][1][:11].astype(float).tolist(),
    },
}
out = ROOT / "data" / "films" / "lut-model.json"
out.write_text(json.dumps(model, separators=(",", ":")) + "\n")
print("wrote", out.relative_to(ROOT), f"({ok.sum()} patches)")

block = src / BLOCK0
if not block.exists():
    raise SystemExit(f"no {block}: the firmware tables are not written (the stock firmware 1.6 unpacked into build/blocks/)")
b0 = block.read_bytes()


def table(address: int) -> list[int]:
    at = address - BLOCK0_BASE
    return list(struct.unpack("<256H", b0[at : at + 512]))


fw = ROOT / "web" / "apps" / "site" / "public" / "lut" / "firmware-tables.json"
fw.parent.mkdir(parents=True, exist_ok=True)
fw.write_text(json.dumps({"base": table(BASE_GAMMA), "identity": table(IDENTITY)}) + "\n")
print("wrote", fw.relative_to(ROOT), "(not committed)")
