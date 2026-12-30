"""The second pilot's RAWs: the same colours in patches of 32 to 128 px, next to similar and to very different colours, at three places.

    python pilot2.py KIT DONOR PACK     writes KIT/sizes-a.ORF, sizes-b.ORF, their layouts, PACK as pack-00.bin, and plan-pilot2.json

Each RAW has 10 colours. In each third of the frame, every colour stands in every size inside three frames of 32 px: a similar colour, a
saturated one far away (another one in each third), and black or white. 32 px is the control: the first pilot showed that it blends, so it must fail here too.
The layout has one entry per tested patch: ``size``, ``colour`` (0 to 19), ``around`` (0 similar, 1 saturated, 2 black or white), ``third``."""
import hashlib, json, shutil, sys
from pathlib import Path
import numpy as np
import cover, orf
from epm2mod import lutfit as lf

CELL, FRAME, SIZES, SEED = 16, 2, (128, 96, 80, 64, 48, 32), 20270101      # FRAME: cells of 16 px on each side
ROWS, COLS = (orf.H - orf.Y0) // CELL, (orf.W - orf.X0 - 16) // CELL
TOP, LEFT = -(-(orf.CROP_Y - orf.Y0) // CELL), -(-(orf.CROP_X - orf.X0) // CELL)
COLOURS = [*((t,) * 3 for t in (.08, .35, .5, .65, .8, 1.0)), (.42, .3, .24), (.72, .6, .53), (.35, .45, .2), (.5, .6, .78),
           *(tuple(h if on else l for on in c) for h, l, cs in ((.75, .15, ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (0, 1, 1), (1, 0, 1))), (.4, .06, ((1, 0, 0), (0, 0, 1), (1, 0, 1), (0, 1, 0)))) for c in cs)]
raw_of = lambda t: np.round(cover.even(np.array(t, float)) / orf.WB).astype(int)
FAR = [raw_of([.93 if on else .02 for on in c]) for c in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (0, 1, 1), (1, 0, 1))]; ENDS = [raw_of((0, 0, 0)), raw_of((1, 1, 1))]


def farthest(raw, among, nth=0):
    d = np.linalg.norm(cover.lab(np.array(among) * orf.WB) - cover.lab(raw[None] * orf.WB), axis=1); return among[int(np.argsort(-d)[nth])]


def make(kit, donor, name, numbers, rng):
    red = np.round(np.array([3600, 150, 150]) / orf.WB).astype(int); grid = np.tile(red, (ROWS, COLS, 1)); out = []; width = (COLS - 2 * LEFT) // 3
    for third in range(3):
        shelves = []
        for size in SIZES:
            cell = size // CELL + 2 * FRAME; todo = [(size, n, a) for n in numbers for a in range(3)]; rng.shuffle(todo); fit = width // cell
            shelves += [(cell, todo[i:i + fit]) for i in range(0, len(todo), fit)]
        rng.shuffle(shelves); y = TOP; assert sum(c for c, _ in shelves) <= ROWS - 2 * TOP, "the patches do not fit"
        for cell, shelf in shelves:
            for k, (size, n, a) in enumerate(shelf):
                x = LEFT + third * width + k * cell; own = raw_of(COLOURS[n]); s = size // CELL
                around = (own * .93).round().astype(int) if a == 0 else farthest(own, FAR, third) if a == 1 else farthest(own, ENDS)
                grid[y:y + cell, x:x + cell] = around; grid[y + FRAME:y + FRAME + s, x + FRAME:x + FRAME + s] = own
                out.append((y + cell / 2 - .5, x + cell / 2 - .5, size, n, a, third, *own))
            y += cell
    r, c = np.mgrid[0:ROWS, 0:COLS]; pos = np.stack([r.ravel(), c.ravel()], 1); R = grid.reshape(-1, 3); orf.write(kit / f"{name}.ORF", donor, CELL, pos, R); o = np.array(out)
    np.savez_compressed(kit / f"{name}.npz", pos=o[:, :2], size=o[:, 2].astype(int), colour=o[:, 3].astype(int), around=o[:, 4].astype(int), third=o[:, 5].astype(int), raw_rgb=o[:, 6:].astype(int), kind=np.full(len(o), 30), sid=np.full(len(o), -1),
                        P=CELL, X0=orf.X0, Y0=orf.Y0, NC=COLS, NR=ROWS, WB=orf.WB, M=np.array(lf.M5300).reshape(3, 3), grid=grid.astype(np.int16))
    print(name, len(o), "tested patches; scene stage idle:", orf.scene_stats(R)[1])


if __name__ == "__main__":
    kit = Path(sys.argv[1]); kit.mkdir(exist_ok=True); rng = np.random.default_rng(SEED); shutil.copy(sys.argv[3], kit / "pack-00.bin"); sha = lambda n: hashlib.sha256((kit / n).read_bytes()).hexdigest(); plan = []
    for i, name in enumerate(("sizes-a", "sizes-b")):
        make(kit, sys.argv[2], name, range(i, len(COLOURS), 2), rng); plan.append(dict(name=name, **{k: v for key, f in (("raw", f"{name}.ORF"), ("layout", f"{name}.npz"), ("pack", "pack-00.bin")) for k, v in ((key, f), (key + "_sha", sha(f)))}))
    (kit / "plan-pilot2.json").write_text(json.dumps(plan, indent=1))
