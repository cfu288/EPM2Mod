#!/bin/sh
# Camera run A1: the webcam from the shipped Mac app (the disk image CI makes), with no hands.
#   appcheck.sh DMG [SECONDS|rule [REPORT]]
# SECONDS: a fixed run. rule: the pin-time run, which stops by camwebcam.stop_rule (at least 2 table wraps and the
# body thermistor flat for 15 min, read from the app's report each minute) or FAILs at its 2 h cap.
# Before: the camera has a webcam build, is plugged in (camera off, cable in, camera on) in USB mode MTP.
# It starts the app from the disk image as EPM2Mod.app does (launch.sh, serve on port 8899), starts the webcam through
# the app's own API, reads the OBS stream for SECONDS (default 60), closes the app as Close the installer does, and
# checks the app's log: the camera's settings restored and the session ended. One PASS or FAIL line per check; exit 0
# when all pass. Research code.
set -u
DMG=$1
RUN=${2:-60}
RULE=
[ "$RUN" = rule ] && { RULE=1; RUN=7200; }
REPORT=${3:-$HOME/usb-live/a1-report.json}
PORT=8899
MNT=$(mktemp -d)
DEST="$HOME/Library/Application Support/EPM2Mod"
LOG="$DEST/start.log"
hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG" >/dev/null || { echo "FAIL mount: $DMG"; exit 1; }
trap 'hdiutil detach "$MNT" >/dev/null 2>&1' EXIT
FAILED=0
check() { if [ "$2" = 0 ]; then echo "PASS $1"; else echo "FAIL $1"; FAILED=1; fi; }

rm -f "$LOG"
"$MNT/EPM2Mod.app/Contents/Resources/launch.sh" serve --no-browser --port "$PORT" &
APP=$!
TOKEN=
for _ in $(seq 300); do
  TOKEN=$(sed -n 's/^EPM2Mod is open in your browser: .*#token=//p' "$LOG" 2>/dev/null | tail -n 1)
  [ -n "$TOKEN" ] && break
  sleep 1
done
[ -n "$TOKEN" ]; check "the app started (A1.1)" $?
api() { curl -s -H "X-EPM2-Token: $TOKEN" -H 'Content-Type: application/json' "$@"; }
state() { api "http://127.0.0.1:$PORT/api/webcam" | sed -n 's/.*"status": *"\([a-z]*\)".*/\1/p'; }

api -X POST -d '{"action": "start", "width": 1920}' "http://127.0.0.1:$PORT/api/webcam" >/dev/null
STATUS=
for _ in $(seq 180); do  # the first start also downloads PyAV
  STATUS=$(state)
  [ "$STATUS" = streaming ] || [ "$STATUS" = error ] && break
  sleep 1
done
SEEN=$(api "http://127.0.0.1:$PORT/api/webcam")
[ "$STATUS" = streaming ]; check "the webcam streams (A1.2): $SEEN" $?

