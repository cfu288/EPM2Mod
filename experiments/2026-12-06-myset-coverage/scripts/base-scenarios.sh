#!/usr/bin/env bash
# base-scenarios.sh IMAGE.BIN STATE FIRST.BIN: the scenarios of experiments/2026-12-05-myset-button-2/NOTES.md section 5
# on IMAGE. Research code. STATE (build/emu/state/STATE.json) is English, P, no Myset saved, made by emulator/mkstate.
# FIRST.BIN is the first candidate's image (myset-latch), which makes the stranded state. Each line prints the mode
# dial state (tag 0x9954: 1-4 P A S M, 10 movie, 49 iAUTO, 53-56 Myset1-4) after each step, and what the base build gave.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
img=$1 st=$2 first=$3
L=$HERE/lab.sh; T=tag:9954
FN="key:CUSTOM2 w:800 $T"; REC="key:CUSTOM1 w:800 $T"
SET="MENU RIGHT OK"; RM="$SET RIGHT OK"; BACK="MENU MENU MENU w:500"
FNLIST="$SET DOWN DOWN DOWN RIGHT DOWN RIGHT RIGHT RIGHT"          # the Fn Function list, at Live Guide
U6="UP UP UP UP UP UP"; D9="DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN"
dial() { "$L" "$@" | sed -n 's/^tag 0x9954.* = \([0-9]*\)$/\1/p' | tr '\n' ' '; }
say() { printf '%-64s base build: %-24s this image: %s\n' "$1" "$2" "$3"; }
"$L" "$img" "$st" bs-ready bs-ready $FNLIST UP $U6 OK $BACK $SET RIGHT OK DOWN RIGHT OK MENU MENU w:500 >/dev/null   # Fn = Myset1, Myset1 saved
say "press, press, long press 2.5 s, press, press; menus; playback; power off" "53 1 53 1 53 53 53" \
  "$(dial "$img" bs-ready bs-on s1 $FN $FN hold:CUSTOM2:2500 $T $FN $FN $SET MENU MENU w:500 $T PLAY w:800 PLAY w:800 $T shot:my1-on key:POWER w:2500)"
say "start with My1 on; press" "53 1" "$(dial "$img" bs-on - s2 $T shot:start-my1-on $FN)"
say "My1 on: Myset1 -> Reset; press; press; power off" "53 1 1" "$(dial "$img" bs-on bs-nodata s3 $RM DOWN RIGHT DOWN OK MENU MENU w:500 $T $FN $FN key:POWER w:2500)"
say "start after that" "1" "$(dial "$img" bs-nodata - s4 $T)"
"$L" "$img" bs-ready bs-two bs-two $RM DOWN DOWN RIGHT OK MENU MENU w:500 $FNLIST MENU DOWN RIGHT $D9 shot:rec-myset2 OK $BACK >/dev/null   # Myset2 saved, ◉ = Myset2
say "two buttons: Fn, ◉, Fn, ◉, Fn, ◉" "53 53 1 54 54 1" "$(dial "$img" bs-two - s5 $FN $REC $FN $REC $FN $REC)"
say "My1 on: MENU, OK; Fn; MENU, ▼ (A), OK; Fn; MENU, ◀ (movie), OK" "1 53 2 53 10" \
  "$(dial "$img" bs-ready - s6 $FN MENU shot:mode-screen-my1-on OK w:800 $T $FN MENU DOWN OK w:800 $T $FN MENU LEFT OK w:800 $T | cut -d' ' -f2,3,4,5,6)"
say "My1 on: Reset -> Basic -> Yes, back to live view; power off" "1" "$(dial "$img" bs-on bs-basic s7 $RM OK UP OK MENU MENU w:800 $T key:POWER w:2500)"
say "start after that" "1" "$(dial "$img" bs-basic - s8 $T)"
say "My1 on: Reset -> Full -> Yes, back to live view" "49" "$(dial "$img" bs-on - s9 $RM RIGHT DOWN OK OK UP OK w:1500 MENU MENU w:800 $T)"
say "My1 on: Fn Function -> Live Guide, back to live view; Fn" "1 1" "$(dial "$img" bs-on - s10 $FNLIST DOWN DOWN DOWN DOWN DOWN DOWN DOWN OK $BACK $T key:CUSTOM2 w:800 shot:live-guide $T MENU)"
"$L" "$img" "$st" bs-early bs-early $SET RIGHT OK DOWN RIGHT OK MENU MENU w:500 $FNLIST UP $U6 OK $BACK >/dev/null   # Myset1 saved before Fn was set
say "Myset1 saved before Fn was set: Fn; menu recall (in the menu); live view" "53 53 1" \
  "$(dial "$img" bs-early - s11 $FN $RM DOWN OK UP OK $T MENU MENU MENU w:800 $T)"
"$L" "$first" bs-ready bs-stranded bs-stranded key:CUSTOM2 w:800 $FNLIST DOWN DOWN DOWN DOWN DOWN DOWN DOWN OK $BACK $T key:POWER w:2500 | grep '^tag' | sed 's/.*= /  (first candidate, My1 on, Fn = Live Guide: dial /; s/$/)/'
say "the first candidate's stranded state started on this image" "1" "$(dial "$img" bs-stranded - s12 $T)"
"$L" "$img" "$st" bs-my2 bs-my2 $FNLIST $U6 OK $BACK >/dev/null     # Fn = Myset2, which was never saved
say "never-saved Myset2 on Fn: press, press, MENU, OK, press; power off" "1 1 1" "$(dial "$img" bs-my2 bs-my2b s13 $FN $FN MENU OK w:500 $FN key:POWER w:2500 | cut -d' ' -f1,2,3)"
say "start after that; press" "1 1" "$(dial "$img" bs-my2b - s14 $T $FN)"
say "dial forced to 54 in RAM (never saved): MENU, MENU" "1" "$(dial "$img" bs-ready - s15 poke8:604131b0:54 MENU MENU w:800 $T)"
