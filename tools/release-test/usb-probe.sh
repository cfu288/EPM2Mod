#!/bin/bash
# usb-probe.sh OUT: the USB probe of the release test, on the Mac (the steps of
# experiments/2026-12-10-card-corruption/PROBE.md). It checks that the camera writes nothing to the card after a USB
# session with Debug Log On. The owner only pulls the cable and moves the card to the Mac's reader.
# Needs: the camera plugged in with the camera off (USB Storage), the helper ~/usb-live/serve.sh running, and
# host/debug-log-on.txt next to this script. Writes into OUT the files that `release_check.py --usb OUT` reads.
set -u
OUT=${1:?usage: usb-probe.sh OUT}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
vol() { for d in /Volumes/*/; do [ -d "${d}DCOLYMP" ] && { echo "${d%/}"; return; }; done; }
wait_vol() { for _ in $(seq 1 "$1"); do V=$(vol); [ -n "$V" ] && return 0; sleep 1; done; return 1; }
verify() { diskutil verifyVolume "$1" > "$2" 2>&1; echo "exit $?" >> "$2"; }
say() { echo "usb-probe: $*"; }

wait_vol 60 || { say "no card with DCOLYMP is mounted: plug the camera in with the camera off"; exit 1; }
DEV=$(diskutil info "$V" | awk '/Device Node/ {print $3}')
verify "$DEV" "$OUT/verify-before.txt"
grep -q "^exit 0$" "$OUT/verify-before.txt" || { say "the card does not verify before the probe: stop"; exit 1; }

# Debug Log On over the cable; the camera's disk must not be mounted on the Mac while the helper talks to it
diskutil unmount "$V" > /dev/null 2>&1 || { say "unmount refused: stop"; exit 1; }
rm -f ~/usb-live/out/usb-probe-on.log
cp "$HERE/host/debug-log-on.txt" ~/usb-live/in/usb-probe-on.txt
for _ in $(seq 1 180); do grep -q "^exit " ~/usb-live/out/usb-probe-on.log 2>/dev/null && break; sleep 1; done
cp ~/usb-live/out/usb-probe-on.log "$OUT/debug-log-on.log" 2> /dev/null
grep -q "^exit 0$" "$OUT/debug-log-on.log" 2> /dev/null || { say "Debug Log On did not read back: stop"; exit 1; }

# the computer's writes: delete the log, copy a 43 MB file, then unmount without force
diskutil mount "$DEV" > /dev/null 2>&1; wait_vol 30 || { say "the card did not mount again: stop"; exit 1; }
rm -f "$V/EPM2LOG.BIN"
cp "$V/DCOLYMP/E1019999.BIN" "$V/PROBE.BIN" && sync
shasum -a 256 "$V/PROBE.BIN" | awk '{print $1}' > "$OUT/probe-before.sha256"
diskutil unmount "$V" > /dev/null 2>&1 || { say "unmount refused: stop"; exit 1; }
verify "$DEV" "$OUT/verify-copy.txt"
grep -q "^exit 0$" "$OUT/verify-copy.txt" || { say "the card does not verify after the copy: stop"; exit 1; }

say "OWNER: pull the USB cable now (no button on the camera), then put the card in the Mac's card reader."
# the camera's disk goes away with the cable; the card comes back from the reader
for _ in $(seq 1 600); do diskutil info "$DEV" > /dev/null 2>&1 || break; sleep 1; done
wait_vol 900 || { say "the card did not appear in the reader within 15 minutes"; exit 1; }
DEV=$(diskutil info "$V" | awk '/Device Node/ {print $3}')
(cd "$V" && find . -maxdepth 1 -type f ! -name '.*' -exec stat -f '%z %N' {} + | sed 's#\./##' | sort -k2) > "$OUT/root-after.txt"
if [ -f "$V/PROBE.BIN" ]; then shasum -a 256 "$V/PROBE.BIN" | awk '{print $1}' > "$OUT/probe-after.sha256"; else echo missing > "$OUT/probe-after.sha256"; fi
verify "$DEV" "$OUT/verify-reader.txt"
say "done: the results are in $OUT. Tell Claude the probe is done."