# OBS's address, read for RUN s as OBS reads it: each picture's arrival time and the size of the last one
VERDICT="$REPORT.verdict"
rm -f "$VERDICT"
READ=$(RUN="$RUN" RULE="$RULE" TOKEN="$TOKEN" PORT="$PORT" VERDICT="$VERDICT" PYTHONPATH="$DEST/cli/src" \
  UV_CACHE_DIR="$DEST/.uv/cache" UV_PYTHON_INSTALL_DIR="$DEST/.uv/python" \
  "$DEST/.uv/bin/uv" run --no-project --python 3.12 python -c '
import json, os, struct, time, urllib.request
run, times, size = float(os.environ["RUN"]), [], (0, 0)
def judged(elapsed):
    """The stop rule on the report of the app, once a minute in a rule run; False to go on."""
    from epm2mod import camwebcam
    ask = urllib.request.Request("http://127.0.0.1:%s/api/webcam/report" % os.environ["PORT"],
                                 headers={"X-EPM2-Token": os.environ["TOKEN"]})
    with urllib.request.urlopen(ask, timeout=30) as got:
        verdict, why = camwebcam.stop_rule(json.load(got)["samples"], elapsed)
    if verdict == "continue":
        return False
    open(os.environ["VERDICT"], "w").write(f"{verdict} {why}\n")
    return True
with urllib.request.urlopen("http://127.0.0.1:8484/stream.mjpg", timeout=30) as answer:
    began = time.monotonic()
    end, checked = began + run, began
    while time.monotonic() < end:
        if os.environ["RULE"] and time.monotonic() - checked >= 60:
            checked = time.monotonic()
            if judged(checked - began):
                break
        head = answer.readline()
        if not head:
            break
        if head.lower().startswith(b"content-length:"):
            length = int(head.split(b":")[1])
            answer.readline()
            jpeg = answer.read(length)
            times.append(time.monotonic())
            at = jpeg.find(b"\xff\xc0")
            if at >= 0:
                size = struct.unpack(">HH", jpeg[at + 5 : at + 9])[::-1]
span = times[-1] - times[0] if len(times) > 1 else 0.0
gap = max((b - a for a, b in zip(times, times[1:])), default=0.0)
print(len(times), round(span, 1), round((len(times) - 1) / span, 2) if span else 0, round(gap, 3), f"{size[0]}x{size[1]}")
' 2>"$DEST/appcheck-reader.log")
set -- $READ
PARTS=${1:-0} SPAN=${2:-0} RATE=${3:-0} GAP=${4:-9} SIZE=${5:-none}
[ "$PARTS" -ge $((RUN * 29)) ]; check "OBS's address served $PARTS pictures in $SPAN s, $RATE a second, at least 29.5 (A1.3)" $?
awk "BEGIN { exit !($RATE >= 29.5) }"; check "the rate is at least 29.5 pictures a second: $RATE (A1.3)" $?
awk "BEGIN { exit !($GAP <= 0.5) }"; check "the longest gap between two pictures is at most 0.5 s: $GAP s (A1.8)" $?
[ "$SIZE" = 1920x1080 ]; check "the pictures are 1920 x 1080: $SIZE (A1.6)" $?
SEEN=$(api "http://127.0.0.1:$PORT/api/webcam")
FPS=$(echo "$SEEN" | sed -n 's/.*"fps": *\([0-9.]*\).*/\1/p')
[ "${FPS%%.*}" -ge 25 ] 2>/dev/null; check "the app's status says ${FPS:-?} pictures a second, at least 25 (A1.7)" $?

# Stop first, so the app reads the card's free space after the session, then close it
api -X POST -d '{"action": "stop"}' "http://127.0.0.1:$PORT/api/webcam" >/dev/null
for _ in $(seq 60); do [ "$(state)" = stopped ] && break; sleep 1; done
SEEN=$(api "http://127.0.0.1:$PORT/api/webcam")
BEFORE=$(echo "$SEEN" | sed -n 's/.*"free_before": *\([0-9]*\).*/\1/p')
AFTER=$(echo "$SEEN" | sed -n 's/.*"free_after": *\([0-9]*\).*/\1/p')
SKIPPED=$(echo "$SEEN" | sed -n 's/.*"skipped": *\([0-9]*\).*/\1/p')
[ -n "$BEFORE" ] && [ "$BEFORE" = "$AFTER" ] && [ "${SKIPPED:-0}" -gt 0 ]
check "the card's free space is the same before and after: $BEFORE -> $AFTER bytes, $SKIPPED movie writes skipped (A1.9)" $?
# the session's report, with a temperature sample a minute (draw it with tools/webcam-report/graph.py)
api "http://127.0.0.1:$PORT/api/webcam/report" > "$REPORT.app"
# the setup beside the report: the Mac, and whether the camera is on a port of the Mac or behind a hub
MAC="$(sw_vers -productName) $(sw_vers -productVersion) $(sysctl -n hw.model) $(uname -m)"
CHAIN=$(ioreg -p IOUSB -w0 | sed -n '1,/E-PM2@/p' | grep -E '^[ |]*\+-o' | tail -n 3 | sed 's/^[ |]*+-o //; s/  <.*//' | paste -sd '>' -)
SETUP="$MAC" CHAIN="$CHAIN" VERDICTFILE="$VERDICT" PYTHONPATH="$DEST/cli/src" UV_CACHE_DIR="$DEST/.uv/cache" \
  UV_PYTHON_INSTALL_DIR="$DEST/.uv/python" "$DEST/.uv/bin/uv" run --no-project --python 3.12 python -c '
import json, os, sys
r = json.load(open(sys.argv[1]))
r["setup"] = {"mac": os.environ["SETUP"], "usb": os.environ["CHAIN"], "app": sys.argv[3]}
v = os.environ["VERDICTFILE"]
r["stop_rule"] = open(v).read().strip() if os.path.exists(v) else None
json.dump(r, open(sys.argv[2], "w"), indent=1)
' "$REPORT.app" "$REPORT" "$DMG" && rm -f "$REPORT.app"
SAMPLES=$(grep -o '"body_celsius"' "$REPORT" | wc -l | tr -d ' ')
[ "$SAMPLES" -ge $((RUN / 60)) ]; check "the report has $SAMPLES temperature samples, one a minute and at the end: $REPORT (A1.10)" $?
if [ -n "$RULE" ]; then
  RULED=$(cat "$VERDICT" 2>/dev/null || echo "none: the stream ended first")
  case "$RULED" in pass*) true ;; *) false ;; esac; check "the stop rule: $RULED (A1.11)" $?
fi

api -X POST "http://127.0.0.1:$PORT/api/quit" >/dev/null
for _ in $(seq 60); do kill -0 "$APP" 2>/dev/null || break; sleep 1; done
! kill -0 "$APP" 2>/dev/null; check "the app closed (A1.4)" $?
for line in "Rec View written back" "brightness back" "Debug Log written back" "session ended"; do
  grep -q "webcam: .*$line" "$LOG"; check "the log says: $line (A1.5)" $?
done
grep 'webcam: ' "$LOG" | grep -E 'mode |Rec View|brightness|Debug Log|session|restore' | tail -n 12
exit $FAILED
