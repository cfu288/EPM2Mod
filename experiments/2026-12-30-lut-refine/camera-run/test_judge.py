"""The judge on made-up pilots: it must name the size that the blending allows, and refuse a fault of the place.   python test_judge.py KIT"""
import json, subprocess, sys, tempfile
from pathlib import Path
from simulate_jpeg import develop
kit = Path(sys.argv[1]).resolve(); plan = json.loads((kit / "plan-pilot2.json").read_text())
for what, kw, status in (("blending as in the first pilot", dict(blur=6), 0), ("wide blending", dict(blur=11), 0), ("no blending", dict(blur=.5), 1), ("a tint in one third", dict(blur=6, tint=3), 1)):
    with tempfile.TemporaryDirectory() as tmp:
        for b in plan:
            (Path(tmp) / b["name"]).mkdir(); j = develop(kit / b["raw"], **kw)
            for n in range(13): (Path(tmp) / b["name"] / f"{n:02d}.jpg").write_bytes(j)
        r = subprocess.run([sys.executable, "judge_pilot.py", kit, tmp], capture_output=True, text=True); print("==", what, "exit", r.returncode, "\n" + (r.stdout or r.stderr[-1500:]), flush=True); assert r.returncode == status, what
