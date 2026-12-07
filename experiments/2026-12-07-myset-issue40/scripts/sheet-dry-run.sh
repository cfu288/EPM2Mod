#!/usr/bin/env bash
# sheet-dry-run.sh IMAGE.BIN STATE: the camera sheet (NOTES.md section 10) in the boot lab with a card and Debug Log On,
# one screenshot per sheet step and the decoded log. Research code. STATE: English, P, no Myset saved.
# The live control opens at the item used last (Picture Mode after step 3).
# Output: build/emu/out/sheet-1 (screenshots, named by step), build/emu/sheet/ (card, log.json, timeline.txt).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd); cd "$ROOT"
img=$1 st=$2
L=experiments/2026-12-06-myset-button-4/scripts/lab.sh
D3="DOWN DOWN DOWN"; D4="$D3 DOWN"; D5="$D4 DOWN"; D6="$D5 DOWN"; D9="$D5 $D4"; U7="UP UP UP UP UP UP UP"
CM="MENU RIGHT OK $D3 RIGHT"                   # SETUP, the gears tab (Custom Menu), A
W="w:1500"; T="tag:9954 user:2+9+39+43+85+91+111+132+133+384+385+623"
out=build/emu/sheet; rm -rf "$out"; mkdir -p "$out/card"
LV="MENU MENU"                                 # from a Custom Menu group's list or a menu list to live view
S1="$CM $D9 RIGHT $D5 DOWN RIGHT DOWN OK shot:01a-debug-log-on $LV shot:01b-lv MENU RIGHT OK $D5 RIGHT $D5 shot:01c-firmware-row OK shot:01d-firmware $LV shot:01e-lv"
S2="$CM DOWN RIGHT RIGHT RIGHT $U7 shot:02a-myset1 OK $D6 RIGHT DOWN shot:02b-on OK shot:02c-rows MENU $LV shot:02d-lv"
S3="MENU DOWN shot:03a-mode-a OK $W OK UP RIGHT RIGHT RIGHT RIGHT RIGHT shot:03b-art1 OK $W shot:03c-lv"
S4="UP RIGHT RIGHT shot:04a-ev OK LEFT RIGHT RIGHT UP UP shot:04b-af OK UP INFO RIGHT RIGHT shot:04c-hi INFO LEFT shot:04d-sh OK $W shot:04e-lv"
S5="$CM $D6 RIGHT $D3 RIGHT RIGHT shot:05a-shift UP UP shot:05b-a2 OK shot:05c-back MENU $LV shot:05d-lv"
S6="MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT shot:06a-set OK shot:06b-saved $LV shot:06c-lv $T"
S7="UP LEFT LEFT LEFT shot:07a-ev OK LEFT LEFT LEFT DOWN DOWN shot:07b-af OK UP INFO LEFT LEFT shot:07c-hi INFO RIGHT RIGHT shot:07d-sh OK $W OK LEFT LEFT LEFT LEFT LEFT shot:07e-natural OK $W OK DOWN RIGHT shot:07f-sunny OK $W MENU UP UP shot:07g-mode-m OK $W shot:07h-lv"
S8="MENU RIGHT OK RIGHT DOWN OK DOWN DOWN RIGHT OK shot:08a-saved $LV shot:08b-lv $T"
S9="MENU RIGHT RIGHT RIGHT shot:09a-entry OK $W shot:09b-myset1 $T"
S10="MENU shot:10a-cursor OK $W shot:10b-left $T"
S11="MENU RIGHT RIGHT RIGHT DOWN shot:11a-entry OK $W shot:11b-myset2 $T MENU OK $W shot:11c-left $T"
S12="key:CUSTOM2 w:900 shot:12a-fn-on $T key:CUSTOM2 w:900 shot:12b-fn-off $T"
S13="MENU RIGHT OK RIGHT DOWN OK DOWN DOWN OK UP shot:13a-yes OK shot:13b-sm1 MENU shot:13c-lv $T"
CARD=$out/card CARDOUT=$out/card $L "$img" "$st" - sheet-1 $S1 $S2 $S3 $S4 $S5 $S6 $S7 $S8 $S9 $S10 $S11 $S12 $S13 key:POWER w:2500 \
  | grep -v "^done" | cut -c1-220
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run python "$HERE/read_myset_log.py" "$out/log.json" > "$out/timeline.txt" || true
