#!/usr/bin/env bash
# gen/run.sh [--check]: run every generator of gen/, in order. They write their patch specs into data/specs/.
# --check: then fail if a committed spec or build description differs from what its generator makes (CI runs this).
# Needs: the MN103 binutils (uv run epm2mod repo init) and Olympus's firmware (uv run epm2mod repo fetch-stock).
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
uv run python gen/lss-core/mkspec.py "$work/lss-core"
uv run python gen/build-label/mkspec.py
uv run python gen/stock-films/structure.py "$work/structure"
uv run python gen/stock-films/loader.py "$work/loader"
uv run python gen/interval/mkspec_v2.py
uv run python gen/interval/mkspec_frames240.py
uv run python gen/level-gauge/mkspec_step_a.py
uv run python gen/level-gauge/mkspec_step_b.py
uv run python gen/peaking/mkspec_direct4.py "$work/peaking-direct4"
uv run python gen/lss-menu/mkspec.py
uv run python gen/peaking/mkspec_colours.py "$work/peaking-colours"
uv run python gen/peaking/mkspec_fast.py "$work/peaking-fast"
uv run python gen/peaking/mkspec_guard.py "$work/peaking-guard"
uv run python gen/peaking/mkspec_mf.py "$work/peaking-mf"
uv run python gen/gauge-info/mkspec_gauge_info.py
uv run python gen/gauge-info/mkspec_gauge_bar_left.py
uv run python gen/spot-core/mkspec.py "$work/spot-core"
uv run python gen/spot-menu/mkspec.py
# then log-menu: it reads the film loader's labels from the loader's spec, and the bytes it hooks from the build's other specs
uv run python gen/log-menu/mkspec.py "$work/log-menu"
# after log-menu and spot-menu: it reads the bytes of every spec before its own in data/builds/light-box-2.json
uv run python gen/light-box/mkspec.py
# then raw-edit-art-bkt: its base is the other specs of data/builds/artbkt.json (FILMNAME's address, the bytes it must find stock)
uv run python gen/raw-edit-art-bkt/mkspec.py "$work/raw-edit-art-bkt"
# then raw-edit-name: its base is the other specs of data/builds/raw-edit-film-name-2.json (FILMNAME, the bytes it must find stock)
uv run python gen/raw-edit-name/mkspec.py "$work/raw-edit-name"
# then snap-focus: its base is data/builds/raw-edit-film-name-2.json; it writes data/builds/snap-focus.json
uv run python gen/snap-focus/mkspec.py "$work/snap-focus"
# then iso-low: the base of its second spec is the other specs of data/builds/iso-low-4.json
uv run python gen/iso-low/mkspec_iso_low.py "$work/iso-low"
# then artbkt-names: its base is data/builds/iso-low-4.json (FILMNAME's table and store, the build id); it writes data/builds/artbkt-names.json
uv run python gen/artbkt-names/mkspec.py "$work/artbkt-names"
# then myset: the Myset button, what a Myset stores, its Debug Log records and the mode-screen row, in that order;
# their bases are data/builds/snap-focus.json, data/builds/myset-button-2.json and data/builds/iso-low-4.json with
# artbkt-names; mkspec_modescreen2.py takes the handlers' bounds from gen/card-runner/mkspec.py
uv run python gen/myset/mkspec_button2.py "$work/myset-button-2"
uv run python gen/myset/mkspec_coverage.py
uv run python gen/myset/mkspec_log2.py
uv run python gen/myset/mkspec_modescreen2.py "$work/myset-modescreen-2"
# then myset-modescreen-3: myset-modescreen-2 less its row in Button Function (the row is in Custom Menu B)
uv run python gen/myset/mkspec_modescreen3.py
# then the Myset place of the mode screen, version 2: its base is data/builds/iso-low-4.json with artbkt-names
# and the Myset specs before its own; it writes a log dictionary
uv run python gen/myset/mkspec_panel2.py "$work/myset-panel-2"
# then card-runner (a developer test build: its description says "developer_tool"): its base is
# data/builds/iso-low-4.json with the specs of EXTRA in mkspec.py (artbkt-names, the Myset specs); it writes
# data/builds/myset-panel-6.json; its deny-list is data/cam/script-deny.json and its operation codes are data/cam/script.json
uv run python gen/card-runner/mkspec.py "$work/card-runner"
# then lv-closeup-texts: its base is data/builds/myset-panel-6.json; it moves the texts Hyperfocal and the card
# runner's help off the stock row LV Close Up Mode and writes data/builds/myset-panel-7.json
uv run python gen/lv-closeup-texts/mkspec.py
# then console-restore: its base is data/builds/myset-panel-7.json; it moves the code and data that build keeps in
# Olympus's console code to string pools of segment 1 that nothing reads, and writes data/builds/myset-panel-8.json
uv run python gen/console-restore/mkspec.py
# then iso-low-off: its base is data/builds/myset-panel-8.json; it writes Olympus's bytes back where iso-low changed
# them, so the release build offers no ISO LOW, and writes data/builds/myset-panel-9.json
uv run python gen/iso-low-off/mkspec.py
# then log-pc-off: its base is data/builds/myset-panel-9.json; it keeps the Debug Log off the card after a USB
# session (the card damage of 2026-12-09/10) and writes data/builds/myset-panel-10.json
uv run python gen/log-pc-off/mkspec.py
# then log-flush-clamp: its base is data/builds/myset-panel-10.json; a ring whose flushed count is above its
# written count is flushed again, and writes data/builds/myset-panel-11.json
uv run python gen/log-flush-clamp/mkspec.py
# then myset-touch: its base is data/builds/myset-panel-11.json; a touch on a Myset row of the mode screen picks that
# row; it writes its log dictionary and data/builds/myset-panel-12.json
uv run python gen/myset/mkspec_touch.py "$work/myset-touch"
# then myset-label: its base is data/builds/myset-panel-12.json; the label over iAUTO names the Myset that is on, or
# is hidden; it writes its log dictionary and data/builds/myset-panel-13.json
uv run python gen/myset/mkspec_label.py "$work/myset-label"
# then myset-list: its base is data/builds/myset-panel-13.json; the place of iAUTO shows the saved Mysets at every
# cursor place, marks the Myset that is on, and a touch on a row picks it from any cursor place; it writes its log
# dictionary and data/builds/myset-panel-14.json
uv run python gen/myset/mkspec_list.py "$work/myset-list"
# then pin-hole-wb: myset-panel-14 with card-looks-11 (Pin Hole without its white balance) in place of card-looks-10
uv run python gen/stock-films/pin_hole_wb.py myset-panel-14 pin-hole-wb 2027.02.14
# then the USB live view tools (usb-tools-12) on data/builds/myset-panel-14.json: the PTP operations 0x9484 peek, 0x9487 live and 0x948A
# nolimit in overlay B's 0xFF tail, the card-write switch and 0x9489 objsync in segment 2, the muxer gates in a string pool of
# segment 1; it writes usb-tools-12, its log dictionary and its build (usb-tools-10 and -11 stay as committed: webcam-3, -5, -6)
uv run python gen/usb-tools/mkspec.py "$work/usb-tools"
# then the card runner's end on usb-tools-10: card-runner-end-4 and the build webcam-3, which the webcam's camera runs use
uv run python gen/card-runner/mkspec_end.py "$work/runner-end-4" card-runner-end-4 usb-tools-10 webcam-3 2027.02.06
# then webcam-5: the same end on usb-tools-10 under its own name and label, the build the webcam's camera runs take now
# that the sample table ends a writes-off recording at 1,800 s (camera 2026-12-13, the 4 h run; webcam-3 is the lab record)
uv run python gen/card-runner/mkspec_end.py "$work/runner-end-5" card-runner-end-4 usb-tools-10 webcam-5 2027.02.07
# then webcam-6: the same end on usb-tools-11 (the muxer gates out of the `sdk api` handler p32)
uv run python gen/card-runner/mkspec_end.py "$work/runner-end-6" card-runner-end-5 usb-tools-11 webcam-6 2027.02.09
# then webcam-7: the same end on usb-tools-12 (wrapfull leaves a table of capacity 0 alone)
uv run python gen/card-runner/mkspec_end.py "$work/runner-end-7" card-runner-end-6 usb-tools-12 webcam-7 2027.02.11
# then the pinned build webcam-7-pin-hole-wb: webcam-7 with card-looks-11 in place of card-looks-10
uv run python gen/stock-films/pin_hole_wb.py webcam-7 webcam-7-pin-hole-wb 2027.02.15
# then usb-lcd on webcam-7-pin-hole-wb: the Backlit LCD timer runs while the camera is connected over USB in MTP with no
# session of ours; it writes usb-lcd, its log dictionary and data/builds/usb-lcd.json
uv run python gen/usb-lcd/mkspec.py "$work/usb-lcd"
# then the frame list on usb-lcd: the Video Encode handler adds each finished frame to a list in RAM, so the webcam reader
# cuts every frame at its exact size; it writes frame-list and data/builds/usb-lcd-frames.json
uv run python gen/frame-list/mkspec.py "$work/frame-list"
# then usb-flash-mtp on usb-lcd-frames: builder B (MTP) registers the stock firmware-update ops to a wrapper in
# segment 2; it writes its log dictionary and the release build webcam-8
uv run python gen/usb-flash-mtp/mkspec.py "$work/usb-flash-mtp"
# then usb-card-write-2 on webcam-8: builder B (MTP) registers 0x948B cardwrite, which writes the files of an allow-list
# to the card through the camera; it writes its log dictionary (webcam-9 to webcam-14 keep usb-card-write)
uv run python gen/usb-card-write/mkspec.py "$work/usb-card-write"
# then usb-flash-screen on webcam-9: an update over MTP switches the backlight on before it starts; it writes its log
# dictionary and the build webcam-10
uv run python gen/usb-flash-screen/mkspec.py "$work/usb-flash-screen"
# then usb-screen on webcam-10: the camera switches its backlight over USB in MTP by itself (task USRTEST_C); it writes
# its log dictionary and the build webcam-10 again, with this spec last
uv run python gen/usb-screen/mkspec.py "$work/usb-screen"
# then webcam-15: webcam-14 with usb-card-write-2 in place of usb-card-write (the data phase received into the stock pool)
uv run python gen/usb-card-write/mkspec.py --build
# then webcam-16 and webcam-17: webcam-15 with usb-screen-6 and usb-screen-7 in place of usb-screen-5 (only a webcam
# session keeps the screen off)
uv run python gen/usb-screen/mkspec.py --build
# then snap-focus-2 on webcam-17: Preset MF comes back after a power-off, a Myset and SCN; it writes its log dictionary and
# the build fix-preset-mf-1
uv run python gen/snap-focus/mkspec_keep.py "$work/snap-focus-keep"
# then myset-reset-basic on fix-preset-mf-1: Reset, Basic with a Myset on leaves the Myset first; it writes its log dictionary
# and the build fix-reset-basic-1
uv run python gen/myset/mkspec_reset.py "$work/myset-reset"
# then card-runner-end-7, which reaches the Firmware screen in every shooting mode, and interval-clock on
# fix-reset-basic-1 with it: a start without the clock is a normal start. The second one writes its log dictionary and webcam-18
uv run python gen/card-runner/mkspec_end.py "$work/runner-end-any" --any-mode
uv run python gen/interval/mkspec_clock.py "$work/interval-clock"
# then usb-onoff on webcam-18: with the USB cable in, a press of ON/OFF does not stop photos; it writes its log dictionary
# and webcam-19
uv run python gen/usb-onoff/mkspec.py "$work/usb-onoff"
# then raw-edit-sharpness on webcam-19: Sharpness for the RAW Data Edit slots; it writes its log dictionary and the build
# raw-edit-sharpness-1
uv run python gen/raw-edit-sharpness/mkspec.py "$work/raw-edit-sharpness"
# then myset-cycle on webcam-19: the Fn Function entry Myset Cycle steps through the saved Mysets; it writes myset-cycle,
# myset-cycle-log, its log dictionary and myset-cycle-3
uv run python gen/myset/mkspec_cycle.py "$work/myset-cycle"
# then myset-lens on webcam-19: a lens linked to a Myset switches it on (GitHub issue 187); it writes its log dictionary and
# the build myset-lens-5
uv run python gen/myset/mkspec_lens.py "$work/myset-lens"
# then both on webcam-19, for one camera test; it writes myset-21-log, its log dictionary and the build myset-21
uv run python gen/myset/mkspec_both.py
# then playback-cable on webcam-19: with the cable in and the camera in MTP, the playback button shows the photos; it writes
# its log dictionary and the build playback-cable-3
uv run python gen/playback-cable/mkspec.py "$work/playback-cable"
# then every feature for the next release on webcam-19; it writes the log spec, the log dictionary and the build next-release-3
uv run python gen/next-release/mkspec.py
# then raw-edit-saturation on raw-edit-sharpness-1: Saturation for the RAW Data Edit slots; it writes its log dictionary
# and the build raw-edit-saturation-2
uv run python gen/raw-edit-saturation/mkspec.py "$work/raw-edit-saturation"

