# Feasibility and real limits

Evidence: [experiments/2026-11-14-feasibility/](../../experiments/2026-11-14-feasibility/).

Other Olympus generations, and what each can be modded to do: [model-matrix.md](../reference/model-matrix.md).

## Why this file exists

**The rule: a limit counts only if a measurement, a datasheet or the firmware itself proves it.**
"It could be risky" and "we have not tried" are not limits. They are tasks.

## What the evidence says about risk

- **A bad flash has always been recoverable here.** Five builds failed (three froze live view: `slots7-code`,
  `slots7-kind`, `remap7-code`, and two crashed: `peaking-direct-1`, `peaking-direct-3`). A normal card update
  recovered each.
- **New code works.** Ten patch specs with new machine code are in the pinned build and passed
  camera tests (`interval-timelapse-v2`, `peaking-direct-4`, `peaking-colours`, `peaking-fast`,
  `peaking-save-guard`, `stock-films-structure`, `card-looks-5`, `log-menu-2`, `lss-core`, `spot-core-2`).
- **Others went much further on the same family.** The Caduceus mods for the OM-3 and the E-P7 add an
  on-camera editor, files loaded from the card and new menu entries. Their first camera-tested
  editor was 8.2 KB of code. They report one boot loop on each body, both recovered by a normal card
  update, and no permanent brick.
- **One real gap:** this body has no recorded recovery from a boot loop. Code and hooks that stay in
  segments 2 and 3 do not run on the update path (inferred from the load map), so the updater stays
  reachable. A deliberate boot-loop test needs the owner's agreement.

## Real limits

