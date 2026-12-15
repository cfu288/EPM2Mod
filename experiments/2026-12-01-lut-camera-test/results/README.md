# Camera MTP run 1 of `epm2mod lut camera-check` over the cable (2026-12-14, 05:06 UTC)

Build webcam-6 Disable IBIS (label 2027.02.09), mains power, cable in, USB mode Storage at the start. Mac
checkout `lutcheck` at 50c6b9a2, cable helper running. Command:
`uv run --no-sync epm2mod lut camera-check --log ~/usb-live/lutcheck-camera.log`.

Result: exit 6 at the first cable-helper request, `lut-check-to-mtp`. Its program
`tools/lut_camera_shell.py` stopped at line 20: `from epm2mod.paths import repo_paths` raised ImportError, because
`epm2mod.paths` in 50c6b9a2 has `RepoPaths` and no `repo_paths`. The camera did not restart, and no setting
changed. No key was sent, and nothing was measured. No `--log` file was written.

The tool's clean-up did not put the card back, because that step also needs the helper request. The card held
LUTC9999.ORF and the test EPM2LOOK.BIN (sha256 `756708d4…e8f0`). By hand, from the tool's backup, the card's
own EPM2LOOK.BIN was put back (sha256 `fa7d950a…a199`, checked on the card) and LUTC9999.ORF was deleted. No new
JPEG was on the card. Then the camera was switched to MTP through the helper. Settings 82, 447, 31 and 19 read
0/1/-7/0 in Storage and 4/1/-7/0 in MTP, as before the run.

Not tested yet: key 135 in the cable session, playback = GUI 0x3000, the pauses inside RAW Data Edit, and the write
count during ART BKT. Wear: no restart, no shutter press, no replug.

Raw output: `out/camera-mtp-run-1.log` and `out/camera-mtp-run-1-to-mtp.log` (not in git).

## Run 2 (2026-12-14, 05:40 UTC, checkout 9fad9aa1)

Same camera and setup as run 1, after the e2e suite run (camera in MTP, switched to Storage with `camera usb-switch
storage`). The first start ran before macOS had mounted the card and stopped at once: "the camera's card is not on
this computer". Nothing had changed. After the mount, the run went as follows:

- The look pack was kept in the backup. Live view showed GUI 0x5100. The first key 135 (PLAYBACK) gave GUI 0x0002,
  then "probe: playback key gave GUI state 0x3000". This is the first camera proof that key 135 works in the cable
  session and that 0x3000 is playback.
- Exit 6 at "probe: playback key again: the camera shows GUI state 0x3000 after 10 s". A second key 135 does not
  leave playback.
- Clean-up worked. The camera went back to Storage, and the log says "card put back: 0 new JPEGs and the copied
  files deleted, EPM2LOOK.BIN restored". On the card, EPM2LOOK.BIN matches the backup (`fa7d950a…`) and there is
  no LUTC file.
- `--log ~/usb-live/lutcheck-camera.log` was not written, as in run 1.

Not reached: RAW Data Edit, ART BKT, "card write 13". No group numbers. Wear: 1 restart, no shutter press. Raw
output: `out/camera-mtp-run-2.log` (not in git).

## Run 3 (2026-12-14, 05:47 UTC, checkout c2d430a4)

Same setup. Before the run, the camera was switched to Storage with `camera usb-switch storage` and the card was
listed (49 files). Then the run went as follows:

- Key 135 gave GUI 0x3000 (playback). The half press left playback: "the half press gave live view", then GUI
  0x5100. The half press is the playback exit that works.
- 21 settings were set for the run.
- Exit 6 at "Load Looks: MENU again: the camera shows GUI state 0x5701 after 10 s". The first MENU press opened the
  menu (0x5701), and the second one did not close it.
- Clean-up worked. All 21 settings were written back, and the log says "card put back". EPM2LOOK.BIN matches the
  backup (`fa7d950a…`), and the card listing is the same as before the run (DCIM/101OLYMP kept). The camera was
  switched back to MTP. Settings 82, 447, 31 and 19 read 4/1/-7/0.
- `--log` was written, with 5 `Tested:` lines, each FAIL with the stop reason.

Not reached: "card write 13", RAW Data Edit, ART BKT. No group numbers. Wear: 1 restart, no shutter press. Raw
output: `out/camera-mtp-run-3.log` and `out/camera-mtp-run-3-tested.log` (not in git).

## Dry walk 1 (2026-12-14, 06:05 UTC, checkout 361fda2f)

`epm2mod lut camera-check --walk`, from USB mode Storage (49 files on the card). Each step's GUI state, menu tab,
row and RAW cursor:

