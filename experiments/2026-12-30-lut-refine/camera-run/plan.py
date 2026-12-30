"""Write KIT/plan-main.json: the batches, with the sha256 of each file.   python plan.py KIT

cover-24 is held out: its colours fit nothing. PB130001 in the middle and at the end is the link to the past scores, and shows drift;
the pilot has its batch with pack-00 (old-00). The normal RAWs use the held-out settings, each setting on two of the RAWs."""
import hashlib, json, sys
from pathlib import Path
kit = Path(sys.argv[1]); sha = lambda n: hashlib.sha256((kit / n).read_bytes()).hexdigest()
def batch(name, raw, layout, pack): return dict(name=name, raw=raw, raw_sha=sha(raw), layout=layout, layout_sha=sha(layout), pack=pack, pack_sha=sha(pack))
old = lambda name, n: batch(name, "PB130001.ORF", "pb130001-layout.json", f"pack-{n:02d}.bin")
cover = lambda n: batch(f"cover-{n:02d}", f"cover-{n:02d}.ORF", f"cover-{n:02d}.npz", f"pack-{n:02d}.bin")
raws = len(list(kit.glob("normal-?.ORF"))); pairs = [(i % raws, (i + (raws == 5) * (i // 5)) % 5) for i in range(10)]
assert raws <= 10 and len(set(pairs)) == 10, "each setting needs two different RAWs"
normal = [batch(f"normal-{i}", f"normal-{r}.ORF", f"normal-{r}.npz", f"pack-h{h}.bin") for i, (r, h) in enumerate(pairs)]
plan = [*map(cover, range(13)), old("old-12", 12), *map(cover, range(13, 25)), *normal, old("old-00-again", 0)]
(kit / "plan-main.json").write_text(json.dumps(plan, indent=1)); print(len(plan), "batches,", round(len(plan) * 197 / 3600, 1), "h at 197 s per batch")
