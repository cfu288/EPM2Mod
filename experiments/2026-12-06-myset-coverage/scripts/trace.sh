#!/usr/bin/env bash
# trace.sh IMAGE.BIN STATE OUT.tsv [JOBS]: the runtime trace of NOTES.md section 3. Research code.
# It runs the scenarios below on IMAGE from the settings state STATE (build/emu/state/STATE.json: English, P, made by
# emulator/mkstate on that image) with probe.mjs's IDWATCH on the ids of IDS, and writes OUT.tsv: one line
# "function id caller count scenarios" per (accessor, id, caller).
#   CARD_EMPTY  a card folder with no picture (playback); CARD_UPDATE  a card folder with DCOLYMP/E1019999.BIN
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); ROOT=$(cd "$HERE/../../.." && pwd)
img=$1 st=$2 out=$(realpath -m "$3") jobs=${4:-8}
L=$HERE/lab.sh; T=$ROOT/build/emu/trace; rm -rf "${T:?}"; mkdir -p "$T"
# the ids that leave the lists (and three that were not chosen), Spot Hilight's new and old setting, and 583: a setting
# in no table, which shows the callers that touch every id
export IDWATCH=${IDS:-542:81f1,552:8581,620:9801,622:9851,571:88d2,641:9dca,617:9ff1,106:8ec1,88:88f9,402:6281,660:9f91,583:8a51}
export W=150
one() { # one NAME STATE_IN STATE_OUT TOKEN...
  local name=$1 si=$2 so=$3; shift 3
  WATCHOUT=$T/$name.w "$L" "$img" "$si" "$so" "trace-$name" "$@" > "$T/$name.log" 2>&1 || true
  touch "$T/$name.w"
}
export -f one; export L T img st
rep() { local n=$1 k=$2 i; for ((i = 0; i < n; i++)); do printf '%s ' "$k"; done; }
SET="MENU RIGHT OK"                      # live view -> the menus, at Shooting Menu 1
RM="$SET RIGHT OK"                       # -> the Reset/Myset panel, at Reset
FN1="$SET DOWN DOWN DOWN RIGHT DOWN RIGHT RIGHT RIGHT UP UP UP UP UP UP UP OK MENU MENU MENU"   # Fn Function = Myset1
{
  echo "one start-empty-store - - w:3000"
  echo "one start $st - w:3000"
  # every shooting mode: A, S, M, movie (and the record button), SCN, iAUTO, ART, back to P; half and full press
  echo "one modes $st - MENU DOWN OK w:500 MENU DOWN OK w:500 MENU DOWN OK w:500 MENU LEFT OK w:800 CUSTOM1 w:800 CUSTOM1 w:800 S1 MENU LEFT OK OK w:800 MENU LEFT OK w:800 S1 MENU LEFT OK OK w:800 S1 MENU RIGHT RIGHT RIGHT RIGHT OK w:800 MENU UP UP UP OK w:500 S1 S2 w:1500 INFO INFO INFO OK OK LEFT OK"
  # the menus: every row of the five plain tabs and of the ten Custom Menu groups, opened one level and two levels
  for t in 0 1 2 4 5; do for r in 0 1 2 3 4 5 6 7 8; do
    echo "one menu-t$t-r$r $st - $SET $(rep $t DOWN) RIGHT $(rep $r DOWN) RIGHT RIGHT DOWN LEFT MENU MENU MENU MENU MENU"; done; done
  for g in 0 1 2 3 4 5 6 7 8 9; do for r in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    echo "one menu-c$g-r$r $st - $SET DOWN DOWN DOWN RIGHT $(rep $g DOWN) RIGHT $(rep $r DOWN) RIGHT RIGHT DOWN LEFT MENU MENU MENU MENU MENU MENU"; done; done
  # Myset: Set and menu recall of all four, Reset of one
  echo "one myset-menu $st tr-saved $RM DOWN RIGHT OK DOWN RIGHT OK DOWN RIGHT OK DOWN RIGHT OK MENU MENU $RM DOWN OK UP OK MENU $RM DOWN DOWN OK UP OK MENU $RM DOWN DOWN DOWN OK UP OK MENU $RM DOWN DOWN DOWN DOWN OK UP OK MENU MENU"
} > "$T/jobs1"
xargs -P "$jobs" -I{} bash -c {} < "$T/jobs1"
# the Myset button (bank 0 is the backup), a power cycle with the Myset on, the mode screen with it on
one button tr-saved tr-on $FN1 key:CUSTOM2 w:800 key:CUSTOM2 w:800 key:CUSTOM2 w:800 MENU OK w:800 key:CUSTOM2 w:800 tag:9954 key:POWER w:2500
{
  echo "one start-myset-on tr-on - w:2000 key:CUSTOM2 w:800 key:POWER w:2500"
  echo "one myset-reset tr-saved - $RM DOWN RIGHT DOWN OK MENU MENU w:500"
  echo "one reset-basic tr-on - $RM OK UP OK MENU MENU w:800 key:POWER w:2500"
  echo "one reset-full tr-saved - $RM RIGHT DOWN OK OK UP OK w:1500 MENU MENU w:800 key:POWER w:2500"
  # playback with a card that holds no picture: with a picture the lab faults at PLAY (it has no image processor)
  echo "CARD=${CARD_EMPTY:-$ROOT/build/emu/card-empty} one playback $st - PLAY w:1500 INFO INFO LEFT RIGHT OK w:500 MENU ERASE w:500 MENU PLAY w:800 $SET DOWN DOWN RIGHT RIGHT DOWN RIGHT RIGHT MENU MENU MENU MENU"
  echo "one playback-no-card $st - PLAY w:1000 INFO PLAY w:500"
  echo "OKHELD=1 BOOTMS=3000 CARD=${CARD_UPDATE:-$ROOT/build/emu/card-update} one update-start $st - w:10"
  echo "one power-off $st - key:POWER w:2500"
} > "$T/jobs2"
xargs -P "$jobs" -I{} bash -c {} < "$T/jobs2"
cd "$T"; for f in *.w; do awk -v s="${f%.w}" '{print $1, $2, $3, $4, s}' "$f"; done |
  awk '{k = $1 " " $2 " " $3; n[k] += $4; s[k] = s[k] (s[k] ? "," : "") $5} END {for (k in n) print k, n[k], s[k]}' | sort -k2n -k1,1 -k3 > "$out"
echo "scenarios: $(ls *.w | wc -l); with no 'done' line: $(grep -L '^done' *.log | tr '\n' ' ')"
