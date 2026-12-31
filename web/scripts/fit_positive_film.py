"""Fit the catalogue's Positive Film from ThomasHMD's measurement of a Ricoh GR III.

    uv run python web/scripts/fit_positive_film.py [--cache DIR]

The source is no LUT but a model of the camera: a matrix from XYZ to its linear RGB, and one tone curve, measured from 40
pairs of RAW and JPEG (positive-film.json, CC BY-NC-SA 4.0). So the target of each patch comes from the patch's raw values
and not from Natural's JPEG. Middle gray comes out as bright as in Natural (118 of 255), so exposure stays as it is.

Downloads the file at the pinned commit, refuses it when its sha256 differs, and writes
data/films/fits/positive-film.npz. Prints the predicted difference (ΔE2000, mean / worst 5 %) for each group of colors.
Then run web/scripts/export_films.py.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod import container, lutfit  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402
from epm2mod.stock import read_stock  # noqa: E402

COMMIT = "52f5501678d21944c8408695dc795138616cf33b"
SOURCE = f"https://raw.githubusercontent.com/ThomasHMD/retro-ingenierie-boitiers/{COMMIT}/d40/recettes/mesures/positive-film.json"
SHA256 = "3260240f7760a58ac622d2d3229175b4d5547f2af97117b954fe8f79ddfc45c7"
#: Linear sRGB to XYZ (IEC 61966-2-1).
TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
#: The raw value of middle gray in the model's patches, its light, and its code in Natural's JPEG.
GRAY_RAW, GRAY_LIGHT, GRAY_CODE = 264, 0.18, 118


def fetch(cache: Path) -> dict:
    """The measurement, from the cache or the pinned commit; stops when its sha256 is not the pinned one."""
    path = cache / "positive-film.json"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(SOURCE) as answer:
            path.write_bytes(answer.read())
    data = path.read_bytes()
    if (digest := hashlib.sha256(data).hexdigest()) != SHA256:
        sys.exit(f"{path}: sha256 {digest}, expected {SHA256}")
    return json.loads(data)


def target(gr: dict, u: np.ndarray) -> np.ndarray:
    """The GR III's Positive Film, in 8-bit RGB, of each patch with white-balanced raw values ``u``."""
    curve = np.array(gr["courbe"])
    steps = np.linspace(0, 1, len(curve))
    gain = np.interp(GRAY_CODE / 255, curve, steps) / GRAY_LIGHT
    light = np.maximum(u @ np.array(lutfit.M5300).reshape(3, 3).T / GRAY_RAW * GRAY_LIGHT, 0)
    white = gr["gain_blanc"] * np.array(gr["teinte_du_blanc"])
    linear = light @ TO_XYZ.T @ np.array(gr["K_XYZ_vers_lineaire"]).T / white * gain
    return np.interp(np.clip(linear, 0, 1), steps, curve) * 255


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=ROOT / ".local/positive-film")
    gr = fetch(ap.parse_args().cache)
    paths = RepoPaths(ROOT)
    model = json.loads((ROOT / "data/films/lut-model.json").read_text())
    patches = model["patches"]
    u, jpg = (np.array(patches[k], float).reshape(-1, 3) for k in ("u", "jpg"))
    wanted = target(gr, u)
    # the fitter reads the grays from a LUT, and the patches from target_rgb
    grays = np.isin(patches["kind"], (2, 6))
    order = np.argsort(jpg[grays][:, 1])
    steps = np.linspace(0, 1, 1024)
    curves = [np.interp(steps, jpg[grays][order][:, c] / 255, wanted[grays][order][:, c] / 255) for c in range(3)]
    cube = ({"size": 1024, "data": np.stack(curves, 1).reshape(-1), "min": [0.0] * 3, "max": [1.0] * 3}, None)
    lutfit.target_rgb = lambda _cube, _jpg: wanted
    stock = read_stock(paths, paths.pinned_build().stock_firmware)
    tables = lutfit.firmware_tables(container.parse(stock).blocks[0].payload)
    fit = lutfit.fit_lut(model, tables, cube, lutfit.load_settings(ROOT / "data/films/lut-fit-settings.json"))
    lutfit.save_fit(ROOT / "data/films/fits/positive-film.npz", fit, "ThomasHMD positive-film.json")
    print(fit["score"]["grade"], "at a limit" if fit["at_limit"] else "")
    for row in fit["score"]["groups"]:
        print(f"{row['label']:<24} {row['mean']:.2f} / {row['p95']:.2f}")


if __name__ == "__main__":
    main()
