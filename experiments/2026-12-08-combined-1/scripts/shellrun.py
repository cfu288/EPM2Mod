"""Run shellrun.mjs on a firmware image: boot the boot lab, type shell lines, press keys, keep the card.

    uv run python experiments/2026-12-08-combined-1/scripts/shellrun.py IMAGE.BIN OUTDIR LINE...

Research code (experiments/2026-12-08-combined-1/NOTES.md). The first LINE is usually `:` (S_SHELL passes lines to
U_SHELL); `@press KEY`, `@wait MS` are lab actions. Env as shellrun.mjs: E101_STATE, E101_CARD, CARDOUT, BOOTMS,
CMDMS. The report lines go to stdout.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "emulator"))
import emuenv  # noqa: E402

image, out, *lines = sys.argv[1:]
env = emuenv.tool_env(image)
sys.exit(subprocess.run(emuenv.tool_command(os.path.join(HERE, "shellrun.mjs"), [out, *lines]), env=env).returncode)
