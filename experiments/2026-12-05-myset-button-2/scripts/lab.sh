#!/usr/bin/env bash
# lab.sh IMAGE.BIN STATE_IN.json OUTDIR STEP...: one boot-lab run of the Myset probe with the stand-in for start
# check 15 (NOTES.md of 2026-12-04-myset-latch, section 1). Research code.
#   OM_EMU_DIR  the om-emu checkout when the submodule emulator/om-emu is not initialised
#   TRACE, STACK, GUILOG, STATE_OUT, SETD0 (more stand-ins, comma-separated) pass through to latchprobe.mjs
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
export SETD0=7ecd1d9f:1${SETD0:+,$SETD0}
exec "$ROOT/tools/node.sh" node "$ROOT/experiments/2026-12-04-myset-latch/scripts/latchprobe.mjs" "$@"
