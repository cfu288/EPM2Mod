#!/bin/bash
# premf-runs.sh OUTDIR CARDDIR: the emulator runs of the Preset MF build (design.md section 5.9), from the repository root.
# BIN=FILE: another image; CMP=1: only the Button Function pickers (for the comparison with light-box-dial).
S=${1:?OUTDIR}
C=${2:?CARDDIR}
export OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 STEPS=1
BIN=${BIN:-build/snap-focus.BIN}
RUN="tools/node.sh node experiments/2026-11-28-snap-focus/scripts/snapshots.mjs $BIN build/emu/state/snap-p.json $C"
NAV="w:500 key:MENU key:RIGHT key:OK w:500 key:DOWN key:DOWN key:DOWN key:RIGHT w:500 key:RIGHT w:800"
D8="key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN"
BF="w:500 key:MENU key:RIGHT key:OK w:500 key:DOWN key:DOWN key:DOWN key:RIGHT w:500 key:DOWN key:RIGHT w:500 key:RIGHT w:500"
OUTLV="key:MENU w:500 key:MENU w:500 key:MENU w:2000"
LV="set16:8612:2319 key:MENU w:1500 key:MENU w:2500 shot:lv-af key:CUSTOM2 w:4000 shot:lv"
r() { n=$1; shift; (timeout 3000 $RUN $S/$n "$@" > $S/$n.txt 2>&1; echo exit $? >> $S/$n.txt) & }
if [ -n "$CMP" ]; then
  r c1 $BF shot:bf key:RIGHT w:800 shot:fn-picker key:MENU w:500 key:DOWN w:300 key:RIGHT w:800 shot:rec-picker key:UP w:300 shot:rec-picker-up key:MENU w:500 key:DOWN w:300 key:RIGHT w:800 shot:right-picker key:UP w:300 shot:right-picker-up
  wait; exit
fi
r m1 $NAV $D8 w:300 shot:row-default key:RIGHT w:800 shot:list-2m key:DOWN key:DOWN key:DOWN key:DOWN w:300 shot:list-inf key:DOWN w:300 shot:list-hyperfocal key:OK w:800 shot:row-h key:RIGHT w:800 key:UP key:UP key:UP key:UP key:UP key:UP key:UP w:300 shot:list-1m key:OK w:800 shot:row-1m tag:D7D1
FAKELENS=1 r f1 tag16:8612 $BF shot:bf-stock key:RIGHT w:800 shot:fn-picker-stock key:DOWN key:DOWN w:300 shot:fn-picker-magnify key:DOWN w:300 shot:fn-picker-preset-mf key:DOWN w:300 shot:fn-picker-hdr-bkt key:UP w:300 key:OK w:500 shot:bf-preset-mf tag16:8612 $OUTLV shot:lv-af key:CUSTOM2 w:4000 shot:lv-pmf-2m key:CUSTOM2 w:3000 shot:lv-af-again tag:C021 key:CUSTOM2 w:3000 tag:C021 key:MENU w:1500 key:MENU w:2500 shot:lv-pmf-after-menu
FAKELENS=1 r f2 $BF key:RIGHT w:800 key:UP key:UP key:UP key:UP key:UP key:UP key:UP key:UP key:UP w:300 shot:fn-picker-mf key:OK w:500 tag16:8612 $OUTLV shot:lv-af key:CUSTOM2 w:3000 shot:lv-mf tag:C021 key:CUSTOM2 w:3000 shot:lv-af-again tag:C021
FAKELENS=1 r v7 set:D7D1:7 $LV
FAKELENS=1 r v5 set:D7D1:5 $LV
FAKELENS=1 r v4 set:D7D1:4 $LV
r v0n set:D7D1:0 $LV tag:C021 key:CUSTOM2 w:3000 shot:lv2 tag:C021
FAKELENS=refuse r v0r set:D7D1:0 $LV tag:C021 w:3000 shot:lv-later tag:C021
# r0: in MF without the label, as after a restart: Preset MF on, then its RAM state cleared (w32 of the state bytes)
FAKELENS=1 r r0 set16:8612:2319 key:MENU w:1500 key:MENU w:2500 key:CUSTOM2 w:3000 w32:BE4FD0A8:0 w:3000 shot:lv-mf-no-label tag:C021 key:CUSTOM2 w:3000 shot:lv tag:C021 key:CUSTOM2 w:3000 shot:lv-af tag:C021
FAKELENS=1 FOCAL=12 r v2 set:D7D1:2 $LV
FAKELENS=1 FOCAL=25 r v5b set:D7D1:5 $LV
wait