| Limit | Kind | Basis |
|---|---|---|
| 1/4000 s shutter, 1/250 s flash sync | Hardware | Measured for the shutter speed (2026-12-04, two bodies): a build with the limit raised to 1/8000 s gives about 1/13500 s and 0.8 to 1.4 stop less light at one edge of the frame than at the other; the stock 1/4000 s is already about a third of a stop short and 0.3 to 0.5 stop uneven. Every speed loses a fixed 20 to 90 µs that grows across the frame, and the driver sets one delay for the whole frame (`experiments/2026-12-04-ss-8000/NOTES.md` section 11, `docs/camera-log/2026-12-04-ss-8000.md`). Flash sync: manual |
| 2-axis stabiliser: no 5-axis, no high-res shot | Hardware | Manual, firmware strings |
| No radio, no viewfinder, no microphone jack | Hardware | Manual |
| No 4K, no RAW video | Hardware | Sensor modes in the firmware (table 0x7E7BA370); card path about 25 to 28 MB/s (measured on the E-M5) |
| 1080p at 30 fps only; the 60, 120 and 240 fps modes drop most lines | Hardware, as far as known | Sensor mode table; no sensor register map found |
| No 3D lookup table; per-colour control is a six-axis stage, and for stills a 12-region stage ([colour-pipeline.md](colour-pipeline.md)) | Image processor | Firmware search; measured stages (the 12-region stage camera-tested 2026-11-20 with test tables) |
| No colour wheel in live view or movies: the 12-region hue, saturation and lightness stage runs for stills only | Image processor | Stage at 0x7E76C3C8, pipe A only ([caduceus review 05 §4](../../experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md#4-the-12-region-stage)) |
| A film simulation is a set of tables chosen by art-filter number | Firmware design | Read from the firmware. The tables are in RAM, and a Load writes them (camera-tested 2026-11-17) |
| 128 rows in one menu list | Firmware | Camera-tested |
| The emulator shows no camera picture | Tooling | It has no image processor, no sensor and no mechanism. Since 2026-11-14 it does boot the firmware from reset and draws the shooting screens and the whole menu system, with keys, saved settings and an SD card (see "The emulator" below) |

## What the body has

| Resource | Finding | Label |
|---|---|---|
| Processor | Two MN103 cores, uITRON; hardware face detector; GPU | Verified from the firmware |
| RAM | 512 MiB | Inferred from address use |
| Accelerometer | 3-axis, with a driver task and a roll/pitch interface | Verified |
| Code space proven on the camera | 320 bytes, and since 2026-11-14 the area at 0x7EBF1F00 (the first area that had only passed the static checks: code ran there at the first attempt), and the blank run in the kernel range at 0x7E4C9200 (420 bytes of focus-peaking code; 0x7E4C90CA–0x7E4C9800 is the area). In segment 1, the reclaimed `exp` debug printers: `lss-core` (641 B) and since 2026-11-24 `spot-core-2` (291 B at 0x7E69ED8B–0x7E69EEAE; 1 B of that free area is left) | Verified |
| Spot metering window | The spot BV is a fixed 4×4 window of the 18×18 BV grid. A 5-byte hook moves the grid pointer so the window lies under the AF point: the selected AF target (prm 0x88B2) or the touch frame (the special AF frame of TAKE_FOCUS, x and y −100..+100). The grid covers the middle 93.75 % of the AF frame | Camera-tested 2026-11-24 (`spot-af-2`: touched points on bright and dark areas, the four corners, the smallest and largest touch frame, the arrow-key targets, the bottom-left target) |
| Code space that passes every static check | [code-space-map.md §4](../reference/code-space-map.md#4-totals-bytes) | Verified by scan; needs a camera probe |
| More candidates | 7.2 KB dead 3D helpers; 124 KB debug handlers; 579 KB 3D and slideshow stack; 1.59 MB of the main block that is never loaded | Static only |
| Data space | Blank tails in blocks 1, 2 and 3: 11.1 MB, 130 KB, 677 KB (flash only) | Verified bytes; updater behaviour unknown |
| Memory allocator | `scheap` pools, table 0x7E7348E4; 16 KB blocks: alloc 0x7E507325, free 0x7E507333 | Verified |
| File routines | open 0x7E5C52DC, write 0x7E5C5339, seek 0x7E5C53A5, close 0x7E5C5308, read 0x7E5C536F | Verified from a stock caller (read: argument order inferred) |
| Load a card file by name pattern | 0x7E5437F0, used by the lens update for `DCOLYMP/L???????BIN` on a normally booted camera | Verified |
| Menus | Data tables (list table 0x7F00D710); value records can be re-pointed | Camera-tested for one setting |
| Menu texts at run time | The loaded language's text table is in RAM (blob 0xBFF3D000, its pointer array at the address in its first word); re-pointing a string id changes the text on screen, also after a language change when written again | Camera-tested 2026-11-17 (`card-looks-4`: loaded film simulations show their own names) |
| Screenshots off the camera | A card runner script writes the display's memory to card files with `file memdump`, and `tools/shot2png.py` makes a PNG ([camera-scripts.md](camera-scripts.md#copy-the-screen-to-the-card)). The three display planes are at 0xBE1F4200 (2,150,400 B: two pages each of the 8-bit menu plane and of two 4-bit planes) and their palettes at 0x605AFAF4. The picture behind the mode screen is in the memory area MENU_BG at 0xBE016000 (883,200 B): the decoded picture, 2 bytes a pixel in the order Y, Cb, Y, Cr, and from offset 0xAC840 the 720 × 480 JPEG file it came from | Verified on the camera 2026-12-09 (`myset-panel-4`: 23 dumps at five stops, status 0 each; the decoded picture is within 0.8 of 255 of the JPEG on average). Inferred: the video plane's two pages at 0xBD73E000 hold the same picture (one page at one stop did). Unknown: which buffer the display shows (the driver's word at 0x60505F40 read 0xBE016000), the frame plane's colors, a copy of live view. The dumped pictures are Olympus's and stay out of the repository |
| A dormant setting as an own menu row, kept after power-off | Setting 447 with the stock Off / On panel 608 (Custom Menu J, Debug Log); the firmware never writes it at start | Camera-tested 2026-11-18 (`log-menu`: On kept after power-off and after a flash) |
| RAM kept across power-off | The log's ring RAM 0x7E4F9000 keeps its content; bits can turn from 0 to 1 while the camera is off (seen twice, both before a start from USB) | Camera-tested 2026-11-18; the ring has a check word since `log-menu` |
| Settings memory for own data | The EEROM settings bank's unused tail, 53,680 bytes, saved by the firmware and by the bank save API 0x7E680272 | Camera-tested 2026-11-17 (looks kept after power-off without the card) |
| Hidden art-filter numbers | 110 to 118 exist in the pipeline switches, with no menu value | Camera-tested 2026-11-18 (`stock-films`: 111, 112, 114, 115, 118 carry film simulations in stills, live view, movie and ART BKT) |
| Art filters switched at run time | Olympus's 12 filters stay in flash; a Load writes each entry's routing words and its RAM tables (0x7E4D1000, 0x3200 per entry); 30 hooks make ART BKT follow | Camera-tested 2026-11-18 (`stock-films`). Until `films-start-texts` (2026-11-21) the loader ran at the first GUI state, about 0.5 s after the first stage job, and the selected entry used its Olympus code until then. Since then the stored file is applied from segment 3's constructor table, 1.2 s before the first stage job (camera log) |
| Add Effects (Soft Focus, Pin-Hole, White Edge, Frame, Star Light) | Per-filter data lists at 0x7E849E2B to 0x7E849E5A | Verified; on a film slot untested |

## What is feasible

**Low effort: data edits, one camera check each**

- Light Box, as one switch, as on the E-M10 and later bodies: camera-tested and pinned on 2026-11-26 (`light-box-2`:
  `light-box-row-2`, and `light-box-switch`, 4 bytes, the INFO key's rule without the ▶ Close Up Mode test). The display
  and its code were in the firmware; the menu row was missing. The E-PL5's form (rows Light Box and ▶ Close Up Mode,
  display only with mode2) passed too (`light-box`). The ▶ Info row re-uses a sub-item record and a picker
  list of panel 651 (Mode Dial Function), which no menu reaches on this body. Fn set to Magnify does not zoom in
  playback; the control dial does, and sometimes it changes the picture instead, as on `light-box` (U why)
  (`experiments/2026-11-19-light-box/NOTES.md`).
- Add Effects on a film simulation (glow, vignette, white edge, frame).
- Higher video bitrate and no 29-minute limit (`experiments/2026-11-12-hardware/`, patches written,
  not flashed).

**Medium effort: new code, method known**

- ~~RAW Data Edit with ART BKT~~ **Done on 2026-11-27** (`artbkt`, `raw-edit-art-bkt-3`; `docs/guide/art-bkt.md`):
  a fifth row in RAW Data Edit's list runs one stock Current edit per frame of the camera's ART BKT selection, with
  the stored Picture Mode set before each, in 596 B of segment 2. Each JPEG records its frame's film name. Camera:
  13 JPEGs in menu order with the right names, no fault in the Debug Log. Not camera-tested: keys and power-off
  during the run, a full card. Dramatic Tone, Key Line and Watercolor frames have Natural's brightness and colour
  (2026-11-22) (`experiments/2026-11-24-artbkt-production/NOTES.md`).
- ~~RAW Data Edit → Custom1 / Custom2 film name~~ **Done on 2026-12-02** (`raw-edit-film-name-2`, `raw-edit-film-name`):
  69 B of segment 2 after the source RAW's tag copy write the name of the film simulation the JPEG is developed with
  into ImageDescription. Camera: Current, Custom1 (ART 3) and Custom2 (ART 4) JPEGs of one RAW each carry their own
  film's name, ART BKT as before, and the next photo the selected Picture Mode's name
  (`experiments/2026-12-01-raw-edit-film-name/NOTES.md` §6).
- ~~Preset MF (snap focus)~~ **Pinned on 2026-12-02 as experimental** (`snap-focus`: `custom-menu-rows-6`,
  `snap-menu`, `snap-focus`; `docs/guide/snap-focus.md`). An Fn Function entry (code 621, which the mode controller's
  rules treat as MF) switches to MF and sends the lens LENS_FOCUS_MODE_DST_ABS with the distance of a Custom Menu A
  row; a live-view label shows the distance and the zone of sharpness. The lens reaches the distance it reports
  (verified, Debug Log `snap_check`): 17mm F2.8 2045 mm for 2 m; 40-150 5065, 1000, 2010 mm; 45mm F1.8 2020 and
  1010 mm. Measured with a tape: 40-150 at 40 mm, 1 m: 1.02 m; 45mm F1.8, 2 m: 2.0 m, 1 m: about 0.76 m, so the
  accuracy is the lens's own distance reading. Lenses from other makers: unknown; the fallback for lenses that refuse
  the request is designed but not built.
- ~~Looks loaded from a file on the card~~ **Done on 2026-11-17** (`docs/guide/film-looks.md`): our own task
  reads the file when Load Looks → Load runs, keeps it in the EEROM settings bank's unused tail (53,680 bytes,
  empty on this camera, saved by the firmware) and writes each listed entry's tables into its RAM block. Every
  start applies the stored copy.
- ~~Lowest shutter speed for Auto ISO~~ **Done on 2026-11-19** (`lss-menu`, `lss-core`; GitHub issue #2). A copy of
  the PEN-F 3.1's logic in 641 B of segment-1 code; it matches the PEN-F's own code in the function harness and was
  camera-tested in P and A (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` sections 11 and 12).
- ~~Level gauge~~ **Done on 2026-11-14 with three data edits and no code.** The whole feature was in
  the firmware; only a menu row was missing. Lesson: compare with the E-PL6 first. It shares 58,642
  identical functions with this body (the E-P5: 21,940).
- ~~Film simulations without Natural's 12-region table~~ **Done on 2026-11-21** (`films-twelve-off`). The film codes get a
  12-region table with every record off; Olympus's filters keep theirs. All 31 colour films were corrected from a camera
  round on the build and measured again: every one is closer to its target on natural colours, hold-out colours and the
  ColorChecker (median natural colours 1.19 -> 1.04; per film: [film-emulation.md](film-emulation.md) §4).
- ~~Film simulations as fitted, and their names in the photo~~ **Done on 2026-11-20** (`films-look-exif`). Since
  2026-11-18 the card path had given every film Cross Process I's look curve (ΔL* −5 … +6); the films now use the
  identity look, and all 32 films were developed on the camera and corrected where needed. A photo with a film
  records ArtFilter Off and the film's name in ImageDescription (`experiments/2026-11-20-film-camera-round/NOTES.md`,
  `experiments/2026-11-20-film-name-exif/NOTES.md`).
- ~~Shooting information on the level gauge screen~~ **Done on 2026-11-19** (`gauge-info`, `gauge-bar-left-2`; GitHub
  issue #1). Data edits only: eleven layout lists of the live-view producers get the gauge's layout, and the bar's
  position when the camera is held vertically moves inward, as the PEN-F places it
  (`experiments/2026-11-19-gauge-info/NOTES.md`).
- ~~Spot metering at the AF target~~ **Done on 2026-11-24** (`spot-core-2`, `spot-menu`), as the E-M5 II does it: a
  5-byte hook in segment 1 and 291 B of code move the spot window to the touched point or the selected AF target
  (`experiments/2026-11-24-af-spot-metering/NOTES.md`). The Spot Hilight row has a known defect. It is setting 660,
  and the stock menu recall of Myset n writes n into 660. The row then reads On in the emulator (verified). The
  write is verified on the camera on a test build, and the row on a camera with the pinned build is inferred. The
  item is in [TODO.md](../../TODO.md).
- ISO LOW: **taken out of the release build on 2026-12-10** (`iso-low-off` in `myset-panel-9` and `-10` writes
  Olympus's bytes back; it was never in a release). Pinned on 2026-12-07 (`iso-low-4`: `iso-low`, `iso-low-play`; `docs/guide/iso-low.md`). The E-PL6's
  LOW item (Sv 0x0500) in the ISO lists for stills, in the 2013 design of the E-P5 and E-PL6: LOW meters one stop more
  than ISO 200 and has 0.33 stop more sensor gain, so 1.33 stops less highlight room in the RAW (SensorCalibration
  646 against 256). 64 B in segment 2 show ISO LOW in playback information. Camera (verified, files and Debug Log):
  17 RAW+JPEG photos with bursts of 2, 6 and 6 frames, no hang; RAW LOW over ISO 200 at equal exposure +0.34 stop; in
  A exposure +1.00 stop and JPEG +0.03 stop (one LOW frame); RAW Data Edit of a LOW RAW −0.01 stop against the
  camera's JPEG; ISO Auto never under 200; movie mode uses ISO Auto; LOW kept through a power cycle. EXIF GainControl
  is the E-P5's (ISO 200 Low gain up, stock None); Rec View keeps its stock code, so it shows ISO 100 (inferred).
  The 2014 design (LOW with ISO 200's sensor gain, `iso-low-3`) hung the camera at its first LOW burst; cause
  unknown (`experiments/2026-12-04-iso-low/NOTES.md` sections 11 and 12, `BODIES.md`). Not measured: highlights with
  a lamp. The new design (ISO 200's sensor gain, a tone curve one stop up; `iso-low-5` to `-8d`, NOTES section 13)
  gives the right RAW on the camera (sensor value 1195, RAW within 0.04 stop of ISO 200 at equal speed,
  SensorCalibration 512, 1.0 stop highlight cost, no hang), but its JPEGs come out 0.2 to 0.7 stop dark: the
  development keeps the stock curve below ISO 200 (fits within each metered pair, four builds). Where the still development takes
  its curve is unknown; `iso-low-8d` logs it.
- ~~Mysets with one press, and on the mode screen~~ **Pinned on 2026-12-08** (`runner-2`: `myset-button-2`,
  `myset-coverage`, `myset-log-2`, `myset-modescreen-2`; `docs/guide/mysets.md`; GitHub issue #40). A button set to
  Myset1 to Myset4 switches with one press and back with the next. A Myset stores Peaking, Lowest S/S Setting, the
  three Spot Metering rows and Preset MF distance. With the row Mysets for iAUTO On, the mode screen's iAUTO position
  offers the saved Mysets, each with its own shooting mode. Camera (verified, Debug Log of the scripted run): four
  Mysets saved, each loaded from the mode screen with its shooting mode, Picture Mode, WB, exposure compensation, AF
  target, highlight and shadow, and left with MENU, OK back to the values from before; start mode M. The button, the
  six rows and the menu recall: camera-tested on `myset-button-4` (2026-12-07), not again on this build. Not measured
  on a camera: WB shift, a never-saved Myset on the mode screen, the row Off
  (`experiments/2026-12-07-myset-issue40/NOTES.md`, `experiments/2026-12-08-runner-2/NOTES.md` section 4).
- ~~Film simulation names with ART BKT while shooting~~ **Pinned on 2026-12-08** (`runner-2`: `artbkt-names`;
  `docs/guide/film-looks.md`; GitHub issue #50). 219 B of code in segment 1 after the bracket frame copy. Camera
  (verified, files and Debug Log): one bracket of 5 JPEGs, each film simulation's frame with its name in EXIF
  ImageDescription (Portra 400, Velvia, Gold 200, Superia 400) and the current Picture Mode's frame with Olympus's
  text. Not measured on a camera: a frame of an Olympus art filter
  (`experiments/2026-12-07-artbkt-capture-names/NOTES.md`).
- ~~The Myset place of the mode screen, and the row Mysets for iAUTO in Custom Menu B~~ **Pinned on 2026-12-09**
  (`myset-panel-6`: `myset-panel-4`, `myset-modescreen-3`, `custom-menu-rows-9`, `card-looks-10`;
  `docs/guide/mysets.md`). With the cursor on the place of iAUTO the saved Mysets stand there as My1 to My4, as the
  screen shows P, A, S and M; on another place a label names the Myset that OK would load (652 B in `sdk api`
  handlers from p29 on). The row Mysets for iAUTO is the fifth row of Custom Menu B. Button/Dial, and Button Function
  has Olympus's rows again. Its help text, "Show saved Mysets on the mode screen in place of iAUTO.", is written by
  the film loader in every menu language (text 1512; the loader's text table and Picture Mode map in handler p32).
  Camera (verified, Debug Log and screenshots from the camera's memory, `myset-panel-6`, 16 criteria PASS): four
  saved Mysets, the place's record at each visit, each Myset loaded and left, the row set On at its new place, Button
  Function with Olympus's six rows, and a Myset entered by the mode screen left with one press of Fn set to that
  Myset; the owner approved the look on `myset-panel-4`. The help box itself is verified in the emulator only
  (English and Deutsch): the camera's dump 3.5 s after the cursor reached the row showed no box yet. Not run on a
  camera: the layouts with one, two and three saved Mysets, other languages, touch, the standard variant
  (`experiments/2026-12-08-myset-panel/NOTES.md` sections 9.8 and 9.9).
- A run of the card runner without a key: camera-tested on 2026-12-08 (`armed-1`) and 2026-12-09 (`myset-panel-4`, `myset-panel-6`).
  The value 2 written to setting 448 over the USB cable survives the cable pull and the power-off, starts one run at
  the next live view, and the camera clears it first ([camera-scripts.md](camera-scripts.md#start-a-run-with-no-key)).
- The Debug Log's `film_stage` record with one gate per processor (`log-menu-4`): camera-tested on 2026-12-09
  (`myset-panel-4`). In 30 s of live view with the peaking lines on the log held 0 `film_stage` records and 38
  `pk_stats`; `log-menu-3` wrote about 365. Pinned with `myset-panel-6`.
- Every stock console and `sdk api` command answers as on stock again (`console-restore`, pinned with
  `myset-panel-11`). The features that used Olympus's console code, its exposure debug routines and their strings run
  from 18 string pools of segment 1 that nothing reads (no pointer at any alignment, no read in a boot, a card and menu
  session or any of 1,543 console commands; `experiments/2026-12-09-exp-restore/NOTES.md`). Emulator: 1,673 of 1,686
  console lines equal to stock, the rest explained. Camera: the moved code ran in the release test.
- With Debug Log On, the log stays off the card for the rest of a session once the camera has been in USB mode
  (`log-pc-off`, pinned with `myset-panel-11`). A ring whose flushed count stands above its written count, after a
  bit of it changed in RAM while the camera was off, is flushed again from 0 (`log-flush-clamp`, pinned with
  `myset-panel-11`; camera: the log of its release run 1 has CPU 0 records again). Its power-off write after a USB Storage session went through the
  camera's view of the card from before the computer's writes and damaged the card twice (2026-12-09/10). A computer
  that writes to the card over USB can still collide with a later camera write: put `.fseventsd/no_log` and
  `.metadata_never_index` on the card, and make the camera list the card after the computer's last write.
- The pinned build `myset-panel-14` also holds a developer tool, the card runner: a compiled script from the card drives
  the keys, settings and shell and logs each step ([camera-scripts.md](camera-scripts.md)). Camera-run on 2026-12-09:
  status 0, 16 criteria PASS. `epm2mod release` refuses this build unless `--developer-tool` is given.
- The other E-PL6 addition (small AF target), ported as interval shooting was.
- A simple on-camera editor made from existing menu lists.

**High effort: port or write**

- Focus peaking, from the E-P5: done 2026-11-14 (`experiments/2026-11-14-focus-peaking/NOTES.md`); in MF without the
  zoom, with any lens (GitHub issue #4): done 2026-11-21 (`peaking-mf`, `experiments/2026-11-21-peaking-mf/NOTES.md`).
- Colour grain, halation.
- A custom editor screen.
- Live Composite.

Not in the stock firmware (no text, no code): focus peaking, Color Creator, keystone, focus
bracketing, zebra, silent shutter. These must be ported or written. They are not hidden features.

## Colour wheel and twelve colour editors

Checked 2026-11-18 against the four public mods that have one, after users asked for it for older bodies.

**What the other mods do.** Each one adds new editor code that writes hue, saturation and lightness into a
12-record colour table that the image processor already has. None of them makes 12 colours out of fewer axes.

| Mod | Body (processor) | Stock colour features | What the mod changes |
|---|---|---|---|
| [oly_fw_analysis](https://github.com/fishcu/oly_fw_analysis/blob/HEAD/docs/color/pen-f/HSL_TABLES.md) | PEN-F (TruePic VII) | COLOR profiles: saturation of 12 colours | Hue and lightness written into the stock 12-record table (28 bytes per record) after the stock builder. "The native HSL tables also contain hue and lightness coefficients" |
| [caduceus-ep7](https://github.com/cakelesscoder/caduceus-ep7/blob/HEAD/docs/HSL_PORT.md) | E-P7 (TruePic VIII) | COLOR profiles, Color Creator | The same: "the native HSL tables already carry hue and lightness coefficients; stock firmware just doesn't expose them" |
| [caduceus-om3](https://github.com/androidfanman/caduceus-om3/blob/HEAD/docs/DEVELOPER_NOTES.md) | OM-3 (TruePic X) | COLOR profiles | The same, on the OM-3's colour builder |
| [om10mi-mods](https://github.com/Meghnus/om10mi-mods/blob/HEAD/docs/lookfile/LOOKFILE_SPEC.md) | E-M10 I (TruePic VII) | Color Creator only, no COLOR profiles | A 12-colour editor. "The camera has a 12-region table of hue shift, saturation and lightness per colour region": the table is in the hardware although no stock menu used it |

**What this means for the E-PM2 (TruePic VI).** TruePic VI has a 12-region hue, saturation and lightness stage
for stills. Table A is at 0x7E76C3C8 and table B at 0x7E76CF9C: 12 records of 28 bytes each, with an enable mask
at +3024 (builder 0x7E56E186). The stage runs in pipe A only: stills and RAW Data Edit. Live view and standard
movie use pipe B, which has no 12-region stage. Since `films-twelve-off` (2026-11-21) the film simulations get a table
with every record off; before, they got Natural's table A, which cost them 0.07–0.10 ΔE on natural colours
(`experiments/2026-11-20-model-calibration/NOTES.md` §6). EPM2Mod writes no table of its own: the probe's rules
predict a real table only in part. Evidence: [caduceus review 05 §4](../../experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md#4-the-12-region-stage).
A 12-colour editor for stills is possible in principle. It is not built. It would not show in live view or
movies. The stage, its table and Natural's values in detail: [colour-pipeline.md](colour-pipeline.md).

**What is possible here:**

- A six-colour editor: hue and saturation for red, yellow, green, cyan, blue and magenta, written into the
  six-axis stage. It is coarser than a colour wheel (60 degrees per axis, not 30), and green, cyan and magenta are
  only approximate in our model of the stage (section 5 of `experiments/2026-11-14-feasibility/firmware.md`).
- A Color Creator-like control (one hue turn and one saturation for the whole picture) through the 3x3 colour
  matrix, which every film simulation already sets.
- Lightness per colour is not possible in live view or movies.
- In-camera edits on the stages we have, and look import fitted to those stages: requirements and limits in
  `experiments/2026-11-18-look-editor/NOTES.md`.

## Unknowns and their probes

| Unknown | Probe |
|---|---|
| Does code run from the statically checked free areas, and from RAM? | A small routine there that writes a marker to a card file |
| ~~Which task and moment are safe for file reads?~~ | **Answered 2026-11-17 (camera):** the dormant task USRTEST_A, started from the GUI state hook at the first menu or playback screen, reads a 20 KB file (`data/builds/card-looks.json`) |
| ~~Does the image engine accept tables at a RAM address?~~ | **Answered 2026-11-17 (camera):** tables written in RAM at run time take effect in the next photo and in live view, after the boot init's cache refresh (`experiments/2026-11-17-card-looks/design.md` section 9.2) |
| Can the load range be made longer to reach the unloaded 1.59 MB? | The Caduceus method: move the end word in steps, with a pattern and a checksum reported to a card file |
| Does the updater write the blank tails of blocks 1 to 3? | Write a marker there, read it back with 0x7E6756B5 |
| Does this body recover from a boot loop by card update? | Owner's decision |
| Why did the Raspberry Pi Zero's USB host link to the camera fail on 2026-12-09? The link reset again and again through a hub adapter. The camera's side is healthy: the same camera and cable work on a Mac | Unknown. Connect the camera to the Pi's port with a plain OTG cable and no hub, then with a powered hub, and read `dmesg` for each |
| Can the E-PM2 have zero-second anti-shock (electronic first curtain)? | Needs a sensor probe (`experiments/2026-11-17-anti-shock/NOTES.md`). Deferred by the owner |

## Where code may go

The firmware loads in steps. The kernel and segment 1 are in RAM first. Segments 2 and 3 are copied
later, by the task Usr1, and on the update path they are not copied at all. The full account, the exact rule,
the space left and the open risks: [load-order.md](load-order.md).

**A hook in the kernel or in segment 1 must jump only to code in the kernel or in segment 1**, unless
you have proof that the hooked function runs only after Usr1. The build `peaking-direct-2` broke this
rule: a hook in a segment-1 function that the boot task calls jumped into segment 2. The emulator
showed a crash at start-up before anyone flashed it. On the camera that is a boot loop, and it could
also break the update path, which is the only way back.

Check every build that adds a hook with the boot test of the emulator before a flash:
`emulator/boot-test data/builds/NAME.json` and `emulator/update-path-test data/builds/NAME.json`.

## The emulator

om-emu boots the E-PM2 firmware, stock or patched, from its reset vector on both cores. om-emu is
the git submodule `emulator/om-emu`: our fork ([github.com/cfu288/om-emu](https://github.com/cfu288/om-emu),
branch `e101`, MIT licence) of upstream om-emu, with the E-PM2's boot lab added in upstream's layout
(`emu/src/boot/`, `emu/bin/boot.mjs`). Set up once with `uv run epm2mod repo init`. How it works, the
stand-ins and the limits are in
[emulator/om-emu/docs/e101-boot-spec.md](../../emulator/om-emu/docs/e101-boot-spec.md); our checks
and scripts in [emulator/boot/README.md](../../emulator/boot/README.md). Upstream lists this camera
generation as "no work planned".

IMAGE is `stock`, `data/builds/NAME.json` or a `.BIN` file. No firmware is in the repository.

| Check | Command (from the repository root) | What it proves |
|---|---|---|
| Boot test | `emulator/boot-test IMAGE` | The image starts like stock: loader copies, both kernels, all tasks, the application. Exit status 0 = pass; a start with moved time stamps fails (the tool lists them). It caught a build that would have crashed at every start |
| Update path | `emulator/update-path-test IMAGE` | With OK held and an update file on the card, the image finds the file as stock does |
| Menu screenshots | `emulator/emu-run IMAGE play.mjs OUTDIR STEP...` | The firmware's own menus, drawn by its own code, in English, as PNG files |
| Screenshot comparison | `emulator/boot/shotdiff.sh IMAGE_A IMAGE_B OUTDIR STEP...` | Which screens a patch changes |
| Menu crawl | `emulator/boot/crawl-all.sh CONFIG IMAGE...`, then `crawldiff.py` or `crawlcmp.py` | Every menu screen of two images, compared |
| Card | `E101_CARD=FOLDER emulator/emu-run IMAGE play.mjs ...` | A FAT card from a host folder mounts; the stock file routines work |

In this repository, `emulator/` has the scenario tests (whole call chains with real initial memory)
and `emulator/hookcheck.py` (the load-order check).

Trust it for: start-up, menus, lists, labels, the INFO screens, settings, card mount. Do not trust it
for: live view, the picture, capture, movies, timing, anything the mechanism or the sensor does. A
pass is evidence, not proof.

**Use it before every flash that changes a hook or a menu.** It also gives exact menu paths and
screen texts for the test instructions.

## Rules for people and agents who work on this

1. Do not call something impossible or unsafe without the evidence. Say what is verified, what is
   inferred and what is unknown.
2. When something is unknown, propose the smallest camera probe that settles it. Do not route around
   it.
3. New code is normal here. Use it when it is the direct way to the feature.
4. The owner flashes and decides. Give the build, the sha256, what the test checks and how to go
   back. Do not hold back a build because it adds code.
5. Keep the real safety steps: the camera log before and after each flash, the stock file at hand,
   the free-space check for a candidate, one change per flash.
6. Do not spend rounds on polish (fit accuracy, tooling reviews) while a feature question is open.
7. Tell users only what is measured. A feature's text matches its evidence: the stage, the range, the measured
   error. No "any LUT", "exact" or "matches the film" without a measurement behind it.
