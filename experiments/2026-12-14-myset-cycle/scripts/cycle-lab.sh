#!/usr/bin/env bash
# cycle-lab.sh IMAGE.BIN STATE: the lab scenarios of NOTES.md section 2 (A3-A13) on IMAGE, without a card. Research
# code. STATE (build/emu/state/STATE.json, emulator/mkstate ... p) is English, P, no Myset saved. Each line prints the
# mode dial state after each step (tag 0x9954: 1-4 P A S M, 49 iAUTO, 53-56 Myset1-4), some user values (2 exposure
# compensation: 0 = 0.0, 170 = +0.7; 43 the shooting mode, 3-6 = P A S M; 47 Fn Function) and each myset_cycle record
# as MLOG gets it (cyc=arg1: low byte the outcome, 1 into, 2 next, 3 back, 4 none saved, 5 wrong mode, 6 start checks; next byte the state set).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
. "$ROOT/experiments/2026-12-07-myset-issue40/scripts/keys.sh"
img=$1 st=$2
L=$ROOT/experiments/2026-12-06-myset-button-4/scripts/lab.sh
export TRACE=7e7d8d0e:MLOG                                 # MLOG of myset-log-2, where console-restore moved it
W="w:1500"; T="tag:9954"; V="tag:9954 user:2+43"
FN="key:CUSTOM2 w:1500"
FNC="$BF RIGHT UP UP UP UP OK MENU MENU MENU"                # Fn Function: Live Guide -> Myset Cycle (4 x ▲)
ROWON="$CM DOWN RIGHT DOWN DOWN DOWN DOWN RIGHT DOWN OK MENU MENU MENU"   # Custom Menu B, Mysets for iAUTO: Off -> On
NEXT="MENU DOWN OK $W"                                       # the mode screen: the next of P, A, S, M
out() { "$L" "$@" | sed 's/ | /\n/g; s/^\[[^]]*\] //' | sed -n 's/^tag 0x9954.* = \([0-9]*\)$/dial \1/p; s/^user //p; s/^MLOG(d0 0xb12 d1 \(0x[0-9a-f]*\) .*/cyc=\1/p' | tr '\n' ' '; }
say() { printf '%-62s expected: %-28s got: %s\n' "$1" "$2" "$3"; }

"$L" "$img" "$st" cyc-fn cyc-fn $FNC >/dev/null
say "A1. Fn Function set by the picker (4 x ▲ from Live Guide)" "47=2255" "$(out "$img" cyc-fn - a1 user:47)"
say "A8. no Myset saved: press" "cyc=0x4 dial 1" "$(out "$img" cyc-fn - a8 $FN $T)"
# Myset1 in A with +0.7, Myset2 in S with 0.0, Myset4 in M; Myset3 never saved; then P with 0.0
"$L" "$img" cyc-fn cyc-3 cyc-3 $NEXT $EV07 $(save 1) $NEXT $EV0 $(save 2) $NEXT $(save 4) $NEXT >/dev/null
say "A3/A4/A5. P 0.0; press x4" "1 2=0 43=3; 53 170 4; 54 0 5; 56 0 6; 1 0 3" \
  "$(out "$img" cyc-3 - a3 $V $FN $V $FN $V $FN $V $FN $V)"
say "A6. hold Fn 2 s: one step" "one cyc=0x1001.., dial 53" "$(out "$img" cyc-3 - a6 down:CUSTOM2:2000 up:CUSTOM2:1500 $T)"
"$L" "$img" cyc-3 cyc-my2 cyc-my2 $FN $FN key:POWER w:2500 >/dev/null
say "A7. power off in Myset2, start; press; press" "54; 56; 1 2=0 43=3" "$(out "$img" cyc-my2 - a7 $W $T $FN $T $FN $V)"
say "A9. Myset2 by Fn x2, MENU OK" "54, 1 2=0 43=3" "$(out "$img" cyc-3 - a9 $FN $FN $T MENU OK $W $V)"
"$L" "$img" cyc-3 cyc-row cyc-row $ROWON >/dev/null
say "A10. row On: mode screen Myset2 (▼), OK; press Fn" "54; cyc=0x..1302 56" "$(out "$img" cyc-row - a10 $IAUTO DOWN OK $W $T $FN $T)"
say "A11a. in Myset1 by Fn: menus, playback, back" "53 53 53" "$(out "$img" cyc-3 - a11a $FN $T MENU MENU $W $T key:PLAY w:1500 key:PLAY $W $T)"
say "A11b. in Myset2 by Fn: Fn Function -> Myset1 (4 x ▲)" "54, then 1" \
  "$(out "$img" cyc-3 - a11b $FN $FN $T $BF RIGHT UP UP UP UP OK MENU MENU MENU $W $T)"
"$L" "$img" cyc-3 cyc-fn1 cyc-fn1 $BF RIGHT UP UP UP UP OK MENU MENU MENU >/dev/null
say "A12. Fn = Myset1 (shipped): press, press" "47=2263; 53; 1" "$(out "$img" cyc-fn1 - a12 user:47 $FN $T $FN $T)"
say "A13. iAUTO: press" "cyc=0x5 dial 49" "$(out "$img" cyc-3 - a13 $IAUTO OK $W $T $FN $T)"
