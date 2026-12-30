"""Made-up JPEGs of the normal RAW and a coverage RAW through read_run: the colours come back.   python test_read.py KIT"""
import os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import cover, reader
from simulate_jpeg import develop
kit = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    want = {}
    for name, layout in (("cover-01", "cover-01.npz"), ("normal-0", "normal-0.npz")):
        L = reader.layout_of(kit / layout); want[name] = L, np.clip(cover.natural(L.raw * L.wb), 0, 255).round(); jpeg = develop(kit / layout.replace("npz", "ORF")); (Path(tmp) / name).mkdir()
        for i in range(13): (Path(tmp) / name / f"{i:02d}.jpg").write_bytes(jpeg)
    subprocess.run([sys.executable, "read_run.py", kit, tmp, "8"], check=True)
    for name, (L, c) in want.items():
        got = np.load(Path(tmp) / "read" / f"{name}.npz")["rgb"]; use = ~np.isin(L.kind, (0, 20, 29)); seen = np.isfinite(got[5][:, 0]) & use; miss = np.abs(got[5] - c)[seen].mean()
        print(name, got.shape, f"read {seen.sum()} of {use.sum()}, mean miss {miss:.2f} codes"); assert seen.sum() > .97 * use.sum() and miss < 1
