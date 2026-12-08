#!/bin/zsh
# crawl-all.sh CONFIG IMAGE...: run the menu crawl units of one configuration on the images, PAR (default: one for each
# processor) at a time.
# CONFIG = <mode>-<card|nocard>-<full|shallow>, mode in iauto p movie art.
# IMAGE: stock, data/builds/NAME.json, a .BIN file or a folder of unpacked blocks.
# Output: EMU_OUT/crawl/CONFIG/<image name>/<unit>.NN...png and <unit>.log.json (EMU_OUT default: build/emu/out).
# "full" = DEPTH 4 (every sub-screen, every list scrolled to its end); "shallow" = DEPTH 1 (each row's first
# sub-screen, scrolled). With a card the clock is set too (E101_RTC), as on a camera in use; without a card the
# clock is not set (the emulator's default). Compare two outputs with crawldiff.py, or with crawlcmp.py when one
# image has one more Custom Menu row. Each image starts from its state EMU_STATE/NAME-MODE.json (emulator/mkstate).
# An image whose output folder is the result of the same run is not crawled again: the folder's file .key is the
# sha256 of everything its units read (the firmware file, the state, the emulator, these tools, Node, the options and
# the units' commands). NO_CACHE=1 crawls it again; so does the removal of the folder.
# SHARD=i/n runs every n-th unit, from unit i (1..n): n computers each run one part, for example a CI matrix. The
# parts have different files, so the n output folders of an image, copied into one folder, are the whole crawl.
# Exit status: 0 every unit ended well, 1 a unit failed (its line says so), 2 wrong arguments, 3 not set up.
. ${0:A:h}/env.sh
(( $# >= 2 )) || { sed -n '2,16p' $0; exit 2 }
cfg=$1; shift; imgs=($@)
mode=${cfg%%-*}; rest=${cfg#*-}; card=${rest%%-*}; depth=${rest#*-}
case $mode in
  iauto) pre=(w:500 key:MENU key:LEFT key:LEFT key:OK);;
  p)     pre=(w:500 key:MENU key:RIGHT key:OK);;
  movie) pre=(w:500 key:MENU key:RIGHT key:RIGHT key:OK);;
  art)   pre=(w:500 key:OK w:500 key:MENU key:LEFT key:OK);;
  *)     echo "unknown mode $mode"; exit 2;;
esac
[[ $depth == full ]] && D=4 || D=1
cardsrc=$EMU_OUT/crawl/cardsrc; mkdir -p $cardsrc/DCIM/100OLYMP
# the sha256 of what every unit reads, but its image and its state
tools() {
  { find $OM_EMU_DIR $BOOT $EMU/e101 $cardsrc $NODE -type f -not -path '*/.git/*' -print0 | sort -z | xargs -0 sha256sum
    env | grep -E '^(E101_|EMU_|OM_EMU_|BOOTMS=|MAXLIST=|MAXSHOTS=|BUDGET=|TOPMAX=|DEPTH=)' | sort } | sha256sum
}
read1() { sha256sum $@ | sha256sum }  # the sha256 of what the units of one image read: its firmware file, its state
t=$(tools)
jobs=(); crawled=()
for img in $imgs; do
  out=$EMU_OUT/crawl/$cfg/$(imgname $img)
  dir=$(blocks $img) || exit 3; st=$(state $img $mode) || exit 3
  # the firmware file that the units read (forkcli.mjs: EMU_BIN first); none for a folder of unpacked blocks
  bin=${EMU_BIN:-$(python3 -c "import sys; sys.path.insert(0, '$EMU'); import emuenv; print(emuenv.image_bin(sys.argv[1])[1])" $img 2>/dev/null)}
  envs="BLOCKS=$dir ${bin:+EMU_BIN=$bin} E101_STATE=$st DEPTH=$D"
  [[ $card == card ]] && envs="$envs E101_CARD=$cardsrc E101_RTC=2026-11-14T12:00:00"
  mine=()
  u() { mine+=("env $envs ${3:+DEPTH=$3} $4 $NODE $BOOT/crawl.mjs $out $1 $pre shot:start $2 > $out/$1.out 2>&1 || { echo UNIT FAILED: $1, exit status \$? >> $out/$1.out; exit 1 }"); }
  u tabs "" 0
  u sm1 "key:RIGHT" "" BUDGET=500; u sm2 "key:DOWN key:RIGHT" "" BUDGET=700; u pb "key:DOWN key:DOWN key:RIGHT"
  u cust "key:DOWN key:DOWN key:DOWN key:RIGHT" 0
  # the Custom Menu's rows are one long list (groups A..K follow each other): walk it in chunks of 8 rows
  if [[ $depth != full ]]; then u custrows "key:DOWN key:DOWN key:DOWN key:RIGHT key:RIGHT" 0; fi
  # custA: the lists of the rows of group A (shallow runs)
  if [[ $depth != full ]]; then u custA "key:DOWN key:DOWN key:DOWN key:RIGHT key:RIGHT" 1 "TOPMAX=11"; fi
  g=""; [[ $depth == full ]] && for k in {00..15}; do u custrows$k "key:DOWN key:DOWN key:DOWN key:RIGHT key:RIGHT $g" "" "TOPMAX=8"; g="$g key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN"; done
  u acc "key:DOWN key:DOWN key:DOWN key:DOWN key:RIGHT" "" BUDGET=400; u setup "key:DOWN key:DOWN key:DOWN key:DOWN key:DOWN key:RIGHT" "" BUDGET=400
  # CRAWL_UNITS="tabs cust": run only these units (default: all)
  [[ -n $CRAWL_UNITS ]] && mine=(${(f)"$(print -l $mine | grep -E "crawl\.mjs [^ ]+ (${CRAWL_UNITS// /|}) ")"})
  if [[ -n $SHARD ]]; then
    [[ $SHARD == <1->/<1-> ]] && (( ${SHARD%/*} <= ${SHARD#*/} )) || { echo "SHARD=$SHARD: not i/n, i from 1 to n"; exit 2 }
    part=(); for (( k = ${SHARD%/*}; k <= $#mine; k += ${SHARD#*/} )); do part+=($mine[k]); done; mine=($part)
  fi
  [[ -n $bin ]] && key=$({ print -r -- $t; read1 $bin $st; print -l $mine } | sha256sum) || key=
  if [[ -z $NO_CACHE && -n $key && -f $out/.key && $(<$out/.key) == $key ]]; then
    echo "$cfg $(imgname $img): not crawled again, $out is the result of the same run (NO_CACHE=1 crawls it again)"
  else
    rm -rf $out; mkdir -p $out; jobs+=($mine)
    [[ -n $key ]] && crawled+=("$out|$bin|$st|$(read1 $bin $st)|$key")
  fi
done
print -l $jobs | xargs -r -P ${PAR:-$(nproc)} -I{} zsh -c "{}"; failed=$?
# a key is written when every unit ended well and what the units read is the same after the run as before it
if (( failed == 0 )) && [[ $(tools) == $t ]]; then
  for c in $crawled; do w=(${(s:|:)c}); [[ $(read1 $w[2] $w[3]) == $w[4] ]] && print -r -- $w[5] > $w[1]/.key; done
fi
for img in $imgs; do echo "== $cfg $(imgname $img)"; cat $EMU_OUT/crawl/$cfg/$(imgname $img)/*.out | cut -c1-260; done
(( failed == 0 )) || { echo "crawl-all.sh: a unit failed: see the lines UNIT FAILED above" >&2; exit 1 }
