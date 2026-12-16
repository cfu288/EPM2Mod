#!/bin/sh
# Make EPM2Mod-VERSION.dmg from the release zip (epm2mod release package), on a Mac: EPM2Mod.app (its program and
# camera extension from camera-extension/build.sh, launch.sh and the zip's folder) next to a link to Applications. Run
# the app from the disk image, or drag it to Applications to keep it (the camera for Zoom, Meet and FaceTime needs that).
#   make-dmg.sh ZIP [OUT_DIR]
# Environment:
#   EPM2MOD_SIGN_IDENTITY   a "Developer ID Application: ..." certificate in the keychain; default: ad-hoc (local tests)
#   EPM2MOD_NOTARY_PROFILE  a notarytool keychain profile (xcrun notarytool store-credentials): notarize and staple
# With an identity, also (macOS starts a camera extension only with both profiles):
#   EPM2MOD_TEAM_ID         the identity's team ID
#   EPM2MOD_APP_PROFILE     the Developer ID provisioning profile of io.github.cfu288.epm2mod (System Extension)
#   EPM2MOD_EXT_PROFILE     the Developer ID provisioning profile of io.github.cfu288.epm2mod.camera.extension
# An ad hoc app opens the installer, but macOS does not load its camera extension.
set -eu
ZIP=$1
OUT=${2:-.}
HERE=$(cd "$(dirname "$0")" && pwd)
IDENTITY=${EPM2MOD_SIGN_IDENTITY:--}
PROFILE=${EPM2MOD_NOTARY_PROFILE:-}
[ -n "$PROFILE" ] && [ "$IDENTITY" = - ] && { echo "notarizing needs EPM2MOD_SIGN_IDENTITY" >&2; exit 1; }
TEAM=${EPM2MOD_TEAM_ID:-}
if [ "$IDENTITY" != - ]; then
  [ -n "$TEAM" ] || { echo "signing needs EPM2MOD_TEAM_ID" >&2; exit 1; }
  for p in "${EPM2MOD_APP_PROFILE:-}" "${EPM2MOD_EXT_PROFILE:-}"; do
    [ -f "$p" ] || { echo "signing needs EPM2MOD_APP_PROFILE and EPM2MOD_EXT_PROFILE: without them the camera for Zoom, Meet and FaceTime would not work" >&2; exit 1; }
  done
fi
TEAM=${TEAM:-AAAAAAAAAA} # ad hoc: any ten characters