# then raw-edit-probe on webcam-19, for one camera test: built-in edits of RAW Data Edit that setting 293 chooses; it writes
# its log dictionary and the build raw-edit-probe-2
uv run python gen/raw-edit-probe/mkspec.py "$work/raw-edit-probe"
# then natural-regions on next-release-3: a film simulation of a look pack can keep Natural's 12-region table; it writes its log
# dictionary and the build natural-regions-1
uv run python gen/natural-regions/mkspec.py "$work/natural-regions"
# then raw-edit-colors on natural-regions-1: Sharpness, Saturation, eight colors, Grain, Mist, Date Stamp and All Edits for the RAW Data
# Edit slots; it writes its log dictionary and the build raw-edit-colors-12
uv run python gen/raw-edit-colors/mkspec.py "$work/raw-edit-colors"
# then baking-message on raw-edit-colors: the two messages of RAW Data Edit and their row in Custom Menu J; it writes the build
# baking-1
uv run python gen/baking-message/mkspec.py "$work/baking-message"
# then baking-symbols on baking-1: a loaf and a bicycle before the two messages; it writes the build next-release-4
uv run python gen/baking-symbols/mkspec.py
if [ "${1:-}" = "--check" ]; then
  git diff --exit-code --stat -- data/specs/ data/builds/ || { echo "gen/run.sh: a committed spec or build description differs from its generator's output" >&2; exit 1; }
  # the generators also write a log dictionary named by its build id (a new file when the events change): none may
  # differ from the committed files or be new
  changed=$(git status --porcelain -- data/builds/ 'data/logdict/events-*.json')
  [ -z "$changed" ] || { echo "gen/run.sh: a generated build description or log dictionary differs or is new:" >&2; echo "$changed" >&2; exit 1; }
  echo "gen/run.sh: every generated spec and build description is as committed"
fi
