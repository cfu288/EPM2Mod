# To do

Open work. When an item is done, move its result to the camera log or the README and delete the item here.

## Release

- **Firmware: myset_press reads 'before' after the leave.** The record is written in the wrong order. Camera run 061b on 2026-12-23 shows it: the leave was right, but its record said no_change before=1. No test case reads that record.
- **Find why the taps after a release run left no Debug Log record** on myset-panel-13. On myset-panel-14 the taps after an off and on were logged.

## Bugs to fix in the next release

The first two are in v2026.12.11 and webcam-17. Each has a check that is expected to fail until the fix (`known` in
`cli/tests/settings/features.json`). To run both, run this command from `cli/`:
`uv run pytest --on emulator tests/features -k "lost_clock or snap_focus_interval" --build NAME`.

1. **Time Lapse Settings On and a lost clock: the camera does not start properly.** Seen in the emulator only.
   - Reproduce: store Time Lapse Settings On (482 = 1) in P, then start with the clock not set (`lost_clock`).
   - Effect: the camera starts with iAUTO in use and gray menu rows. After a mode change its keys do nothing until it is
     switched off and on. The restart clears the fault.
   - Cause: Olympus's start-up code ends interval shooting because the clock is not set, and does not load the shooting
     mode. Stock 1.6 does the same with 482 = 1, but only our menu row can store that value.
   - Smallest fix: when the clock is not set, write 482 = 0 (current and stored) before the first check of the start,
     0x7ECDFC0F. In the emulator, that write alone gives a normal start in P and S. Not known: whether the camera's
     clock can be read that early.
2. **Preset MF on Fn runs while interval shooting waits, and C-AF is lost.** Seen in the emulator only.
   - Reproduce: Time Lapse Settings On, AF Mode C-AF or C-AF+TR, Fn Function Preset MF. Press Fn twice
     (`snap_focus_interval`, `snap_focus_interval_tr`).
   - Effect: AF Mode stays at S-AF after interval shooting.
   - Cause: the table of start checks for button functions (0x7EED0EE4) has no entry for Preset MF (621), so nothing
     refuses it. Olympus's MF (88) has one.
   - Smallest fix, not tried: at the start of `T_PMF` (`gen/snap-focus/snap.s`), return when 482 is 1.

The next bugs are for the release after webcam-17. Each is seen in the emulator only (2026-12-26), and none has a test yet.
The ID is the row in the state charts (`cli/tests/features/states/`).

3. **Preset MF is half on after an off and on** (`snap_focus/off-on`). Also in v2026.12.11.
   - Reproduce: press Fn with Preset MF, then switch the camera off and on.
   - Effect: the camera is in MF without the distance on the screen. The next Fn sends the lens there, and only the Fn
     after that goes back to autofocus.
   - Wanted: Preset MF comes back as it was left.
4. **Preset MF is lost through a Myset** (`mysets/preset-mf`, `snap_focus/myset`). Also in v2026.12.11.
   - Reproduce: Preset MF on with Fn, a Myset on the movie button. Press the movie button twice.
   - Effect: after the Myset the camera is in autofocus.
   - Wanted: leaving the Myset brings back the focus state from before.
5. **Preset MF is half on after SCN** (`snap_focus/scn-and-back`). Also in v2026.12.11.
   - Reproduce: Preset MF on in P, change to SCN, then back to P.
   - Effect: the camera is in MF without the distance on the screen.
   - Wanted: leaving SCN brings back the focus state from before.
6. **Reset Basic with a Myset on does not give the defaults** (`mysets/reset-basic-row-off`,
   `mysets/reset-basic-row-on`). Also in v2026.12.11.
   - Reproduce: load a Myset with Fn, then Reset/Myset, Reset, Basic.
   - Effect with Mysets for iAUTO Off: the camera leaves the Myset, but the settings from before the Myset come back
     instead of the defaults. With Mysets for iAUTO On, the Myset stays on with default values, and after an off and on
     it has its saved values again.
   - Wanted: in both cases the camera leaves the Myset and has the default settings.
