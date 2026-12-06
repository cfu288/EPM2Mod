#!/usr/bin/env bash
# lab.sh IMAGE.BIN STATE_IN STATE_OUT OUTDIR TOKEN...: one boot-lab run of probe.mjs with the stand-in for start check
# 15 (experiments/2026-12-04-myset-latch/NOTES.md, section 1). Research code. STATE_IN and STATE_OUT are names in
# build/emu/state/ ('-': an empty store, or no save). OUTDIR is a name in build/emu/out/.
# TOKEN = KEY (a press, then a wait of W ms, default 450), KEY=name (and a numbered screenshot), or a raw step with ':'.
#   OM_EMU_DIR  the om-emu checkout when the submodule emulator/om-emu is not initialised
#   W, IDWATCH, WLOG, WATCHOUT, CARD, CARDOUT, OKHELD, TRACE, STACK, GUILOG, SETD0 pass through to probe.mjs
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
img=$1 si=$2 so=$3 od=$ROOT/build/emu/out/$4; shift 4
ST=$ROOT/build/emu/state; mkdir -p "$ST"
n=0; steps=()
for t in "$@"; do
  case $t in
    *:*) steps+=("$t");;
    *=*) n=$((n+1)); steps+=("key:${t%%=*}" "w:${W:-450}" "shot:$(printf %02d $n)-${t#*=}");;
    *) steps+=("key:$t" "w:${W:-450}");;
  esac
done
rm -rf "${od:?}"
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
export SETD0=7ecd1d9f:1${SETD0:+,$SETD0}
[ "$si" = - ] || si=$ST/$si.json
[ "$so" = - ] || export STATE_OUT=$ST/$so.json
"$ROOT/tools/node.sh" node "$ROOT/experiments/2026-12-06-myset-button-4/scripts/probe.mjs" "$img" "$si" "$od" "${steps[@]}" 2>&1 | grep -v "^state saved\|^poked" | cut -c1-"${COLS:-400}"
