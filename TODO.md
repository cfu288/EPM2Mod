# To do

Open work. When an item is done, move its result to the camera log or the README and delete the item here.

## Release

- **Myset list: touch on the mode screen.** On myset-panel-11 a touch on the Myset rows of the mode screen does nothing;
  the keys work (reported by the owner, 2026-12-10). It blocks the release. The fix comes as myset-panel-12, with a
  touch test.
- **Mode screen: the iAUTO place keeps the MyN label after leaving the Myset.** On myset-panel-12, after leaving a
  Myset by choosing P, the mode screen still labels the place of iAUTO My1, which reads as My1 still on (reported by
  the owner, 2026-12-10). It blocks the release.

## Experiments after the release

- **Tethering and live USB control.** Probe: one camera run of `usb-live-4` (branch `exp/usb-live-4`,
  `experiments/2026-12-09-usb-live-4/SHEET.md`). If it works, the release test runs over the cable with no pulls.
- **Highlight-weighted metering.** Probe: find where the metering modes compute the exposure (spot metering at the AF
  point shows the path), and whether a highlight-weighted calculation fits there.
- **Crop modes with framelines.** Probe: find the crop and aspect path, and draw framelines with the live-view overlay
  that peaking and the level gauge use.

## Myset

- **Save the interval shooting settings in a Myset.** A Myset now stores Preset MF distance, Lowest S/S Setting, the
  three Spot Metering rows and Peaking (`docs/guide/mysets.md`). The interval shooting settings are not checked: set
  them, save a Myset, change them, load the Myset.
- **The latest release still sets Spot Hilight to On when a Myset is recalled from the menu.** In the release
  v2026.11.30 Spot Hilight is setting 660, and the stock recall of Myset n (Reset/Myset → Myset n → Yes) writes n into
  it. The pinned build `runner-2` fixes this: Spot Hilight is setting 402 there. Camera evidence is from the build
  `myset-button-4`, which has the same change: after a recall the Debug Log shows 660 written and Spot Hilight taking
  the Myset's value (`docs/camera-log/2026-12-06-myset-button-4.md`). The camera run of `runner-2` made no menu
  recall. The item is done when a release holds the fix.

- **Bring ISO LOW back with a JPEG as bright as at ISO 200.** The RAW of the new design is right on the camera, the
  JPEG is 0.2 to 0.7 stop dark (`experiments/2026-12-04-iso-low/NOTES.md` section 13). Run `iso-low-8d`, which logs
  where the still development takes its curve.
- **A Myset that is reset while it is on stays on.** Reset/Myset → Myset n → Reset while the camera is in Myset n
  leaves the camera in the Myset with default settings until the Myset is left (emulator; not camera-tested). Leaving
  the Myset at the reset would take about 20 to 30 B of code. Not asked for.
- **The Myset place with one, two and three saved Mysets, in other languages and by touch.** The camera run had four
  saved Mysets, in English, with keys. Add a stop for each layout to the camera script of the next run.

## Stabilizer

- **Skip a broken stabilizer with no separate version.** Today a broken body needs the Disable IBIS version. Next:
  one firmware that, after the stabilizer's start-up fails (error 0x8228, the fault flag), treats the body as having
  no stabilizer from then on, plus an optional Custom Menu row (Off by default) that switches a working stabilizer
  off for a start about 0.9 s faster. Test on a working and a broken body. Notes: `experiments/2026-11-27-no-ibis/NOTES.md`.
- **Find the 0.3 s.** The owner's earlier build (log build id 8bf70fea) reached the first screen at 1.47 s; the
  builds since then take 1.77 s on the same body.

## Film simulations

- One more correction round from the 2026-11-21 readings, weighted for skin and grays: 12 films lost 0.07–0.24 on skin
  against films-look-exif, and grays improved less than model3 predicted (0.75 against 0.63)
  (`experiments/2026-11-20-model-calibration/NOTES.md` §11).
- Per-film 12-region tables: only after the stage rules predict a real table (same notes, §6).
- Grain: stock-strength grain needs about 40 bytes of code.
- Add Effects (glow, vignette, white edge, frame) on a film simulation: a data edit, not yet tried.
- In-camera look edits and look import (LUT): `experiments/2026-11-18-look-editor/NOTES.md`.
- Look packs: not yet seen on the camera: the film name in playback info.
- The published test RAW files are not yet developed on the camera.
- **Develop every site photo in one camera session.** The site's photos come from six camera runs, and settings
  drift between runs: batch 4 had Keep Warm Color On and LN, which changed scene 1 by 6 ΔE. One session: every
  site RAW in every film simulation with one fixed set of settings (WB Auto, Keep Warm Color Off, Natural, LF), the
  film list split into ART BKT runs of up to 12 entries, and `web/scripts/film_photos.py` reading that batch layout.
  Size and camera time: `experiments/2026-12-07-scene1-films/NOTES.md` §5.
- Not decided, for the next film feature that needs a flash: film codes 185 to 255 with one range test per colour
  stage, in place of table and hash entries per code. Cost: 5 or 6 new hooks in segment 1 and a full film re-test on
  the camera. Check first in the emulator: `emulator/filmcheck.py` with one entry on code 200.

