#!/bin/sh
# Compile EPM2Mod.app's program and its camera extension (the camera "EPM2Mod E-PM2" for Zoom, Meet, FaceTime and
# OBS), universal for Apple silicon and Intel Macs, unsigned. make-dmg.sh puts them into EPM2Mod.app and signs them.
# Also compiles the menu bar app (EPM2Mod Webcam.app, for Contents/Library/LoginItems) and four checks: reader-check,
# menubar-check and helper-check (CI, no camera) and capture-check (a Mac with the camera extension on).
#   build.sh OUT_DIR [VERSION [BUILD]]
# OUT_DIR gets: EPM2Mod (the app's program, macOS 11+), io.github.cfu288.epm2mod.camera.extension.systemextension
# (macOS 13+; its Info.plist has the short version VERSION and the bundle version BUILD, which make-dmg.sh sets, by
# default the UTC date and the time in seconds, and the team prefix @TEAM@ for make-dmg.sh to
# fill), EPM2Mod Webcam.app (macOS 13+), reader-check, menubar-check, helper-check and capture-check.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:?usage: build.sh OUT_DIR [VERSION [BUILD]]}
VERSION=${2:-$(date -u +%Y.%m.%d)}
BUILD=${3:-$(date -u +%s)}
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
compile "$OUT/reader-check" 13 "$HERE/checks/reader/main.swift" "$HERE/extension/MJPEG.swift" \
  "$HERE/extension/H264.swift" "$HERE/extension/Sample.swift"
MENUBAR="$OUT/EPM2Mod Webcam.app"
rm -rf "${MENUBAR:?}"
mkdir -p "$MENUBAR/Contents/MacOS"
compile "$MENUBAR/Contents/MacOS/EPM2Mod Webcam" 13 "$HERE/menubar/main.swift" "$HERE/menubar/Webcam.swift" \
  "$HERE/menubar/Screen.swift" "$HERE/extension/MJPEG.swift"
sed "s/@VERSION@/$VERSION/g; s/@BUILD@/$BUILD/g" "$HERE/menubar/Info.plist" > "$MENUBAR/Contents/Info.plist"
plutil -lint -s "$MENUBAR/Contents/Info.plist"
compile "$OUT/menubar-check" 13 "$HERE/checks/menubar/main.swift" "$HERE/menubar/Webcam.swift" \
  "$HERE/menubar/Screen.swift" "$HERE/extension/MJPEG.swift"
# the camera helper's request loop: ptp_helper.swift up to its program part, and the program of the check
# (make-dmg.sh runs this from a release zip, which has no cli/src: no helper-check there)
HELPER_SOURCE="$HERE/../../../cli/src/epm2mod/ptp_helper.swift"
if [ -f "$HELPER_SOURCE" ]; then
  sed '/^let args = CommandLine.arguments$/,$d' "$HELPER_SOURCE" > "$WORK/Helper.swift"
  compile "$OUT/helper-check" 11 "$WORK/Helper.swift" "$HERE/checks/helper/main.swift"
fi
sed "s/@VERSION@/$VERSION/g; s/@BUILD@/$BUILD/g" "$HERE/extension/Info.plist" > "$EXT/Contents/Info.plist"
plutil -lint -s "$EXT/Contents/Info.plist"
echo "$OUT (version $VERSION, build $BUILD)"
