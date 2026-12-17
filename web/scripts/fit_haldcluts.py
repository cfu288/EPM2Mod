"""Fit the catalogue's film simulations from the RawTherapee Film Simulation Collection.

    uv run python web/scripts/fit_haldcluts.py [--cache DIR] [ID ...]

Reads third_party/rawtherapee-film-simulation/sources.tsv (catalogue id, file in the collection, sha256). For each
film (or only the IDs named), downloads the HaldCLUT .png from the collection's mirror at the pinned commit, refuses a
file whose sha256 differs, and runs `epm2mod lut convert --json` on it, which writes data/films/fits/<id>.npz. Prints
each film's grade and its mean and worst 5 % ΔE2000 of all colors. Then run web/scripts/export_films.py.
"""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "third_party/rawtherapee-film-simulation/sources.tsv"
MIRROR = "https://raw.githubusercontent.com/cedeber/hald-clut/3b3180f82d4dcea1e6e8c5648473539a910d7f49/HaldCLUT/Film%20Simulation/"


def fetch(row: dict[str, str], cache: Path) -> Path:
    """The HaldCLUT of one row, from the cache or the mirror; stops when its sha256 is not the pinned one."""
    path = cache / f"{row['id']}.png"
    if not path.exists():
        with urllib.request.urlopen(MIRROR + urllib.parse.quote(row["file"])) as answer:
            path.write_bytes(answer.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != row["sha256"]:
        sys.exit(f"{row['file']}: sha256 {digest}, expected {row['sha256']}")
    return path


def fit(row: dict[str, str], cache: Path) -> str:
    """Fit one film into data/films/fits/<id>.npz and return its score line."""
    out = ROOT / "data/films/fits" / f"{row['id']}.npz"
    run = subprocess.run(["uv", "run", "epm2mod", "lut", "convert", str(fetch(row, cache)), "-o", str(out), "--json"],
                         cwd=ROOT, capture_output=True, text=True)
    doc = json.loads(run.stdout)
    if not doc["ok"]:
        sys.exit(f"{row['id']}: {doc['error']}")
    every = next(r for r in doc["regions"] if r["label"] == "All colors")
    return f"{row['id']:<18} {doc['grade']:<12} {every['mean']:.2f} / {every['p95']:.2f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=ROOT / ".local/haldclut")
    ap.add_argument("ids", nargs="*")
    args = ap.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(SOURCES.open(), delimiter="\t"))
    rows = [r for r in rows if not args.ids or r["id"] in args.ids]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for line in pool.map(lambda r: fit(r, args.cache), rows):
            print(line)


if __name__ == "__main__":
    main()