| Step | GUI | Tab, row, cursor |
|---|---|---|
| Session start (live view) | 0x5100 | 0, 255, 1 |
| MENU | 0x5701 | 0, 255, 1 |
| Half press (leave the menu) | 0x5100 | 0, 255, 1 |
| Playback key | 0x3000 | 0, 255, 1 |
| INFO 1, 2, 3 | 0x3000 | 0, 255, 1 |
| Half press (leave playback) | 0x6005 | not read |
| Playback key held 0.3 s | 0x6005 after 10 s | not read |

Exit 6 at "leave playback without Yes": after the three INFO presses, the half press took the camera to 0x6005.
That is the screen the camera shows on USB without our session after each restart. Before the INFO presses, in
run 3, the half press had given live view. The menu row read 255 and the cursor 1 on every screen.

The camera was put back. The card listing is the same as before, there is no MISC/ folder, and EPM2LOOK.BIN matches
the backup. The camera is back in MTP, and settings 82, 447, 31 and 19 read 4/1/-7/0. The real run was not started.
Wear: 1 restart, no shutter press. Raw output: `out/camera-walk-1.log` (not in git).

## Dry walk 2 (2026-12-14, 06:13-06:14 UTC, checkout 90ba9f11)

The steps up to INFO 3 gave the same screens as walk 1: live view 0x5100, MENU 0x5701, a half press back to
0x5100, the playback key 0x3000, and INFO 1 to 3 in 0x3000. Tab 0, row 255 and RAW cursor 1 on every screen.

- The first 0x6005 came at "OK: the RAW menu". The OK press in playback, which should open the RAW Data Edit
  menu, took the camera to the USB screen 0x6005 instead. The log has no times for its lines; the whole walk ran
  from 06:13:23 to 06:14:02 UTC.
- A half press stayed in 0x6005. `live 0x101` gave live view 0x5100 again.
- Exit 6 at "OK: the RAW menu: the camera shows GUI state 0x6005 after 10 s".
- The RAW cursor read 1 on every screen, and the RAW Data Edit list never opened.

Inferred: in playback with the cable in, OK leaves to the USB screen. This may be what the owner saw as the camera
"trying to print". The camera and card were put back: the card listing is the same, there is no MISC/ folder, and
EPM2LOOK.BIN matches the backup. The camera is back in MTP, and 82/447/31/19 read 4/1/-7/0. The real run was not
started. Wear: 1 restart, no shutter press. Raw output: `out/camera-walk-2.log` (not in git).

## Dry walk 3 and run 4 (2026-12-14, 06:45-06:50 UTC, checkout 02a2ff41, build webcam-5)

The camera was flashed back to webcam-5 Disable IBIS (label 2027.02.07) over USB before these runs.

**Dry walk 3: PASS.** It took the menu path to RAW Data Edit: MENU, RIGHT to SETUP, OK, DOWN twice to tab 2 (the
Playback Menu), RIGHT, then DOWN twice to row 2 (Edit). After that it pressed OK on Edit, Sel. Image, the RAW
menu and RAW Data Edit's list, DOWN twice, and OK on ART BKT (Yes / No). Every step gave GUI 0x5701, and a half
press went back to 0x5100. The walk ended with "every screen as expected; the camera and the card are as they
were". The RAW cursor read 1 through both DOWN presses and 0 only after OK, so it may not follow the list (U).

**Run 4: exit 6 at the Natural check.**
- The same path ran with DOWN three times to ART BKT, then OK. The camera developed for 3 min (01:46:27 to
  01:49:27 on the Mac clock). The run then chose No (do not reset) and pressed a half press back to live view.
- 13 JPEGs (PC140001 to PC140013) were read back, then deleted from the card. The JPEGs are kept on the Mac in
  `build/lut-check/20261214-014555/`.
- The run logged "develop: 0 card writes" although 13 JPEGs landed, so the write count reads wrong.
- Exit 6: "the Natural JPEG differs from the model's reading by 19.23 (most 1.0): set the white balance and the
  exposure as for the reading". `--score` on the kept JPEGs (host only) stops at the same gate, so there are no
  per-group numbers.
- `--log` was not written in this run.

Clean-up worked. The 21 settings were written back, and the log says "card put back: 13 new JPEGs and the copied
files deleted, EPM2LOOK.BIN restored". The card listing is the same as before, and there is no MISC/ folder. The
camera is back in MTP, and 82/447/31/19 read 4/1/-7/0. Wear: 2 restarts, no shutter press, 13 JPEG writes. Raw
output: `out/camera-walk-3.log`, `out/camera-mtp-run-4.log` (not in git).

