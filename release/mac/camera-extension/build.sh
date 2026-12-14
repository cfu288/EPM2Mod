#!/bin/sh
# Compile EPM2Mod.app's program and its camera extension (the camera "EPM2Mod E-PM2" for Zoom, Meet, FaceTime and
# OBS), universal for Apple silicon and Intel Macs, unsigned. make-dmg.sh puts them into EPM2Mod.app and signs them.
# Also compiles the two checks: reader-check (CI, no camera) and capture-check (a Mac with the camera extension on).
#   build.sh OUT_DIR [VERSION]
# OUT_DIR gets: EPM2Mod (the app's program, macOS 11+), io.github.cfu288.epm2mod.camera.extension.systemextension
# (macOS 13+; its Info.plist has VERSION, default the UTC date and time, and the team prefix @TEAM@ for make-dmg.sh to
# fill), reader-check and capture-check.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:?usage: build.sh OUT_DIR [VERSION]}
VERSION=${2:-$(date -u +%Y%m%d.%H%M)}
EXT_ID=io.github.cfu288.epm2mod.camera.extension
WORK=$(mktemp -d)
trap 'rm -rf "${WORK:?}"' EXIT

# compile OUT MACOS SOURCE...: one universal file
compile() {
  out=$1
  macos=$2
  shift 2
  for arch in arm64 x86_64; do
    swiftc -O -target "$arch-apple-macos$macos" "$@" -o "$WORK/bin.$arch"
  done
  lipo -create "$WORK/bin.arm64" "$WORK/bin.x86_64" -output "$out"
  lipo "$out" -verify_arch arm64 x86_64
}

mkdir -p "$OUT"
EXT="$OUT/$EXT_ID.systemextension"
rm -rf "${EXT:?}"
mkdir -p "$EXT/Contents/MacOS"
# macOS 11 is the first with Apple silicon; the camera extension needs macOS 13, where the app offers it.
compile "$OUT/EPM2Mod" 11 "$HERE/app/main.swift"
compile "$EXT/Contents/MacOS/$EXT_ID" 13 "$HERE"/extension/*.swift
compile "$OUT/capture-check" 13 "$HERE/checks/capture/main.swift"
compile "$OUT/reader-check" 13 "$HERE/checks/reader/main.swift" "$HERE/extension/MJPEG.swift"
sed "s/@VERSION@/$VERSION/g" "$HERE/extension/Info.plist" > "$EXT/Contents/Info.plist"
plutil -lint -s "$EXT/Contents/Info.plist"
echo "$OUT (version $VERSION)"
