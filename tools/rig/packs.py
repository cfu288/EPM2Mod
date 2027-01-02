"""Compare the camera's film simulations before and after a firmware update.

    python packs.py stored FILE     write what the camera has now to FILE, or compare it with FILE when that exists

PYTHONPATH holds cli/src of this checkout. Exit status 1 = they differ.
"""

import hashlib
import json
import sys
from pathlib import Path

from epm2mod.camera import Camera
from epm2mod.paths import RepoPaths

if sys.argv[1:2] != ["stored"] or len(sys.argv) != 3:
    sys.exit(__doc__)
file = Path(sys.argv[2])
with Camera.connect(RepoPaths(Path(__file__).resolve().parents[2]), wait=60) as camera:
    camera.health()
    now = {
        "pack": hashlib.sha256(camera._look_pack()).hexdigest(),
        "menu": camera.looks(),
        "firmware": camera.firmware()[0],
    }
now = json.loads(json.dumps(now))  # as a file gives it back
print(json.dumps(now))
if not file.exists():
    file.write_text(json.dumps(now))
    sys.exit(0)
before = json.loads(file.read_text())
same = all(now[k] == before[k] for k in ("pack", "menu"))
print("the same film simulations" if same else f"other film simulations than before: {before}")
sys.exit(not same)
