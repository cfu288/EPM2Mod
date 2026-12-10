#!/usr/bin/env bash
# touch.sh IMAGE.BIN STATE OUT: the touch scenarios of experiments/2026-12-10-myset-touch/NOTES.md section 3 in the
# boot lab.
# STATE is a settings state of IMAGE in mode P (emulator/mkstate IMAGE STATE p). OUT is a scratch folder.
# Prints one line per case, "PASS" or "FAIL", and exits 1 when a case fails. The dial state after OK (prm tag 0x9954):
# 53-56 = Myset1-4, 49 = iAUTO; P is read from the same state's key path (MENU, OK on P).
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
img=$1 st=$2 out=$3
mkdir -p "$out"
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
P() { "$ROOT/tools/node.sh" node "$HERE/touch-probe.mjs" "$img" "$@"; }
k() { for t in "$@"; do printf 'key:%s ' "$t"; done; }
CM="MENU RIGHT OK DOWN DOWN DOWN RIGHT"
ROWON="$CM DOWN RIGHT DOWN DOWN DOWN DOWN RIGHT DOWN OK MENU MENU"     # Custom Menu B, Mysets for iAUTO: On
save() { local d=""; for i in $(seq 1 "$1"); do d="$d DOWN"; done; echo "MENU RIGHT OK RIGHT OK$d RIGHT OK MENU MENU"; }
PLACE="MENU RIGHT RIGHT RIGHT"                                         # from P: the mode screen, the place of iAUTO
# the states: the row On with none, one (Myset2), two (Myset1, 2), three (Myset2-4) and four saved
STATE_OUT=$out/s0.json P "$st" $(k $ROWON) >/dev/null
STATE_OUT=$out/s1.json P "$out/s0.json" $(k $(save 2)) >/dev/null
STATE_OUT=$out/s2.json P "$out/s0.json" $(k $(save 1) $(save 2)) >/dev/null
STATE_OUT=$out/s3.json P "$out/s0.json" $(k $(save 2) $(save 3) $(save 4)) >/dev/null
STATE_OUT=$out/s4.json P "$out/s2.json" $(k $(save 3) $(save 4)) >/dev/null
check() {   # check NAME WANT STATE STEP...
  local name=$1 want=$2 s=$3; shift 3
  local r; r=$(P "$s" "$@" tag:9954)
  local got; got=$(echo "$r" | sed -n 's/^tag 0x9954 = //p' | tail -n 1)
  local log; log=$(echo "$r" | grep -o 'log myset_touch.*' | tail -n 1)
  if [ "$got" = "$want" ]; then echo "PASS $name: dial $got ${log:+| $log}"; else echo "FAIL $name: dial $got, want $want ${log:+| $log}"; fi
}
L="w:1500 logon"
cases() {
# a row picks its Myset: 4 saved (cells 98 high from y 88), 3 (131 from 87), 2 (197 from 86)
check "4 saved, row 1 (y 130)" 53 "$out/s4.json" $L $(k $PLACE) w:600 touch:42:180:130 key:OK w:1500 &
check "4 saved, row 2 (y 230)" 54 "$out/s4.json" $L $(k $PLACE) w:600 touch:42:180:230 key:OK w:1500 &
check "4 saved, row 3 (y 330)" 55 "$out/s4.json" $L $(k $PLACE) w:600 touch:42:180:330 key:OK w:1500 &
check "4 saved, row 4 (y 430)" 56 "$out/s4.json" $L $(k $PLACE) w:600 touch:42:180:430 key:OK w:1500 &
check "4 saved, the text line (y 40): row 1" 53 "$out/s4.json" $L $(k $PLACE) w:600 touch:42:180:40 key:OK w:1500 &
check "4 saved, down to Myset3, row 2 (y 230)" 54 "$out/s4.json" $L $(k $PLACE DOWN DOWN) w:600 touch:42:180:230 key:OK w:1500 &
wait
check "3 saved, row 1 (y 150): Myset2" 54 "$out/s3.json" $L $(k $PLACE) w:600 touch:42:180:150 key:OK w:1500 &
check "3 saved, row 2 (y 300): Myset3" 55 "$out/s3.json" $L $(k $PLACE) w:600 touch:42:180:300 key:OK w:1500 &
check "3 saved, row 3 (y 400): Myset4" 56 "$out/s3.json" $L $(k $PLACE) w:600 touch:42:180:400 key:OK w:1500 &
check "2 saved, row 1 (y 200)" 53 "$out/s2.json" $L $(k $PLACE) w:600 touch:42:180:200 key:OK w:1500 &
check "2 saved, row 2 (y 400)" 54 "$out/s2.json" $L $(k $PLACE) w:600 touch:42:180:400 key:OK w:1500 &
wait
# the stock path: the cursor elsewhere (the label: Myset1 loads), another place, one saved, none saved
check "cursor on P, press on the place's label (y 430): its Myset1" 53 "$out/s4.json" $L key:MENU w:600 touch:42:180:430 key:OK w:1500 &
ref=$(P "$out/s4.json" w:1500 key:MENU w:600 key:OK w:1500 tag:9954 | sed -n 's/^tag 0x9954 = //p')
check "cursor on the place, press on P (code 45): P" "$ref" "$out/s4.json" $L $(k $PLACE) w:600 touch:45:540:90 key:OK w:1500 &
check "1 saved (Myset2), y 430: Myset2" 54 "$out/s1.json" $L $(k $PLACE) w:600 touch:42:180:430 key:OK w:1500 &
check "none saved (the place is iAUTO), y 430: iAUTO" 49 "$out/s0.json" $L $(k $PLACE) w:600 touch:42:180:430 key:OK w:1500 &
wait
echo "P by keys: dial $ref"
}
cases | tee "$out/result.txt"
! grep -q "^FAIL" "$out/result.txt"
