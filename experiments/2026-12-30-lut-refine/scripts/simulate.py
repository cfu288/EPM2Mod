"""`lut refine` on the 12 test LUTs at full size with two made-up cameras. No camera needed.

    python experiments/2026-12-30-lut-refine/scripts/simulate.py readings.pkl JOBS

"run 12": the model plus, for each patch of each LUT, the miss measured on the real camera on 2026-12-15, held constant
when the settings change. "strong": saturation 8 % and exposure 4 % above the model."""
import pickle, sys, tempfile
from pathlib import Path
from unittest import mock
import numpy as np
sys.path.insert(0, "cli/tests/component"); sys.path.insert(0, "cli/tests")
import test_lutcheck as made_up
from epm2mod import lutcheck, lutfit, lutrefine

if __name__ == "__main__":
    D = pickle.load(open(sys.argv[1], "rb")); model, tables = D["model"], D["tables"]
    rows = [r for r in D["rows"] if r["family"] == "luts"]
    M = lutfit.load_model(model, tables); U = np.array(model["patches"]["u"], float).reshape(-1, 3)
    natural = np.where(np.isfinite(D["natural"]), D["natural"], np.array(model["patches"]["jpg"], float).reshape(-1, 3))
    settings = lutfit.load_settings(Path("data/films/lut-fit-settings.json"))
    miss = [np.nan_to_num(lutfit.measured_offset(M, r["fit"], r["rgb"], U)) for r in rows]
    luts_dir = Path("web/packages/ui/src/test/luts")
    names = [s for s, _ in lutcheck.TEST_FITS] if isinstance(lutcheck.TEST_FITS[0], (tuple, list)) else list(lutcheck.TEST_FITS)
    strong = {**model, "satPerGain": model["satPerGain"] * 1.08, "K": model["K"] * 1.04}

    def measured(fit, i):
        p = np.stack(lutfit.render_pre(M, fit["G"], fit["gain"] * M["satPerGain"], fit["S"], fit["H"], fit["P"], U[:, 0], U[:, 1], U[:, 2]), 1) + miss[i]
        return np.clip(np.stack(lutfit.chroma_stored(p[:, 0], p[:, 1], p[:, 2], fit["cb"], fit["cr"]), 1), 0, 255)

    for name, camera in (("run 12", measured), ("strong", lambda fit, i: lutcheck.predict(fit, strong, tables))):
        fits = {}
        def pack(slots):
            fits.clear(); fits.update({s.art: s for s in slots}); return b""
        def develop(_, number):
            out = [made_up.jpeg(natural)] * lutcheck.JPEGS
            for art, s in fits.items(): out[art] = made_up.jpeg(camera(lutcheck.stages(s.fit), order[s.name]))
            return out
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lutcheck, "pack", pack):
            luts = lutrefine.luts_of([luts_dir / f"{n}.cube" for n in names], Path(tmp))
            order = {f"LUT {i + 1}": i for i in range(len(luts))}
            got = lutrefine.refine(luts, model, tables, settings, made_up.LAYOUT, develop, 3, int(sys.argv[2]), lambda *_: None)
        first = [r.rounds[0].measured for r in got]; last = [r.rounds[r.kept - 1].measured for r in got]
        print(f"camera '{name}': median error {np.median(first):.2f} -> {np.median(last):.2f}")
        for n, r in zip(names, got):
            print(f"  {n:22s} kept {r.kept} of {len(r.rounds)}: " + ", ".join(f"{x.measured:.2f} (predicted {x.predicted:.2f})" for x in r.rounds), flush=True)
