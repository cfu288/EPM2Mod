#!/usr/bin/env bash
# run.sh IMAGE.BIN STATE NAME CARDDIR [TOKEN...]: one lab session from a start: the row Run EPM2CMD.TXT set to On, MENU
# to live view, 12 s, the TOKENs, then MENU twice (a log flush) and power off. Research code.
# STATE is a state in build/emu/state/ (logon.sh makes one with Debug Log On).
# Result: build/emu/out/NAME/*.png, build/emu/NAME/card (the card's root after the run: EPM2CMD.LOG, EPM2LOG.BIN).
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 st=$2 name=$3 card=$4; shift 4
D9="DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN"; D6="DOWN DOWN DOWN DOWN DOWN DOWN"
out=build/emu/$name; rm -rf "$out"; mkdir -p "$out"; cp -r "$card/." "$out/card/" 2>/dev/null || mkdir -p "$out/card"
CARD=$out/card CARDOUT=$out/card experiments/2026-12-07-card-runner/scripts/lab.sh "$img" "$st" - "$name" \
  MENU=menu RIGHT OK DOWN DOWN DOWN RIGHT $D9 RIGHT $D6 DOWN=row RIGHT=picker DOWN=on OK=row-after \
  MENU=back1 MENU=back2 MENU=back3 MENU=live-view w:12000 shot:after-run "$@" MENU=menu-again MENU w:3000 key:POWER w:2500
