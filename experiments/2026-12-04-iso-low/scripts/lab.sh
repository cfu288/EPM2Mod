#!/usr/bin/env bash
# lab.sh IMAGE.BIN STATE_IN STATE_OUT OUTDIR TOKEN...: one boot-lab run of probe.mjs. Research code.
# STATE_IN and STATE_OUT are names in build/emu/state/ ('-': an empty store, or no save). OUTDIR is a name in
# build/emu/out/. TOKEN = KEY (a press, then a wait of W ms, default 450), KEY=name (and a numbered screenshot), or a
# raw step with ':'. COUNT, TRACE, STACK, CARD, CARDOUT, SETD0, BOOTMS pass through to probe.mjs.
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
[ "$si" = - ] || si=$ST/$si.json
[ "$so" = - ] || export STATE_OUT=$ST/$so.json
"$ROOT/tools/node.sh" node "$ROOT/experiments/2026-12-04-iso-low/scripts/probe.mjs" "$img" "$si" "$od" "${steps[@]}" 2>&1 | grep -v "^state saved\|^poked" | cut -c1-"${COLS:-400}"
