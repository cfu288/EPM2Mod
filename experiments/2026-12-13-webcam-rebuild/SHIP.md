# What the macOS webcam needs for release (2026-12-14)

This note assesses whether the macOS webcam is ready to ship. It combines the user stories and criteria from four sources into the steps a user actually takes, assigns each criterion a status based on the available evidence, and lists the remaining work. No earlier notes are modified (AGENTS.md rule 20).

Sources, listed by the IDs they use:

- **W1-W20, S1-S10, §9, §13 (F1-F9, G1-G8, X1-X24), §14**: [DESIGN.md](DESIGN.md) on `rebuild/webcam` (PR #126).
- **W21-W34, C1-C10, U1-U4, D1-D4, states c1-c11, P1-P5, PC1-PC6, runs M1 and M2**: DESIGN.md sections 11 and 12 on `feat/camera-extension` (draft PR #127).
- **S1-S7, R1-R15, runs T1-T3**: `experiments/2026-12-13-tether-rebuild/DESIGN.md` on `rebuild/tether`.
- **WEB, SHOWN, regression runs 1-4, SHUT, SETS, CARD, LOG, FLOW, LABEL**: `docs/release-tests/webcam-2.md` in `.worktrees/camera-foundation` (uncommitted).
- **A1.1-A1.9**: checks in `appcheck.sh` (camera run A1: running the Mac app from a disk image, hands-off).

Statuses: **PASS-camera** (verified on an E-PM2, with a log record), **PASS-fake** (verified by unit test, fake camera, emulator, or e2e screenshots), **FAIL**, and **NOT TESTED**. "Fixed, not re-walked" marks a FAIL from the §13.4 walkthrough whose text was changed in `a88798ee` but has not been reviewed since; it counts as NOT TESTED.

Records (camera runs are stored on the owner's Mac under `~/usb-live/`):

| Record | What it is |
|---|---|
| a1-1200 | `a1-1200.log`: 1,200 s A1 run on webcam-2 using disk image `a1-0e5d.dmg` (2026-12-13). Every line PASS, exit 0 |
| a1c, a1, a1b | `a1c.log` (60 s, 1080p, PASS), `a1.log` (60 s at width 1280, PASS), `a1b.log` (no camera in MTP: printed the error line, FAIL as a run) |
| a1-4h | `a1-4h.log` (copy at `wc2/out/a1-4h-failed-copy.log`): 4 h A1 run on webcam-2. FAIL: recording ended at 1,799 s (§14); no restore lines in the log |
| a1-journal | `a1-journal.log`, `a1-e804.dmg`: "the camera did not answer within 15 s"; every subsequent line FAIL |
| w180, movie, t3 | `morning/`: `w180.log` (180 s CLI run, W2-W14 PASS), `movie.log` (normal 20 s movie over the cable, PASS), `t3.log` (photos taken during the stream, 4.51 s and 4.40 s, FAIL at the time) |
| t3c | `t3c.log`: two tethered photos taken during the stream at 47493d75; pauses of 4.26 s and 4.46 s, PASS (W13 limit: 5 s) |
| ext | `ext-capture.log`: #127 probe app, `capture-check 60` while the camera streamed; "EPM2Mod E-PM2" listed, 1,764 frames at 1920 x 1080 and 30.41 fps, gap 0.226 s, median delay 15.6 ms |
| w5 | `w5/`: webcam-5 (label EPM2Mod 2027.02.07 read from the camera's memory) 2,400 s CLI run, then `moviecheck.py`, 2026-12-13: 2,402 s, 71,809 frames, 29.97 fps, longest gap 0.349 s, 0 restarts, the sample table reset after 1,800 s, card free space unchanged (5,647 movie writes skipped), every setting restored; the normal movie 20.6 s, 40,148,130 B, read back in full, ftyp and moov found |
| log-wc2, log-wc5 | `docs/camera-log/2026-12-13-webcam-2.md`, `2026-12-14-webcam-5.md` |
| T1, T2 | tether DESIGN.md section 6, camera results |
| walk | DESIGN.md §13.4: X walkthrough on #127's screen at `968113ff` (e2e screenshots with real server sentences) |
| ux10, ux12 | DESIGN.md §10 (5 review rounds, converged) and #127 §12.5 and 12.7 (criteria rounds) |
| unit | `test_camwebcam test_cammovie test_camlayers test_webcam_app`: 92 tests OK at `f537e3d6` (2026-12-14); every PR #126 CI check at `f537e3d6` passed |

## 1. Stories and their criteria

### SH1. I learn that my camera can be a webcam

"I read on the EPM2Mod site that my E-PM2 can work as a webcam, and what I need: a Mac, the cable, and the right firmware."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH1.1 | A site page reached from the home page lists the webcam and its requirements: a Mac, the USB cable, and the firmware date as shown on the camera's Firmware screen | X1, F1 | NOT TESTED | Fixed, not re-walked: `features.ts` has a Webcam entry (a88798ee), but it lists 2027.02.04 (webcam-2) rather than the build a release would ship |
| SH1.2 | The site states only what has been measured: routing through OBS Virtual Camera to Zoom or Meet has not been measured | rule 3 | FAIL | `features.ts` says "through OBS to Zoom or Meet"; no record shows OBS's Virtual Camera working with this stream |

### SH2. I install EPM2Mod without a password or Terminal

"I download EPM2Mod, drag it to Applications, open it, and it is ready to use as a webcam. I never enter a password or run a command."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH2.1 | The macOS install steps on the site and in the README say to drag the app to Applications, eject the disk image, and open it from Applications; dragging is not optional | X2, G2, D4 | NOT TESTED | Fixed, not re-walked (a88798ee, README and `Install.tsx`) |
| SH2.2 | The site or app tells the user which macOS button to select when warned about an app from the internet | X3 | PASS-fake | walk |
| SH2.3 | No administrator privileges required anywhere: no `sudo` in commands, help text, messages, or app paths; agent files stay in the home folder | W1, R12, C4 | PASS-fake; PASS-camera for the app path | unit (`NoAdmin.test_no_sudo`); a1-1200 ran the app from a disk image hands-off with no password |
| SH2.4 | The release disk image is signed and notarized, and runs the webcam with no Xcode tools and no administrator prompt | W17, S2, W32 | NOT TESTED | a1-1200 used a development disk image on a Mac with Xcode tools installed; `check-dmg.py --signed` runs only in a release |
| SH2.5 | The webcam entry on the first screen avoids words like "developer", "build", or "release", and does not imply it cannot work | X4, F3 | NOT TESTED | Fixed, not re-walked: "Use the camera as a webcam for OBS, Zoom or Meet, over its USB cable." |

### SH3. I know my firmware supports it, and EPM2Mod gives me the right one

"Before plugging anything in, I know whether my camera's firmware supports the webcam. If not, EPM2Mod writes the right firmware to my card, and my camera's other features keep working."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH3.1 | Before Start, the page shows the required firmware date and where to check it on the camera | X5, F4 | NOT TESTED | Fixed, not re-walked: displays "needs EPM2Mod DATE ... MENU, Setup Menu, Firmware" |
| SH3.2 | When the firmware lacks webcam support, the message points to a path EPM2Mod itself provides (a button that writes the firmware to the card) | X5, G8 | FAIL | `cammovie.Firmware.fix` with `installer=False` says "which this installer does not write yet". The pinned build is `myset-panel-14` (no webcam spec), so the button never appears |
| SH3.3 | A webcam build is pinned, and the app accepts its label | G8, LABEL | FAIL | `data/pinned-build.json` points to myset-panel-14. `cammovie` accepts 2027.02.04 and 2027.02.07, but `WEBCAM_LABEL` names webcam-2 |
| SH3.4 | Every feature from the last release still passes on the webcam build: runs 1-4, the taps, the USB probe, and SHUT, SETS, CARD, LOG, FLOW, LABEL | webcam-2.md | NOT TESTED | `~/usb-live/wc2/out/` has no run output; the plan names webcam-2 and its sha256, not webcam-5 |
| SH3.5 | A card runner script ends on the Firmware screen (`cmd_end` 0 then `cmd_shown`) | SHOWN | NOT TESTED | no record |
| SH3.6 | The build passes hookcheck, boot-test, and update-path-test (rule 7) | rule 7 | PASS-fake | log-wc5 (both variants) |

### SH4. I plug in, start, and the page shows it works

"I turn the camera off, plug it into my Mac, turn it on, choose the option the page tells me to, select Start, and see my picture."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH4.1 | The plug-in step follows the manual's order: camera off, cable in, camera on, then the USB screen | X6, F5 | PASS-fake | walk |
| SH4.2 | It names the USB screen and the option to choose (select MTP with the arrow pad, then press OK) and specifies a direct cable rather than a hub or dock | X7, X18 | NOT TESTED | Fixed, not re-walked (`plugStep`) |
| SH4.3 | It explains what to do if the USB screen does not appear (Custom Menu > U > USB Mode > Auto) and how to show the Custom Menu | X8 | NOT TESTED | Fixed, not re-walked. The menu path on the page ("Setup Menu, Menu Display, Custom Menu Display") has not been checked against the camera's menu text (rule 9) |
| SH4.4 | After Start, the page explains what the camera displays, including the dark monitor | X9, G6 | NOT TESTED | Fixed, not re-walked |
| SH4.5 | The Webcam screen shows Start, one-line status updates for each state, and Stop, and passes a blind review with no blockers or majors | W16 | PASS-fake | ux10 (round 5: 0 blockers, 0 majors); the §13 walkthrough later found 17 flow FAILs |
| SH4.6 | Uses MTP transport (USB product 0x012F) | W2 | PASS-camera | w180 |
| SH4.7 | 1920 x 1080 at 29.5 fps or higher, with under 1 % missed frames | W3, A1.3, A1.6, A1.7 | PASS-camera | a1-1200 (29.99 a second, 1920 x 1080); w180 (30.23 fps, 0.11 % missed) |
| SH4.8 | No gap over 0.5 s between frames | W4, A1.8 | PASS-camera | a1-1200 (0.273 s) |
| SH4.9 | Median host delay of at most 50 ms | W9 | PASS-camera | w180 (44 ms) |
| SH4.10 | Smaller picture sizes (width 1280 or 640) available for slower computers | W12, S9 | PASS-camera at 1280; PASS-fake at 640 | a1; unit (`Decode.test_width`) |
| SH4.11 | Nothing is written to the card: free space stays equal and skipped writes are above 0 | W5, A1.9, S6 | PASS-camera | a1-1200 (4,463 skipped, free space equal) |
| SH4.12 | Median lens-to-screen delay of at most 0.2 s | W18, S3 | NOT TESTED | not built |
| SH4.13 | Every key press, restart, reconnect, refusal, and end is logged as a timed host line, and firmware events reach EPM2LOG.BIN | W14, R14 | PASS-camera for host lines; NOT TESTED for firmware events | w180 (W14 PASS); reading EPM2LOG.BIN over MTP is open question 2 |

### SH5. I show the picture in OBS

"I add the address in OBS and see my camera."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH5.1 | `/stream.mjpg` serves one JPEG per part; a client connecting before the first frame still receives it | W7 | PASS-camera | w180 (5,245 parts sent to a reader); a1-1200 (35,990 sent to OBS's address) |
| SH5.2 | The OBS instructions use OBS's own labels (Sources, +, Media Source, Local File, Input) and explain what to do if the preview stays black | X10, U1 | PASS-fake | walk |
| SH5.3 | OBS itself displays the picture from the Media Source | S1, W7 | NOT TESTED | every camera run read the stream with `curl` or Python, never OBS. The POC's Browser source stayed black once (§2) |
| SH5.4 | Start works without checking the call-app box | D1, G1 | PASS-fake | ux12 |

### SH6. I pick the camera in Zoom, Meet, or FaceTime

"I check one box, allow it once in System Settings with the page guiding me, start the webcam, and select EPM2Mod E-PM2 in my call."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH6.1 | macOS lists "EPM2Mod E-PM2" as a camera | W21, C1 | PASS-camera (probe app) | ext; the shipped app (M2): NOT TESTED |
| SH6.2 | In an app, every frame is 1920 x 1080 at 29 fps or higher, with no gap over 0.5 s and median added delay of at most 50 ms | W22, W23, C2 | PASS-camera (probe app) | ext |
| SH6.3 | When picked before Start, the picture appears automatically within 2 s of Start | W24, C3 | PASS-fake | CI run 49145474360 (1.31 s) |
| SH6.4 | FaceTime, Zoom, Meet, and OBS all list the camera and show the picture (one screenshot each) | W25, W15, X11 | NOT TESTED | no screenshots found; X11 wording: PASS-fake (walk) |
| SH6.5 | One System Settings switch and no password required from copying the app to the first picture | W26, C4, C6 | NOT TESTED | no record of the prompts; the shipped switch runs only in M2 |
| SH6.6 | The checkbox drives macOS through off, waiting, on, and refusal states; nothing is sent when run outside /Applications | W29, C7, C8 | PASS-fake | #127 unit (`test_camdevice`) |
| SH6.7 | Each state (c1-c11) gives one next action, shows no raw error code, avoids "extension" on the call path, and cuts off nothing at 390 px | W30, W33, P1-P5 | PASS-fake | ux12 confirming round; the c7 and c6 fixes had no separate round |
| SH6.8 | The page shows whether the call app or OBS is receiving the picture | W31, C10 | PASS-fake | #127 unit (`test_webcam_app.Server`) |
| SH6.9 | The disk image holds the signed extension with both profiles, and Gatekeeper accepts it | W32 | PASS-fake (ad hoc); NOT TESTED (signed) | `MAC_APP_PROFILE` is not yet a release secret; `release` admits only `main` and `v*` |
| SH6.10 | The shipped app's switch works on a Mac from the release build (M2 steps 1-6) | W34 | NOT TESTED | needs the profile and a signed dry run |
| SH6.11 | Removal: unchecking removes the camera from every list | W27, C5, C9 | NOT TESTED | |
| SH6.12 | The extension logs start, each stream start and stop, and the rate | W28 | NOT TESTED | |
| SH6.13 | #127 includes the later webcam fixes (a88798ee, eba987eb, webcam-5) | §13 | FAIL | none of the three is in `feat/camera-extension` |

### SH7. It lasts the whole meeting

"I start the webcam and it runs for my entire call, with voice and picture in sync."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH7.1 | No unrequested stops or restarts at any length | W4, S4 | FAIL on webcam-2; PASS-camera on webcam-5 to 2,402 s | w5: past the table's 1,800 s with 0 restarts. a1-4h on webcam-2 ended at 1,799 s (§14). Longer runs: the e2e soak test |
| SH7.2 | 3,600 s on mains power meeting SH4.7 and SH4.8 | W19 | FAIL on webcam-2; NOT TESTED on webcam-5 | a1-4h; no mains (dummy battery) run on record |
| SH7.3 | webcam-5 step 2: 2,400 s run past the table, with no gap over 0.5 s there | §14.2 | PASS-camera (CLI); NOT TESTED from the disk image | w5: the table reset after 1,800 s, longest gap 0.349 s. The disk-image run moves to the e2e soak test |
| SH7.4 | webcam-5 step 3: the long run, wrapping every 1,800 s, stopped by the stop rule (SH7.12) | §14.3, WEB | NOT TESTED | the e2e suite's soak test (`test/webcam-5-regression`) |
| SH7.5 | webcam-5 step 4: a normal movie recorded with card writes on is complete | §14.4 | PASS-camera on webcam-5 and webcam-2 | w5: 20.6 s, 40,148,130 B, read back, ftyp and moov found |
| SH7.6 | The page notes that the camera does not charge over USB, so a long call needs a full battery or mains power | X12 | NOT TESTED | Fixed, not re-walked. The page mentions only "a full battery", not mains power |
| SH7.7 | Temperature logged: each session logs the body thermistor (`pwr tmp`), the image sensor's reading and level (`per ccdtemp all-st`, with this body's thresholds from `get-prm`) and the firmware's state (`sdk api A27`) at the start, once a minute next to the battery line, and at the end, and the report holds each sample with the battery, the frame rate and the longest gap of the minute | owner 2026-12-14 | PASS-fake; NOT TESTED on the camera | `test_camwebcam.Stream.test_temperature_is_sampled_at_start_each_minute_and_at_the_end`, `test_camlayers.TemperatureReading`; A1.10 checks it on the camera |
| SH7.8 | Warning shown: when the camera's heat warning comes on (A27 WARNING or sensor level 2), the page says so in plain words and the session keeps running | owner 2026-12-14 | PASS-fake | `test_a_warning_is_shown_and_the_session_goes_on`, `webcamFlow.test.ts` (heat warning) |
| SH7.9 | Clean stop before the camera's own heat shutdown: within `LOCK_MARGIN` raw counts of the lock threshold, or at A27 LOCK, the session ends with every restore and the page says why and what to do | owner 2026-12-14 | PASS-fake | `test_near_lock_the_session_ends_cleanly_first` |
| SH7.10 | The report has the graph: `tools/webcam-report/graph.py REPORT.json OUT.png` draws one PNG per long run, titled with the reader's question, the temperatures with the warning and lock lines, the battery, the frame rate and the longest gap on separate panels; the same report gives the same PNG | owner 2026-12-14 | PASS-fake | `test_webcam_graph` |
| SH7.11 | Over the 4 h run the image sensor levels off below the heat warning (or SH7.9 ends the session cleanly before lock), and the graph's line states the slope of the last hour | owner 2026-12-14 | NOT TESTED | the 4 h A1 run with webcam-5, its report drawn with graph.py. Degrees stay inferred until one reading at a known room temperature checks the model |
| SH7.12 | The pin-time run stops by a rule, not a fixed time: at least 2 muxer table wraps (a drop in the video sample count between snapshots) and the raw body thermistor flat for 15 min (the least-squares slope over the last 15 min under 0.1 counts a minute, one count per ten minutes), with a 2 h cap; at the cap the run FAILs with the slope and the wraps (`camwebcam.stop_rule`, `appcheck.sh DMG rule`) | owner 2026-12-14 | PASS-fake; NOT TESTED on the camera | `test_camwebcam.StopRule` |
| SH7.13 | Every run snapshots its side effects (temperatures and state, battery, heap, frame rate and longest gap of the window, table counts, reconnects) every 60 s, every 30 s in a heavy phase (the stream, a photo during it), and at each event (start, end, table wrap, photo, restart, reconnect, temperature state change, midpoint); each snapshot names its event, phase and the plan's features, the graph marks the event snapshots, and one default (`camwebcam.SNAPSHOTS`) holds the interval and the triggers, which a plan overrides | owner 2026-12-14 | PASS-fake | `test_camwebcam.Snapshot` |

### SH8. I take a photo during the call

"During a call, I press the shutter, my photo is saved (and lands in my editor's folder when I tether), and the video resumes on its own."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH8.1 | Photo taken from the computer during the stream: video resumes within 5 s | W13, §9, S7 | ACCEPTED KNOWN ISSUE (owner, 2026-12-15) | t3c (4.26 s, 4.46 s) on webcam-2; FAIL since: webcam-5 5.13-5.20 s, webcam-6 5.07-5.50 s. Queue 012c: the camera ends the session's recording (0.57 s) and saves the photo (1.55 s) first; camera-side wait median 2.26 s. Follow-up: TODO.md, the webcam-2 comparison (queue 012b) |
| SH8.2 | Pressing the camera's shutter button during the stream: peek answers within 10 s and the stream resumes within 5 s | W13, X13, G7 | NOT TESTED | run R2 step 2 has not been run (open question 1) |
| SH8.3 | Tethered photos arrive complete, once each, with none from before, within 10 s | R4, R6, R7, R8, R11 | PASS-camera | t3c (4 files, 7.16 s and 7.25 s) |
| SH8.4 | No tether traffic while the stream restarts after a photo | R11 | PASS-fake | tether unit (`Watcher(quiet=...)`); t3c had no freeze |
| SH8.5 | Same behavior during a call in the app: tethering while the Webcam screen streams | S7, G4 | NOT TESTED | only `camera webcam --tether` supports this. `serve.tether_start` opens its own link (I: a second link while the webcam holds the camera) |
| SH8.6 | Every plan uses the same pause limit | T3, W13 | FAIL | tether T3 says "at most 4 s", while W13 says 5 s (7f30ed6f) |
| SH8.7 | The page explains what a shutter press does during the stream | X13 | PASS-fake | walk; `webcam.ts` includes "the picture pauses for about 4 seconds" |

### SH9. I stop, close EPM2Mod, unplug, and my camera is back to normal

"When I finish, I select Stop, close EPM2Mod, and unplug. My camera's screen, settings, and card are just as I left them."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH9.1 | Stop is shown while live; the stopped state explains what OBS and the call show | X14 | PASS-fake | walk |
| SH9.2 | One action stops the stream; at the end, recording has stopped, live 0x200 has been sent, and the switch word is 0 | W8, A1.4 | PASS-camera | a1-1200; w180 (W8) |
| SH9.3 | The page explains how to close EPM2Mod and what happens if the tab closes while streaming | X15 | NOT TESTED | Fixed, not re-walked |
| SH9.4 | The page states when it is safe to unplug and confirms that settings return | X16 | NOT TESTED | Fixed, not re-walked: the stopped sentence |
| SH9.5 | Rec View, brightness, and Debug Log are written back and the session ends | A1.5, W8, S10 | PASS-camera after Stop; FAIL after an error | a1-1200 (all four lines); a1-4h (none; the run ended in error). The fix `eba987eb` has not been run on a camera |
| SH9.6 | After a killed session (app quit or power loss), the next start restores the saved settings (camera-restore.json) | §14.1 | PASS-camera from the CLI; FAIL from the app | the CLI start restored three settings from camera-restore.json and removed it; a1-journal (the app relaunched) did not reach the camera: "did not answer within 15 s" |
| SH9.7 | A normal movie records cleanly afterward—after ending via Stop, pulling the cable, or pulling the battery | W6 | NOT TESTED | run R2 steps 4-6 have not been run |
| SH9.8 | No empty movie file is left on the card after a session | W20 | FAIL | each start deletes the file left by the previous session: w5 ("1 empty movie files deleted (PC130202.MOV)"), t3 (PC120177.MOV). A card read on a computer after a session still holds a 0-byte MOV |
| SH9.9 | A tether run's settings return after a reconnect | T2 | PASS-fake | fixed in 402ec000, fake test; T2 on the camera failed before the fix |

### SH10. I come back another day

"The next day I open EPM2Mod, plug in, select Start, and my OBS scene and call app still find the camera."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH10.1 | The OBS address stays the same after restarting the app | §10 | PASS-fake | fixed port 8484 in `serve.py`; every camera run used it |
| SH10.2 | The call-app box stays on; select Start, then pick the camera | U3 | NOT TESTED | needs M2 |
| SH10.3 | Reopening EPM2Mod after closing the tab during a session shows the running session and Stop within one action | X20 | PASS-fake | walk round 2 |
| SH10.4 | A second consecutive session starts and streams | T5 | PASS-camera | morning: w180 then t3 in one plug-in; a1, a1c, a1-1200 on the same day |

### SH11. When something goes wrong, the page tells me what to do, and it works

"If I choose the wrong USB mode, use a dock, have old firmware, have another app holding the camera, pull the cable out, or run out of battery, the page tells me what happened and what to do next."

| Id | Criterion | Sources | Status | Evidence |
|---|---|---|---|---|
| SH11.1 | Each refusal (wrong USB mode, no agent, no card, old firmware, not in live view, low battery) prints one line with the cause and fix, exits 6, and presses no key | W11 | PASS-fake | unit (`test_cammovie.Refusals`) |
| SH11.2 | After Storage or Print: unplug, switch off, plug in, switch on, choose MTP | X17 | NOT TESTED | Fixed, not re-walked (`camlink.REPLUG`); a1b showed the old sentence on the camera |
| SH11.3 | Another app (Photos, Image Capture) holds the camera: the message names the app or the action | X19 | NOT TESTED | Fixed, not re-walked; whether those apps actually block the session is U (probe in §13.4) |
| SH11.4 | Low battery: explains how to charge (out of the camera, in its charger), in one sentence, with one Start | X21 | NOT TESTED | Fixed, not re-walked. The level reads 100 % for most of a charge (`camwebcam.py`, recend2), so the 10 % refusal may come late (I) |
| SH11.5 | When the battery dies mid-stream, the page names the battery, not only the cable | X22 | NOT TESTED | the sentence names both (a88798ee); no run to an empty battery yet |
| SH11.6 | No card: lists the steps in the camera's order | X23 | NOT TESTED | Fixed, not re-walked |
| SH11.7 | Every error state shows one working next action, with no error code, internal name, or doubled Start | X24, P1, P2 | NOT TESTED | Fixed, not re-walked (port sentence) |
| SH11.8 | Cable pulled out: after off, plug in, and on, the running session streams again within 20 s with writes off and without restarting the app | W10, S5, U4 | PASS-fake; NOT TESTED on the camera | unit (`Stream.test_reconnect`); run R2 step 3 has not been run |
| SH11.9 | A photo taken while the cable is out lands once after replugging | R9, R8 | PASS-camera (tether alone) | T2 |
| SH11.10 | When an error ends a session, the session ends and settings return | eba987eb, A1.5 | PASS-fake | unit; a1-4h shows the failure this fixes |

### Counts

The 79 rows above merge the source criteria, each source id cited once or more: **PASS-camera 13** (3 of them only with the probe app or the tether alone), **PASS-fake 20**, **FAIL 10**, **NOT TESTED 36** (15 of them "fixed, not re-walked"). A row with two statuses counts once, under the weaker one. PC1-PC6 are deferred until M2 passes (#127 §12.7) and are not judged here.

## 2. Gaps, by what blocks shipping

1. **No user-accessible webcam firmware, and the length fix is unproven.** SH3.2, SH3.3: the release firmware has no webcam support, and the page offers no way to get one. SH7.1-SH7.4: webcam-2 ends at 1,799 s; webcam-5 is listed as "not flashed" in the camera log, and its 2,400 s check (w5) runs the CLI rather than the disk image and does not read the Debug Log. SH3.4: no regression run has been done on any webcam build, and the plan still names webcam-2.
2. **Recovery and safety runs are incomplete.** Run R2 (SH8.2 shutter press, SH11.8 cable out, SH9.7 movies after each kind of end) has never run. SH9.6: restoring after a killed session failed on the camera. SH9.5: restoring after an error has not been run on the camera. SH9.8: an empty MOV remains on the card.
3. **Unverified flow UX.** 15 walkthrough FAILs were fixed in text but not re-walked (SH1.1, SH2.1, SH2.5, SH3.1, SH4.2-SH4.4, SH7.6, SH9.3, SH9.4, SH11.2-SH11.7). SH1.2 claims a path nobody has measured. SH5.3: OBS itself has never shown the picture. SH4.3's menu path has not been checked against the camera.
4. **Call-app camera (#127).** SH6.13: #127 lacks a88798ee, eba987eb, and webcam-5. SH6.9, SH6.10: the release needs the `MAC_APP_PROFILE` profile and a signed dry run, followed by M2 (SH6.4, SH6.5, SH6.11, SH6.12, SH10.2). Without #127, the webcam ships for OBS only, and neither the site nor the first screen may name Zoom or Meet.
5. **Documentation (rule 15).** Missing `docs/guide/webcam.md`, the linked line in `README.md`, and updates to `docs/dev/feasibility.md`; the webcam camera-log entries record runs but no pin.
6. **Site page.** The `features.ts` entry has no screenshots, lists webcam-2's date, and claims Zoom or Meet through OBS (SH1.1, SH1.2).

## 3. Remaining work

"Agent" is work a program or session can handle; "Owner hands" is a physical or account step only the owner can perform.

| # | Item | Who | Test (pass) |
|---|---|---|---|
| 1 | Check w5 once it ends: confirm the stream passes 1,800 s and the movie check passes | Agent | `w5/status` shows "w2400 exit 0" and "movie exit 0"; no gap over 0.5 s in `w2400.json` near 1,800 s |
| 2 | If webcam-5 is already on the camera, record it in its camera log; otherwise, flash it | Owner hands (flash) | CLI reads label 2027.02.07 |
| 3 | Run §14 steps 1-5 on webcam-5 from the disk image: `appcheck.sh DMG 60`, `DMG 2400`, `DMG 14400`, `moviecheck.py`, and read `usb_table_wrap` from the Debug Log | Agent; owner hands: plug-in order, mains adapter for the 4 h | every A1 line PASS, exit 0; `restore:` lines present and journal gone; wraps every 1,800 s |
| 4 | Fix the restore-journal start (SH9.6): find why the camera did not answer within 15 s at startup after a killed session | Agent | re-run a1-journal: A1.2 PASS and three `restore:` lines |
| 5 | Create `docs/release-tests/webcam-5.md` from `webcam-2.md` (build, sha256, label 2027.02.07) and commit it on the foundation branch | Agent | `release check` accepts it |
| 6 | Run the regression suite on webcam-5: runs 1-4, taps, and USB probe | Owner hands: the `wc2/HANDS.md` steps (about 50 min) | every criterion of the plan PASS, including SHUT ... LABEL |
| 7 | Run R2 (`r2.py r2.json`): shutter press, cable out, and three movie ends | Owner hands: the 7 prompts of DESIGN §5 R2 | `check.py r2.json`: W6, W10, W13 PASS |
| 8 | Delete the session's empty MOV at session end, not only at the next start (SH9.8) | Agent | fake test; card listing after R2 shows 0 empty MOVs |
| 9 | Pin the webcam build, set `WEBCAM_LABEL`, and have the page's button write it to the card (SH3.2, SH3.3) | Agent, after the owner's pin decision (G8) | `serve.webcam_firmware` gives `installer=True`; e2e firmware state shows the button |
| 10 | Run one live OBS check: Media Source shows the stream (SH5.3) | Owner hands: open OBS, add the source, take a screenshot | screenshot showing the picture, or an `obs-websocket` frame read by the agent |
| 11 | Re-walk §13 X1-X24 on the current screen with real sentences (the 15 fixed rows) and check SH4.3's menu path against the camera's menu text | Agent (blind reviewer) | every X row PASS |
| 12 | Align the pause limit to one number (set tether T3 to 5 s) and remove "Zoom or Meet" from the site entry until #127 passes | Agent | doc check; `features.ts` test |
| 13 | Bring a88798ee, eba987eb, and webcam-5 into #127 (rebase on `rebuild/webcam` or merge #126 first) | Agent | #127 CI green |
| 14 | Add the `MAC_APP_PROFILE` profile (App ID `io.github.cfu288.epm2mod`, System Extension) to the `release` environment | Owner hands (Apple account, `gh secret set`) | release dry run passes `check-dmg.py --signed` |
| 15 | Run M2 from the signed disk image | Agent; owner hands: the one System Settings switch, noting any password | M2 steps 1-6 PASS; W25 screenshots from FaceTime, Zoom, Meet, and OBS; W27 removal |
| 16 | Support tethering while the Webcam screen streams in the app (SH8.5) by using the webcam's link | Agent | fake test; one camera photo during an app stream lands |
| 17 | Write `docs/guide/webcam.md` with screenshots, add one line to `README.md`, update feasibility, and add the camera log pin row (rule 15) | Agent, after 1-15 pass | first-time read against the current build |
| 18 | Update the site page with screenshots and the pinned date | Agent, after 9 | `Check the website` CI; a read of the page |

## 4. Blind second opinion

A haiku reviewer got the goal and the stories and criteria of section 1 (no statuses, no files) and listed 12 blind
spots a Mac user would hit. Each was checked here against section 1. Dropped as covered: call apps open before the
approval (#127 state c5 says to quit and reopen them), the camera switching itself off (a1-1200 ran 1,200 s with no
press), a second copy of EPM2Mod (SH11.7), and a full card while tethering (the webcam writes nothing; the tether
screen in the app is SH8.5). A firewall prompt is kept as B6 in the form the evidence supports. These hold up and are
added, all NOT TESTED:

| Id | Criterion | Why a user hits it |
|---|---|---|
| B1 | After the Mac sleeps (lid closed) and wakes during a session, the page shows the stream again or one action that brings it back | A laptop user closes the lid between calls |
| B2 | A standard (non-admin) Mac account installs EPM2Mod, approves the camera and streams, and every prompt is written down | #127 §11.6: copying to /Applications as a standard user may ask for a password (I) |
| B3 | When a call app has no camera permission (macOS Privacy & Security > Camera), the page or guide names that setting | Zoom or Meet shows black, and the Webcam page says the call receives nothing |
| B4 | After an EPM2Mod update, the camera extension still works; if macOS asks for the approval again, the page shows that step | #127 §12.2: macOS replaces the extension for each new version |
| B5 | Moving EPM2Mod to the Trash without unchecking the box removes EPM2Mod E-PM2 from the call apps, or the guide says to uncheck it first | SH6.11 covers only unchecking |
| B6 | The extension reaches the app's server on a Mac with the macOS firewall on | #127 §11.4: a non-Apple Python server accepted no connection in one launch context, cause U; the owner's firewall is off |
| B7 | The guide states the oldest macOS (13, #127 §11.2) and that Intel Macs work; one run on an Intel Mac or the oldest macOS | Every recorded Mac run was on the owner's Mac, macOS 15.7.1 on arm64 |
| B8 | The guide names the browser the Webcam page is tested in, and the page works in Safari and Chrome | EPM2Mod opens its page in the default browser; the e2e screenshots come from one engine (I) |

With these, the counts are PASS-camera 13, PASS-fake 20, FAIL 10, NOT TESTED 44. B1, B2 and B6 go into run M2
(work item 15); B3 to B5, B7 and B8 into the guide (item 17), B4 and B5 with an M2 step each.
