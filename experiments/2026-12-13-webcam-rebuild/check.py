"""Judge a webcam session report against DESIGN.md section 1: one line per requirement, exit 1 if one fails.

    uv run python experiments/2026-12-13-webcam-rebuild/check.py REPORT.json
"""

import json
import sys

from epm2mod.camwebcam import verdicts

report = json.load(open(sys.argv[1]))
results = verdicts(report)
for rid, ok, what in results:
    print(f"{rid} {'PASS' if ok else 'FAIL'}: {what}")
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
