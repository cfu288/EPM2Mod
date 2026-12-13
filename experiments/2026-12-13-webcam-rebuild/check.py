"""Judge a webcam session report against DESIGN.md section 1: one line per requirement, exit 1 if one fails.

    uv run python experiments/2026-12-13-webcam-rebuild/check.py REPORT.json [MIN_SECONDS]

MIN_SECONDS (default 1000) is the run length W4 needs; a short restart probe passes 150. The gap of each planned
restart is printed too.
"""

import json
import sys

from epm2mod.camwebcam import verdicts

report = json.load(open(sys.argv[1]))
results = verdicts(report, float(sys.argv[2]) if len(sys.argv) > 2 else 1000.0)
served = [row[2] for row in report["frames"]]
for at in report["restarts"]:
    around = [b - a for a, b in zip(served, served[1:]) if a <= at <= b + 10]
    print(f"restart at {at:.1f} s: gap {max(around, default=0):.2f} s")
for rid, ok, what in results:
    print(f"{rid} {'PASS' if ok else 'FAIL'}: {what}")
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
