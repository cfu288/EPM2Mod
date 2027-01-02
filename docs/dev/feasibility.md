# Feasibility and real limits

Before you spend time designing a new feature or writing a patch, check this page to see what the Olympus PEN E-PM2 hardware and firmware actually allow. Say you want to add focus bracketing, 60 fps video, or a color wheel. You can look here first to see if the hardware blocks it, if someone already built it, or what test would settle whether it works.

Because Olympus published no documentation or source code for this camera, everything here comes from reading the compiled firmware or measuring real bodies. When you need details, use the specialized guides:

- [load-order.md](load-order.md) for where to place code
- [colour-pipeline.md](colour-pipeline.md) for how the image processor handles color
- [code-space-map.md](../reference/code-space-map.md#4-totals-bytes) for each free byte range
- [model-matrix.md](../reference/model-matrix.md) for which newer Olympus cameras have a feature
- [testing.md](testing.md) for how a build is tested
- [camera log](../camera-log/README.md) for the record of each flash

## Why this file exists

Ideas for an older camera often die on a guess, such as "that could be risky" or "the hardware surely cannot do it." Here, a limit counts only when a measurement, datasheet, or firmware code proves it. Anything nobody has tried yet is work to do, not a limit.

## What the evidence says about risk

Past tests on this camera and related Olympus models show what fails safely and where the real danger lies.

- **Every bad flash here has been recoverable.** Five builds failed: three froze live view (`slots7-code`, `slots7-kind`, and `remap7-code`) and two crashed (`peaking-direct-1` and `peaking-direct-3`). A normal SD card update recovered every one.
- **New machine code works.** Ten patch specs (individual patch files) with custom code for the MN103, the camera's processor type, passed camera tests: `interval-timelapse-v2`, `peaking-direct-4`, `peaking-colours`, `peaking-fast`, `peaking-save-guard`, `stock-films-structure`, `card-looks-5`, `log-menu-2`, `lss-core`, and `spot-core-2`.
- **Other projects went further on the same family.** Caduceus mods for the OM-3 and E-P7 add an on-camera editor, card file loading, and new menu entries, using 8.2 KB of code in their first camera-tested editor. They reported one boot loop (the camera crashes and restarts at every start) on each body with full recovery via a normal card update and zero permanent bricks.
- **One real gap remains.** This body has no recorded recovery from a boot loop. The firmware program is split into parts called segments, loaded into memory one after another at start-up. Code and hooks (places where original code jumps to new code) in segments 2 and 3 do not run on the update path, as inferred from the load map, so the updater stays reachable. A deliberate boot-loop test requires the owner's agreement.

## Real limits

These limits are backed by hardware measurements, manuals, or firmware inspection. The image processor (TruePic VI, Olympus's name for it) has two chains: pipe A for stills and pipe B for live view and movies. You can find the underlying notes and measurements in the evidence archive at [experiments/2026-11-14-feasibility/](../../experiments/2026-11-14-feasibility/).

| Limit | Kind | Basis |
|---|---|---|
| 1/4000 s shutter, 1/250 s flash sync | Hardware | Measured for shutter speed on 2026-12-04 across two bodies. Raising the limit to 1/8000 s gives about 1/13500 s and 0.8 to 1.4 stop uneven exposure across the frame. Stock 1/4000 s is already about 1/3 stop short and 0.3 to 0.5 stop uneven. Every speed loses a fixed 20 to 90 µs that grows across the frame, and the driver sets one delay for the whole frame (`experiments/2026-12-04-ss-8000/NOTES.md` section 11, `docs/camera-log/2026-12-04-ss-8000.md`). Flash sync comes from the manual. |
| 2-axis stabilizer: no 5-axis, no high-res shot | Hardware | Manual, firmware strings |
| No radio, no viewfinder, no microphone jack | Hardware | Manual |
| No 4K, no RAW video | Hardware | Sensor modes in the firmware (table `0x7E7BA370`), plus a card path of about 25 to 28 MB/s measured on the E-M5 |
| 1080p at 30 fps only: 60, 120, and 240 fps modes drop most lines | Hardware, as far as known | Sensor mode table, with no sensor register map found |
| No 3D lookup table: per-color control is a six-axis stage, and for stills a 12-region stage ([colour-pipeline.md](colour-pipeline.md)) | Image processor | Firmware search and measured stages (12-region camera-tested 2026-11-20 with test tables) |
| No color wheel in live view or movies: the 12-region HSL stage runs for stills only | Image processor | Stage at `0x7E76C3C8`, pipe A only ([caduceus review 05 §4](../../experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md#4-the-12-region-stage)) |
| A film simulation is a set of tables selected by art-filter number | Firmware design | Read from firmware. Tables live in RAM, and Load Looks writes them (camera-tested 2026-11-17) |
| 128 rows in one menu list | Firmware | Camera-tested |
| The emulator shows no camera picture | Tooling | No image processor, sensor, or mechanism. It boots firmware from reset and draws menus and shooting screens with keys, settings, and an SD card (see "The emulator") |

## What is feasible

This section lists features already built, tested, or identified as candidates, grouped by the effort they take.

### Low effort data edits

Data edits change existing firmware tables or flags without writing new machine code.

- **Zoom both photos together in playback via Light Box (done 2026-11-26, `light-box-2`).** Enabled via `light-box-row-2` and 4-byte `light-box-switch` without requiring `▶ Close Up Mode`. The control dial zooms both photos (`light-box-dial`). **Fn** assigned to Magnify does not zoom in playback (`experiments/2026-11-19-light-box/NOTES.md`).
- **Add Effects on film simulations.** Glow, vignette, white edge, and frame are data edits (not yet tested).
- **Raise video bitrate and remove the 29-minute limit.** Patches exist in `experiments/2026-11-12-hardware/` (not in pinned build).

### Medium effort new code

Medium-effort patches add small routines in MN103 machine code alongside menu or setting edits.

- **Develop enabled ART BKT entries from one menu row in RAW Data Edit (done 2026-11-27, `artbkt`, [guide](../guide/art-bkt.md)).** Adds a fifth row in RAW Data Edit using 596 B (bytes) in segment 2. It runs ART BKT (art bracketing, which develops one shot in several ART entries) and writes each film simulation name in EXIF (metadata stored inside an image file). Dramatic Tone, Key Line, and Watercolor render like Natural. Not camera-tested: keys and power-off during the run, and a full card (`experiments/2026-11-24-artbkt-production/NOTES.md`).
- **Write the developed film simulation name to EXIF during RAW Data Edit (done 2026-12-02, `raw-edit-film-name-2`).** Uses 69 B in segment 2 to write the film simulation name to EXIF ImageDescription for Current, Custom1, and Custom2 (`experiments/2026-12-01-raw-edit-film-name/NOTES.md` §6).
- **Jump to a preset manual focus distance with Snap focus / Preset MF (shipped in `v2026.12.11`, [guide](../guide/snap-focus.md)).** Adds **Preset MF** to Fn Function and **Preset MF distance** to Custom Menu A. It sends `LENS_FOCUS_MODE_DST_ABS` and displays distance and depth of field. Tested on three Olympus M.Zuiko lenses. Users report that it works with two more and fails with four Panasonic Lumix lenses ([tested lenses](../guide/snap-focus.md#tested-lenses)). The fallback for lenses that refuse the request is designed but unbuilt.
- **Load custom look packs from the SD card (done 2026-11-17, [guide](../guide/film-looks.md)).** Loads `EPM2LOOK.BIN` into the 53,680 B EEROM settings tail and populates RAM tables on every boot.
- **Set a lowest shutter speed for ISO Auto (done 2026-11-19, `lss-menu` + `lss-core`, [guide](../guide/lowest-shutter-speed.md)).** Ports PEN-F 3.1 logic in 641 B of segment-1 code (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` sections 11–12). Verified on the camera on 2026-12-11 through the ISO of two photos.
- **Show a level gauge on screen (done 2026-11-14, [guide](../guide/level-gauge.md)).** Enabled with three data edits and no new code because the feature was already present in firmware.
- **Show shooting info on the level gauge screen (done 2026-11-19, `gauge-info` + `gauge-bar-left-2`).** Data edits adding live-view shooting info and PEN-F vertical bar placement (`experiments/2026-11-19-gauge-info/NOTES.md`).
- **Use film simulations without Natural's 12-region table and with EXIF names (done 2026-11-20 and 2026-11-21).** Switched to an identity look curve and disabled Natural's 12-region table (`films-twelve-off`), improving median natural-color ΔE from 1.19 to 1.04 ([film-emulation.md](film-emulation.md) §4).
- **Link spot metering to the active AF point (done 2026-11-24, `spot-core-2` + `spot-menu`, [guide](../guide/spot-metering.md)).** Uses a 5-byte hook in segment 1 plus 291 B of code (`experiments/2026-11-24-af-spot-metering/NOTES.md`). Known defect on **Spot Hilight** up to `v2026.11.30` (setting 660): stock menu recall of Myset `n` (one of four saved sets of settings) writes `n` into setting 660 so the row reads On in the emulator (verified). `v2026.12.11` moves the row to setting 402 (`myset-coverage`), and the write is verified on test build `myset-button-4` (`docs/camera-log/2026-12-06-myset-button-4.md`).
- **ISO LOW (removed from release build on 2026-12-10 via `iso-low-off`).**
  - **2013 E-P5/E-PL6 design (`iso-low-4`, camera-tested 2026-12-07).** Meters +1.0 stop with +0.33 stop sensor gain (1.33 stops less RAW highlight headroom) and 64 B in segment 2 for playback text. Never shipped in a release.
  - **2014 design (`iso-low-3`).** Using ISO 200 sensor gain directly hung the camera on bursts (cause unknown, `experiments/2026-12-04-iso-low/NOTES.md` sections 11–12).
  - **New tone-curve design (`iso-low-5` to `-8d`).** Produces the right RAW exposure (+1.0 stop highlight cost, no hang) but JPEGs render 0.2–0.7 stop dark. `iso-low-8d` logs where still development selects its curve.
- **Toggle Mysets from Fn or the movie button and pick them on the top menu (shipped in `v2026.12.11` via `myset-panel-14`, [guide](../guide/mysets.md)).** Adds one-press Myset toggle on Fn and the movie button, plus Myset coverage for six EPM2Mod rows and **Mysets for iAUTO**. `myset-list` always shows saved Mysets on the top menu at every cursor position with the active Myset marked pale, replacing `myset-label` over iAUTO. `myset-touch` loads a touched Myset row in one tap (`experiments/2026-12-08-myset-panel/NOTES.md`). Touch passed on the camera in the `myset-panel-14` release test, and the one-saved layout was seen on the camera on 2026-12-11. Not camera-tested: WB shift, a never-saved Myset on the mode screen, and the row Off. Also not camera-tested: layouts with 2 or 3 saved Mysets, other languages, and the standard variant (help box verified in emulator only).
- **Record each bracket JPEG's film simulation name in EXIF while shooting ART BKT (pinned 2026-12-08, `artbkt-names`).** Uses 219 B in segment 1. Not camera-tested: a frame of an Olympus art filter (`experiments/2026-12-07-artbkt-capture-names/NOTES.md`).
- **Run compiled test scripts from the card or over USB (shipped in `v2026.12.11` via `myset-panel-14`, [camera-scripts.md](camera-scripts.md)).** Runs compiled `EPM2CMD.BIN` test scripts from the card and supports scheduled runs over USB (`myset-panel-6` onward). Shipped in `v2026.12.11` by owner decision (`epm2mod release check` requires `--developer-tool` when a build carries `"developer_tool": true`).
- **Shoot and transfer photos to a Mac over USB ([Tethered shooting](../guide/tethered-shooting.md)).** Verified on a Mac in MTP mode. Three computer shots transferred six complete JPEG and RAW files in 3.44 to 3.62 s per shot. A separate run transferred all three photos across a cable disconnect, including one taken while disconnected, though restoring image quality after reconnect failed in that run. The fix has a fake camera test ([T1 and T2](../../experiments/2026-12-13-tether-rebuild/DESIGN.md#camera-results)).
- **Stream 1080p live view as a webcam over USB (pinned build `next-release-4`, [guide](../guide/webcam.md)).** In MTP USB mode, the macOS menu bar app and Camera Extension (`EPM2Mod E-PM2`) stream 1920 × 1080 live view at 30 frames per second to video apps without writing to the card. Each webcam case of the test suite passed on `webcam-19`, standard and Disable IBIS (`docs/camera-runs/cases/`). On 2026-12-17, a 195 s run through the camera extension delivered 4,989 frames at 29.35 frames per second (`docs/camera-log/2026-12-17-webcam-facetime.md`). Its longest gap was 0.281 s, median delay was 7.3 ms, and server plus extension CPU was 9.4 % with VideoToolbox H.264 decode. FaceTime showed the live picture. That build was `webcam-7-pin-hole-wb`. Taking a photo during the stream pauses the picture for 5.07 to 5.50 s over tether (`docs/camera-log/2026-12-14-webcam-6.md`) or 6.63 s from the shutter button (`docs/camera-log/2026-12-17-webcam-facetime.md`). Not camera-tested: a pulled cable during a stream and runs longer than the soak test.
- **Dim the camera screen over USB (`usb-lcd`, in `webcam-8`).** Uses 255 B in segment 3 to start the stock Backlit LCD timer in MTP with no session of ours, and in live view after a webcam session. The timer stays off during a session. Camera-tested on `usb-lcd-frames` 2027.02.22 (task 047c): dims after the time in MTP and after a session, with no change in Storage.
- **The screen in a session (`usb-screen-7`, in `webcam-17`).** `webcam-14` and `webcam-15` switch the screen off in every session that `live 1` or `live 0x101` starts, so also in tethered shooting. `usb-screen-6` (`webcam-16`) tells the two apart by `usb-tools`' `writes_off`, which only the webcam's `live 0x101` sets. On the camera (task 069, 2026-12-25) a tethered session kept the Backlit LCD time and the wake at a key. The webcam's screen lit by itself 3.4 s after the recording started and stayed lit to the session's end. While a movie records, the stock code wakes the level about once a second, so the stock timer never runs out. Which stock event does it is unknown. `usb-screen-7` reads the key's own event in the GUI's event loop and counts the light's time itself. The movie button does not count, because the computer presses it too. On the camera (task 070, 2026-12-25) the webcam's screen stayed dark, and each press lit it for 9 s. The lab `gen/usb-screen/lab.mjs` shows both results.
- **Read the backlight's state over USB.** The firmware's power task keeps a table at `0x60417338`, 28 bytes a row. Byte 1 of row 0 is 1 while the backlight's PWM channel runs, and byte 1 of row 6 is 1 while its enable port is set. Every stock and custom path to the backlight goes through this task (verified in the code). In the emulator both bytes follow the PWM channel's start and stop (`gen/usb-screen/lab.mjs`, B1). A `peek` of `0xA0417338` therefore shows a light that has no Debug Log record. On the camera, the test case `the_backlight_follows` reads it.
- **Cut webcam frames cleanly with a RAM frame list (`frame-list`, in `webcam-8`).** Uses 92 B in segment 3 to list each finished movie frame in RAM (`0x7E4F7200`–`0x7E4F7408`), so the Mac cuts every frame at its exact size. Camera-tested on 2027.02.22 (task 047c): of 18,723 frames in 10 min, none was broken or repeated, and nothing wrote outside the list.
- **Update firmware over USB in MTP (`usb-flash-mtp`, in `webcam-8`, [notes](usb-update.md)).** Builder B registers the nine stock update operations to a 456 B wrapper in segment 2 (the printing handlers n28–n34). On the camera it wrote `webcam-10` to `webcam-17` (2026-12-20 to 2026-12-25). The update of `webcam-17` has a sealed record (`docs/camera-runs/2026-12-25-webcam-17-update.json`).
- **Release `v2026.12.11` regression run (2026-12-11 on `myset-panel-14`).** Camera regression tests passed for interval shooting, level gauge, Light Box, spot metering, peaking, Load Looks, ART BKT, and Disable IBIS.
- **Keep the Debug Log clean and prevent card corruption (`log-menu-4`, `log-pc-off`, `log-flush-clamp`, and `console-restore`).** Per-CPU `film_stage` filtering reduces log flood during peaking. `log-pc-off` suppresses card flushes after USB sessions to prevent FAT corruption. A computer writing to the card over USB can still collide with later camera writes: place `.fseventsd/no_log` and `.metadata_never_index` on the card and make the camera list the card after the computer's last write. `log-flush-clamp` recovers rings whose flush counter drifted in RAM while powered off. `console-restore` restores stock console and `sdk api` commands by moving mod code into unused segment-1 string pools (`experiments/2026-12-09-exp-restore/NOTES.md`).
- **Edit a RAW photo in RAW Data Edit (`raw-edit-colors`, in the test build `raw-edit-colors-9`, [guide](../guide/raw-edits.md)).** Custom1 and Custom2 each keep their own settings for sharpness, overall saturation, grain, mist, and the hue, saturation, and luminance of eight colors. Sharpness was camera-tested on 2026-12-30 and 2026-12-31, and overall Saturation on 2026-12-31 (`experiments/2026-12-30-raw-edit-sharpness/NOTES.md`, `experiments/2026-12-30-raw-edit-saturation/NOTES.md`). The color and grain edits passed their camera tests on 2026-12-31. So did Halation, a red glow that Mist replaces in `raw-edit-colors-8`. Mist acts like a mist filter on the lens, and it passed its camera test on 2026-12-31 in `raw-edit-colors-8` and `raw-edit-colors-9` (`docs/camera-log/2026-12-31-raw-edit-colors.md`). Later versions, from `raw-edit-colors-10` on, keep the colors of surfaces and lift the dark places beside bright areas. They are verified in the emulator only (`experiments/2026-12-31-raw-edit-aspect-date/NOTES.md`). Grain at +5 turns pure white slightly gray, from 254 to 249 (`experiments/2026-12-30-raw-edit-colors/NOTES.md`). The aspect ratios 21:9 and 65:24 passed on the camera on 2026-12-31 with `raw-edit-colors-5`. Playback showed the 65:24 JPEG whole, with black above and below it. The date stamp was missing in two of three JPEGs that had no other edit. `raw-edit-colors-6` corrects this and passed its camera test cases on 2026-12-31. It shows wrong values beside saved Mysets in Reset/Myset. `raw-edit-colors-7` corrects that (verified on the camera). JPEG Edit can't trim or resize a 65:24 JPEG or change its aspect ratio, and the date is sideways in an upright photo (both verified on the camera) (`experiments/2026-12-31-raw-edit-aspect-date/NOTES.md`).
- **Step through saved Mysets with the Fn button (`myset-cycle`, in the test build `next-release-3`, [guide](../guide/mysets.md#step-through-your-mysets-with-fn)).** Adds **Myset Cycle** to Fn Function using 882 B in segment 1. Camera-tested on 2026-12-30 (`experiments/2026-12-14-myset-cycle/NOTES.md`).
- **Switch to a Myset when a lens is attached (`myset-lens`, in the test build `next-release-3`, [guide](../guide/mysets-by-lens.md)).** Adds **Mysets by Lens**, **Link Lens**, and **Unlink Lens** to Reset/Myset. The menu, links, and a restart are camera-tested. A real lens change was camera-tested with two lenses on 2026-12-31 with `raw-edit-colors-7`: with the camera on, and with the camera off before the next start (`docs/camera-log/2026-12-31-raw-edit-colors.md`). A lens change while the camera sleeps is verified in the emulator only (`experiments/2026-12-26-lens-myset/NOTES.md`).
- **View photos on the camera while connected over USB (`playback-cable-2`, in the test build `next-release-3`, [guide](../guide/tethered-shooting.md#check-your-photos-on-the-camera)).** In MTP mode, the playback button opens your photos instead of the print screen, and the camera refreshes its photo list after the computer deletes files. Camera-tested on 2026-12-31 (`gen/playback-cable/PLAN.md`). Not camera-tested: printing over USB.
- **Unbuilt medium-effort candidates.** Small AF target from the E-PL6 and a simple on-camera menu editor.

### High effort port or write

High-effort work requires porting large subsystems or writing complex new pipelines from scratch.

- **Highlight in-focus edges with focus peaking (done 2026-11-14 and 2026-11-21, [guide](../guide/focus-peaking.md)).** Ported from the E-P5 and extended to work in full-frame MF with any lens (`experiments/2026-11-14-focus-peaking/NOTES.md` and `experiments/2026-11-21-peaking-mf/NOTES.md`).
- **Unbuilt high-effort candidates.** Color grain, a custom editor screen, and Live Composite.

Features absent from stock E-PM2 firmware (no strings and no code):

- Focus peaking
- Color Creator
- Keystone
- Focus bracketing
- Zebra
- Silent shutter

## Unknowns and their probes

These open questions have not been settled yet. Each row pairs an unknown with the smallest test that would answer it, along with questions already answered by past probes.

| Unknown | Probe |
|---|---|
| Does code run from statically checked free areas and RAM? | Small routine writing a marker to a card file |
| ~~Which task and moment are safe for file reads?~~ | **Answered 2026-11-17 (camera):** dormant task `USRTEST_A` started from GUI state hook reads a 20 KB file (`data/builds/card-looks.json`) |
| ~~Does the image engine accept tables at a RAM address?~~ | **Answered 2026-11-17 (camera):** RAM tables take effect in stills and live view after boot cache refresh (`experiments/2026-11-17-card-looks/design.md` §9.2) |
| Can the load range be extended to reach the unloaded 1.59 MB? | Move the copy end word in steps and report pattern checksum to a card file |
| Does the updater write blank tails of blocks 1 to 3? | Write a marker there and read it back via `0x7E6756B5` |
| Does this body recover from a boot loop by card update? | Requires owner agreement |
| Why did the Raspberry Pi Zero USB host link reset through a hub adapter (2026-12-09)? | Connect with a plain OTG cable and then a powered hub and inspect `dmesg` |
| Can the E-PM2 do 0 s anti-shock (electronic first curtain)? | Sensor probe (`experiments/2026-11-17-anti-shock/NOTES.md`), deferred by owner |

## What the body has

This table summarizes the processor, memory, storage, and firmware routines available to your patches. Labels mark how each fact was established: **Verified** means confirmed in firmware or on hardware, **Inferred** means deduced from addresses or callers, and **Static only** means found by scanning the binary without a runtime test.

| Resource | Finding | Label |
|---|---|---|
| Processor | Two MN103 cores, uITRON; hardware face detector; GPU | Verified from firmware |
| RAM | 512 MiB | Inferred from address use |
| Accelerometer | 3-axis, with driver task and roll/pitch interface | Verified |
| Proven code space | 320 B plus 0x7EBF1F00 (since 2026-11-14), kernel blank run 0x7E4C90CA–0x7E4C9800, and reclaimed segment-1 `exp` debug printers (`lss-core` 641 B, `spot-core-2` 291 B) | Verified |
| Spot metering window | Fixed 4×4 window of the 18×18 BV grid. A 5-byte hook shifts the grid pointer to the selected AF target (`prm 0x88B2`) or touch frame (`TAKE_FOCUS` x/y −100..+100), covering the middle 93.75% of the AF frame | Camera-tested 2026-11-24 (`spot-af-2`) |
| Statically checked free code space | [code-space-map.md §4](../reference/code-space-map.md#4-totals-bytes) | Verified by scan; needs camera probe |
| More candidates | 7.2 KB dead 3D helpers; 124 KB debug handlers; 579 KB 3D and slideshow stack; 1.59 MB unloaded main block | Static only |
| Data space | Blank tails in blocks 1, 2 and 3: 11.1 MB, 130 KB, 677 KB (flash only) | Verified bytes; updater behavior unknown |
| Memory allocator | `scheap` pools (`0x7E7348E4`); 16 KB blocks (`alloc 0x7E507325`, `free 0x7E507333`) | Verified |
| File routines | `open 0x7E5C52DC`, `write 0x7E5C5339`, `seek 0x7E5C53A5`, `close 0x7E5C5308`, `read 0x7E5C536F` | Verified from stock caller (`read` arg order inferred) |
| Load card file by pattern | `0x7E5437F0` (used by lens update for `DCOLYMP/L???????BIN`) | Verified |
| Menus | Data tables (`0x7F00D710`); value records can be re-pointed | Camera-tested for one setting |
| Runtime menu texts | Active language string table in RAM (`0xBFF3D000`); re-pointing a string ID changes on-screen text across language switches when reapplied | Camera-tested 2026-11-17 (`card-looks-4`) |
| On-camera screenshots | Card runner dumps display planes (`0xBE1F4200`, 2,150,400 B), palettes (`0x605AFAF4`), and `MENU_BG` (`0xBE016000`, 883,200 B); `tools/shot2png.py` converts to PNG ([camera-scripts.md](camera-scripts.md#copy-the-screen-to-the-card)). Dumped images belong to Olympus and stay out of git | Verified on camera 2026-12-09 (`myset-panel-4`). The screen shows a video page at `0xBD73E000` or `0xBD8BE000`, which the word at `0x605060A4` names (9 of 9 dumps). `epm2mod camera screenshot` reads the same memory over USB: verified on the camera 2026-12-30 (`webcam-19`) |
| Persistent custom menu row | Setting 447 with stock Off/On panel 608 (Custom Menu J, Debug Log); firmware never resets it at boot | Camera-tested 2026-11-18 (`log-menu`) |
| RAM kept across power-off | Log ring RAM (`0x7E4F9000`) retains contents across power-off; bits can flip 0→1 while off (seen twice before USB start). Guarded by check word since `log-menu` | Camera-tested 2026-11-18 |
| Persistent settings storage | Unused 53,680 B tail of EEROM settings bank saved via `0x7E680272` | Camera-tested 2026-11-17 |
| Hidden art-filter numbers | 110–118 exist in pipeline switches with no menu entry | Camera-tested 2026-11-18 (`stock-films`: 111, 112, 114, 115, 118) |
| Runtime art-filter switching | Stock 12 filters remain in flash; Load Looks rewrites routing words and RAM tables (`0x7E4D1000`, `0x3200` per entry) and applies stored pack from segment 3's constructor table 1.2 s before first stage job | Camera-tested 2026-11-18 (`stock-films`) and 2026-11-21 (`films-start-texts`) |
| Add Effects | Per-filter data lists at `0x7E849E2B–0x7E849E5A` | Verified; untested on film slots |

## Color wheel and twelve color editors

This comparison checks how four public Olympus mods build color wheels and shows what the E-PM2's TruePic VI processor supports (checked on 2026-11-18). Each mod writes hue, saturation, and lightness into a 12-record table already present in hardware.

| Mod | Body (processor) | Stock color features | What the mod changes |
|---|---|---|---|
| [oly_fw_analysis](https://github.com/fishcu/oly_fw_analysis/blob/HEAD/docs/color/pen-f/HSL_TABLES.md) | PEN-F (TruePic VII) | COLOR profiles: saturation of 12 colors | Writes hue and lightness into the stock 12-record table (28 B per record) after the stock builder |
| [caduceus-ep7](https://github.com/cakelesscoder/caduceus-ep7/blob/HEAD/docs/HSL_PORT.md) | E-P7 (TruePic VIII) | COLOR profiles, Color Creator | Same approach on native HSL tables |
| [caduceus-om3](https://github.com/androidfanman/caduceus-om3/blob/HEAD/docs/DEVELOPER_NOTES.md) | OM-3 (TruePic X) | COLOR profiles | Same approach on the OM-3 color builder |
| [om10mi-mods](https://github.com/Meghnus/om10mi-mods/blob/HEAD/docs/lookfile/LOOKFILE_SPEC.md) | E-M10 I (TruePic VII) | Color Creator only | Exposes the hidden hardware 12-region HSL table |

**What this means for the E-PM2 (TruePic VI).** TruePic VI has a 12-region HSL stage for stills and RAW Data Edit (pipe A with Table A at `0x7E76C3C8`, Table B at `0x7E76CF9C`, and builder `0x7E56E186`). Live view and standard movies use pipe B without a 12-region stage. RAW Data Edit uses this stage to change the hue, saturation, and luminance of eight colors ([guide](../guide/raw-edits.md#change-one-color)). An edit of this kind cannot preview in live view ([colour-pipeline.md](colour-pipeline.md)).

What is possible in live view and movies:

- A six-color hue and saturation editor using the six-axis stage (60-degree spacing). Green, cyan, and magenta are approximate in our model (`experiments/2026-11-14-feasibility/firmware.md` §5).
- Global hue and saturation control via the 3×3 color matrix.
- Per-color lightness is not possible in live view or movies.

## Where code may go

The firmware loads into memory in stages, so where you place a hook determines whether the camera can still boot and update. The kernel and segment 1 load first, while task `Usr1` copies segments 2 and 3 later on normal boots only and never on the update path. See [load-order.md](load-order.md) for full rules and free space.

**Any hook in the kernel or segment 1 must jump only to code in the kernel or segment 1** unless you prove the hooked function runs only after `Usr1`. Breaking this rule causes a boot crash (caught by `emulator/boot-test` on `peaking-direct-2`) and can break the update path.

Run `emulator/boot-test data/builds/NAME.json` and `emulator/update-path-test data/builds/NAME.json` before offering any build that adds a hook.

## The emulator

`emulator/om-emu` runs real E-PM2 firmware from reset on your computer so you can catch start-up crashes and menu bugs before flashing a camera. It is our git submodule fork ([github.com/cfu288/om-emu](https://github.com/cfu288/om-emu) on branch `e101` under the MIT license) that boots both cores. Initialize it with `uv run epm2mod repo init`. For internals, see [emulator/om-emu/docs/e101-boot-spec.md](../../emulator/om-emu/docs/e101-boot-spec.md) and [emulator/boot/README.md](../../emulator/boot/README.md).

`IMAGE` is `stock`, `data/builds/NAME.json`, or a `.BIN` path:

| Check | Command | What it proves |
|---|---|---|
| Boot test | `emulator/boot-test IMAGE` | Image starts like stock across both kernels and all tasks (`TIMES MOVED` fails) |
| Update path | `emulator/update-path-test IMAGE` | With OK held, image finds the card update file like stock |
| Menu screenshots | `emulator/emu-run IMAGE play.mjs OUTDIR STEP...` | Firmware renders real menus as PNGs |
| Screenshot diff | `emulator/boot/shotdiff.sh IMAGE_A IMAGE_B OUTDIR STEP...` | Identifies screens changed by a patch |
| Menu crawl | `emulator/boot/crawl-all.sh CONFIG IMAGE...`, then `crawldiff.py` or `crawlcmp.py` | Compares every menu screen across two builds |
| Card mount | `E101_CARD=FOLDER emulator/emu-run IMAGE play.mjs ...` | Mounts a FAT card from a host folder and tests stock file routines |

`emulator/` also holds scenario tests and `emulator/hookcheck.py` (the load-order check).

Trust the emulator for start-up, menus, INFO screens, settings, and card mounting. Do not trust it for live view, image output, capture, movies, or sensor and mechanism timing. A pass is evidence rather than proof.

**Run the emulator before every flash that changes a hook or menu.** It also provides exact menu paths and screen text for test instructions.

## Rules for contributors and agents

Every contributor and AI agent follows these seven rules when investigating limits or preparing a build to flash.

1. Never claim something is impossible or unsafe without evidence. Label claims verified, inferred, or unknown.
2. When something is unknown, propose the smallest camera probe that settles it.
3. New machine code is normal when it is the direct way to implement a feature.
4. The owner flashes the camera and decides. Provide the build description, sha256, verification steps, and recovery instructions.
5. Follow the safety steps before every flash: log before and after in the camera log, keep a stock BIN ready, run the free-space check, and change one thing per flash.
6. Do not polish while a core feature question remains open.
7. Tell users only what is measured. Never claim "any LUT" or "exact match" without a measurement supporting it.
