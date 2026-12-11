#!/usr/bin/env bash
# list.sh IMAGE.BIN STATES OUT: the Myset list on the mode screen for every cursor place, its mark of the Myset that is
# on, and a touch on a row with the cursor elsewhere (experiments/2026-12-10-myset-touch/NOTES.md section 7).
# STATES is the OUT folder of touch.sh on the same image (s0-s4.json: the row On, mode P; none, Myset2, Myset1-2,
# Myset2-4, Myset1-4 saved). Each case runs the steps, then reads the last screen picture, the dial state (prm tag
# 0x9954: 1 P, 53-56 Myset1-4, 49 iAUTO) and the Debug Log records, and compares what the case asks for:
#   rows=  the place's rows on the picture, top to bottom: CUR the strip with the blue row (the cursor's row), on the
#          strip with a black row (the Myset that is on), . the strip, plain; - a dark row, ON a pale blue row (the
#          Myset that is on, the cursor elsewhere); x no cell (iAUTO's picture, or live view). The count of rows is
#          the case's N
#   list=  text that the last myset_list record holds;  touch= text that the last myset_touch record holds
#   dial=  the dial state;  loads=  the count of myset_mode records (a Myset or a mode loaded)
# Exit status 1 when a case fails.
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
img=$1 st=$2 out=$3
mkdir -p "$out"
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
# the Debug Log switch tests (`movbu (PST+2),dN`) of myset-panel-14's Myset code, so that their records reach log_put
# (in another image the probe forces only the addresses that still hold the test)
export LOGAT=${LOGAT:-7E793E7F,7E79954E,7E799643,7E7996B3,7E79974A,7E799B2B,7E7D8D10,7E813C1C,7E813D64}
P() { "$ROOT/tools/node.sh" node "$HERE/touch-probe.mjs" "$img" "$@"; }
k() { for t in "$@"; do printf 'key:%s ' "$t"; done; }
CM="MENU RIGHT OK DOWN DOWN DOWN RIGHT"
FN1="$CM DOWN RIGHT RIGHT RIGHT UP UP UP UP UP UP UP OK MENU MENU MENU"   # Fn Function: Live Guide -> Myset1
PLACE="MENU RIGHT RIGHT RIGHT"                                         # from P: the mode screen, the place of iAUTO
ON2="$PLACE DOWN OK"                                                   # Myset2 on by the keys (4 saved)
rows() {   # rows SHOT N: the classes of the place's N rows (cells as panel2.s draws them: height 394 / N, from the bottom)
  (cd "$ROOT" && uv run python - "$1" "$2" <<'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
n = int(sys.argv[2]); h = 394 // n; top = 480 - n * h
out = []
for r in range(n):
    y0 = top + r * h
    bg = [im.getpixel((124, y)) for y in range(y0 + 8, y0 + h - 8, 4)]
    text = [im.getpixel((x, y)) for x in range(140, 220) for y in range(y0 + h // 2 - 16, y0 + h // 2 + 16)]
    if all(p == (68, 71, 76) for p in bg):
        out.append("-")
    elif all(p == (218, 228, 252) for p in bg):
        out.append("ON")
    elif all(p == (254, 254, 254) for p in bg):
        blue = sum(1 for p in text if p[2] > 200 and p[0] < 80)
        black = sum(1 for p in text if max(p) < 50)
        out.append("CUR" if blue > 20 else "on" if black > 20 else ".")
    else:
        out.append("x")
print(",".join(out))
PY
)
}
check() {   # check NAME STATE N WANTS STEP...: WANTS is a list of key=value (see the head of the file)
  local name=$1 s=$2 n=$3 wants=$4; shift 4
  local shot; shot="$out/$(printf %s "$name" | tr -c 'a-zA-Z0-9' '_').png"
  local r; r=$(P "$st/$s.json" w:1500 logon "$@" w:800 shot:"$shot" tag:9954)
  local got_rows got_dial got_list got_touch loads
  got_rows=$(rows "$shot" "$n")
  got_dial=$(echo "$r" | sed -n 's/^tag 0x9954 = //p' | tail -n 1)
  got_list=$(echo "$r" | grep -o 'log myset_list [^|]*' | tail -n 1 | sed 's/ *$//')
  got_touch=$(echo "$r" | grep -o 'log myset_touch [^|]*' | tail -n 1 | sed 's/ *$//')
  loads=$(echo "$r" | grep -o 'log myset_mode [^|]*' | wc -l)
  local ok=1 w
  for w in $wants; do
    local val=${w#*=}; val=${val//_/ }
    case $w in
      rows=*) [ "$got_rows" = "${w#rows=}" ] || ok=0;;
      dial=*) [ "$got_dial" = "${w#dial=}" ] || ok=0;;
      loads=*) [ "$loads" = "$val" ] || ok=0;;
      list=*) case "$got_list" in *"$val"*) ;; *) ok=0;; esac;;
      touch=*) case "$got_touch" in *"$val"*) ;; *) ok=0;; esac;;
    esac
  done
  local v; v="rows $got_rows, dial $got_dial, loads $loads | ${got_list:-no myset_list} | ${got_touch:-no myset_touch}"
  if [ $ok = 1 ]; then echo "PASS $name: $v"; else echo "FAIL $name: $v; want $wants"; fi
}
U=_   # a space inside a list= or touch= value
cases() {
# the list when the screen opens, the cursor on each place; no Myset on
check "open, cursor on P: dark list" s4 4 "rows=-,-,-,- list=mode${U}9${U}entry${U}6" key:MENU &
check "cursor on A: dark list" s4 4 "rows=-,-,-,- list=entry${U}7" key:MENU key:DOWN &
check "cursor on S: dark list" s4 4 "rows=-,-,-,- list=entry${U}8" key:MENU key:DOWN key:DOWN &
check "cursor on M: dark list" s4 4 "rows=-,-,-,- list=entry${U}9" key:MENU key:DOWN key:DOWN key:DOWN &
wait
check "cursor on SETUP: dark list" s4 4 "rows=-,-,-,- list=entry${U}10" key:MENU key:RIGHT &
check "cursor on movie: dark list" s4 4 "rows=-,-,-,- list=entry${U}5" key:MENU key:LEFT &
check "cursor on the place: the strip, Myset1 blue" s4 4 "rows=CUR,.,.,. list=entry${U}3${U}current${U}16" $(k $PLACE) &
check "one saved (Myset2), cursor on P: one dark row" s1 1 "rows=- list=rows${U}1" key:MENU &
wait
check "none saved, cursor on P: iAUTO, no list" s0 1 "rows=x" key:MENU &
# the mark of the Myset that is on
check "Myset2 on by keys, open: cursor on P, Myset2 marked" s4 4 "rows=-,ON,-,- dial=54 list=mode${U}17${U}entry${U}6" $(k $ON2) w:1500 key:MENU &
check "Myset2 on, cursor on the place: Myset2 blue" s4 4 "rows=.,CUR,.,. list=mode${U}17${U}entry${U}3${U}current${U}17" $(k $ON2) w:1500 $(k MENU RIGHT RIGHT RIGHT) &
check "Myset2 on, cursor on the place, DOWN: Myset3 blue, Myset2 black" s4 4 "rows=.,on,CUR,. list=mode${U}17${U}entry${U}3${U}current${U}18" $(k $ON2) w:1500 $(k MENU RIGHT RIGHT RIGHT DOWN) &
wait
check "Myset1 on by Fn: Myset1 marked" s4 4 "rows=ON,-,-,- list=mode${U}16" $(k $FN1) w:600 key:CUSTOM2 w:1500 key:MENU &
check "left by Fn: no mark" s4 4 "rows=-,-,-,- list=mode${U}9" $(k $FN1) w:600 key:CUSTOM2 w:1500 key:CUSTOM2 w:1500 key:MENU &
check "left by MENU, OK: no mark" s4 4 "rows=-,-,-,- dial=1 list=mode${U}9" $(k $ON2) w:1500 $(k MENU OK) w:1500 key:MENU &
check "left by keys (DOWN to A, OK): no mark" s4 4 "rows=-,-,-,- dial=2 list=mode${U}10" $(k $ON2) w:1500 $(k MENU DOWN OK) w:1500 key:MENU &
wait
# a touch on a row with the cursor on another place: that press picks the row, the tap (OK) loads it and closes the
# screen (no cell left on the live view picture)
check "cursor on P, touch row 1: Myset1, screen closed" s4 4 "rows=x,x,x,x dial=53 touch=result${U}0${U}code${U}42${U}cell${U}0" key:MENU w:600 touch:42:180:130 key:OK w:1500 &
check "cursor on P, touch row 4: Myset4, screen closed" s4 4 "rows=x,x,x,x dial=56 touch=cell${U}3" key:MENU w:600 touch:42:180:430 key:OK w:1500 &
check "cursor on A, touch row 2: Myset2" s4 4 "rows=x,x,x,x dial=54 touch=cell${U}1" key:MENU key:DOWN w:600 touch:42:180:230 key:OK w:1500 &
check "cursor on S, touch row 3: Myset3" s4 4 "rows=x,x,x,x dial=55 touch=cell${U}2" key:MENU key:DOWN key:DOWN w:600 touch:42:180:330 key:OK w:1500 &
wait
check "cursor on M, touch row 4: Myset4" s4 4 "rows=x,x,x,x dial=56 touch=cell${U}3" $(k MENU DOWN DOWN DOWN) w:600 touch:42:180:430 key:OK w:1500 &
check "cursor on SETUP, touch row 3: Myset3" s4 4 "rows=x,x,x,x dial=55" key:MENU key:RIGHT w:600 touch:42:180:330 key:OK w:1500 &
check "cursor on P, row 2's top edge (y 186): Myset2" s4 4 "dial=54 touch=cell${U}1" key:MENU w:600 touch:42:180:186 key:OK w:1500 &
check "cursor on P, row 2's bottom edge (y 283): Myset2" s4 4 "dial=54 touch=cell${U}1" key:MENU w:600 touch:42:180:283 key:OK w:1500 &
wait
check "cursor on P, row 1's bottom edge (y 185): Myset1" s4 4 "dial=53 touch=cell${U}0" key:MENU w:600 touch:42:180:185 key:OK w:1500 &
check "3 saved, cursor on P, row 3 (y 400): Myset4" s3 3 "dial=56 touch=cell${U}2" key:MENU w:600 touch:42:180:400 key:OK w:1500 &
check "2 saved, cursor on P, row 2 (y 400): Myset2" s2 2 "dial=54 touch=cell${U}1" key:MENU w:600 touch:42:180:400 key:OK w:1500 &
check "one saved, cursor on P, touch: Myset2" s1 1 "rows=x dial=54" key:MENU w:600 touch:42:180:300 key:OK w:1500 &
wait
check "none saved, cursor on P, touch: iAUTO (stock)" s0 1 "dial=49" key:MENU w:600 touch:42:180:300 key:OK w:1500 &
check "after a touch load, MENU: the cursor on the Myset's mode (P), Myset3 marked" s4 4 "rows=-,-,ON,- dial=55 list=mode${U}18${U}entry${U}6" key:MENU w:600 touch:42:180:330 key:OK w:1500 key:MENU &
check "Myset2 on, touch its row (cursor on P): no second load, screen closed" s4 4 "rows=x,x,x,x dial=54 loads=1" $(k $ON2) w:1500 key:MENU w:600 touch:42:180:230 key:OK w:1500 &
check "Myset2 on, touch row 4 (cursor on P): Myset4" s4 4 "rows=x,x,x,x dial=56" $(k $ON2) w:1500 key:MENU w:600 touch:42:180:430 key:OK w:1500 &
wait
# the stock paths: a touch on P, the keys on the place
ref=$(P "$st/s4.json" w:1500 key:MENU w:600 key:OK w:1500 tag:9954 | sed -n 's/^tag 0x9954 = //p')
check "cursor on S, touch P: P (stock)" s4 4 "dial=$ref" key:MENU key:DOWN key:DOWN w:600 touch:45:540:90 key:OK w:1500 &
check "cursor on the place, touch P: P (stock)" s4 4 "dial=$ref" $(k $PLACE) w:600 touch:45:540:90 key:OK w:1500 &
check "keys: the place, DOWN DOWN, OK: Myset3" s4 4 "rows=x,x,x,x dial=55" $(k $PLACE DOWN DOWN OK) w:1500 &
wait
# the banks: a touch load of Myset3 with the cursor on P, and a leave by a touch on P
P "$st/s4.json" w:1500 dump:"$out/b0.json" key:MENU w:600 touch:42:180:330 key:OK w:1500 key:MENU w:600 touch:45:540:90 key:OK w:1500 dump:"$out/b1.json" >/dev/null
(cd "$ROOT" && uv run python - "$out" <<'PY'
import json, sys
a, b = (json.load(open("%s/b%d.json" % (sys.argv[1], i))) for i in (0, 1))
n = 2 * 701
changed = sorted({i // n for i in range(len(a["banks"])) if a["banks"][i] != b["banks"][i]})
print(("PASS" if not set(changed) - {0} else "FAIL") + " a touch load and leave change no Myset bank 1-8 (banks changed: %s)" % changed)
PY
)
}
cases 2>&1 | tee "$out/result.txt"
! grep -q "^FAIL" "$out/result.txt"
