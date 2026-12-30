"""Read every picture of a run once:  python read_run.py KIT RUN JOBS     writes RUN/read/BATCH.npz (rgb and ycc: 13 pictures, patches, 3 channels)"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import reader
kit, run = Path(sys.argv[1]), Path(sys.argv[2])
def one(job): L, d = reader.layout_of(kit / job[1]), (run / job[0] / f"{job[2]:02d}.jpg").read_bytes(); return *reader.read(d, L), reader.read(d, L, mode="YCbCr")[0]
if __name__ == "__main__":
    (run / "read").mkdir(exist_ok=True); todo = {b["name"]: b["layout"] for p in kit.glob("plan-*.json") for b in json.loads(p.read_text()) if (run / b["name"]).is_dir() and not (run / "read" / f"{b['name']}.npz").exists()}
    with ProcessPoolExecutor(int(sys.argv[3])) as pool: got = list(pool.map(one, [(n, l, i) for n, l in todo.items() for i in range(13)]))
    for k, n in enumerate(todo):
        rgb, spread, ycc = (np.array(v, np.float32) for v in zip(*got[13 * k:13 * k + 13])); np.savez_compressed(run / "read" / f"{n}.npz", rgb=rgb, spread=spread, ycc=ycc); print(n, f"{np.nanmean(spread > 6):.2%} of the patches uneven")
