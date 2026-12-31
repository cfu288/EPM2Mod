"""The camera run of the look pack versions: make its kit, read the stored pack, and judge the photos.

    python camera_packs.py kit KIT                 no camera: 4 look packs, the RAW, and the plan that run_camera.py runs
    python camera_packs.py load PACK BEFORE        load PACK and write the camera's own look pack to BEFORE, which must not exist
    python camera_packs.py stored FILE             the camera's look pack and ART menu: FILE is written, or compared when it exists
    python camera_packs.py judge RUN level1|level2 no camera: exit status 1 when a photo is not as expected

PYTHONPATH holds cli/src of this checkout. ../../2026-12-30-lut-refine/camera-run/run_camera.py develops the photos and puts the camera back."""
import dataclasses, hashlib, json, shutil, sys
from pathlib import Path
from epm2mod.looks import lookfile, records
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]; REPO = RepoPaths(ROOT); RAW = "PB130001.ORF"; LAYOUT = "pb130001-layout.json"
sha = lambda data: hashlib.sha256(data).hexdigest()


def kit(out):
    out = Path(out); out.mkdir(parents=True); known = records.load(REPO); films = ("portra-400", "gold-200", "superia-400", "superia-reala", "natura-1600", "kodachrome", "ektachrome", "velvia-50", "vision3-500t", "fp-100c", "tri-x", "double-x")
    new = records.looks_of_choices(known, [f"ART{n}={f}" for n, f in enumerate(films, 1)], known.firmware[-1]); old = [dataclasses.replace(x, revision=0) for x in new]
    packs = {"1-old": old, "2-revision": new, "3-old-again": old, "4-table": [dataclasses.replace(x, revision=2, natural_regions=True) for x in new]}
    (out / RAW).write_bytes((ROOT / "emulator/testraw" / RAW).read_bytes()); shutil.copy(ROOT / "data/films" / LAYOUT, out)
    for name, looks in packs.items(): (out / f"{name}.bin").write_bytes(lookfile.pack(looks))
    (out / "plan-versions.json").write_text(json.dumps([{"name": n, **{k: v for key, file in (("raw", RAW), ("layout", LAYOUT), ("pack", f"{n}.bin")) for k, v in ((key, file), (key + "_sha", sha((out / file).read_bytes())))}} for n in packs], indent=1)); print("kit in", out); return 0


def load(pack, before):
    from epm2mod.camera import Camera
    with Camera.connect(REPO, wait=60) as camera, open(before, "xb") as kept: camera.health(); kept.write(camera._look_pack()); kept.flush(); camera.load_looks(Path(pack).read_bytes()); print(camera.looks())
    return 0


def stored(file):
    from epm2mod.camera import Camera
    with Camera.connect(REPO, wait=60) as camera: camera.health(); now = {"pack": sha(camera._look_pack()), "menu": camera.looks(), "firmware": camera.firmware()[0]}
    file = Path(file); print(json.dumps(now))
    if not file.exists(): file.write_text(json.dumps(now)); return 0
    before = json.loads(file.read_text()); same = all(now[k] == before[k] for k in ("pack", "menu")); print("ok   the same film simulations" if same else f"FAIL before: {before}", f"({before['firmware']} to {now['firmware']})"); return int(not same)


def judge(run, level):
    import numpy as np
    from PIL import Image
    read = lambda batch, n: np.asarray(Image.open(Path(run) / batch / f"{n:02d}.jpg").convert("RGB")).astype(int)
    level2, bad = {"level1": False, "level2": True}[level], 0
    for n in range(13):
        old = read("1-old", n); gap = {b: float(np.abs(read(b, n) - old).mean()) for b in ("2-revision", "3-old-again", "4-table")}; most = gap["3-old-again"] + .01  # 8-bit steps, on average
        changes = gap["4-table"] > most + .1; ok = gap["2-revision"] <= most and changes == (level2 and n not in (0, 11, 12))  # 0 is Natural; ART 11 and 12 are black and white
        bad += not ok; print("ok  " if ok else "FAIL", "Natural" if n == 0 else f"ART {n}", {k: round(v, 3) for k, v in gap.items()})
    return int(bad > 0)


if __name__ == "__main__": sys.exit({"kit": kit, "load": load, "stored": stored, "judge": judge}[sys.argv[1]](*sys.argv[2:]))
