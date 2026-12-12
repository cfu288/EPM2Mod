"""snapshot.py OUT.json: the probe form of `epm2mod camera snapshot OUT.json` for the cable helper (plain arguments)."""

import sys

from epm2mod.cli import main

sys.exit(main(["camera", "snapshot", sys.argv[1]]))