## Run 4 analysed offline (2026-12-14)

The Natural JPEG of run 4 is 19.23 ΔE2000 from the model's reading because it was developed at 3000 K (Tungsten).
The reading came from a JPEG at White Balance Auto. Evidence:

- EXIF of run 4's Natural JPEG: WhiteBalance Manual, LightSource Tungsten, WB_RBLevels 330 808. The reading's JPEG
  (experiments/2026-11-09-film-portra/shots/measured/A_natural.JPG): WhiteBalance Auto, WB_RBLevels 520 470. The test
  RAW records 5300 K (528 460). So setting 9 = 1, which `lutcheck.DEVELOP` set as "Sunny", is 3000 K (V camera).
- Per patch, the camera against the reading: mean R × 0.70, G × 1.13, B × 1.44; Δb* −25.8, ΔL* +4.7. A channel ratio,
  not one shift for all channels and not scatter: G correlates 0.991 with the reading, and 9 of 6,591 patches were
  not read, so the patch positions are right.
- Picture Mode Natural, exposure compensation 0 and the RAW (PB130001, 4608 × 3456) are the same as in the reading's
  JPEG. Two other differences remain, and their effect is unknown: Noise Filter (Standard in run 4, Off in the
  reading) and the JPEG compression (LN in run 4, LF in the reading).

The write count of 0 has its own cause: RAW Data Edit's saves never raise the media-writing flag. Run 4 counted 0
rises in 180 s while 13 JPEGs were saved, and in the emulator (webcam-5, artbkt-test) the flag read 0 at every
100 ms sample through three saves. `--log` was not written because the score's stop was outside the code that
writes the FAIL lines.

## Run 5 and the ART BKT run state (2026-12-14)

Run 5 (commit 80c838c6, webcam-5) stopped before developing: "the ART BKT run is not on at its Yes / No (ACT 0 at
0xBEBB2CC8)", exit 6. The settings and the card were put back.

