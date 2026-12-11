"""liveframes.py OUT [N]: run `epm2mod camera live --frames N --out OUT` (N default 30) through the cable helper.

The Mac's cable helper runs only camera scripts and tracked probe programs; this program is the probe form of the
command, so the first camera test of build usb-tools-1 needs no hand step.
"""

import sys

from epm2mod.cli import main

out = sys.argv[1]
count = sys.argv[2] if len(sys.argv) > 2 else "30"
sys.exit(main(["camera", "live", "--frames", count, "--out", out]))
