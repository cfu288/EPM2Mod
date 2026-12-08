#!/usr/bin/env bash
# dpof.sh IMAGE.BIN NAME CARD STATE [STEP...]: playback with the photos of CARD in the boot lab, with the playback
# stand-ins of experiments/2026-12-04-iso-low/scripts/rawedit.mjs (scripts/playlab.mjs, every card file kept), then the STEPs (key:NAME[:MS], w:MS, shot:NAME).
# Research code (experiments/2026-12-08-combined-1/NOTES.md). Result: build/emu/NAME/shots/*.png and
# build/emu/NAME/card/ (the card's root after the run).
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 name=$2 card=$3 state=$4; shift 4
out=$ROOT/build/emu/$name; rm -rf "${out:?}"; mkdir -p "$out/card" "$out/root"
cp -r "$card/." "$out/root/"
E101_STATE=$ROOT/build/emu/state/$state.json E101_CARD=$out/root E101_RTC=2026-12-08T12:00:00 STANDIN=1 HIST=1 \
  SHOTS=$out/shots CARDOUT=$out/card emulator/emu-run "$img" \
  "$ROOT/experiments/2026-12-08-combined-1/scripts/playlab.mjs" w:500 key:PLAY w:3000 shot:00-play "$@" | grep -E '"end"' | cut -c1-300
