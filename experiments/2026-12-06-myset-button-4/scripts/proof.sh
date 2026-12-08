#!/usr/bin/env bash
# proof.sh IMAGE.BIN STATE NAME: the owner's kind of session in the boot lab, with Debug Log On and a card, and the
# decoded log. Research code. STATE is a state in build/emu/state/ with Fn Function = Myset1 (run with bash).
# Result: build/emu/out/NAME-1 and NAME-2 (screenshots), build/emu/NAME/EPM2LOG.BIN, log.json and timeline.txt.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 st=$2 name=$3
L=experiments/2026-12-06-myset-button-4/scripts/lab.sh
CM="MENU RIGHT OK DOWN DOWN DOWN RIGHT"                       # MENU, SETUP, Custom Menu, the list of groups at A
D4="DOWN DOWN DOWN DOWN"; D5="$D4 DOWN"; D9="$D5 $D4"
LOGON="$CM $D9 RIGHT $D5 DOWN RIGHT DOWN OK MENU MENU MENU MENU"      # J. Utility, Debug Log, On
SPOT="$CM $D4 RIGHT $D5 $D5 RIGHT DOWN RIGHT"                 # E. Exp/ISO, Spot Metering, Spot Hilight, its list
BACK="MENU MENU MENU MENU MENU"
TOGGLE="$SPOT DOWN OK $BACK"                                  # the list has two items and wraps: Off <-> On
SAVE1="MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT OK MENU MENU"   # Reset/Myset (below Card Setup with a card), Myset1, Set
RECALL1="MENU RIGHT OK RIGHT DOWN OK DOWN OK UP OK MENU"      # Reset/Myset, Myset1, Yes
FN="key:CUSTOM2 w:900"
out=build/emu/$name; rm -rf "$out"; mkdir -p "$out/card"
R="tag:9954 user:402+660 tags:6281"
# STATE has Spot Hilight Off. On, Off (the explicit write), save Myset1, On outside; press on, press off; press on,
# On inside, press off, press on; menu recall; power off with the Myset on; start; press off; MENU (a flush)
CARD=$out/card CARDOUT=$out/card $L "$img" "$st" "$name" "$name-1" $LOGON $TOGGLE $TOGGLE $SAVE1 $TOGGLE shot:00-before-any-press $R \
  $FN shot:01-press-on $R $FN shot:02-press-off $R \
  $FN $TOGGLE shot:03-on-set-inside $R $FN shot:04-press-off $R $FN shot:05-press-on $R \
  $RECALL1 shot:06-after-recall $R key:POWER w:2500 | grep -v "^done" | cut -c1-200
CARD=$out/card CARDOUT=$out/card $L "$img" "$name" - "$name-2" w:1500 shot:07-start-with-myset-on $R \
  $FN shot:08-press-off $R MENU w:1500 MENU w:500 key:POWER w:2500 | grep -v "^done" | cut -c1-200
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run python experiments/2026-12-06-myset-button-4/scripts/read_myset_log.py "$out/log.json" > "$out/timeline.txt"
uv run epm2mod log "$out/card/EPM2LOG.BIN" | sed -n 1,8p