7. **Run Custom Script changes the shooting mode in iAUTO, ART and SCN** (`run_custom_script/other-mode`). Not in
   v2026.12.11, which does not open the Firmware screen after a script.
   - Reproduce: Run Custom Script On in ART, then MENU to live view.
   - Effect: the script's steps run. Then the keys that open the Firmware screen choose another shooting mode, such as
     iAUTO after ART.
   - Wanted: the camera stays in its shooting mode.

## Experiments after the release

- **Restart the camera over the cable without unplugging it.** Probe: send `file reboot` over the cable (branch `exp/usb-reboot-probe`, `experiments/2026-12-14-usb-reboot/NOTES.md`). This passes when the camera comes back in the stored USB Mode within 20 s with the cable still plugged in.
- **Flash over USB without holding a button.** The stock update operations 0x911C, 0x9125, 0x9119, 0x9121, 0x9122, and 0x9123 respond in Storage mode (`experiments/2026-12-11-usb-live-view/SELF-FLASH.md` on branch `feat/usb-live-view`). First probe: send 0x911C and the read-only check 0x9121 FirmwareCheck.
- **Wake the camera on a timer with the cable unplugged.** Probe: send `per rtc setalrm_s 30` (probe B in `experiments/2026-12-11-usb-live-view/HANDS-FREE.md` on branch `feat/usb-live-view`).
- **Write files to the card over MTP without root.** Built as 0x948B in webcam-9 (#181). Next: the camera probe, task 050 step 1c.
- **Fix the boot lab's card writes.** In the lab, stock firmware with no EPM2Mod code stops a growing file. It stops at 4,608 B in 512 B writes and near 145 KB in 16 KiB writes. The SD model answers every command with status 0 (`experiments/2026-12-19-usb-card-write/NOTES.md` section 4). Until this is fixed, no lab can prove a card write sequence. Next: trace the file layer above the SD driver (owner callback 0x7E5B42FC).
- **Shorten the webcam's photo pause below 5 s.** The owner accepted 5.07-5.50 s as a known issue for the webcam release (2026-12-15). Queue 012c measured the camera ending the session's recording (0.57 s) and saving the photo (1.55 s) first. Next, run the same script on webcam-2 (queue task blocked/012b). On webcam-2 the pause was 4.26-4.46 s, so this run tells the firmware from the camera.
- **Show the webcam picture in OBS.** Next: verify via OBS's websocket that OBS displays the camera's picture.
- **Flash firmware over USB with no card and no button hold.** The stock update ops (SELF-FLASH.md); the read-only check passed on the camera on 2026-12-14 (exp/usb-flash-check); next, the write ops 0x9123/0x9117 with the owner's go.
- **Firmware: make the flash screen-on (SCRN action 8) stop the stock Backlit LCD timer itself.** On 2026-12-22 (task 061, webcam-14) the timer switched the screen off 8 s after action 8 lit it. Until then `epm2mod camera flash` sets Backlit LCD (setting 161) to Hold for the write and puts the camera's value back after it.
- **Firmware: write `usb_lcd` once per change.** In a webcam session before the recording starts, and after it, the Debug Log gets about ten equal `usb_lcd` records a second (runs 069 and 070). They push older records out of the 512-record ring in under a minute. No test lost a record because of it.
- **Highlight-weighted metering.** Probe: find where the metering modes compute the exposure (spot metering at the AF
  point shows the path), and whether a highlight-weighted calculation fits there.
- **Crop modes with framelines.** Probe: find the crop and aspect path, and draw framelines with the live-view overlay
  that peaking and the level gauge use.

## Myset

- **Cycle through the saved Mysets with Fn (issue 99), after the webcam release.** Branch `feat/myset-cycle` adds Myset
  Cycle to Fn Function. It is based on myset-panel-14 and has not run on the camera. Rebase it on the released webcam
  build. Move its 499 B block from 0x7E79978F, which `usb-tools-12` now uses. Merge its text-table patch with
  `card-looks-11` and regenerate its log dictionary. Then rerun the emulator checks and update camera task 009. Add a
  check of Fn while a movie records.
- **Save the interval shooting settings in a Myset.** A Myset now stores Preset MF distance, Lowest S/S Setting, the
  three Spot Metering rows and Peaking (`docs/guide/mysets.md`). The interval shooting settings are not checked. To check
  them, set them and save a Myset. Then change them and load the Myset.
- **Bring ISO LOW back with a JPEG as bright as at ISO 200.** The RAW of the new design is right on the camera, the
  JPEG is 0.2 to 0.7 stop dark (`experiments/2026-12-04-iso-low/NOTES.md` section 13). Run `iso-low-8d`, which logs
  where the still development takes its curve.
- **A Myset that is reset while it is on stays on.** Reset/Myset → Myset n → Reset while the camera is in Myset n
  leaves the camera in the Myset with default settings until the Myset is left (emulator; not camera-tested). Leaving
  the Myset at the reset would take about 20 to 30 B of code. Not asked for.
- **The Myset place with one, two and three saved Mysets, in other languages and by touch.** The camera run had four
  saved Mysets. It ran in English and with keys. Add a stop for each layout to the camera script of the next run.

## Stabilizer

- **Skip a broken stabilizer with no separate version.** Today a broken body needs the Disable IBIS version. Next:
  one firmware that treats the body as having no stabilizer after the stabilizer's start-up fails (error 0x8228, the
  fault flag). Add an optional Custom Menu row (Off by default) that switches a working stabilizer off for a start
  about 0.9 s faster. Test on a working and a broken body. Notes: `experiments/2026-11-27-no-ibis/NOTES.md`.
