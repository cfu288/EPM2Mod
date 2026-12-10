#!/usr/bin/env bash
# label.sh IMAGE.BIN STATES OUT: the label of the Myset place after each way in and out of a Myset
# (experiments/2026-12-10-myset-touch/NOTES.md section 5).
# STATES is the OUT folder of touch.sh on the same image (s4.json: the row On, Myset1-4 saved, mode P).
# Each case ends with MENU: the mode screen opens with the cursor on another place, and PANEL draws the place's label;
# the last myset_label record of that MENU must be `shown 1 mode 16+N` while Myset N is on and `shown 0` when none is.
# A load and a leave must also leave the Myset banks 1-8 as they were (bank 0 holds the settings from before a Myset).
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
img=$1 st=$2/s4.json out=$3
mkdir -p "$out"
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
P() { "$ROOT/tools/node.sh" node "$HERE/touch-probe.mjs" "$img" "$st" w:1500 logon "$@"; }
k() { for t in "$@"; do printf 'key:%s ' "$t"; done; }
CM="MENU RIGHT OK DOWN DOWN DOWN RIGHT"
FN1="$CM DOWN RIGHT RIGHT RIGHT UP UP UP UP UP UP UP OK MENU MENU MENU"   # Fn Function: Live Guide -> Myset1
PLACE="MENU RIGHT RIGHT RIGHT"
check() {   # check NAME WANT STEP...: WANT is the last myset_label record after the final MENU; the screen must agree
  local name=$1 want=$2; shift 2
  local shot; shot="$out/$(printf %s "$name" | tr -c 'a-zA-Z0-9' '_').png"
  local got; got=$(P "$@" w:800 shot:"$shot" | grep -o 'log myset_label [^|]*' | tail -n 1 | sed 's/log myset_label //; s/ *$//')
  # the label's box (plane x 128-226, y 209-259): white when it shows
  local box; box=$(cd "$ROOT" && uv run python -c "from PIL import Image; im=Image.open('$shot').convert('RGB'); px=[im.getpixel((x,y)) for x in range(130,225) for y in range(212,257)]; print('label' if sum(p==(254,254,254) or p==(255,255,255) for p in px)>len(px)//2 else 'none')")
  local wbox=none; case $want in "shown 1"*) wbox=label;; esac
  if [ "$got" = "$want" ] && [ "$box" = "$wbox" ]; then echo "PASS $name: $got, screen $box"; else echo "FAIL $name: $got, screen $box; want $want, screen $wbox"; fi
}
cases() {
check "no Myset on: neutral" "shown 0 mode 9" key:MENU &
check "Myset1 on by OK on the place: My1" "shown 1 mode 16" $(k $PLACE OK) w:1500 key:MENU &
check "left by the mode screen's keys (DOWN to A, OK): neutral" "shown 0 mode 10" $(k $PLACE OK) w:1500 $(k MENU DOWN OK) w:1500 key:MENU &
check "left by MENU, OK: neutral" "shown 0 mode 9" $(k $PLACE OK) w:1500 $(k MENU OK) w:1500 key:MENU &
wait
check "Myset3 on by a touch on its row: My3" "shown 1 mode 18" $(k $PLACE) w:600 touch:42:180:330 key:OK w:1500 key:MENU &
check "left by a touch on P: neutral" "shown 0 mode 9" $(k $PLACE) w:600 touch:42:180:330 key:OK w:1500 key:MENU w:600 touch:45:540:90 key:OK w:1500 key:MENU &
check "Myset1 on by Fn: My1" "shown 1 mode 16" $(k $FN1) w:600 key:CUSTOM2 w:1500 key:MENU &
check "left by Fn: neutral" "shown 0 mode 9" $(k $FN1) w:600 key:CUSTOM2 w:1500 key:CUSTOM2 w:1500 key:MENU &
wait
# the banks: a touch load of Myset3 and a leave by a touch on P
P dump:"$out/b0.json" $(k $PLACE) w:600 touch:42:180:330 key:OK w:1500 key:MENU w:600 touch:45:540:90 key:OK w:1500 dump:"$out/b1.json" >/dev/null
python3 - "$out" <<'PY'
import json, sys
a, b = (json.load(open("%s/b%d.json" % (sys.argv[1], i))) for i in (0, 1))
n = 2 * 701
changed = sorted({i // n for i in range(len(a["banks"])) if a["banks"][i] != b["banks"][i]})
print(("PASS" if not set(changed) - {0} else "FAIL") + " a load and a leave change no Myset bank 1-8 (banks changed: %s)" % changed)
PY
}
cases | tee "$out/result.txt"
! grep -q "^FAIL" "$out/result.txt"
