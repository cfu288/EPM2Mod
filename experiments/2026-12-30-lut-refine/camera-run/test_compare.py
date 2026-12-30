"""The comparison's score on made-up cameras: python test_compare.py KIT     (KIT with fits.pkl and the plan)

The first camera is the new model: a forecast. For the others, the error against each LUT is made up: each picture is the LUT's target, moved in lightness by a known amount. So the right verdict is known."""
import contextlib, io, json, pickle, sys, tempfile
from pathlib import Path
import numpy as np
import compare, new_model
from epm2mod import lutcheck, lutfit as lf
kit = Path(sys.argv[1]); rows = pickle.load(open(kit / "fits.pkl", "rb")); natural = json.loads((kit / "natural.json").read_text()); tables = compare.firmware(); n = len(rows)
assert sorted((p, a) for p, a, _, _ in compare.slots(n)) == [(p, a) for p in range(n // 6) for a in range(1, 13)] and len({(i, new) for *_, i, new in compare.slots(n)}) == 2 * n


def run(picture):
    """The verdict when ``picture(LUT, model, u, target)`` is the camera."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "read").mkdir()
        for b in json.loads((kit / "plan-compare.json").read_text()):
            L = np.load(kit / b["layout"]); u = L["raw_rgb"] * L["WB"]; rgb = np.zeros((13, len(u), 3)); rgb[:] = [natural.get(" ".join(map(str, r)), (np.nan,) * 3) for r in L["raw_rgb"].astype(int)]      # the real Natural
            for p, art, i, new in compare.slots(n):
                if p == int(b["pack"][8]): rgb[art] = np.where(np.isfinite(rgb[0]), picture(i, new, u, np.nan_to_num(rgb[0])).clip(0, 255).round(), np.nan)
            np.savez(Path(tmp) / "read" / f"{b['name']}.npz", rgb=rgb)
        return compare.score(kit, Path(tmp))


camera = lambda i, new, u, _: new_model.predict(lutcheck.stages(rows[i][("old", "new")[new]]), u, compare.model, tables)
print("== the camera is the new model"); first = run(camera)
def refused(picture):
    try: run(picture)
    except SystemExit as error: print("== refused:", str(error)[:150]); return True
assert refused(lambda i, new, *a: camera(i, 1 - new, *a)), "swapped pairs must be refused"
def moved(by):
    """Cameras whose error against the LUT is known: the target, darker by by(LUT, model) codes."""
    return lambda i, new, u, nat: lf.target_rgb(rows[i]["cube"], nat.astype(float)) - by(i, new)
def verdict(by):
    compare.CHECK = False                                  # these pictures show no fit
    try:
        with contextlib.redirect_stdout(io.StringIO()): return run(moved(by))
    finally: compare.CHECK = True
for what, by, want in (("new better", lambda i, new: 3 - new, "ship"), ("the same", lambda i, new: 3, "about the same"), ("new worse", lambda i, new: 3 + new, "do not ship"), ("better, but one LUT much worse", lambda i, new: 3 - new + 6 * (new and i == 5), "do not ship")):
    print("==", what); got = verdict(by); assert got == want, (what, got)
print("all right; with the new model as the camera the verdict is:", first)