- **Find the 0.3 s.** The owner's earlier build (log build id 8bf70fea) reached the first screen at 1.47 s; the
  builds since then take 1.77 s on the same body.

## Film simulations

- One more correction round from the 2026-11-21 readings, weighted for skin and grays. 12 films lost 0.07–0.24 on skin
  against films-look-exif. Grays improved less than model3 predicted (0.75 against 0.63)
  (`experiments/2026-11-20-model-calibration/NOTES.md` §11).
- Per-film 12-region tables: only after the stage rules predict a real table (same notes, §6).
- Grain: stock-strength grain needs about 40 bytes of code.
- Add Effects on a film simulation (glow, vignette, white edge and frame). It is a data edit, not yet tried.
- In-camera look edits and look import (LUT): `experiments/2026-11-18-look-editor/NOTES.md`.
- Look packs: not yet seen on the camera: the film name in playback info.
- The published test RAW files are not yet developed on the camera.
- **Develop every site photo in one camera session.** The site's photos come from six camera runs. Settings
  drift between runs: batch 4 had Keep Warm Color On and LN, which changed scene 1 by 6 ΔE. One session develops every
  site RAW in every film simulation with one fixed set of settings (WB Auto, Keep Warm Color Off, Natural and LF). The
  film list is split into ART BKT runs of up to 12 entries, and `web/scripts/film_photos.py` reads that batch layout.
  Size and camera time: `experiments/2026-12-07-scene1-films/NOTES.md` §5.
- Not decided for the next film feature that needs a flash: film codes 185 to 255 with one range test per colour
  stage, in place of table and hash entries per code. Cost: 5 or 6 new hooks in segment 1 and a full film re-test on
  the camera. Check first in the emulator: `emulator/filmcheck.py` with one entry on code 200.

## Focus peaking

