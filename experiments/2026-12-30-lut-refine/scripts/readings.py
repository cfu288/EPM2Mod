"""Collect the stored camera readings of PB130001 into one file: per filter its stages, the camera's colour of each model
patch, and its family. Run from the repository root:

    uv run python experiments/2026-12-30-lut-refine/scripts/readings.py REPO_WITH_LOCAL_FILES OUT.pkl

Families: films (the 31 film simulations of the convergence round, 2026-11-21, no 12-region table; their first round fitted
the shipped model), luts (the 12 test LUTs of the camera check of 2026-12-15) and rawtherapee (12 HaldCLUTs, 2026-12-17).
The luts and rawtherapee readings never fitted a model."""
import json, pickle, sys
from pathlib import Path
import numpy as np
from epm2mod import container, lutcheck, lutcmd, lutfit, testraw

repo, out = Path(sys.argv[1]), sys.argv[2]
D = Path("data/films")
L = testraw.load_layout(D / "pb130001-layout.json")
model = json.loads((D / "lut-model.json").read_text())
tables = lutfit.firmware_tables(container.parse(next((repo / "firmware/stock/E-PM2").glob("*1600*")).read_bytes()).blocks[0].payload)
pos = {tuple(p): i for i, p in enumerate(L.pos[L.model].tolist())}
rows = []
OLD = repo / "experiments/2026-11-09-film-portra/out"
cat = json.loads((D / "catalogue.json").read_text())["films"]
for f in cat:
    r = OLD / "mock" / f"read_OFF2_{f['id']}.npz"
    fit = D / "fits" / Path(f["fit"]).name.replace("trix-n3", "trix-n2")
    if not r.exists() or not fit.name.endswith("-n2.npz"):
        print("skipped", f["id"], fit.name, r.exists()); continue
    z, J = np.load(r), np.full((len(pos), 3), np.nan)
    ok = np.isfinite(z["jpg"][:, 0]) & (z["spread"] < 3)
    for p, c, good in zip(z["pos"].tolist(), z["jpg"], ok):
        if good and tuple(p) in pos: J[pos[tuple(p)]] = c
    rows.append(dict(family="films", name=f["id"], fit=lutcheck.stages(dict(np.load(fit))), rgb=J, cube=None))
runs = repo / ".local/lut-runs"
jp = lutcheck.load_jpegs(runs / "run12-jpegs"); natural = testraw.read(jp[0], L)[L.model]
for s in lutcheck.test_slots(Path("web/packages/ui/src/test/luts"), D / "lut-check"):
    rows.append(dict(family="luts", name=s.name, fit=lutcheck.stages(s.fit), rgb=testraw.read(jp[s.art], L)[L.model], cube=s.cube))
jp = lutcheck.load_jpegs(runs / "rawtherapee-films-042c")
print("Natural of the two runs differs by at most", np.nanmax(abs(testraw.read(jp[0], L)[L.model] - natural)))
RT = "time-zero px-100-cold px-70 soft-warming edgy-ember polachrome fuji-160c elite-color-400 crisp-winter futuristic-bleak moonlight smokey".split()
for art, n in enumerate(RT, 1):
    cube = lutcmd.read_file(repo / ".local/haldclut" / f"{n}.png", True)[0]
    rows.append(dict(family="rawtherapee", name=n, fit=lutcheck.stages(dict(np.load(D / "fits" / f"{n}.npz"))), rgb=testraw.read(jp[art], L)[L.model], cube=cube))
for r in rows:
    d = lutcheck._de(lutcheck._lab(r["rgb"]), lutcheck._lab(lutcheck.predict(r["fit"], model, tables)))
    print(f"{r['family']:12s} {r['name']:20s} {np.nanmean(d):.3f}  unread {int(np.isnan(d).sum())}")
pickle.dump(dict(rows=rows, natural=natural, model=model, tables=tables), open(out, "wb"))
