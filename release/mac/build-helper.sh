#!/bin/sh
# Build the macOS camera helper (cli/src/epm2mod/ptp_helper.swift) as one universal file for Apple silicon and Intel
# Macs, signed ad hoc, so `epm2mod camera agent install` needs no swiftc on the user's Mac. The release zip carries it
# beside the source; make-dmg.sh signs it again with the Developer ID for the disk image.
#   build-helper.sh [OUT]   default OUT: cli/src/epm2mod/EPM2Mod Camera Helper
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SOURCE="$ROOT/cli/src/epm2mod/ptp_helper.swift"
OUT=${1:-"$ROOT/cli/src/epm2mod/EPM2Mod Camera Helper"}
WORK=$(mktemp -d)
trap 'rm -rf "${WORK:?}"' EXIT
# macOS 11 is the first with Apple silicon; ImageCaptureCore's PTP pass-through needs 10.15.
for arch in arm64 x86_64; do
  swiftc -O -target "$arch-apple-macos11" "$SOURCE" -o "$WORK/$arch"
done
lipo -create "$WORK/arm64" "$WORK/x86_64" -output "$WORK/ptp_helper"
codesign --force --sign - --identifier org.epm2mod.ptp-helper "$WORK/ptp_helper"
codesign --verify --strict "$WORK/ptp_helper"
lipo "$WORK/ptp_helper" -verify_arch arm64 x86_64
# With no arguments the helper prints its usage and exits with 2: it starts on this Mac.
status=0
"$WORK/ptp_helper" 2>/dev/null || status=$?
[ "$status" = 2 ] || { echo "the helper did not start (exit $status)" >&2; exit 1; }
mv "$WORK/ptp_helper" "$OUT"
echo "$OUT"