- Two small windows of the save guard stay open (`experiments/2026-11-14-focus-peaking/NOTES.md` §18.5).
- More than 10 frames per second needs a shorter pass list or the 50 ms frame class (same notes, §17).
- Peaking in movie mode: no lines there, recording or not (the latch's movie condition).
- The row name Peaking is English only.

## Level gauge

- Not yet reported on the camera: Level Adjust → Reset and the info menu of an electronic viewfinder (the row
  re-uses the unused panel 594, "EVF Info Settings").

## Interval shooting

- Not yet reported on the camera:
  - a full sequence of 240 frames;
  - cancelling a sequence;
  - intervals longer than 90 seconds;
  - a full card.
- In the emulator, Time Lapse On with 230 frames and 16 shots left gives "Card Full", and after a restart the row
  reads Off. Find out on the camera: set more frames than the card has room for.
- An empty settings store shows Frame 99, 00:00:01, 00:00:01 in the emulator, not 10 frames and 5 seconds. Find out
  on the camera after Reset → Full.

## Exposure

Deferred by the owner on 2026-11-17: anti-shock 0 s, silent shutter and on-screen information.

- Exposure compensation in M with Auto ISO: 2 bytes at 0x7E5878AF, not run
  (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` §6).
- **Anti-shock 0 s and a silent shutter: not settled.** The E-P5 is no donor. Before any build, take two RAW
  pictures of a plain wall: Live Time 0.5 s against a normal 0.5 s (`experiments/2026-11-17-anti-shock/NOTES.md`).
- **On-screen information.** `osd-battery` (a battery percentage in live view) is a candidate on an old base; a rebase
  on the pinned build needs space of its own, as its old bytes are in use. Next in the same label: the shutter count,
  a calibration of the percentage scale and a row in LV-Info to switch it (`experiments/2026-11-17-osd-info/NOTES.md`).

## Engineering checks

From the review of 2026-11-25. First decide if each check is worth having.

- CI does not check a build when only one of its specs changes. The test of the build selection matches text only.
- The pre-commit hook reads the working tree, not the staged content, for documents and web files.
- `epm2mod repo init` accepts an edited binutils source as the pinned one.
- Untracked files under `cli/`, `tools/`, `emulator/` and `gen/` take part in local checks.
- The build ID in the log identifies the dictionary rather than the firmware; add a firmware ID to the `boot` event.
- A test in `cli/tests/test_hookcheck.py` fails on the development host but passes elsewhere. Next: identify what differs on that host (branch `fix/hookcheck-host-test`).
- `epm2mod camera restore` writes the movie button's function while live view is open. The button may then not record
  until a restart. The webcam had the same fault and its fix applies here: write the function before live view starts.
- A restart over USB loses the shutter count since the last save. Try `prm psave 4` before the restart. Not tested on a
  camera.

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
- Not measured: a cold start with the shutter held and wake from sleep, against the 1.28 s margin of the film hooks.
- Load order: 60 of the 62 transfers into segments 2 and 3 are safe by timing only (`stock-films-structure-4`). Not
  known: whether a cold start in ART mode with a film simulation reaches one before the copy ends. Probe:
  `experiments/2026-11-24-slow-boot/NOTES.md` §7 in that state. A clean fix for 0x7E56C6A5 moves 219 bytes into a dead
  function of segment 1 ([load-order.md](docs/dev/load-order.md) §5).
- Stock debug output: usb-tools-12 leaves out the two debug prints of the movie writer's short-write path
  (0x7E6D70C2, segment 1) to make room. When the writer is next changed, put them back.
- Debug Log: unknown whether the ring RAM survives a crash restart; a ring overflows after about 100 s of peaking
  without a menu (`experiments/2026-11-15-log/evaluation-1.md`).
- To explore, not decided: a loader, as [OMKit](https://github.com/necrostaz/omkit) has for the OM-5 Mark II. One
  small flashed hook starts a task that reads code from the card into RAM and runs it, so a new feature is a file copy
  and not a flash; holding OK at power-on skips it. Unknown on the E-PM2: a start-up point late enough, and free RAM
  that may hold code. The smallest probe is one flash. Our task reads a file into RAM we own and jumps to it. The code writes one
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
