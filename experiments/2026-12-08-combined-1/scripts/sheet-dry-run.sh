#!/usr/bin/env bash
# sheet-dry-run.sh IMAGE.BIN STATE: the Myset steps of the combined-1 camera sheet (NOTES.md section 9) in the boot lab
# with a card and Debug Log On, one screenshot per step part, and the decoded log read by read_myset_log.py. Research
# code, after experiments/2026-12-07-myset-issue40/scripts/sheet-dry-run.sh. STATE: English, P, no Myset saved.
# Output: build/emu/out/c1-sheet (screenshots), build/emu/c1-sheet/ (card, log.json, timeline.txt).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd); cd "$ROOT"
img=$1 st=$2
L=experiments/2026-12-06-myset-button-4/scripts/lab.sh
D3="DOWN DOWN DOWN"; D6="$D3 $D3"
CM="MENU RIGHT OK $D3 RIGHT"                   # SETUP, the gears tab (Custom Menu), A
W="w:1500"; T="tag:9954 user:43+111+442"; LV="MENU MENU"
N=${NAME:-c1-sheet}; out=build/emu/$N; rm -rf "$out"; mkdir -p "$out/card"
R="$CM DOWN shot:r1-b RIGHT RIGHT shot:r2-bf $D6 shot:r3-row RIGHT DOWN shot:r4-on OK shot:r5-rows MENU $LV shot:r6-lv"
M1="MENU DOWN shot:a1-mode-a OK $W MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT shot:a2-set OK shot:a3-saved $LV shot:a4-lv $T"
M2="MENU DOWN DOWN shot:b1-mode-m OK $W MENU RIGHT OK RIGHT DOWN OK DOWN DOWN RIGHT shot:b2-set OK shot:b3-saved $LV shot:b4-lv $T"
E1="MENU RIGHT RIGHT RIGHT shot:c1-entry OK $W shot:c2-myset1 $T"
E2="MENU shot:d1-cursor OK $W shot:d2-left $T"
E3="MENU RIGHT RIGHT RIGHT DOWN shot:e1-entry OK $W shot:e2-myset2 $T MENU OK $W shot:e3-left $T"
CARD=$out/card CARDOUT=$out/card $L "$img" "$st" - $N $R $M1 $M2 $E1 $E2 $E3 key:POWER w:2500 | grep -v "^done" | cut -c1-220
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run python experiments/2026-12-07-myset-issue40/scripts/read_myset_log.py "$out/log.json" > "$out/timeline.txt" || true