WORK=$(mktemp -d)
trap 'rm -rf "${WORK:?}"' EXIT
ditto -x -k "$ZIP" "$WORK/zip"
FOLDER=$(ls "$WORK/zip")
VERSION=${FOLDER#EPM2Mod-}
[ "$FOLDER" != "$VERSION" ] || { echo "$ZIP: no EPM2Mod-VERSION folder in it" >&2; exit 1; }

APP="$WORK/dmg/EPM2Mod.app"
mkdir -p "$WORK/dmg"
# osacompile makes the app's bundle, Info.plist and icon; the Swift program replaces the AppleScript applet in it.
osacompile -o "$APP" -e 'return'
rm -rf "${APP:?}/Contents/MacOS/applet" "${APP:?}/Contents/Resources/Scripts"
# One bundle version for the app, its camera extension and the menu bar app: the commit's time (UTC), as three
# integers (YEAR.MMDD.HHMMSS). macOS replaces an active camera extension only with another version, and a later
# commit's build has a greater one: the date alone gave every build of a day the same version (task 040, 2026-12-16).
build_version() {  # a commit's version: build_version REV
  t=$(git -C "$HERE" show -s --format=%ct "$1" 2>/dev/null) || return 1
  date -u -r "$t" '+%Y %m%d %H%M%S' | awk '{ printf "%d.%d.%d", $1, $2, $3 }'
}
BUILD=${EPM2MOD_BUILD_VERSION:-$(build_version HEAD || date -u '+%Y %m%d %H%M%S' | awk '{ printf "%d.%d.%d", $1, $2, $3 }')}
if LAST=$(build_version HEAD^); then
  greater=$(printf '%s\n%s\n' "$LAST" "$BUILD" | sort -t. -k1,1n -k2,2n -k3,3n | tail -1)
  [ "$greater" = "$BUILD" ] && [ "$BUILD" != "$LAST" ] || {
    echo "bundle version $BUILD is not greater than the parent commit's $LAST: macOS would keep the old extension" >&2
    exit 1
  }
fi
"$HERE/camera-extension/build.sh" "$WORK/swift" "$BUILD"
cp "$WORK/swift/EPM2Mod" "$APP/Contents/MacOS/EPM2Mod"
EXT_ID=io.github.cfu288.epm2mod.camera.extension
EXT="$APP/Contents/Library/SystemExtensions/$EXT_ID.systemextension"
mkdir -p "$APP/Contents/Library/SystemExtensions"
ditto "$WORK/swift/$EXT_ID.systemextension" "$EXT"
sed -i '' "s/@TEAM@/$TEAM/g" "$EXT/Contents/Info.plist"
# the menu bar app, a login item the app's program registers (EPM2Mod menubar on)
MENUBAR="$APP/Contents/Library/LoginItems/EPM2Mod Webcam.app"
mkdir -p "$APP/Contents/Library/LoginItems"
ditto "$WORK/swift/EPM2Mod Webcam.app" "$MENUBAR"
cp "$HERE/launch.sh" "$APP/Contents/Resources/launch.sh"
chmod +x "$APP/Contents/Resources/launch.sh"
ditto "$WORK/zip/$FOLDER" "$APP/Contents/Resources/EPM2Mod"
PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string io.github.cfu288.epm2mod "$PLIST"
plutil -replace CFBundleExecutable -string EPM2Mod "$PLIST"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$BUILD" "$PLIST"
xattr -cr "$APP"

# The camera helper of the release zip (build-helper.sh) is signed ad hoc. Notarization accepts the disk image only
# when each program in it has a Developer ID signature with the hardened runtime.
HELPER="$APP/Contents/Resources/EPM2Mod/cli/src/epm2mod/ptp_helper"
[ -f "$HELPER" ] || { echo "the zip has no camera helper (cli/src/epm2mod/ptp_helper): tethering would not work" >&2; exit 1; }
chmod +x "$HELPER"
if [ "$IDENTITY" != - ]; then
  codesign --force --options runtime --timestamp --entitlements "$HERE/helper.entitlements" \
    --identifier org.epm2mod.ptp-helper --sign "$IDENTITY" "$HELPER"
fi

# entitlements NAME: the camera-extension/NAME/entitlements.plist with the team ID
entitlements() {
  sed "s/@TEAM@/$TEAM/g" "$HERE/camera-extension/$1/entitlements.plist" > "$WORK/$1.entitlements"
  echo "$WORK/$1.entitlements"
}
# The app seals the code inside it, so the extension is signed first.
if [ "$IDENTITY" = - ]; then
  codesign --force --sign - "$MENUBAR"
  codesign --force --sign - --entitlements "$(entitlements extension)" "$EXT"
  # The app's install entitlement is valid only with its profile: an ad hoc app with it would not open.
  codesign --force --sign - "$APP"
else
  cp "$EPM2MOD_EXT_PROFILE" "$EXT/Contents/embedded.provisionprofile"
  cp "$EPM2MOD_APP_PROFILE" "$APP/Contents/embedded.provisionprofile"
  codesign --force --options runtime --timestamp --sign "$IDENTITY" "$MENUBAR"
  codesign --force --options runtime --timestamp --entitlements "$(entitlements extension)" --sign "$IDENTITY" "$EXT"
  codesign --force --options runtime --timestamp --entitlements "$(entitlements app)" --sign "$IDENTITY" "$APP"
  # macOS starts the signed program only when it accepts the profile and the install entitlement (usage: exit 2).
  status=0
  "$APP/Contents/MacOS/EPM2Mod" camera > /dev/null || status=$?
  [ "$status" = 2 ] || { echo "macOS did not start the signed app (exit $status): check EPM2MOD_APP_PROFILE" >&2; exit 1; }
fi
codesign --verify --strict --verbose=2 "$APP"

ln -s /Applications "$WORK/dmg/Applications"
mkdir -p "$OUT"
DMG="$OUT/EPM2Mod-$VERSION.dmg"
hdiutil create -quiet -volname "EPM2Mod $VERSION" -srcfolder "$WORK/dmg" -format UDZO -ov "$DMG"
# hdiutil can return while its diskimages-helper still has the image open: an attach then fails with "Resource
# temporarily unavailable" (CI 2026-12-13 and 12-14). Wait until no process has it open.
i=0
while lsof "$DMG" >/dev/null 2>&1; do
  [ "$i" -lt 60 ] || { echo "$DMG: still open after 60 s" >&2; lsof "$DMG" >&2; exit 1; }
  [ "$i" -gt 0 ] || { echo "waiting for these to close $DMG:"; lsof "$DMG"; }
  i=$((i + 1))
  sleep 1
done
[ "$IDENTITY" = - ] || codesign --force --timestamp --sign "$IDENTITY" "$DMG"

if [ -n "$PROFILE" ]; then
  RESULT=$(xcrun notarytool submit "$DMG" --keychain-profile "$PROFILE" --wait --output-format json)
  echo "$RESULT"
  case "$RESULT" in
    *'"status":"Accepted"'*) ;;
    *) echo "notarization failed: xcrun notarytool log ID --keychain-profile $PROFILE gives the reason" >&2; exit 1 ;;
  esac
  xcrun stapler staple "$DMG"
  spctl --assess --type open --context context:primary-signature --verbose=2 "$DMG"
fi
echo "$DMG"
