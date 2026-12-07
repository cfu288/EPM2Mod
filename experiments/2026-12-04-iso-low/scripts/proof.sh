#!/usr/bin/env bash
# proof.sh IMAGE.BIN NAME: a session in the boot lab with Debug Log On and a card that changes the ISO from every
# screen, goes to movie mode, restarts and develops a RAW, and the decoded log. Research code (run with bash).
# Result: build/emu/out/NAME-0..3 (screenshots), build/emu/NAME/card/EPM2LOG.BIN, log.json and timeline.txt.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
img=$1 name=$2
S=experiments/2026-12-04-iso-low/scripts; L=$S/lab.sh
out=build/emu/$name; rm -rf "$out"; mkdir -p "$out/card/DCIM/100OLYMP"
export W=700
D3="DOWN DOWN DOWN"; D4="$D3 DOWN"; D5="$D4 DOWN"; D9="$D5 $D4"
CM="MENU RIGHT OK $D3 RIGHT"                                  # MENU, SETUP, Custom Menu, the list of groups at A
EISO="$CM $D4 RIGHT $D3 RIGHT"                                # E. Exp/ISO, ISO, its list (the cursor is on the value)
BACK="MENU MENU MENU MENU"
emulator/mkstate "$img" "build/emu/state/$name-new.json" p | tail -1
# 0: Debug Log On (J), Live SCP On (D, Control Settings, P/A/S/M)
$L "$img" "$name-new" "$name-0" "$name-0" w:500 $CM $D9 RIGHT $D5 DOWN RIGHT DOWN OK=debug-log-on $BACK \
  $CM $D3 RIGHT DOWN DOWN RIGHT DOWN RIGHT DOWN RIGHT DOWN OK=live-scp-on $BACK key:POWER w:2500 | { grep -v "^done" || true; }
# 1: live control Auto -> LOW -> 200; Custom Menu E -> LOW; Super Control Panel -> 250; Myset1 Set (250);
#    Custom Menu E -> Auto; Myset1 recall (-> 250); Reset (-> Auto); power off
CARD=$out/card CARDOUT=$out/card $L "$img" "$name-0" "$name-1" "$name-1" w:500 \
  OK $D9 RIGHT=lc-low OK=lv-low OK RIGHT=lc-200 OK=lv-200 \
  $EISO UP=menu-low OK=menu-low-set $BACK=lv-low-menu \
  OK INFO=scp OK=scp-iso RIGHT RIGHT=scp-250 OK=lv-250 \
  MENU RIGHT OK RIGHT DOWN OK DOWN RIGHT=myset1-set OK=myset1-saved MENU MENU=lv-saved \
  $EISO UP UP UP=menu-auto OK $BACK=lv-auto \
  MENU RIGHT OK RIGHT DOWN OK DOWN OK UP=recall-yes OK=recalled MENU=lv-recalled \
  MENU RIGHT OK RIGHT DOWN OK OK UP=reset-yes OK=reset-done MENU=lv-reset key:POWER w:2500 | { grep -v "^done" || true; }
# 2: a start; Custom Menu E -> LOW; movie mode (top menu), its live control, back to P; power off
CARD=$out/card CARDOUT=$out/card $L "$img" "$name-1" "$name-2" "$name-2" w:1500 \
  $EISO DOWN=menu-low OK $BACK=lv-low MENU LEFT=top-movie OK=movie w:1500 OK=movie-lc \
  MENU=top RIGHT=top-p OK=p-again w:1000 MENU w:1500 MENU w:500 key:POWER w:2500 | { grep -v "^done" || true; }
# 3: RAW Data Edit of the test RAW (ISO 200), Current, Yes; then MENU for a flush
cp emulator/testraw/PB130001.ORF "$out/card/DCIM/100OLYMP/"
E101_STATE=$ROOT/build/emu/state/$name-2.json E101_CARD=$ROOT/$out/card E101_RTC=2026-12-07T12:00:00 STANDIN=1 \
  SHOTS=$ROOT/build/emu/out/$name-3 CARDOUT=$ROOT/$out/card COUNT=7e71053b:still_recording emulator/emu-run "$img" \
  "$ROOT/$S/rawedit.mjs" w:500 key:PLAY w:1500 key:OK w:800 key:OK w:1500 shot:1-raw-data-edit key:OK w:8000 \
  shot:2-yes key:OK w:15000 shot:3-saved key:MENU w:1500 key:PLAY w:1500 key:MENU w:1500 key:POWER w:2500 \
  | grep -E '^counts|"end"' | cut -c1-200
uv run epm2mod log "$out/card/EPM2LOG.BIN" --json > "$out/log.json"
uv run python $S/read_iso_log.py "$out/log.json" > "$out/timeline.txt"
uv run epm2mod log "$out/card/EPM2LOG.BIN" | sed -n 1,7p
