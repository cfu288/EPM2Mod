#!/usr/bin/env bash
# Develop the test RAW on the camera with the 12 film simulations of the LUT fit pack, with no hands on the camera
# except the power button, then score the JPEGs against the fitter's prediction. Designed, not run (NOTES.md section 5).
#
#   experiments/2026-12-12-lut-fit/scripts/camera-run.sh prepare   # fit, pack, stage the script (no camera)
#   experiments/2026-12-12-lut-fit/scripts/camera-run.sh arm       # camera on USB, Storage: copy files, arm one run
#   (pull the cable; press ON/OFF; the run starts at live view and ends with three half-presses, about 90 s)
#   experiments/2026-12-12-lut-fit/scripts/camera-run.sh collect   # camera on USB again: check, copy JPEGs and log
#   experiments/2026-12-12-lut-fit/scripts/camera-run.sh analyse   # score camera against model and LUT
#
# Environment: CHECKOUT (default: this repository; a worktree lacks them) holds what git does not keep (build/blocks, experiments/2026-11-09-film-portra/out and calib,
# web/apps/site/public/lut/firmware-tables.json); LUTS holds the Fujifilm Camera Profiles .cube files (make_pack.py);
# BUILD is the build on the camera (default myset-panel-14); IBIS=--disable-ibis for the owner's camera.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
CHECKOUT=${CHECKOUT:-$ROOT}
BUILD=${BUILD:-myset-panel-14}
IBIS=${IBIS:---disable-ibis}
STAGE="$CHECKOUT/build/lut-fit/card"
OUT="$CHECKOUT/build/fw-test/lut-fit"
RAW="$ROOT/experiments/2026-11-09-film-portra/testraw/PB130001.ORF"
SRC="$HERE/lut-camera.src"

# the card's disk while the camera is in USB mode Storage: the partition whose label the camera gives the card
card_device() {
  lsblk -rpo NAME,LABEL,TRAN | awk '$2 ~ /^(Untitled|NO_NAME|EOS_DIGITAL|OLYMPUS)$/ {print $1; exit}'
}

mount_card() {
  local dev
  dev=$(card_device)
  [ -n "$dev" ] || { echo "no card disk: connect the camera with USB Mode Storage" >&2; exit 1; }
  udisksctl mount -b "$dev" --no-user-interaction | sed -E 's/.* at (.*)\.?$/\1/; s/\.$//'
}

unmount_card() {
  udisksctl unmount -b "$(card_device)" --no-user-interaction
}

case "${1:-}" in
  prepare)
    (cd "$ROOT" && uv run --group research --with colour-science python "$HERE/make_pack.py" --checkout "$CHECKOUT" --luts "${LUTS:?set LUTS to the folder of the Fujifilm Camera Profiles .cube files}")
    mkdir -p "$STAGE/DCIM/100OLYMP"
    cp "$CHECKOUT/build/EPM2LOOK-lut-fit.BIN" "$STAGE/EPM2LOOK.BIN"
    cp "$RAW" "$STAGE/DCIM/100OLYMP/PB130001.ORF"
    (cd "$ROOT" && uv run epm2mod script stage "$SRC" "$STAGE" --build "$BUILD" $IBIS)
    sha256sum "$STAGE/EPM2LOOK.BIN" "$STAGE/EPM2CMD.BIN"
    ;;
  arm)
    (cd "$ROOT" && uv run epm2mod camera snapshot "$CHECKOUT/build/lut-fit/before.json")
    dir=$(mount_card)
    # the run develops the newest picture: the card's folder holds the test RAW alone
    [ -z "$(ls -A "$dir/DCIM/100OLYMP" 2>/dev/null)" ] || { echo "$dir/DCIM/100OLYMP is not empty: move its pictures off first" >&2; unmount_card; exit 1; }
    mkdir -p "$dir/DCIM/100OLYMP"
    cp "$STAGE/EPM2LOOK.BIN" "$STAGE/EPM2CMD.BIN" "$dir/"
    cp "$STAGE/DCIM/100OLYMP/PB130001.ORF" "$dir/DCIM/100OLYMP/"
    rm -f "${dir:?}/EPM2LOG.BIN"
    sync
    unmount_card
    (cd "$ROOT" && uv run epm2mod camera run data/cam/script-arm.txt)
    echo "Pull the cable, press ON/OFF, wait for three half-presses (about 90 s), switch off, connect again."
    ;;
  collect)
    (cd "$ROOT" && uv run epm2mod camera run data/cam/script-after.txt)
    (cd "$ROOT" && uv run epm2mod camera snapshot "$CHECKOUT/build/lut-fit/after.json")
    (cd "$ROOT" && uv run epm2mod camera diff "$CHECKOUT/build/lut-fit/before.json" "$CHECKOUT/build/lut-fit/after.json") || true
    dir=$(mount_card)
    mkdir -p "$OUT"
    cp "$dir"/DCIM/100OLYMP/*.JPG "$dir/EPM2LOG.BIN" "$OUT/"
    unmount_card
    (cd "$ROOT" && uv run epm2mod script read "$OUT/EPM2LOG.BIN" "$SRC" --build "$BUILD" $IBIS)
    ls "$OUT"/*.JPG | wc -l
    ;;
  analyse)
    (cd "$ROOT" && uv run --group research --with colour-science python "$HERE/analyse.py" --checkout "$CHECKOUT" "$OUT")
    ;;
  *)
    sed -n '2,13p' "$0"
    exit 2
    ;;
esac