## Focus peaking

- Two small windows of the save guard stay open (`experiments/2026-11-14-focus-peaking/NOTES.md` §18.5).
- More than 10 frames per second needs a shorter pass list or the 50 ms frame class (same notes, §17).
- Peaking in movie mode: no lines there, recording or not (the latch's movie condition).
- The row name Peaking is English only.

## Level gauge

- Not yet reported on the camera: Level Adjust → Reset, and the info menu of an electronic viewfinder (the row
  re-uses the unused panel 594, "EVF Info Settings").

## Interval shooting

- Not yet reported on the camera: a full sequence of 240 frames, cancelling a sequence, intervals longer than
  90 seconds, a full card.
- In the emulator, Time Lapse On with 230 frames and 16 shots left gives "Card Full", and after a restart the row
  reads Off. Find out on the camera: set more frames than the card has room for.
- An empty settings store shows Frame 99, 00:00:01, 00:00:01 in the emulator, not 10 frames and 5 seconds. Find out
  on the camera after Reset → Full.

## Exposure

Deferred by the owner on 2026-11-17: anti-shock 0 s, silent shutter, on-screen information.

- Exposure compensation in M with Auto ISO: 2 bytes at 0x7E5878AF, not run
  (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` §6).
- **Anti-shock 0 s and a silent shutter: not settled.** The E-P5 is no donor. First, without a build: two RAW
  pictures of a plain wall, Live Time 0.5 s against a normal 0.5 s (`experiments/2026-11-17-anti-shock/NOTES.md`).
- **On-screen information.** `osd-battery` (a battery percentage in live view) is a candidate on an old base; a rebase
  on the pinned build needs space of its own, as its old bytes are in use. Next in the same label: the shutter count,
  a calibration of the percentage scale, a row in LV-Info to switch it (`experiments/2026-11-17-osd-info/NOTES.md`).

## Engineering checks

From the review of 2026-11-25. First decide if each check is worth having.

- CI does not check a build when only one of its specs changes. The test of the build selection matches text only.
- The pre-commit hook reads the working tree, not the staged content, for documents and web files.
- `epm2mod repo init` accepts an edited binutils source as the pinned one.
- Untracked files under `cli/`, `tools/`, `emulator/` and `gen/` take part in local checks.
- The log's build id names the dictionary, not the firmware: put a firmware id in the `boot` event.

## Foundations

- Rules for new work, from the firmware review of 2026-11-21 (`experiments/2026-11-21-firmware-dive/NOTES.md`);
  what is flashed and works is not moved:
  - new code goes in segment 2 or 3; when the proven room runs out, prove a slice of the 123,745 B of debug-shell
    handlers in segment 2 (§1). The kernel range gets nothing new unless an early hook forces it; its proven area is
    nearly full ([code-space map](docs/reference/code-space-map.md));
  - code that must run at start uses an entry of segment 3's constructor table, not a jump over code (§2);
  - new menu texts are set at run time (§5);
  - a new film-table layout uses 15 tone tables per entry, not 24 (§4);
  - to try on the camera before a build: the card folder `PARAMDT` overrides settings on stock firmware in the
    emulator (§7). Its worst case is not bounded: start with one harmless tag.
- Not measured: a cold start with the shutter held, and wake from sleep, against the 1.28 s margin of the film hooks.
- Load order: 60 of the 62 transfers into segments 2 and 3 are safe by timing only (`stock-films-structure-4`). Not
  known: whether a cold start in ART mode with a film simulation reaches one before the copy ends. Probe:
  `experiments/2026-11-24-slow-boot/NOTES.md` §7 in that state. A clean fix for 0x7E56C6A5 moves 219 bytes into a dead
  function of segment 1 ([load-order.md](docs/dev/load-order.md) §5).
- Debug Log: unknown whether the ring RAM survives a crash restart; a ring overflows after about 100 s of peaking
  without a menu (`experiments/2026-11-15-log/evaluation-1.md`).
- To explore, not decided: a loader, as [OMKit](https://github.com/necrostaz/omkit) has for the OM-5 Mark II. One
  small flashed hook starts a task that reads code from the card into RAM and runs it, so a new feature is a file copy
  and not a flash; holding OK at power-on skips it. Unknown on the E-PM2: a start-up point late enough, and free RAM
  that may hold code. Smallest probe, one flash: our task reads a file into RAM we own, jumps to it, and writes one
  line to the Debug Log.
- Feature candidates from the survey of 22 other bodies and of other mods: `experiments/2026-11-15-feature-survey/`.
  Cheap ones: video bitrate and time limit (patches written), more film simulations.
- The probes in [feasibility.md](docs/dev/feasibility.md), "Unknowns": the longer load range.
- Emulator ([emulator/boot/README.md](emulator/boot/README.md)), open points:
  - The row Time Lapse Settings is gray when the clock is not set. Start the emulator with
    `E101_RTC=2026-11-14T12:00:00`.
  - Not reached: the screens of a viewfinder, the super control panel.
  - Power-off does not finish. Half-press and full press are not tried. A real JPEG in playback is not tried.
  - The background pictures of the menus are in a flash area that is not in the update file, so they are gray.
