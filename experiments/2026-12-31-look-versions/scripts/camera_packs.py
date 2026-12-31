"""The camera's stored look pack: load one, and compare it before and after a firmware update.

    python camera_packs.py load PACK BEFORE        load PACK and write the camera's own look pack to BEFORE, which must not exist
    python camera_packs.py stored FILE             the camera's look pack and ART menu: FILE is written, or compared when it exists

PYTHONPATH holds cli/src of this checkout."""
import hashlib, json, sys
from pathlib import Path
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]; REPO = RepoPaths(ROOT)
sha = lambda data: hashlib.sha256(data).hexdigest()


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


if __name__ == "__main__": sys.exit({"load": load, "stored": stored}[sys.argv[1]](*sys.argv[2:]))
