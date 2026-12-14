"""The LUT fitter from the command line, for experiments: the package's fitter (cli/src/epm2mod/lutfit.py, the twin of
web/packages/ui/src/lib/lut) with this checkout's data and settings.

    uv run python web/scripts/fit_lut_lm.py FILE.cube [--fast] [-o FIT.npz]

It reads data/films/lut-model.json, data/films/lut-fit-settings.json and web/apps/site/public/lut/firmware-tables.json
(export_lut_model.py), and writes a fit file for `epm2mod look pack`. `epm2mod lut convert` does the same for users.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod import lutfit  # noqa: E402


def __getattr__(name):
    """The package fitter's other names (parse_cube, render_pre, ...), which experiments and tests call."""
    return getattr(lutfit, name)


SETTINGS = lutfit.load_settings(ROOT / "data" / "films" / "lut-fit-settings.json")


def fit_lut(data, fw, cube, fast=False, edge_weight=0.25, f_scale=3.0, progress=None, settings=None):
    """lutfit.fit_lut with this checkout's settings, which `settings` overrides."""
    return lutfit.fit_lut(data, fw, cube, {**SETTINGS, **(settings or {})}, fast, edge_weight, f_scale, progress)


def load_inputs():
    data = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
    fw = json.loads((ROOT / "web" / "apps" / "site" / "public" / "lut" / "firmware-tables.json").read_text())
    return data, fw


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("lut", type=Path)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("-o", "--out", type=Path)
    a = ap.parse_args()
    t0 = time.time()
    cube, _, converted = lutfit.read_lut(a.lut.name, a.lut.read_text())
    if converted:
        print(f"{a.lut.name} is made for {converted} footage, so it is converted for sRGB pictures.")
    elif not lutfit.for_finished_pictures(cube):
        raise SystemExit(f"{a.lut.name} is not made for finished pictures. It expects linear or log input, so the result would be wrong.")
    fit = fit_lut(*load_inputs(), cube, a.fast, progress=lambda s, nf, c: print(f"  {s}: {nf} evaluations, cost {c:.1f}"))
    print(f"{a.lut.name}: {time.time() - t0:.0f} s; gain {fit['gain']}; S {fit['S']}; H {fit['H']}; A {fit['A']}")
    if a.out:
        lutfit.save_fit(a.out, fit, a.lut.name)
