#!/usr/bin/env bash
# states.sh IMAGE.BIN BASE.BIN STOCK.BIN STATE: the mode screen's pictures of NOTES.md section 4 in the boot lab,
# without a card. Research code. IMAGE is the build with the list, BASE the build before it (armed-2), STATE
# (build/emu/state/STATE.json) is English, P, no Myset saved, made by emulator/mkstate on BASE. The pictures go to
# build/emu/out/panel-*/; the last lines compare pictures that must be equal (cmp: the lab writes equal pixels as
# equal files).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
. "$HERE/../../2026-12-07-myset-issue40/scripts/keys.sh"
img=$1 base=$2 stock=$3 st=$4
L=$HERE/../../2026-12-06-myset-button-4/scripts/lab.sh
O=$ROOT/build/emu/out
W="w:1500"
# the states: the row On with 0, 1 (Myset2), 2, 3 (Myset2-4) and 4 saved Mysets; the row Off with 4
"$L" "$img" "$st" pn-on0 panel-mk $ROWON >/dev/null
"$L" "$img" pn-on0 pn-on1 panel-mk $(save 2) >/dev/null
"$L" "$img" pn-on0 pn-on2 panel-mk $(save 1) $(save 2) >/dev/null
"$L" "$img" pn-on2 pn-on4 panel-mk $(save 3) $(save 4) >/dev/null
"$L" "$img" pn-on4 pn-on3 panel-mk MENU RIGHT OK RIGHT OK DOWN RIGHT DOWN OK MENU MENU MENU >/dev/null   # Myset1: Reset
"$L" "$img" pn-on4 pn-off4 panel-mk $ROWOFF >/dev/null
# the walk: live view, the screen as it opens, the three places up to iAUTO's (at once, and after the text line's
# delay), each down and up, the place to the right and back, MENU to live view; then OK on the place and MENU again
WALK="shot:00-live-view MENU=open RIGHT=setup RIGHT=art RIGHT=place w:2500 shot:place-with-text-line DOWN=down-1 DOWN=down-2 DOWN=down-3 DOWN=down-4 UP=up-1 RIGHT=scn LEFT=place-again MENU=live-view-after"
for s in on0 on1 on2 on3 on4 off4; do
  "$L" "$img" pn-$s - panel-$s $WALK MENU RIGHT RIGHT RIGHT OK $W shot:after-ok MENU=open-after-ok MENU=live-view-end >/dev/null &
done
"$L" "$base" pn-off4 - panel-base-off4 $WALK >/dev/null &
"$L" "$base" pn-on4 - panel-base-on4 $WALK >/dev/null &
# an empty settings store (the row Off, iAUTO): the ring from each side, on the build and on Olympus's firmware
RING="MENU=open RIGHT=r1 RIGHT=r2 RIGHT=r3 RIGHT=r4 RIGHT=r5 RIGHT=r6 UP=up DOWN=down LEFT=l1 MENU=live-view"
"$L" "$img" - - panel-empty $RING >/dev/null &
"$L" "$stock" - - panel-stock $RING >/dev/null &
wait
same() { if cmp -s "$O/$1.png" "$O/$2.png"; then echo "equal   $1 = $2"; else echo "DIFFER  $1 / $2"; fi; }
for f in $(cd "$O/panel-stock" && ls *.png); do same panel-empty/${f%.png} panel-stock/${f%.png}; done
for f in $(cd "$O/panel-base-off4" && ls *.png); do same panel-off4/${f%.png} panel-base-off4/${f%.png}; done
for s in on1 on2 on3 on4; do
  same panel-$s/10-scn panel-off4/10-scn                    # the place to the right: nothing of the list is left
  same panel-$s/12-live-view-after panel-$s/00-live-view     # live view after the screen: as before it
done
same panel-on4/08-down-4 panel-on4/place-with-text-line     # four steps down: the first Myset again
same panel-on0/04-place panel-off4/04-place                 # no Myset saved: the place is iAUTO's, as with the row Off
same panel-on0/place-with-text-line panel-off4/place-with-text-line
for f in 01-open 02-setup 03-art 10-scn; do same panel-on4/$f panel-base-on4/$f; done   # other places: as armed-2
