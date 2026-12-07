#!/usr/bin/env bash
# proof.sh IMAGE.BIN STATE NAME: a session with Debug Log On and a card in the boot lab, and the decoded log read by
# read_myset_log.py. Research code. STATE: English, P, no Myset saved. Myset1 in A with +0.7, Myset2 in M with 0.0;
# both chosen on the mode screen and left by it; Fn = Myset1 on and off; a menu recall; a power cycle in Myset2.
# Result: build/emu/NAME/ (EPM2LOG.BIN, log.json, timeline.txt) and build/emu/out/NAME-1, NAME-2.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd); cd "$ROOT"
. "$HERE/keys.sh"
img=$1 st=$2 name=$3
L=experiments/2026-12-06-myset-button-4/scripts/lab.sh
D4="DOWN DOWN DOWN DOWN"; D5="$D4 DOWN"; D9="$D5 $D4"
LOGON="$CM $D9 RIGHT $D5 DOWN RIGHT DOWN OK MENU MENU"            # J. Utility, Debug Log, On (with a card)
SAVEC="MENU RIGHT OK RIGHT DOWN OK"                                # Reset/Myset is below Card Setup with a card
savec() { local d=""; for i in $(seq 1 "$1"); do d="$d DOWN"; done; echo "$SAVEC$d RIGHT OK MENU MENU"; }
RECALL1="$SAVEC DOWN OK UP OK MENU"
W="w:1500"; FN="key:CUSTOM2 w:900"; R="tag:9954 user:2+43"
out=build/emu/$name; rm -rf "$out"; mkdir -p "$out/card"
CARD=$out/card CARDOUT=$out/card $L "$img" "$st" "$name" "$name-1" $LOGON $ROWON $FN1 \
  MENU DOWN OK $W $EV07 $(savec 1) MENU DOWN DOWN OK $W $EV0 $(savec 2) MENU UP UP UP OK $W $R \
  $IAUTO shot:01-iauto-myset1 OK $W shot:02-myset1 $R MENU OK $W $R \
  $IAUTO DOWN shot:03-iauto-myset2 OK $W $R MENU OK $W $R \
  $FN $R $FN $R $RECALL1 $R $IAUTO DOWN OK $W $R key:POWER w:2500 | grep -v "^done" | cut -c1-200
CARD=$out/card CARDOUT=$out/card $L "$img" "$name" - "$name-2" $W $R shot:04-start-myset2 MENU OK $W $R MENU w:1500 MENU w:500 \
  key:POWER w:2500 | grep -v "^done" | cut -c1-200
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run python "$HERE/read_myset_log.py" "$out/log.json" > "$out/timeline.txt"
uv run epm2mod log "$out/card/EPM2LOG.BIN" | sed -n 1,8p
