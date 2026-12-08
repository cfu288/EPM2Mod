#!/usr/bin/env bash
# scen40.sh IMAGE.BIN STATE: the scenarios of NOTES.md section 6 on IMAGE, without a card. Research code. STATE
# (build/emu/state/STATE.json) is English, P, no Myset saved. Each line prints the mode dial state (tag 0x9954: 1-4
# P A S M, 10 movie, 49 iAUTO, 53-56 Myset1-4) after each step, and some user values: 2 exposure compensation (0 =
# 0.0, 170 = +0.7 as stored), 43 the shooting mode a Myset keeps (3-6 = P, A, S, M), 442 the row (0 Off, 1 On).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/keys.sh"
img=$1 st=$2
L=$HERE/../../2026-12-06-myset-button-4/scripts/lab.sh
T="tag:9954"; V="tag:9954 user:2+43+442"; W="w:1500"
out() { "$L" "$@" | sed -n 's/^tag 0x9954.* = \([0-9]*\)$/dial \1/p; s/^user //p' | tr '\n' ' '; }
say() { printf '%-70s expected: %-18s got: %s\n' "$1" "$2" "$3"; }
OPEN="$IAUTO"; PICK="OK $W"; LEAVE="MENU OK $W"
say "A. empty store: the row's value; iAUTO position, OK (row Off: stock)" "442=0, dial 49" \
  "$(out "$img" "$st" - a user:442 $OPEN $PICK $T)"
"$L" "$img" "$st" i40-on i40-on $ROWON >/dev/null                 # the row On, P
say "B. row On, no Myset saved: iAUTO position, OK" "442=1 49" "$(out "$img" i40-on - b user:442 $OPEN $PICK $T)"
# four Mysets: 1 in A (+0.7), 2 in S, 3 in M, 4 in P; then P with 0.0
"$L" "$img" i40-on i40-four i40-four MENU DOWN OK $W $EV07 $(save 1) MENU DOWN OK $W $(save 2) MENU DOWN OK $W \
  $(save 3) MENU DOWN OK $W $EV0 $(save 4) >/dev/null
say "C. four saved, P 0.0: choose, leave; next (▼), leave; next, leave; next, leave" "53 1 54 1 55 1 56 1" \
  "$(out "$img" i40-four - c $OPEN $PICK $T $LEAVE $T $OPEN DOWN $PICK $T $LEAVE $T $OPEN DOWN $PICK $T $LEAVE $T $OPEN DOWN $PICK $T $LEAVE $T)"
say "C2. values: Myset1 (A, +0.7), then leave (P, 0.0)" "53 2=170 43=4, 1 2=0 43=3" "$(out "$img" i40-four - c2 $OPEN $PICK $V $LEAVE $V)"
say "C3. ▲ from Myset1 goes to Myset4" "56" "$(out "$img" i40-four - c3 $OPEN UP $PICK $T)"
say "D. Myset1 -> Myset2 on the mode screen, then leave: P 0.0 from before both" "53, 54, 1 2=0 43=3" \
  "$(out "$img" i40-four - d $OPEN $PICK $T $OPEN DOWN $PICK $T $LEAVE $V)"
"$L" "$img" i40-four i40-my1 i40-my1 $OPEN $PICK key:POWER w:2500 >/dev/null
say "E. power off in Myset1, start; then leave" "53, 1 2=0" "$(out "$img" i40-my1 - e $W $T $LEAVE $V)"
say "F1. in Myset1: Reset -> Basic -> Yes, back to live view; power cycle" "(record)" \
  "$(out "$img" i40-my1 i40-basic f1 $W $SAVE OK UP OK MENU MENU $W $V key:POWER w:2500)"
say "F1b. start after that" "(record)" "$(out "$img" i40-basic - f1b $W $V)"
say "F2. in Myset1: Reset -> Full -> Yes" "49 442=0" "$(out "$img" i40-my1 - f2 $W $SAVE RIGHT DOWN OK OK UP OK $W MENU MENU $W $V)"
say "G. in Myset1, no button: the row Off, back to live view" "1" "$(out "$img" i40-my1 - g $W $ROWOFF $W $V)"
"$L" "$img" i40-on i40-only2 i40-only2 MENU DOWN DOWN OK $W $(save 2) MENU UP UP OK $W >/dev/null
say "H. only Myset2 saved: choose; leave; ▼ (no other saved), OK" "54 1 54" "$(out "$img" i40-only2 - h $OPEN $PICK $T $LEAVE $T $OPEN DOWN $PICK $T)"
"$L" "$img" i40-four i40-iauto i40-iauto $ROWOFF $OPEN $PICK MENU LEFT LEFT ${ROWON#MENU RIGHT } >/dev/null   # in iAUTO SETUP is ◀ ◀
say "I. in iAUTO, row set On: MENU, OK (the cursor stands on the Myset entry)" "49, 53" "$(out "$img" i40-iauto - i $W $T MENU OK $W $T)"
say "J. row Off, four saved: the mode screen is stock (iAUTO position OK; ◀ ◀ ◀ to P, OK; ◀ movie, OK)" "49 1 10" \
  "$(out "$img" i40-four - j $ROWOFF $OPEN $PICK $T MENU LEFT LEFT LEFT OK $W $T MENU LEFT OK $W $T)"
