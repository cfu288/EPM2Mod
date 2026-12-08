"""Put the camera run of NOTES.md §3 on the site: scene 1 in Nostalgic Neg., Classic Neg. and Bleach Bypass.

    uv run --group research python experiments/2026-12-07-scene1-films/scripts/publish.py \\
        --shots /path/to/epm2-tools/.local/site-photos /path/to/epm2-tools/build/fw-test/scene1-films

1. The folder holds one RAW Data Edit -> ART BKT run of P3290068: Natural, then ART 1 to 3 (the three films). Each
   frame has scene 1's capture time, WB Auto with Keep Warm Color Off and Fine compression, as batches 1 to 3 have;
   frames 2 to 4 name their film in ImageDescription.
2. The Natural frame against the scene-1 Natural of batches 1, 2 and 3 (mean ΔE2000 at 400 px, as the fuji-films
   analysis): each at most 0.47, the largest difference of the other eight scenes between batch 4 and batch 1
   (fuji-films NOTES.md §9). Else it stops and changes nothing.
3. Copies the four JPEGs to SHOTS/batch-5/, writes batch 5 into SHOTS/batches.json, runs web/scripts/film_photos.py,
   checks that scene 1 has the three films, runs the site check (tools/ci.sh web) and commits the photos.
"""

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
SCENE1 = "2026:03:29 14:45:20"
FILMS = {"nostalgic-neg": "Nostalgic Neg.", "classic-neg": "Classic Neg.", "bleach-bypass": "Bleach Bypass"}
LIMIT = 0.47
_fl = importlib.util.spec_from_file_location("fl", ROOT / "experiments/2026-11-09-film-portra/fit_look.py")
fl = importlib.util.module_from_spec(_fl)
_fl.loader.exec_module(fl)


def exif(files: list[Path]) -> list[dict]:
    out = subprocess.run(["exiftool", "-j", "-DateTimeOriginal", "-ImageDescription", "-WhiteBalance2",
                          "-CompressionFactor", "-PictureMode", *map(str, files)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def small(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    im.thumbnail((400, 400))
    return fl.srgb_to_lab(np.asarray(im, float).reshape(-1, 3))


def scene1_natural(folder: Path) -> Path:
    files = sorted(folder.glob("*.JPG"))
    return next(f for f, e in zip(files, exif(files)) if e.get("DateTimeOriginal") == SCENE1)  # a run's first frame


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path, default=ROOT / ".local/site-photos")
    ap.add_argument("--no-commit", action="store_true", help="stop before the site check and the commit")
    ap.add_argument("jpegs", type=Path)
    args = ap.parse_args()

    frames = sorted(args.jpegs.glob("*.JPG"))
    tags = exif(frames)
    assert len(frames) == 1 + len(FILMS), f"{len(frames)} JPEGs in {args.jpegs}, one run gives {1 + len(FILMS)}"
    for f, e in zip(frames, tags):
        assert e.get("DateTimeOriginal") == SCENE1, f"{f.name}: not P3290068 ({e.get('DateTimeOriginal')})"
        assert e.get("WhiteBalance2") == "Auto (Keep Warm Color Off)", f"{f.name}: WB {e.get('WhiteBalance2')}"
        assert e.get("CompressionFactor") == 4, f"{f.name}: compression {e.get('CompressionFactor')}, batches 1-3 have 4 (LF)"
        assert str(e.get("PictureMode", "")).startswith("Natural"), f"{f.name}: Picture Mode {e.get('PictureMode')}"
    names = [e.get("ImageDescription", "").strip() for e in tags[1:]]
    assert names == list(FILMS.values()), f"film names {names}, expected {list(FILMS.values())}"

    nat = small(frames[0])
    worst = 0.0
    for b in ("batch-1", "batch-2", "batch-3"):
        d = float(fl.de2000(nat, small(scene1_natural(args.shots / b))).mean())
        print(f"Natural against {b}: {d:.2f}")
        worst = max(worst, d)
    if worst > LIMIT:
        sys.exit(f"FAIL: {worst:.2f} > {LIMIT}; the run does not match batches 1 to 3, nothing changed")
    print(f"PASS: at most {worst:.2f}")

    dest = args.shots / "batch-5"
    dest.mkdir(exist_ok=True)
    for f in frames:
        shutil.copy2(f, dest / f.name)
    bfile = args.shots / "batches.json"
    batches = json.loads(bfile.read_text())
    batches["5"] = list(FILMS)
    bfile.write_text(json.dumps(batches, indent=1) + "\n")
    subprocess.run(["uv", "run", "python", "web/scripts/film_photos.py", "--shots", str(args.shots)], cwd=ROOT, check=True)
    scene1 = json.loads((ROOT / "web/apps/site/src/filmPhotos.json").read_text())[0]["looks"]
    assert set(FILMS) <= set(scene1), f"scene 1 lacks {set(FILMS) - set(scene1)}"
    print("scene 1:", len(scene1), "looks")
    if args.no_commit:
        return
    subprocess.run(["tools/ci.sh", "web"], cwd=ROOT, check=True)
    subprocess.run(["git", "add", "web/apps/site/public/films", "web/apps/site/src/filmPhotos.json"], cwd=ROOT, check=True)
    subprocess.run(["git", "commit", "-m", "feat(site): scene 1 in Nostalgic Neg., Classic Neg. and Bleach Bypass"],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
