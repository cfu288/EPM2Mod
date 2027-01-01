"""The change from the shipped fits, over the LUTs that chance does not move (RUN.md leaves out Superia 200 XPRO and PX-70 Cold 5).

    python summary.py OUT.judged.pkl        the file that fits.py judge writes; negative is better"""
import pickle, sys
import numpy as np
d = pickle.load(open(sys.argv[1], "rb")); T, names = d["table"], d["names"]; assert len(T) == 24; rng = np.random.default_rng(0); keep = np.array([i not in (16, 19) for i in range(24)]); unseen = keep & (np.arange(24) >= 12); OLD, CAM, CAM_NEW = "shipped fit", "shipped fit, in the camera", "shipped weights, new model, in the camera"
get = lambda n, k="score": np.array([T[i][n][k] for i in range(24)])


def line(v, at):
    who = np.flatnonzero(at)[v[at].argmax()]; v = v[at]; b = v[rng.integers(0, len(v), (20000, len(v)))].mean(1); return f"{v.mean():+.3f} (95 % range {np.percentile(b, 2.5):+.3f} to {np.percentile(b, 97.5):+.3f}), better for {(v < 0).sum()} of {len(v)}, worst {v.max():+.2f} {names[who]}, best {v.min():+.2f}"


for n in T[0]:
    if n not in (OLD, CAM, CAM_NEW): print(f"{n}\n  all 22    {line(get(n) - get(OLD), keep)}\n  unseen 10 {line(get(n) - get(OLD), unseen)}\n  photos where it differs visibly from the shipped fit: {np.mean([(d['between'][i][n] > 1.25).mean() for i in np.flatnonzero(keep)]):.0%}")
print("\ncandidate rms by group, mean CIEDE2000"); [print(f"  {k:18s} {get(OLD, k)[keep].mean():.2f} -> {get('rms', k)[keep].mean():.2f}  {line(get('rms', k) - get(OLD, k), keep)}") for k in T[0][OLD] if k != "score"]
a, b = get(CAM_NEW) - get(CAM), get(CAM_NEW, "mean00") - get(CAM, "mean00"); print("\nin the camera, fits of the new model against the shipped ones\n  photo score", line(a, keep), "\n  mean CIEDE2000 with the same weights", line(b, keep), "\n  both agree which fit is better for", ((a < 0) == (b < 0))[keep].sum(), "of 22")
r = lambda x: np.argsort(np.argsort(x)); print("  photo score, prediction against camera: rank correlation %.2f, mean %.2f and %.2f" % (np.corrcoef(r(get(CAM)), r(get(OLD)))[0, 1], get(OLD)[keep].mean(), get(CAM)[keep].mean()))
