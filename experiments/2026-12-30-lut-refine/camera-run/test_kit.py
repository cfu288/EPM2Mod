"""Checks of the kit without a camera: python test_kit.py KIT DONOR"""
import sys
from pathlib import Path
import numpy as np
import orf
kit, donor = Path(sys.argv[1]), Path(sys.argv[2])
for n in (48, 64, 80, 96):
    nr, nc, mk, inner, border = orf.cells(n); all_ = {tuple(x) for a in (mk, inner, border) for x in a}
    assert len(all_) == len(mk) + len(inner) + len(border) == nr * nc
    steps = abs(np.diff(np.array(orf.hilbert(nc, nr)), axis=0)).sum(1); assert steps.max() <= 2 and (steps > 1).mean() < .01, steps.max()
head = lambda p: (lambda d: d[:orf.strip_of(d)[0]])(Path(p).read_bytes())
for f in sorted(kit.glob("*.ORF")):
    if not f.with_suffix(".npz").exists(): continue             # PB130001.ORF, the donor
    d = np.load(f.with_suffix(".npz")); img = orf.read_raw(f) - orf.BLACK; p = int(d["P"])
    if "size" in d:                                         # the second pilot: each tested patch, whole
        for (r, c), s, v in zip(d["pos"], d["size"], d["raw_rgb"]):
            y, x = (int(orf.Y0 + (r + .5) * p - s / 2), int(orf.X0 + (c + .5) * p - s / 2)); w = img[y:y + s, x:x + s]; assert (w[::2, ::2] == v[0]).all() and (w[::2, 1::2] == v[1]).all() and (w[1::2, 1::2] == v[2]).all(), f
        print(f.name, "reads back:", len(d["size"]), "tested patches"); continue
    for ch, (y, x) in enumerate(((0, 0), (0, 1), (1, 1))):
        for off in (0, p - 2):                              # both corners of every patch hold the layout's value
            assert (img[orf.Y0 + d["pos"][:, 0] * p + y + off, orf.X0 + d["pos"][:, 1] * p + x + off] == d["raw_rgb"][:, ch]).all(), f
    a, b = bytearray(head(f)), bytearray(head(donor)); at = orf.strip_of(bytes(a))[2]
    a[at:at + 4] = b[at:at + 4]; assert a == b, "the header differs from the donor's in more than the strip's size"
    print(f.name, "reads back; the header is the donor's")