The emulator (webcam-5, artbkt-test's path with a read after each step) shows the same. The emulator's memory reads
ACT, PH and K as 0 at every step, in both views (0x7EBB2CC8 and 0xBEBB2CC8). This holds at Yes / No, after Yes,
during the saves and at the end. The patch's own code reads ACT 1 from SETUP to STOP and K from 0 to 3 at the same
time. So the check logs ACT and K but does not rely on them. It waits up to 3 minutes and counts the new JPEGs.
Why an outside read does not see the patch's writes is unknown.

## Run 9 analysed offline, and a correction (2026-12-14)

**Correction to the run 5 section.** The run state was read at the wrong address. webcam-5 and webcam-7 build
data/specs/raw-edit-art-bkt-3.json, where ACT, PH and K are at 0x7EBB2CF4. The older spec put them at 0x7EBB2CC8,
and runs 5 and 9 read that address. In the emulator (webcam-7 Disable IBIS), the right address reads the same in both
views:

| When | ACT, PH, K |
|---|---|
| Yes / No, after the OK on ART BKT | 1, 2, 0 |
| During the run | ACT 1, with K counting the saves (1, 2, 3) |
| After the stop | 0, 1, 3 |

So the check can gate and count on these bytes.

**Run 9's JPEGs** (102OLYMP/PC140001 to PC140013, kept in `.local/lut-runs/run9-jpegs/`) are a full development.
The EXIF white balance matches the reading. `--score` stops at the Natural gate: 4.34 ΔE2000 (limit 1.0).

- The channel ratio is 1.10 for R, G and B. Δa* and Δb* are 0, so the white balance is right.
- The error is a tone curve: patches that are 16 to 63 in the reading are 20 codes brighter, and patches over 240 are
  0.4 brighter.
- EXIF Gradation is "Normal; Auto-Override" in runs 4 and 9, and "Normal; User-Selected" in the reading's JPEG. The
  inferred cause is Gradation Auto on the camera. Its setting id is unknown.

Scored with the Natural gate off, for information only: camera against model is about 4.5 in every group of every
slot, over every limit. Camera against LUT is 0.8 to 1.9 in most slots. Two slots differ: dimmed-white_F-Log2C at
about 5.3, and teal-orange at 2.8.

Setting 10 read 5 before run 9. The allow-list knows 1 (LN) and 4 (RAW) only. The reading's JPEG has
CompressionFactor 4, and LN JPEGs have 8, so 5 may be LF (inferred).

## The develop settings that differ from the reading (lab, 2026-12-14)

The EXIF of run 9's Natural JPEG (PC140001) and of the reading's JPEG (A_natural.JPG) differ in three develop
fields. Everything else that a develop setting writes is the same: Picture Mode Natural, Contrast, Sharpness and
Saturation 0, ToneLevel 0, Noise Reduction none, Shading Compensation Off, sRGB, 4608 × 3456, white balance and exposure.
The other differences are the owner's name and serial numbers, the preview image and the face-detect fields.

| EXIF field | Reading | Run 9 | Setting |
|---|---|---|---|
| Gradation | Normal; User-Selected (0 -1 1 0) | Normal; Auto-Override (0 -1 1 1) | 159 and 681: 1 = Auto, 0 = not Auto |
| NoiseFilter | Off (-2) | Standard (0) | 143: -2 Off, -1 Low, 0 Standard, 1 High |
| CompressionFactor | 4 (LF) | 8 (LN) | 10: 2 = LF, 1 = LN |

Method: in the emulator (webcam-5, P mode), `app tool getmodeinfo` before and after one menu change, with a screenshot
of each screen (`experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs`).

- Shooting Menu 1 → Picture Mode → Natural → ▶ → Gradation. Normal to High Key wrote 105 and 314 = 1, Low Key wrote
  them -1. Auto wrote 105 and 314 = 0 with 159 and 681 = 1. Normal wrote 159 and 681 = 0. So 159 is Gradation Auto
  and 105 is the key. Setting 159 also goes to 0 while an ART Myset is loaded (probe-159b): ART modes have no
  Gradation.
- Custom Menu → E → Noise Filter: only 143 changed.
- Shooting Menu 1 → Image Quality → Still Picture: 10 = 1 LN, 5 MN, 0 SN, 2 LF, 4 RAW. The +RAW entries write the
  same values with 22 = 1. So the owner's 5 is MN (Medium Normal), which matches run 3's 2560 × 1920 JPEGs. It is not
  LF, as the run 9 section guessed.

A lab develop confirms each value's EXIF: `emulator/artbkt-test` with the lab's P state gives "Normal;
User-Selected", NoiseFilter Standard and CompressionFactor 8. With Gradation Auto, Noise Filter Off and LF set by the
menus first, it gives "Normal; Auto-Override", NoiseFilter Off and CompressionFactor 4. The lab's pictures are empty,
so the tone is not measured there.

`lutcheck.DEVELOP` now sets 10 = 2, 159 = 681 = 0, 105 = 314 = 0 and 143 = -2 for the develop, and writes the owner's
values back after it, as it does for the other settings. The allow-list lists 2 and 5 for setting 10, so the owner's
MN can be written back on any link.

Gradation Auto computes its curve from each picture, so the effect of the new settings on the Natural gate cannot be
scored offline. Run 10 measures it.

## Run 10 (2026-12-14, 14:06-14:09 UTC, checkout 60b472c4, build webcam-7)

`epm2mod lut camera-check --log ~/lut10.log`, exit 6. The develop passed and the read-back did not start.

- The check switched the camera to MTP (14:07:04), and the OK on ART BKT read ACT 1, K 0. Saves 1 to 13 took
  33.9 s, the run stopped after 13 saves, DOWN: No and OK: No followed, and the half press gave live view (0x5100)
  at 14:08:04.
- About 5 s later the camera stopped answering on MTP (every write-back timed out, from 14:08:14). The check did not
  switch back to Storage, so it read no JPEG and made no Natural or per-group numbers.
- A USB port reset (pyusb, 07b4:012f) brought the shell back. The 26 settings were then written back over MTP
  (52 of 52 read back) and still read the same after a USB restart. Log: `.local/lut-runs/run10-settings-restore.log`.
- The card held LUTC9999.ORF and 13 JPEGs in the new folder DCIM/103OLYMP (6.0-6.5 MB each, LF). Copies are in
  `.local/lut-runs/run10-jpegs/` with SHA256SUMS. The first JPEG has Gradation "Normal; User-Selected", NoiseFilter
  Off and CompressionFactor 4. All 13 have PictureMode Natural and ArtFilter Off in EXIF, as in run 9. Then the
  run's files and 103OLYMP were removed, and EPM2LOOK.BIN was put back (fa7d950a...a199).
- Open: why the MTP shell goes silent about 5 s after the develop returns to live view. The JPEGs can be checked
  against the model's reading offline.

Raw output: `.local/lut-runs/run10.out` (not in git).

## Run 10 scored offline (2026-12-14)

`epm2mod lut camera-check --score .local/lut-runs/run10-jpegs` (the camera's own names), exit 1. Natural against the
model's reading is 0.00. ART 1 to 5 and 7 to 12 pass every group. ART 6 (dimmed-white_F-Log2C) fails all 11 groups:
camera against model is 4.2 to 5.9.

The cause is the Pin Hole entry, not the fit or the model (verified):

- The fits of ART 1 (dimmed-white) and ART 6 are close (gain 267 and 271, tone curve tops 949 and 948), and the
  camera's ART 1 JPEG is 1.24 from ART 6's model. The camera's ART 1 matches its model at 0.62, and the camera's ART 6 matches no slot's model better than 4.6.
- The error has no L* part (dL* -0.05 everywhere) and no vignette (the same at the center and the corners). It is an
  offset: a* -3.3, b* +4.8, the same on the gray patches.
- EXIF WB_RBLevels: 520 470 on the Natural JPEG and ART 1 to 5 and 7 to 12, and 506 424 on ART 6. That is the white
  balance pair of picture mode 105 (Pin Hole), which experiments/2026-11-09-film-portra/NOTES.md (section 37) measured
  at 506 / 424. `gen/stock-films/structure.py` sets the pairs of Pale&Light Color to 1.0 when it has a film, and not
  the pairs of Pin Hole.
- With R × 506/520 and B × 424/470 on the model's patches, ART 6's camera against model is 0.64, and every group
  passes (the largest is 0.67 against its limit of 1.44).

So every film simulation in the Pin Hole entry gets a green-yellow tint on the camera. The fix is in the firmware:
set Pin Hole's white balance pairs to 1.0 when the entry has a film, as for Pale&Light Color.

## Run 11 (2026-12-14, 15:02-15:04 UTC, checkout ed207dba, build webcam-7)

`epm2mod lut camera-check --log ~/lut11.log`, exit 1. This run tests the event-endpoint read on the Linux MTP link,
and it passed: the shell answered all the way through.

- ACT 1, K 0. Saves 1 to 13 took 34.1 s, the run stopped after 13 saves, and DOWN: No and OK: No followed. The half
  press after them gave GUI 0x5000 (run 10: 0x5100), and the run went on.
- "develop: objsync done; 14 ObjectAdded events heard" (13 JPEGs and one more event), then 13 JPEGs read
  (PC140001-13.JPG, 6.0-6.5 MB) in 9.6 s.
- The 26 settings were written back with no "not written back" line, the camera switched back to Storage in 2.9 s,
  and the card was put back: DCIM/101OLYMP 24 files, 102OLYMP empty, no 103OLYMP, EPM2LOOK.BIN fa7d950a...a199.
- Natural against the model's reading: 0.00. ART 1 to 5 and 7 to 12 pass every group (camera-model 0.35 to 0.90).
  ART 6 fails all 11 groups (camera-model 2.49 to 5.94), as predicted from run 10. No other slot is over its limit.
- After the run, `app Get_CameraUserInfo 10` answered `value:5` over the cable. EXIF WB_RBLevels of the ART 6 JPEG
  (the 7th) reads 506 424 256 256; the JPEGs before and after it read 520 470.

Raw output: `.local/lut-runs/run11.out`; JPEGs in `.local/lut-runs/run11-jpegs/` with SHA256SUMS (not in git).

## Run 12 (2026-12-15, 02:07-02:09 UTC, checkout ed207dba, build webcam-7-pin-hole-wb)

`epm2mod lut camera-check --log ~/lut12.log`, exit 0. This run tests card-looks-11, which also sets Pin Hole's white
balance pairs to 1.0 when the entry has a film. The camera was written over USB with flashwrite (label 2027.02.15).

- ACT 1, K 0. The run stopped after 13 saves, and DOWN: No and OK: No followed.
- "develop: objsync done; 14 ObjectAdded events heard", then "13 new JPEGs on the card".
- The 26 settings were written back with no "not written back" line, and the card was put back. EPM2LOOK.BIN reads
  fa7d950a...a199 and no LUTC file is left.
- Natural against the model's reading: 0.00. All 12 slots pass every group. ART 6 now scores camera-model 0.65 on All
  colors (run 11: 4.93), against the 0.64 predicted from the 520/470 correction. ART 1 to 5 and 7 to 12 score the same
  as in run 11 on All colors (0.56 to 0.75).
- EXIF WB_RBLevels reads 520 470 256 256 on all 13 JPEGs, ART 6 (the 7th) included (run 11: 506 424).

Raw output: `.local/lut-runs/run12-pin-hole-wb.out`; JPEGs in `.local/lut-runs/run12-jpegs/` with SHA256SUMS (not in
git).
