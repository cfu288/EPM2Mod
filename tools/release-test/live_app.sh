#!/bin/sh
# Run kind app: the webcam from the shipped Mac app (the disk image CI makes), with no hands, and its run file.
#   app.sh DMG OUT.json SHA256 PORT CABLE [SECONDS]
# PORT is direct or dock, CABLE the cable used. Before: the camera has the webcam build and is plugged in (camera off,
# cable in, camera on) in USB mode MTP. It reads every side effect (live_sides.py read start), logs USB attaches, starts the
# app from the disk image as EPM2Mod.app does (launch.sh, serve on port 8899), starts the webcam through the app's own
# API, reads OBS's address for SECONDS (default 60) keeping each picture's arrival time and the frame size, stops the
# webcam, saves the app's session report, closes the app as Close the installer does, reads every side effect again and
# writes OUT.json (plan app). It prints no verdict: `release_check.py --live OUT.json SHA256` decides. Research code.
set -u
DMG=$1 OUT=$2 SHA=$3 USBPORT=$4 CABLE=$5
RUN=${6:-60}
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
PORT=8899
MNT=$(mktemp -d)
DEST="$HOME/Library/Application Support/EPM2Mod"
LOG="$DEST/start.log"
sides() { uv run python "$HERE/live_sides.py" "$@"; }
sides read start "$WORK/part.json" || { echo "the start read failed"; exit 1; }
sides watch "$WORK/usb.json" &
WATCH=$!
hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG" >/dev/null || { echo "cannot mount $DMG"; exit 1; }
trap 'hdiutil detach "$MNT" >/dev/null 2>&1' EXIT
ENDED=

rm -f "$LOG"
"$MNT/EPM2Mod.app/Contents/Resources/launch.sh" serve --no-browser --port "$PORT" &
APP=$!
TOKEN=
for _ in $(seq 300); do
  TOKEN=$(sed -n 's/^EPM2Mod is open in your browser: .*#token=//p' "$LOG" 2>/dev/null | tail -n 1)
  [ -n "$TOKEN" ] && break
  sleep 1
done
[ -n "$TOKEN" ] || ENDED="the app did not start"
api() { curl -s -H "X-EPM2-Token: $TOKEN" -H 'Content-Type: application/json' "$@"; }
state() { api "http://127.0.0.1:$PORT/api/webcam" | sed -n 's/.*"status": *"\([a-z]*\)".*/\1/p'; }

api -X POST -d '{"action": "start", "width": 1920}' "http://127.0.0.1:$PORT/api/webcam" >/dev/null
for _ in $(seq 180); do  # the first start also downloads PyAV
  STATUS=$(state)
  [ "$STATUS" = streaming ] || [ "$STATUS" = error ] && break
  sleep 1
done

# OBS's address, read for RUN s as OBS reads it: each picture's arrival time and the size of the last one
RUN="$RUN" SERVED="$WORK/served.json" UV_CACHE_DIR="$DEST/.uv/cache" UV_PYTHON_INSTALL_DIR="$DEST/.uv/python" \
  "$DEST/.uv/bin/uv" run --no-project --python 3.12 python -c '
import json, os, struct, time, urllib.request
run, times, size = float(os.environ["RUN"]), [], (None, None)
try:
    with urllib.request.urlopen("http://127.0.0.1:8484/stream.mjpg", timeout=30) as answer:
        end = time.monotonic() + run
        while time.monotonic() < end:
            head = answer.readline()
            if not head:
                break
            if head.lower().startswith(b"content-length:"):
                length = int(head.split(b":")[1])
                answer.readline()
                jpeg = answer.read(length)
                times.append(round(time.monotonic(), 4))
                at = jpeg.find(b"\xff\xc0")
                if at >= 0:
                    size = struct.unpack(">HH", jpeg[at + 5 : at + 9])[::-1]
finally:
    json.dump({"served": times, "width": size[0], "height": size[1]}, open(os.environ["SERVED"], "w"))
' 2>"$WORK/reader.log"

# Stop first, so the app reads the card's free space after the session, then close it
api -X POST -d '{"action": "stop"}' "http://127.0.0.1:$PORT/api/webcam" >/dev/null
for _ in $(seq 60); do [ "$(state)" = stopped ] && break; sleep 1; done
api "http://127.0.0.1:$PORT/api/webcam/report" > "$WORK/report.json"
api -X POST "http://127.0.0.1:$PORT/api/quit" >/dev/null
for _ in $(seq 60); do kill -0 "$APP" 2>/dev/null || break; sleep 1; done
if kill -0 "$APP" 2>/dev/null; then ENDED=${ENDED:-"the app did not close"}; fi
grep -q "webcam: .*session ended" "$LOG" || ENDED=${ENDED:-"the app log has no 'session ended'"}
sides read end "$WORK/part.json" || { echo "the end read failed"; ENDED=${ENDED:-"the end read failed"}; }
kill "$WATCH"; wait "$WATCH"
sides finish "$WORK/part.json" "$OUT" --plan app --sha256 "$SHA" --port "$USBPORT" --cable "$CABLE" \
  --report "$WORK/report.json" --served "$WORK/served.json" --usb "$WORK/usb.json" ${ENDED:+--ended "$ENDED"}
