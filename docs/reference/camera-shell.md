# Camera shell reference

The camera shell is a text command line in the E-PM2 firmware, probably left by Olympus for factory tests. You send one line, such as `app Get_CameraInfo 6`, and the shell answers with text, such as `value:0`. Several `epm2mod camera` commands and camera scripts use it.

Use this page to look up a setting's number, command arguments and output, or why the tools refuse a command. For most tasks, a [camera command](../dev/commands-camera.md) already exists. If you have not connected a camera yet, start with the [Camera automation overview](../dev/camera-automation.md).

Use this long reference for setting numbers and values in [Settings](#settings), or commands grouped by first word (such as `app`) in [Commands](#commands). `sdk api` lines are Olympus's own factory test commands, and the tools send only the ones listed in Commands.

## Settings

This table lists every setting id named in `settings` in `allow.json` or used by a script in `gen/card-runner/tests/`, `data/cam/`, or `tools/guide-*.src`. Menu paths come from the guides in `docs/guide/` or the firmware's menu table.

- **Values.** Values stored in columns 1 and 2. Some value descriptions refer to RAW Data Edit, which is the camera's own raw developer.
- **Type, default.** Data type and default value from the firmware's parameter store, the prm store (code).
- **Bank column (P).** The column where a bank save in P mode copies the stored value, taken from the bank lists at `0x7E83EF4C` (code), where info 109 selects the group. "None" means no bank list includes the id.

The `myset-coverage` spec (a spec is one firmware patch) adds six settings to the bank lists: 402, 451, 458, 593, 621, and 653. On builds with this spec, they use column 3, and on the camera, column 3 of 402, 458, 593, and 653 holds their value (2026-12-11).

| Id | Setting and menu path | Values | Type, default | Bank column (P) | Evidence |
|---|---|---|---|---|---|
| 2 | Exposure compensation | 1/256 EV: 0 is ±0, 170 is +0.7 | s16, 0 | 3 (4 when info 109 = 2) | camera, lab (runner-2) |
| 4 | Shutter speed (S and M modes) | Tv in 1/256 EV: 256 per stop, 512 = 1/4 s, 2048 = 1/250 s, 3072 = 1/4000 s | s16, 2304 | 3 | lab (release-4 check) |
| 6 | ISO | 0 = Auto; 1536 = ISO 200, increasing by 85 or 86 per 1/3 stop up to 3328 | s16, 0 | 3 (4 when info 109 = 2) | camera (camera-1), lab |
| 9 | White balance | 0 = Auto; 1 = 3000 K (Tungsten): a RAW Data Edit JPEG developed at 1 has EXIF WhiteBalance Manual, LightSource Tungsten and WB_RBLevels 330 808 | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab; camera for 1 (lut-check run 4, 2026-12-14) |
| 10 | Image quality, Still Picture (Shooting Menu 1) | 0 = SN, 1 = LN, 2 = LF, 4 = RAW, 5 = MN; with 22 = 1 each JPEG size adds RAW. A RAW Data Edit JPEG at 2 has CompressionFactor 4, at 1 it has 8 | u8, 1 | 3 | lab; lab (menu diff and develop, webcam-5, 2026-12-14) for 0, 2 and 5 |
| 16 | Flash mode in use: the exposure code reads it as `strobe` (tag 0x8171). It follows the shooting mode, and 540 (tag 0x8181) with it | 0 in P, 1 in S and M; only column 1 changes, and the return to S brings it back | u8, 0 | 3 (4 when info 109 = 2) | code; lab (2026-12-11); camera (2026-12-25) |
| 18 | Unknown | Resetting Myset1 sets its Myset bank value to the default | u8, 1 | 3 | camera (the Reset effect); meaning unknown |
| 19 | Rec View (Setup Menu) | tenths of a second: 0 = Off, 3 = 0.3 s, 5 = 0.5 s, 20 = 2 s, 255 = Auto | u8, unknown | unknown | lab (2026-12-13, a picker change changed only this value; 0 by cable showed Off) |
| 22 | RAW with the JPEG | 0 = Off (LN), 1 = On (LN+RAW) | u8, 0 | 3 | camera (guide-shots run 1), lab |
| 31 | Monitor brightness (Setup Menu, monitor adjustment) | -7 to +7, 0 = the default | s8, 0 | unknown | lab (2026-12-13, one step in the dialog changed only this value) |
| 24 | Shooting mode in use | Same as 43 | u8, 0 | none | lab (2026-12-11) |
| 25 | Focus mode in use | 1 with AF Mode MF; 2 with touch tracking | u8, 0 | 3 | lab (myset-panel tests, spot-metering notes) |
| 26 | Mode code | Same as 43 in P, A, S, M; 115 is the 3D lens mode | u8, 2 | none | lab, code |
| 27 | Playback display | Stock list is 0, 4, 7, 8, 10; 11 is the step before Light Box | u8, 0 | none | code (the list); camera (toggles 0 and 7 in release-3); meaning of each value unknown |
| 28 | Live view display (cycled by INFO) | 0 = Image Only, 1 = shooting information (the start value), 11 = Level Gauge, 14 = histogram | u8, 5 | 3 | lab (screens, 2026-12-25) |
| 35 | Unknown | Firmware list: 0, 1, 16 | u8, 0 | 3 (4 when info 109 = 1 or 2) | unknown |
| 40 | AF target area | 0 = a single target, 2 = all targets | u8, 0 | unknown | lab (the test cases) |
| 43 | Shooting mode | 3 = P, 4 = A, 5 = S, 6 = M | u8, 0 | 3 | camera (3), lab (4, 5, 6: MENU from live view in P, then one, two, or three DOWN and OK) |
| 45 | Movie quality, size (with 405 and 694) | 6 = 1920 × 1080, 3 = 1280 × 720, 4 = 640 × 480 | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera value 6 |
| 46 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 47 | Fn Function: MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function | Function code: 2263 = Myset1, 621 = Preset MF | u16, 94 | none | camera, lab (release-2) |
| 48 | ◉ Function (the movie button): MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → ◉ Function | Function code: 44 = REC, 2263 = Myset1, 2267 = Magnify. The movie key over USB runs this function, so it starts a movie only with 44 | u16, 512 | none | code (menu table), camera (2026-12-25) |
| 57 | Unknown; changes with mode changes in the emulator's replay | unknown | u16, 35 | 3 | unknown |
| 69 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 78 | Unknown; changes with mode changes in the emulator's replay | unknown | u8, 0 | 3 | unknown |
| 80 | Unknown; read by the focus packet builder | Firmware list: 0, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 82 | USB Mode | 0 = Storage (mounts as a disk immediately), 255 = Auto (camera prompts) | u8, 255 | none | camera (arm scripts) |
| 85 | AF target position | 0 to 34, five to a column from the top left; 17 = the middle | u16, 0 | 3 (4 when info 109 = 2) | lab |
| 105 | Gradation's key: MENU → Shooting Menu 1 → Picture Mode → Natural → ▶ → Gradation | 0 = Normal, 1 = High Key, -1 = Low Key; the menu writes 314 with it | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 108 | Unknown; follows the shooting mode | Same as 43 | u8, 0 | none | lab (2026-12-11) |
| 111 | Picture Mode | 2 = Natural, 100 = ART1, 101 = ART2, 105 = ART6 | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera (release-2), lab |
| 143 | Noise Filter: MENU → SETUP → Custom Menu → E. Exp/Metering/ISO → Noise Filter | -2 = Off, -1 = Low, 0 = Standard, 1 = High (the EXIF NoiseFilter value) | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 159 | Gradation Auto: MENU → Shooting Menu 1 → Picture Mode → Natural → ▶ → Gradation | 1 = Auto, 0 = Normal, High Key or Low Key (key in 105); the menu writes 681 with it. A RAW Data Edit JPEG at 1 has EXIF Gradation "Normal; Auto-Override", at 0 "Normal; User-Selected". 0 while an ART Myset is loaded or after Load Looks and ART BKT On | u8, 0 | 3 | lab (menu diff and develop, webcam-5, 2026-12-14); camera (probe-159b; Auto-Override in lut-check run 9) |
| 161 | Backlit LCD: MENU → Custom Menu → D → Backlit LCD | seconds: 8, 30, 60; 255 = Hold | u8, unknown | unknown | camera (2026-12-18: read 255, and 8 after `sdk api A09 8`) |
| 257 | Light Box: MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box | 0 = Off, 1 = On | u8, 0 | 3 | camera, lab |
| 262 | Unknown; changed with 295 by keys in live view | 10 before, 45 after RAW Data Edit's keys landed in live view; columns 1 and 2 only | unknown | unknown | camera (e2e run 2, release-3); meaning unknown |
| 273 | Level Gauge: MENU → SETUP → Custom Menu → D → ▶/Info Settings → LV-Info → Level Gauge | 0 = Off, 1 = On | u8, 0 | 3 | camera, lab |
| 291 | AF Mode, Still Picture (Custom Menu A) | 0 = S-AF, 1 = MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 293 | Marks whether RAW Data Edit's edits are in use (builds with raw-edit-colors). In raw-edit-probe-1 and raw-edit-probe-2, the built-in edit | 60 = the next use of Custom1 or Custom2 clears their edits and writes 0; Reset Full writes 60. In the probes, 0 = none, 1 to 20 = an edit of the [first build](../../experiments/2026-12-30-raw-edit-hsl/PROBE.md), 1 to 13 of the [second](../../experiments/2026-12-30-raw-edit-hsl/PROBE-2.md) | u8, 60 | none | lab |
| 295 | Live Control's cursor (inferred: a Live Control ISO change writes it) | 10 before, 45 after RAW Data Edit's keys landed in live view; columns 1 and 2 only | unknown | unknown | lab (sdk-api), camera (e2e run 2, release-3) |
| 314 | Gradation's key, second store | Same as 105 | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 318 | Unknown | Firmware list: 0, 2, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 337 | Place of live view's Magnify frame | Across in the high half, down in the low half, each signed; 0 = the center, 3932220 = 60, 60. Read 0 after Reset/Myset, and 4, then 42 after touches on the mode screen | u32, 0 | none | code (read at 0x7EA1EE49, written at 0x7EA20033, as in stock); camera (myset-panel-12, 13) for the values |
| 363 | Picture Mode's ART companion | Menu writes 1 with ART1 and 0 with ART2; meaning unknown | u8, 0 | none | lab |
| 384 | Highlight (tone curve) | 0; 2 is +2 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 385 | Shadow (tone curve) | 0; 1 is +1 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 402 | Spot Hilight: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Hilight (from `myset-coverage` onward) | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | lab (myset-coverage), camera value |
| 405 | Movie quality, format (with 45 and 694) | 3 = MOV, 1 = Motion JPEG | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera value 3 |
| 406 | ART BKT: MENU → SETUP → Shooting Menu 2 → Bracketing → ART BKT | 0 = Off, 1 = On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 414 to 424 | ART BKT entries Pop Art (ART1) to Key Line (ART11) | 0 = Off, 1 = On | u8; 1 for 424, else 0 | 3 | camera, lab |
| 433 | Menu help box | 1 = On (stock default), 0 = Off (press INFO on a menu while the help box is open) | u8, 1 | none | camera (release run 1), lab |
| 442 | Mysets for iAUTO: MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO | 0 = Off, 1 = On | u8, 1 | none | camera, lab |
| 446 | RAW Data Edit, Custom1's Saturation plus 1 (builds with raw-edit-saturation; unused in others) | 0, 1, 2, 3; 255 is -2, 1 is 0 | u8, 1 | none | lab |
| 447 | Debug Log (Custom Menu J) | 0 = Off, 1 = On | u8, 0 | none | camera, lab |
| 448 | Run Custom Script: MENU → SETUP → Custom Menu → J. Utility → Run Custom Script | 0 arms a run at the next live view; 1 = Off; 2 is the stored arm written over USB (runs once at the next live view, then the camera writes 1) | u8, 0 | none | camera (arm scripts), lab |
| 449 | Load Looks: MENU → SETUP → Custom Menu → J. Utility → Load Looks | 0 loads EPM2LOOK.BIN at the next GUI state; 1 after the load | u8, 0 | none | camera, lab |
| 451 | Preset MF distance: MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance | 0 = 2m, 1 = 2.5m, 6 = 1m | u8, 1 | 3 (myset-coverage) | lab |
| 458 | Peaking: MENU → SETUP → Custom Menu → A. AF/MF → Peaking | 1 = Off, 2 = Red, 3 = White | u8, 1 | 3 (myset-coverage) | camera, lab |
| 469 | ART BKT entry Watercolor (ART12) | 0 = Off, 1 = On | u8, 0 | 3 | lab |
| 482 | Time Lapse Settings: MENU → SETUP → Shooting Menu 2 → Time Lapse Settings | 0 = Off, 1 = On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 483 | Time Lapse Settings, Frame | Number of frames, 1 to 240 | u8, 0 | unknown | lab |
| 484 | Time Lapse Settings, Start Waiting Time | Seconds | u32, 0 | unknown | lab |
| 485 | Time Lapse Settings, Interval Time | Seconds | u32, 0 | unknown | lab |
| 486 | Time Lapse Settings, Time Lapse Movie | 0 = Off, 1 = On | u8, 0 | unknown | lab |
| 488 | A Time Lapse value (prm 0xDE74) | Toggling Time Lapse On then Off changes it from 1 to 0 in the lab; meaning unknown | u32, 0 | none | unknown |
| 509 | RAW Data Edit, Custom1's Picture Mode | Same as 111: 2 = Natural, 100 = ART1, 102 = ART3, 105 = ART6 | u8, 0 | none | lab (release-test playback harness) |
| 510 | RAW Data Edit, Custom2's Picture Mode | Same as 111: 2 = Natural, 100 = ART1, 105 = ART6 | u8, 0 | none | code |
| 511 | RAW Data Edit, Custom1's ART companion | Same as 363 | u8, 0 | none | lab |
| 512 | RAW Data Edit, Custom2's ART companion | Same as 363 | u8, 0 | none | code |
| 515 to 516 | RAW Data Edit, Aspect of Custom1 and Custom2 | 1 = 4:3, 2 = 3:2, 3 = 16:9, 4 = 1:1, 9 = 3:4; with raw-edit-colors-5 and later 7 = 21:9 and 8 = 65:24 | u8, 0 | unknown | lab |
| 527 | RAW Data Edit's cursor | 0 = first row, 1 = second row; remembered by the camera | u16, 0 | none | camera |
| 549 | Drive companion | 1 with Sequential H, 0 with Single | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 550 | RAW Data Edit, Custom2's Saturation plus 1 (builds with raw-edit-saturation; unused in others) | 0, 1, 2, 3; 255 is -2, 1 is 0 | u8, 1 | none | lab |
| 555 | Drive | 0 = Single, 2 = Sequential H. Write 549 and 625 along with it, as the live control does | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 566 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 593 | Spot: MENU → SETUP → Custom Menu → E → Spot Metering → Spot | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | camera, lab |
| 607 | The kind of spot metering in use | 0 = Spot, 1 = Spot Hilight, 2 = Spot Shadow | u8, 0 | unknown | lab (the test cases) |
| 616 | Unknown | Resetting Myset1 sets its Myset bank value to the default | u8, 0 | 3 (4 when info 109 = 2) | camera (the Reset effect); meaning unknown |
| 621 | Spot Shadow: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Shadow | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | lab (spot-menu) |
| 625 | Drive companion | Same as 549 | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 632 | RAW Data Edit, Custom1's Sharpness (builds with raw-edit-sharpness; unused in others) | -2 to 2 | s8, 0 | none | lab |
| 633 | RAW Data Edit, Custom2's Sharpness (builds with raw-edit-sharpness; unused in others) | -2 to 2 | s8, 0 | none | lab |
| 653 | Lowest S/S Setting: MENU → SETUP → Custom Menu → E → Lowest S/S Setting | List index in steps of 1/3 EV: 0 = Auto, 1 = 60", 39 = 1/100, 55 = 1/4000 | u8, 0 | 3 (myset-coverage) | camera, lab |
| 665 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 672 | AF Mode S-AF+MF | 1 with AF Mode S-AF means S-AF+MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 677 | AF Mode C-AF+TR | 1 with AF Mode C-AF means C-AF+TR | u8, 0 | 3 (4 when info 109 = 2) | lab |
| 681 | Gradation Auto, second store (third element of tag 0x6BF1) | Same as 159; the menu writes it with 159 | u8, 0 | 3 (4 in the ART and scene lists) | camera (probe-159b) |
| 694 | Movie quality, Fine or Normal (with 45 and 405) | 1 = Fine, 2 = Normal | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera values |
| 1034 | Unknown; changed by playback's INFO key | 0 to 3 across the INFO presses in guide-shots run 1; only column 1 changes | u16, 0 | none | unknown |
| 15003 to 15029 | RAW Data Edit, Custom1's edits (builds with raw-edit-colors; unused in others): Hue, Saturation and Luminance of red, orange, yellow, green, aqua, blue, purple and magenta, then Grain, Mist, and All Edits (0 = On, 1 = Off). Read them with `peek`: the shell takes no read of these ids | -7 to 7; Grain 0 to 7; Mist 0 Off, 1 Low, 2 High | s8, 0 | none | lab |
| 15122 to 15123 | RAW Data Edit, Date Stamp of Custom1 and Custom2 (raw-edit-colors-5 and later; unused in others). Read them with `peek`, as the row above | 0 = Off, 1 = On | s8, 0 | none | lab |

To identify an unknown id, change one menu row in the lab and compare `app tool getmodeinfo` before and after. Use `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` with `app key` lines, as the 2026-12-11 probe did for the mode change. Good first candidates are:

- 18 and 616: Reset or Myset.
- 46, 69, 80, and 318: the rows saved by a Myset.
- 57 and 78: switching to iAUTO or ART.

### Columns of the settings table

The `app tool getmodeinfo` command prints the camera's settings table, one row per info id in the form `@D<id>,<1>,<2>,<3>,<4>,<5>`. Each row has five columns representing where the value lives, from active RAM to saved flash banks (where a bank is a saved copy of settings in flash memory, and a Myset is one of four user-saved setting sets).

| Column | Name | What writes it | Evidence |
|---|---|---|---|
| 1 | Current value | Written by `app Set_CameraInfo`, a card script's `set` and `set ... current`, and camera menus or keys. This is the value the camera currently uses | camera, lab |
| 2 | Stored value | Written by `app Set_CameraUserInfo`, a card script's `set` (not `set ... current`), and camera menus. A mode change restores this value into column 1 | camera, lab |
| 3 | Bank 0 copy (flash) | Written by a bank save (a mode change, power-off, or Myset save), which copies the stored value of each id assigned to bank 0 in the current mode's bank list. Over the cable, only `epm2mod camera restore` writes it | lab (mode change: 22 and 43, 2026-12-11), code (0x7E706B75) |
| 4 | Bank 1 copy (flash) | Written by the same bank save for ids assigned to bank 1 (scene, ART, movie, and some groups of P) | lab (Myset save), code |
| 5 | Unknown | Always 0 so far | camera, lab |

Ids that are not in any bank list (the firmware's list of which settings a mode saves in which bank) keep columns 3 and 4 at the value written by a reset. On the camera, id 82 reads `0,0,255,255` and id 447 reads `1,1,0,0` after a power cycle (2026-12-11).

Which bank an id belongs to depends on the shooting mode. In P mode, it also depends on info 109, which selects one of P's three bank lists (code), though which menu sets info 109 is unknown. The table above lists the bank column for each id in P.

This behavior creates two consequences for testing:

- After a mode change (switching the shooting mode), column 3 of id 43 holds the mode the camera left. In the lab, id 43 read `3,3,5,3,0` after switching S to P, and restoring columns 1 and 2 does not undo this. `epm2mod camera restore` writes all four columns.
- Power-off writes column 3 or 4 again from the stored value for every id in the current mode's bank list. Read the table after a power cycle to see what the camera keeps.

## How to read the entries

Olympus published no documentation for the shell. The project learned it from the firmware, the emulator, and a real camera. Each entry shows how it was checked:

- `V`: verified.
- `I`: inferred from names or nearby evidence.
- `U`: unknown.
- **camera**: seen on a real E-PM2.
- **lab**: seen in the emulator (`om-emu`, Olympus's firmware 1.6 in shooting mode P with a test card and no lens).
- **code**: read from the firmware's bytes, and not run.

In tables, "emulator" means the same as "lab".

### Types

Command arguments, responses, and setting values use these six data formats across the tables below.

| Type | Form | Example |
|---|---|---|
| decimal | Base-10 integer, with a leading minus sign when negative | `-85` |
| hex word | 8 hex digits, without a `0x` prefix | `0000339E` |
| info id | Decimal; one of the 736 ids from 0 to 1034 listed by `app tool getmodeinfo` | `6` |
| setting value | Decimal. Settings are stored as `u8`, `s8`, `u16`, `s16`, or `u32` in the prm store ([the feature map's settings section](../../experiments/2026-11-08-feature-map/sections/)) | `1536` |
| text | Printable characters, as printed by the camera | `sd: /` |
| prm tag | Hex digits, with or without a `0x` prefix (`3505` is tag 0x3505) | `0x0db1` |

### Classes

A command's class shows what the command changes on the camera.

| Class | Changes |
|---|---|
| READ | Nothing |
| SHELL | A debug state or the shell's folder, in RAM only |
| SETTING | A setting |
| KEY | What the hand key changes. In USB mode Storage the camera ignores keys: use a [camera script](../dev/camera-scripts.md) |
| CARD | One file on the card |
| FLASH | The settings bank in flash, as the power-off save writes it |
| POWER | Restarts the camera, and settings changed since the last save may be lost |

## Commands

These are the commands that the tools can send, grouped by family (the first word of a command). Each entry lists its arguments, output, changes, and an example answer, generated from [data/cam/allow.json](../../data/cam/allow.json) and [data/cam/family.tsv](../../data/cam/family.tsv). A change marked "RAM only" disappears when you switch the camera off. In the "What it does" column, "unknown" means that the project does not know what the command is for.

<!-- BEGIN GENERATED: cam-reference -->
### app

Controls the camera application, the part the user sees: read and write settings by info id, press menu keys, or inspect the key and event queue. Most scripts use these commands.

| Command | Class | What it does |
|---|---|---|
| `app evstat <keyword>` | KEY | Posts any event word to the application's event entry; the GUI's key path uses the same entry |
| `app show dbglvl` | READ | Shows the application's serial debug level (`app dbglvl` sets it) |
| `app show exec` | READ | Shows the application's function-execution slots and their semaphores |
| `app show imdfunc` | READ | unknown |
| `app show hist` | READ | Shows the application's debug history |
| `app show evque` | READ | Shows the application's event queue: 300 slots and the last event words |
| `app Get_CameraInfo <info>` | READ | Reads a setting's current value through the getter the GUI uses (0x7E67F822) |
| `app Get_CameraUserInfo <info>` | READ | Reads a setting's stored (user) value, the one a mode change brings back |
| `app Set_CameraInfo <setting>` | SETTING | Writes a setting's current value through the setter the GUI calls (0x7E67F882) |
| `app Set_CameraUserInfo <setting>` | SETTING | Writes a setting's stored (user) value; the GUI writes both values on a change |
| `app key o` | KEY | Presses and releases the OK key, to test the menus without hands |
| `app key u` | KEY | Presses and releases the up key, to test the menus without hands |
| `app key d` | KEY | Presses and releases the down key, to test the menus without hands |
| `app key l` | KEY | Presses and releases the left key, to test the menus without hands |
| `app key r` | KEY | Presses and releases the right key, to test the menus without hands |
| `app key m` | KEY | Presses and releases the MENU key, to test the menus without hands |
| `app key i` | KEY | Presses and releases the INFO key, to test the menus without hands |
| `app key zd` | KEY | Presses and releases the Fn key, to test the menus without hands |
| `app tool getmodeinfo` | READ | Dumps every info id as one `@D` row: the id, then five values. 1: the current value (Set_CameraInfo writes it). 2: the stored value (Set_CameraUserInfo). 3 and 4: the copies in flash of the two banks, one column per id's bank: a mode change, power-off and a Myset save copy the stored value there (code: 0x7E706B75), and over the cable only `epm2mod camera restore` writes them. 5: always 0 so far |
| `app tool getmodeconf` | READ | Prints the mode configuration in the same `@D` form |

#### `app evstat <keyword>`

- **Arguments:** `keyword` (hex, no 0x): 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys`
- **Prints:** nothing (an empty answer)
- **When to use it:** Press or release one key by its event word, for keys `app key` has no letter for (the movie key, the shutter halves)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V code; V lab 2026-12-07: the press and release word of every key of `keys` reached 0x7E880F0C and gave the prompt back (results/uses/app_evstat_press_release.json)

`app evstat <keyword>`, lab 2026-12-07:

```text
> app evstat 2001205
(an empty answer)
```

#### `app show dbglvl`

- **Prints:** `debuglevel=` and the level in hex
- **Answer fields:** `debuglevel=` (8 hex digits): the application's serial debug level; 0 on the camera and in the lab
- **When to use it:** Check the debug level before reading a trace
- **Changes:** none
- **Evidence:** V lab

`app show dbglvl`, lab 2026-12-07:

```text
> app show dbglvl
debuglevel=00000000
```

#### `app show exec`

- **Prints:** 127 slots (`flag`, `funcno`, `packet_addr`), then the semaphore states
- **Answer fields:**
  - `[n]` (decimal, 0 to 126): the slot number
  - `flag` (0 or 1): 1 while the slot runs a request (inferred)
  - `funcno` (decimal, then hex in brackets): the function number of the slot's last request; meaning of each number unknown
  - `packet_addr` (8 hex digits): RAM address of the request's packet, 00000000 when none
  - `semaphore lines` (text): the state of each semaphore; meaning unknown
- **When to use it:** See whether the application is busy with a request after an action
- **Changes:** none
- **Evidence:** V lab

`app show exec`, camera 2026-12-07:

```text
> app show exec
[0]flag=0, funcno=25[0x00000071], packet_addr=00000000
[1]flag=0, funcno=35[0x0000009e], packet_addr=00000000
[2]flag=0, funcno=15[0x00000022], packet_addr=00000000
[3]flag=0, funcno=35[0x0000009e], packet_addr=00000000
...
```

#### `app show imdfunc`

- **Prints:** the last request index, 127 slots (`flag`, `req_qname`, `com`, `packet_addr`), then the semaphore states
- **Answer fields:**
  - `imdfunc last point->` (8 hex digits): index of the last request (inferred)
  - `[n]` (decimal, 0 to 126): the slot number
  - `flag` (0 or 1): 1 while the slot is busy (inferred)
  - `req_qname` (hex word): the request queue's name; meaning unknown
  - `com` (decimal): command code; meaning unknown
  - `packet_addr` (8 hex digits): RAM address of the request's packet
- **Changes:** none
- **Evidence:** V lab

`app show imdfunc`, lab 2026-12-07:

```text
> app show imdfunc
imdfunc last point-> 00000011
[0]flag=0, req_qname=0x00000000, com=0, packet_addr=00000000
[1]flag=0, req_qname=0x0000000a, com=3, packet_addr=604629C4
[2]flag=0, req_qname=0x0000009e, com=3, packet_addr=00000000
...
```

#### `app show hist`

- **Prints:** a header line; it was empty on the camera and in the lab
- **Answer fields:** `-- app debug history --` (text): header; no entries were seen on the camera or in the lab
- **Changes:** none
- **Evidence:** V lab

`app show hist`, camera 2026-12-07:

```text
> app show hist
-- app debug history --
```

#### `app show evque`

- **Prints:** the queue's addresses, size and count, then each slot's event word (about 5 KiB)
- **Answer fields:**
  - `state event list` (hex address): address of the queue
  - `start, end` (hex address and decimal index): the read and write positions
  - `data` (hex address): the slot array
  - `max` (hex): slot count, 0x12c = 300
  - `count` (hex): events waiting
  - `n 0x...` (decimal index, 8-hex-digit event word): one slot each: an event word the application received (0x0200xxxx key press, 0x0201xxxx key release)
- **When to use it:** See which events the application received last, after a key or a setting change
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 5,276 B of console text, card writes 0

`app show evque`, camera 2026-12-07:

```text
> app show evque
-- api_eventque --
state event list 0x605a01f8
 start: 0x605a0ac0 281
 end  : 0x605a0ac0 281
 data : 0x605a01f8
 max  : 0x0000012c
 count: 0x00000000
   0 0x040d00b6
   1 0x040d00b5
...
```

#### `app Get_CameraInfo <info>`

- **Arguments:** `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists
- **Prints:** `value:` and the value in decimal
- **Answer fields:** `value:` (decimal integer, signed): the setting's value; its meaning is in the Settings table of docs/reference/camera-shell.md
- **When to use it:** Read one setting by its info id before and after an action
- **Changes:** none
- **Evidence:** V lab; V camera 2026-12-07 (camera-1: info 6)

`app Get_CameraInfo <info>`, camera 2026-12-07:

```text
> app Get_CameraInfo 6
value:0
```

#### `app Get_CameraUserInfo <info>`

- **Arguments:** `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists
- **Prints:** `value:` and the value in decimal
- **Answer fields:** `value:` (decimal integer, signed): the stored value (column 2 of `app tool getmodeinfo`)
- **When to use it:** Check that a setting will survive a mode change
- **Changes:** none
- **Evidence:** V lab

`app Get_CameraUserInfo <info>`, lab 2026-12-07:

```text
> app Get_CameraUserInfo 6
value:0
```

#### `app Set_CameraInfo <setting>`

- **Arguments:**
  - `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode)
  - `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros
- **Prints:** `value:` and the new value
- **Answer fields:** `value:` (decimal integer): the value written, read back from the current value
- **When to use it:** Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change
- **Changes:** the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: no (alone); with Set_CameraUserInfo as a menu change (I)
- **Evidence:** V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores (results/uses/app_Set_CameraInfo_all_values.json); V camera 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run

`app Set_CameraInfo <setting>`, camera 2026-12-07:

```text
> app Set_CameraInfo 6 1536
value:1536
```

#### `app Set_CameraUserInfo <setting>`

- **Arguments:**
  - `info` (decimal): an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode)
  - `value` (decimal): a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros
- **Prints:** `value:` and the new value
- **Answer fields:** `value:` (decimal integer): the value written, read back from the stored value
- **When to use it:** Together with `app Set_CameraInfo`, to make a change act like a menu change
- **Changes:** the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN); after power-off: power-off save (I)
- **Evidence:** V lab 2026-12-07: every value of `settings` for 6 and 447, set and read back (results/uses/app_Set_CameraInfo_all_values.json); V lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores (experiments/2026-12-07-sdk-api/results/uses/settings-2026-12-08/), and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values (experiments/2026-12-08-combined-1/NOTES.md on exp/combined-1); V lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys (experiments/2026-12-08-runner-2/NOTES.md sections 2 and 4); V lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen (experiments/2026-12-08-armed-start/NOTES.md sections 3 and 5). On a camera: not run

`app Set_CameraUserInfo <setting>`, lab 2026-12-07:

```text
> app Set_CameraUserInfo 447 1
value:1
```

#### `app key o`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key and the same screen

`app key o`, lab 2026-12-07:

```text
> app key o
(an empty answer)
```

#### `app key u`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key

`app key u`, lab 2026-12-07:

```text
> app key u
(an empty answer)
```

#### `app key d`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key

`app key d`, lab 2026-12-07:

```text
> app key d
(an empty answer)
```

#### `app key l`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key

`app key l`, lab 2026-12-07:

```text
> app key l
(an empty answer)
```

#### `app key r`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key

`app key r`, lab 2026-12-07:

```text
> app key r
(an empty answer)
```

#### `app key m`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key and the same screen

`app key m`, camera 2026-12-07:

```text
> app key m
(an empty answer)
```

#### `app key i`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key and the same screen

`app key i`, lab 2026-12-07:

```text
> app key i
(an empty answer)
```

#### `app key zd`

- **Prints:** nothing (an empty answer)
- **When to use it:** Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab: same call at 0x7E880F0C as the hand key

`app key zd`, lab 2026-12-07:

```text
> app key zd
(an empty answer)
```

#### `app tool getmodeinfo`

- **Prints:** `@S`, 736 `@D` rows, `@E` (about 13 KiB)
- **Answer fields:**
  - `@S` (text): start of the table
  - `@D<id>` (decimal): the info id, 0 to 1034 (736 rows)
  - `column 1` (decimal integer, signed): current value: what the camera uses now; `app Set_CameraInfo` and the menus write it
  - `column 2` (decimal integer, signed): stored value: what a mode change brings back; `app Set_CameraUserInfo` and the menus write it
  - `column 3` (decimal integer, signed): bank 0 copy in flash: a bank save (mode change, power-off, Myset save) copies the stored value here for ids that the current mode's bank list puts in bank 0
  - `column 4` (decimal integer, signed): bank 1 copy in flash: the same for ids in bank 1 (scene, ART and some P/A/S/M groups)
  - `column 5` (decimal): always 0 so far; meaning unknown
  - `@E` (text): end of the table; a snapshot without it is cut
- **When to use it:** The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action changed
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, card writes 0; bank copies: lab 2026-12-11: 22 went 1,1,0 to 1,1,1 at power-off; a change from P to A wrote 22's stored value into its column 3, and a change from S to P wrote 5, the mode left, into 43's column 3; a Myset save moved 22, 109 and 280 in column 3 and 46, 69, 80, 111 and 318 in column 4; camera: guide-shots run 2 left 22 and 43's column 3 changed after a restore

`app tool getmodeinfo`, camera 2026-12-07:

```text
> app tool getmodeinfo
@S
@D0,0,0,0,0,0
@D1,2,2,2,2,0
@D2,-85,-85,-85,0,0
...
```

#### `app tool getmodeconf`

- **Prints:** `@S`, a few `@D` rows, `@E`
- **Answer fields:**
  - `@S, @E` (text): start and end
  - `@D<id>,<a>,<b>` (decimal): an info id and two numbers; meaning unknown (camera: 40,0,2 and 692,25,4)
- **Changes:** none
- **Evidence:** V lab

`app tool getmodeconf`, camera 2026-12-07:

```text
> app tool getmodeconf
@S
@D40,0,2
@D692,25,4
@E
```

### prm

Reads the parameter store, where the firmware keeps every stored setting and factory value under a hexadecimal tag. Use it for values without an info id or to check defaults.

| Command | Class | What it does |
|---|---|---|
| `prm getval <num>` | READ | Reads a prm tag, the firmware's store of parameters |
| `prm getval 9954` | READ | Reads the shooting mode the camera starts in |
| `prm getstr <num>` | READ | Reads a prm tag as a string |
| `prm getval_def <num>` | READ | Reads a prm tag's default value |
| `prm getstr_def <num>` | READ | Reads a prm tag's default string |
| `prm getdevice <num>` | READ | Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) |
| `prm chkload` | READ | Prints the load state of each prm store |
| `prm psave 8` | FLASH | Keeps a setting written over the cable through a restart that skips the power-off save (`file reboot`) |

#### `prm getval <num>`

- **Arguments:** `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab
- **Prints:** the tag's count and address, then each element in hex
- **Answer fields:**
  - `Cnt:` (decimal): number of elements of the tag
  - `Addr:` (8 hex digits): RAM address of the tag's value
  - `-- [n] =` (8 hex digits): element n of the value
- **When to use it:** Read a parameter the project knows by tag, for example 0x0db1 (the ship flag)
- **Changes:** none
- **Evidence:** V lab

`prm getval <num>`, lab 2026-12-07:

```text
> prm getval 0x0db1
Cnt:1(dec), Addr:603B4740(hex)
-- [0] = 00000000(hex)
```

#### `prm getval 9954`

- **Prints:** the tag's count and address, then its one element in hex
- **Answer fields:** `-- [0] =` (8 hex digits): the dial state: 1 P, 2 A, 3 S, 4 M, 0A movie, 2A SCN, 31 iAUTO, 33 ART, 35 to 38 Myset1 to Myset4
- **When to use it:** The settings snapshot: a restore needs it beside the settings table
- **Changes:** none
- **Evidence:** V lab 2026-12-25 (webcam-17 Disable IBIS): 3 in S, as `mcon if camera_get2`; the tag is in the MODE store (`prm getdevice 9954` 7)

`prm getval 9954`, lab 2026-12-25:

```text
> prm getval 9954
Cnt:1(dec), Addr:604131B0(hex)
-- [0] = 00000003(hex)
```

#### `prm getstr <num>`

- **Arguments:** `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab
- **Prints:** `str = [` the string `]`
- **Answer fields:** `str = [...]` (text): the tag read as a string; empty for the tags that ran
- **Changes:** none
- **Evidence:** V lab

`prm getstr <num>`, lab 2026-12-07:

```text
> prm getstr 3505
str = []
```

#### `prm getval_def <num>`

- **Arguments:** `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab
- **Prints:** `DV =` and the default in hex
- **Answer fields:** `DV =` (8 hex digits): the tag's default value
- **When to use it:** Compare a tag with its default
- **Changes:** none
- **Evidence:** V lab

`prm getval_def <num>`, lab 2026-12-07:

```text
> prm getval_def 3505
DV = 00000000
```

#### `prm getstr_def <num>`

- **Arguments:** `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab
- **Prints:** `DS = [` the string `]`
- **Answer fields:** `DS = [...]` (text): the tag's default as a string
- **Changes:** none
- **Evidence:** V lab

`prm getstr_def <num>`, lab 2026-12-07:

```text
> prm getstr_def 3505
DS = []
```

#### `prm getdevice <num>`

- **Arguments:** `tag` (hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval)): 3505 or 0x0db1, the two tags that ran in the lab
- **Prints:** `device =` and the store's number
- **Answer fields:** `device =` (decimal): the store that holds the tag (ROM, CPRAM, BKRAM, FLASH, EEROM, MODE; which number is which is unknown)
- **When to use it:** Find out whether a tag is kept over power-off before relying on it
- **Changes:** none
- **Evidence:** V lab

`prm getdevice <num>`, lab 2026-12-07:

```text
> prm getdevice 3505
device = 5
```

#### `prm chkload`

- **Prints:** one short line per store
- **Answer fields:** `one line per store` (text): a code per store (FlD, ElR, BlD, MlR on the camera); meaning unknown
- **Changes:** none
- **Evidence:** V lab

`prm chkload`, lab 2026-12-07:

```text
> prm chkload
FlD
ElR
BlD
MlR
```

#### `prm psave 8`

- **Prints:** `[prm]: status=0000`
- **Answer fields:** `status` (hex): 0000 when the bank was saved
- **When to use it:** Developer only: before `file reboot` in experiments/2026-12-14-usb-reboot/reboot.cam
- **Changes:** the settings bank in flash, as the power-off save writes it
- **Evidence:** V lab 2026-12-14 (webcam-5 Disable IBIS, experiments/2026-12-14-usb-reboot/savelab.mjs): after 82 = 4 in both stores, a second boot from flash alone (no power-off save) read 255 without it and 4 with it; it answered `[prm]: status=0000` and wrote 0x400C0000 n=0x10000; V camera 2026-12-14: the usb-reboot probe runs and the usb-switch 10-of-10 test (experiments/2026-12-14-usb-reboot/results/camera-run-2.md and camera-run-3.md, on feat/usb-switch and exp/usb-reboot-probe)

`prm psave 8`, lab 2026-12-14:

```text
> prm psave 8
MS. [prm]: status=0000
```

### take

Reports the state of the picture-taking sequence. Use it to find out where a shot stopped.

| Command | Class | What it does |
|---|---|---|
| `take dbginfo` | READ | Prints the take (capture) sequence's state for the factory |

#### `take dbginfo`

- **Prints:** blocks `--takeseq--`, `--takerdy--`, `--takepic--`, the record view and live bulb, each a list of hex fields (about 1 KiB)
- **Answer fields:** `--takeseq--, --takerdy--, --takepic--, record view, live bulb` (text blocks of `name 8-hex-digit value` lines): the capture sequence's internal state; the meaning of most fields is unknown
- **When to use it:** Read the capture sequence's state and history after an action
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 1,066 B of console text, card writes 0

`take dbginfo`, camera 2026-12-07:

```text
> take dbginfo
--takeseq--
state		 00000000
ev_mask		 00000007
history		<14 >14 <19 >19 <26 >26 <01 [01 ]01 >01 <14 >14 <19 >19 <26 >26
		<01 [01 ]01 >01 <00 >00 [00 ]00
...
```

### cam

Inspects the camera module's state and memory pools. Use it to check that the module is idle and how much memory remains.

| Command | Class | What it does |
|---|---|---|
| `cam dbginfo` | READ | Prints the camera (imaging) module's state: status, power count, still phases, frame sync, events and semaphores |
| `cam mem` | READ | Prints the camera task's memory pools |

#### `cam dbginfo`

- **Prints:** one block per source file of the module (`-[cam.c]-`, `-[cam_ev.c]-` ...), about 7 KiB
- **Answer fields:** `-[file.c]- blocks` (text blocks of `name [hex]` lines): the camera module's internal state per source file, for example `Status [00](IDLE)`; most fields unknown
- **When to use it:** Read the imaging chain's state after an action
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 7,161 B of console text, card writes 0

`cam dbginfo`, camera 2026-12-07:

```text
> cam dbginfo
-[cam.c]-------------------
Status [00](IDLE)
CAM Power Count [00]
Packet Count [00]
...
```

#### `cam mem`

- **Prints:** the small and the large pool: blocks used, block size, area or bytes used
- **Answer fields:**
  - `Used Block, Used Block Max Num` (decimal): blocks in use now and at most, per pool (Small, Large)
  - `Used Block Size, Used Block Max Size` (decimal, bytes): block size in use now and at most
  - `Area Size / Used Size` (decimal, bytes): pool size (Small) or bytes in use (Large)
- **When to use it:** Read memory-pool use before and after a test
- **Changes:** none
- **Evidence:** V lab 2026-12-07 s10: 361 B, card writes 0

`cam mem`, camera 2026-12-07:

```text
> cam mem
 === Small Memory ===
   Used Block          = 136
   Used Block Size     = 128
   Used Block Max Num  = 136
   Used Block Max Size = 128
   Area Size           = 29440
 === Large Memory ===
   Used Block          = 4
   Used Block Size     = 512
   Used Block Max Num  = 4
   Used Block Max Size = 512
   Used Size           = 6144
```

### rec

Shows the threads that record pictures and movies, so you can see whether a recording is still running.

| Command | Class | What it does |
|---|---|---|
| `rec dbginfo` | READ | Prints the record threads and the record task's sub-states |

#### `rec dbginfo`

- **Prints:** 30 thread rows (id, address, state), then the main, prepro, image, view, ext, file and sound states
- **Answer fields:**
  - `TH rows` (decimal row number, then hex fields id, addr, spf1, cid, pv, fr, resobj, ps): the record module's 30 threads; field meanings unknown
  - `state blocks` (text): main, prepro, image, view, ext, file and sound states; unknown
- **When to use it:** Read whether a picture is still being recorded
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 1,937 B of console text, card writes 0

`rec dbginfo`, camera 2026-12-07:

```text
> rec dbginfo
TH       id     addr     spf1      cid pv fr   resobj ps
01 00000000 00000000 00000000 00000000  0  0 00000000  0
02 00000000 00000000 00000000 00000000  0  0 00000000  0
...
```

### play

Shows playback's table of pictures and its debug level.

| Command | Class | What it does |
|---|---|---|
| `play info` | READ | Prints the playback frame table |
| `play dbglv` | SHELL | Shows the playback debug and dump levels (with arguments it sets them; the tool sends it without) |

#### `play info`

- **Prints:** a header and one row per frame (id, position, flag, picture number, names)
- **Answer fields:**
  - `id, x, y, rx, ry, px, py` (4 hex digits each): a playback frame's id and positions
  - `flag` (8 hex digits): frame flags (unknown)
  - `picno` (decimal): picture number
  - `pname, oname` (text): names (unknown)
- **Changes:** none
- **Evidence:** V lab

`play info`, lab 2026-12-07:

```text
> play info
  id    x    y   rx   ry   px   py  flag picno    pname    oname
0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------
0000 0000 0000 0000 0000 0000 0000 60475210 ----     0 -------- --------
...
```

#### `play dbglv`

- **Prints:** `DbgLv:` and `DumpLv:` in hex
- **Answer fields:**
  - `DbgLv:` (8 hex digits): playback debug level
  - `DumpLv:` (8 hex digits): playback dump level
- **Changes:** RAM only: a shell or debug state
- **Evidence:** V lab

`play dbglv`, lab 2026-12-07:

```text
> play dbglv
DbgLv: 00000000
DumpLv: 00000000
```

### lens

Queries the attached lens and adapter for their identity, serial number, firmware version, focus limit switch, and power.

| Command | Class | What it does |
|---|---|---|
| `lens data lens` | READ | Without a value, lists the lens data blocks the driver keeps |
| `lens confdata lens` | READ | Prints the mounted lens's identity from the lens driver |
| `lens confdata adapter` | READ | Prints the lens adapter's identity |
| `lens fcslimitsw` | READ | Prints the focus limit switch state |
| `lens llpsw` | READ | Prints the LLPSW state (meaning not known) |
| `lens pow` | READ | Prints the lens power state |
| `lens polling` | READ | Prints the lens polling state |

#### `lens data lens`

- **Prints:** the usage text with the list of block numbers (0 to 33, 255 all)
- **Answer fields:** `usage text` (text): the block numbers 0 to 33 and their names (LENS_INFO_STATE ...); the line with a number is not sent
- **When to use it:** Only to see the block list. With a value the line is refused: `lens data lens 255` timed out the USB session with a lens mounted (camera-3, 2026-12-07)
- **Changes:** none
- **Evidence:** V lab 2026-12-07 s10 (results/reference-lens-lab.txt): without a value it prints the usage text and the block list; card writes 0

`lens data lens`, lab 2026-12-07:

```text
> lens data lens
usage:lens data lens [value]
 [value] : 000 : LENS_INFO_STATE
         : 001 : LENS_INFO_CHARACTER
         : 002 : LENS_INFO_CHARACTER_ZM
         : 003 : LENS_INFO_RESERVED
         : 004 : LENS_INFO_MAKERNOTE
...
```

#### `lens confdata lens`

- **Prints:** `LENS_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version`; all 0 and empty with no lens
- **Answer fields:**
  - `id` (6 decimal numbers): the lens identity; all 0 with no lens
  - `serial_number` (text): the lens serial number; empty with no lens
  - `firm_version` (decimal): the lens firmware, 1004 = 1.004 (inferred)
- **When to use it:** Read which lens is mounted: id, serial number and lens firmware
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 adapter too

`lens confdata lens`, camera 2026-12-07:

```text
> lens confdata lens
LENS_INFO_CONFDATA
id            = 0 0 14 10 0 0
serial_number = ABCD12345
firm_version  = 1004
```

#### `lens confdata adapter`

- **Prints:** `ADAP_INFO_CONFDATA`, then `id`, `serial_number`, `firm_version`
- **Answer fields:**
  - `id` (6 decimal numbers): the adapter identity; all 0 with none
  - `serial_number` (text): empty with none
  - `firm_version` (decimal): 0 with none
- **When to use it:** Read whether an adapter is mounted, and which
- **Changes:** none
- **Evidence:** V lab 2026-12-07 s10

`lens confdata adapter`, camera 2026-12-07:

```text
> lens confdata adapter
ADAP_INFO_CONFDATA
id            = 0 0 0 0 0 0
serial_number =
firm_version  = 0
```

#### `lens fcslimitsw`

- **Prints:** `FOCUS LIMIT SW :` and the state in hex
- **Answer fields:** `FOCUS LIMIT SW :` (8 hex digits): the lens focus limit switch state; values unknown
- **Changes:** none
- **Evidence:** V lab

`lens fcslimitsw`, lab 2026-12-07:

```text
> lens fcslimitsw
FOCUS LIMIT SW : 00000000
```

#### `lens llpsw`

- **Prints:** `LLPSW :` and the state in hex
- **Answer fields:** `LLPSW :` (8 hex digits): a lens switch state; meaning unknown
- **Changes:** none
- **Evidence:** V lab

`lens llpsw`, lab 2026-12-07:

```text
> lens llpsw
LLPSW : 00000000
```

#### `lens pow`

- **Prints:** `LENS POW :` and the state in hex
- **Answer fields:** `LENS POW :` (8 hex digits): lens power state; 0 seen with power on (meaning of values unknown)
- **When to use it:** Read whether the lens is powered. On the camera it read 0 with a lens and 1 without
- **Changes:** none
- **Evidence:** V lab

`lens pow`, camera 2026-12-07:

```text
> lens pow
LENS POW : 00000000
```

#### `lens polling`

- **Prints:** `LENS POLLING :` and the state in hex
- **Answer fields:** `LENS POLLING :` (8 hex digits): 1 while the camera polls the lens (inferred)
- **When to use it:** Read whether the driver polls the lens. On the camera it read 1 with a lens and 0 without
- **Changes:** none
- **Evidence:** V lab

`lens polling`, camera 2026-12-07:

```text
> lens polling
LENS POLLING : 00000001
```

### exp

Shows the state of the exposure control, covering live view, mode, and multi-exposure.

| Command | Class | What it does |
|---|---|---|
| `exp info` | READ | Prints the exposure task's state |

#### `exp info`

- **Prints:** `--take_expose--` and `--g_take_expose--` blocks of hex fields
- **Answer fields:** `--take_expose--, --g_take_expose--` (text blocks of `name 8-hex-digit value` lines): exposure state of the capture (state, live_view, timer_flag ...); most fields unknown
- **When to use it:** Read the exposure state after an action
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 359 B of console text, card writes 0

`exp info`, camera 2026-12-07:

```text
> exp info
--take_expose--
state         00000000
live_view     00000000
panorama      00000000
timer_flag    00000000
light_condi   00000000
through_state 00000000
...
```

### ui

Presses the buttons themselves at the lowest level, as a finger does, including the shutter button halfway and fully.

| Command | Class | What it does |
|---|---|---|
| `ui key skey <skey> <bit>` | KEY | Sets a key's level inside the key task UI_IN, which then posts the event as for a hand press |
| `ui key skey 135 <bit>` | KEY | Opens playback, the way to RAW Data Edit, for the over-the-cable LUT check |
| `ui key skey 256 <bit>` | KEY | Leaves playback for live view, the way the camera's manual does it, in the over-the-cable LUT check |
| `ui key okey` | READ | Prints the key matrix state |
| `ui key pwr_fact` | READ | Prints why the camera powered on |

#### `ui key skey <skey> <bit>`

- **Arguments:**
  - `skey` (decimal): a key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135)
  - `bit` (0 or 1): 0 pressed, 1 released
- **Prints:** `event =` the key's event word, `state =` the level
- **Answer fields:**
  - `event =` (8 hex digits): the key code posted (for example 00001205 INFO)
  - `state =` (8 hex digits): the level written: 0 pressed, 1 released
- **When to use it:** The most hand-like key route. Send 0 then 1 for a press and release. Over USB Storage keys did not reach the screen (camera-1)
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V lab 2026-12-07: every key of `keys`, pressed (0) and released (1), reached 0x7E880F0C with its event word and gave the prompt back (results/uses/ui_key_skey_press_release.json)

`ui key skey <skey> <bit>`, lab 2026-12-07:

```text
> ui key skey 4613 0
event = 00001205
state = 00000000
```

#### `ui key skey 135 <bit>`

- **Arguments:** `bit` (0 or 1): 0 pressed, 1 released
- **Prints:** `event =` the key's event word, `state =` the level
- **Answer fields:**
  - `event =` (8 hex digits): the key code posted
  - `state =` (8 hex digits): the level written: 0 pressed, 1 released
- **When to use it:** Send 0 then 1. With the cable in, the camera's print screen covers playback, and INFO does nothing there (camera, webcam-17, 2026-12-26). Not in the emulator: playback faults its shell
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V camera 2026-12-10: the card runner sent ui key skey 135 0 and 1 and the camera opened playback and developed the RAW with RAW Data Edit (the release test script regression-shipped, step ABK, run 3); V camera 2026-12-13: the same lines in the lut-check card script developed the test RAW. The deny-list entry it was in rests on a lab-only fault: playback faulted the emulator's shell (docs/reference/camera-shell.md). V camera 2026-12-14 over the cable, in the cable-in shooting session: it opened playback, GUI 0x3000 (lut camera-check run 2, experiments/2026-12-01-lut-camera-test/results/README.md). GUI state 0x3000 on every playback screen: V lab (webcam-5, emulator/boot/artbkt.mjs with GUI=1, 2026-12-14)

`ui key skey 135 <bit>`, camera 2026-12-10:

```text
> ui key skey 135 0
```

#### `ui key skey 256 <bit>`

- **Arguments:** `bit` (0 or 1): 0 pressed, 1 released
- **Prints:** nothing (an empty answer, as for the other shutter key lines)
- **When to use it:** Send 0 then 1. It does nothing on the print screen that covers playback with the cable in (camera, webcam-17, 2026-12-26): send live 1 there
- **Changes:** what the hand key does: the menus may change settings or write a card file (lab)
- **Evidence:** V camera 2026-12-14 over the cable: lut camera-check sent ui key skey 256 0 and 1 in playback and the camera went back to live view, GUI 0x5100 (lut camera-check run 3 at c2d430a4, experiments/2026-12-01-lut-camera-test/results/README.md). The line also passes as ui key skey &lt;skey&gt; &lt;bit&gt;

`ui key skey 256 <bit>`, camera 2026-12-14:

```text
> ui key skey 256 0
```

#### `ui key okey`

- **Prints:** the event state of a few switches, then the matrix registers in hex
- **Answer fields:**
  - `ui_key NAME event` (On, Off or ???): the state of a switch (LpSw, Powr, MdDi, MdaC ...)
  - `key_matrix_*` (8 hex digits): raw key matrix registers
- **When to use it:** Read the raw key and switch levels
- **Changes:** none
- **Evidence:** V lab

`ui key okey`, lab 2026-12-07:

```text
> ui key okey
ui_key LpSw event On
ui_key Powr event On
ui_key MdDi event ???
ui_key MdaC event On
key_matrix_power 00000008
key_matrix_gio   00000003
...
```

#### `ui key pwr_fact`

- **Prints:** `key_poweron_factor =` and the factor in hex
- **Answer fields:** `key_poweron_factor =` (8 hex digits): what switched the camera on; values unknown (0x0C seen over USB)
- **Changes:** none
- **Evidence:** V lab

`ui key pwr_fact`, lab 2026-12-07:

```text
> ui key pwr_fact
key_poweron_factor = 0000000C
```

### pwr

Reads the battery and power supply: raw voltage and temperature readings, level, and power source.

| Command | Class | What it does |
|---|---|---|
| `pwr vbat` | READ | Prints the battery voltage as raw ADC values |
| `pwr vac` | READ | Prints the AC (external power) voltage as a raw ADC value |
| `pwr tmp` | READ | Prints the temperature sensor's raw ADC value |
| `pwr pbhtmp` | READ | Prints the battery holder temperature |
| `pwr get_src` | READ | Prints the power source |
| `pwr level` | READ | Prints the battery level |

#### `pwr vbat`

- **Prints:** `vbat16` and `vbat8` in hex (raw ADC, not volts)
- **Answer fields:**
  - `vbat16` (8 hex digits): battery voltage, raw 16-bit ADC reading, not volts
  - `vbat8` (8 hex digits): the same as an 8-bit reading
- **When to use it:** Note the battery before a long test
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 55 B of console text, card writes 0

`pwr vbat`, camera 2026-12-07:

```text
> pwr vbat
vbat16 : 00000334
vbat8  : 000000CD
```

#### `pwr vac`

- **Prints:** `vac :` in hex
- **Answer fields:** `vac :` (8 hex digits): raw ADC reading of the supply; not volts
- **Changes:** none
- **Evidence:** V lab

`pwr vac`, camera 2026-12-07:

```text
> pwr vac
vac : 00000334
```

#### `pwr tmp`

- **Prints:** `tmp :` in hex
- **Answer fields:** `tmp :` (8 hex digits): raw temperature ADC reading; unit unknown
- **When to use it:** Note the temperature during a long test; `sdk api A27` gives the state the firmware derives
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 32 B of console text, card writes 0

`pwr tmp`, camera 2026-12-07:

```text
> pwr tmp
tmp : 000001E0
```

#### `pwr pbhtmp`

- **Prints:** `no tmp` on this body
- **Answer fields:** `no tmp` (text): this body has no grip temperature sensor
- **Changes:** none
- **Evidence:** V lab

`pwr pbhtmp`, camera 2026-12-07:

```text
> pwr pbhtmp
no tmp
```

#### `pwr get_src`

- **Prints:** `src :` in hex (0x200 on the camera on battery, 0x100 in the lab)
- **Answer fields:** `src :` (8 hex digits): the power source: 0x200 battery (camera), 0x100 in the lab
- **Changes:** none
- **Evidence:** V lab

`pwr get_src`, camera 2026-12-07:

```text
> pwr get_src
src : 00000200
```

#### `pwr level`

- **Prints:** `Level :` in hex (0x64 = 100)
- **Answer fields:** `Level :` (8 hex digits): battery level in percent, 0x64 = 100
- **When to use it:** Note the battery before a long test
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 36 B of console text, card writes 0

`pwr level`, camera 2026-12-07:

```text
> pwr level
Level : 00000064
```

### per

Reads the image sensor's temperature and the limits at which the camera warns or stops. Useful during long live view runs.

| Command | Class | What it does |
|---|---|---|
| `per ccdtemp get-prm` | READ | Prints the image-sensor temperature state, its last raw reading and this body's three thresholds |
| `per ccdtemp all-st` | READ | Prints the image-sensor temperature state machine: level, last raw reading, flags and events |

#### `per ccdtemp get-prm`

- **Prints:** `state`, `temp`, `th lock`, `th warn`, `th attn1` in hex
- **Answer fields:**
  - `state :` (8 hex digits): 0 safe, 1 attention, 2 warning, 3 lock (the firmware's level)
  - `temp :` (8 hex digits): last raw sensor-temperature reading; lower is hotter
  - `th lock :` (8 hex digits): raw value at or below which the level is 3
  - `th warn :` (8 hex digits): raw value at or below which the level is 2
  - `th attn1:` (8 hex digits): raw value at or below which the level is 1
- **When to use it:** Read once before a long live-view test: the raw value at which the camera warns and shuts down
- **Changes:** none
- **Evidence:** V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (experiments/2026-12-12-camera-temperature/NOTES.md); camera: not yet read

`per ccdtemp get-prm`, lab 2026-12-12:

```text
> per ccdtemp get-prm
state   : 00000000
temp    : 00000200
th lock : 000000B0
th warn : 000000C5
th attn1: 000000DE
```

#### `per ccdtemp all-st`

- **Prints:** `state`, `temp`, `exec_flag`, `now_event`, `prev_event`, `return` in hex
- **Answer fields:**
  - `state :` (8 hex digits): 0 safe, 1 attention, 2 warning, 3 lock (the firmware's level)
  - `temp :` (8 hex digits): last raw sensor-temperature reading; lower is hotter
  - `exec_flag :` (8 hex digits): unknown
  - `now_event :` (8 hex digits): unknown
  - `prev_event:` (8 hex digits): unknown
  - `return :` (8 hex digits): unknown
- **When to use it:** Sample the sensor temperature during a long live-view test
- **Changes:** none
- **Evidence:** V lab 2026-12-12 (fresh boot): prompt back, app tool getmodeinfo unchanged (experiments/2026-12-12-camera-temperature/NOTES.md); camera: not yet read

`per ccdtemp all-st`, lab 2026-12-12:

```text
> per ccdtemp all-st
state     : 00000000
temp      : 00000200
exec_flag : 00000000
now_event : 00000001
prev_event: 00000000
return    : 00000000
```

### sc

Shows the system heap's allocation bitmaps, which tell you what memory is in use.

| Command | Class | What it does |
|---|---|---|
| `sc heapshow` | READ | Prints the heap's three allocation bitmaps (small, middle and large blocks) |

#### `sc heapshow`

- **Prints:** `small_bm[NN]`, `large_bm[NN]` and `middle_bm[NN]` rows of four 32-bit words in hex
- **Answer fields:**
  - `small_bm[NN] :` (four 0x words): the small-block bitmap from word NN; whether a set bit is a used or a free block is unknown
  - `large_bm[NN] :` (0x words): the large-block bitmap
  - `middle_bm[NN] :` (four 0x words): the middle-block bitmap
- **When to use it:** Sample the heap during a long session: the count of set bits in each bitmap, and the longest run of clear bits
- **Changes:** none
- **Evidence:** V lab 2026-12-14 on stock 1.6 and webcam-5 (Disable IBIS), in the boot lab after a fresh boot: prompt back in 60 ms, 1,830 B of console text; RAM 0xA0000000-0xA7FFFFFF differs from an idle control only where a read line such as pwr level changes it and in the shell task's stack 0xA047500C-0xA0475188; the flash state and the GUI state are unchanged (experiments/2026-12-13-webcam-rebuild/lab/dbglab.mjs). Of the debug monitor's lines, cam dbgmon sw 1 changed 4,701 RAM words and cam dbgmon off a state word (0xA054C900 from 0x10000 to 0), so they are not allowed; cam dbgmon print printed only its header; camera: not yet read

`sc heapshow`, lab 2026-12-14:

```text
> sc heapshow
small_bm[00]  : 0xffffffc6 0xffffffff 0xffffffff 0xffffffff
large_bm[00]  : 0x2205360f 0x00000085
middle_bm[00] : 0xe7e1fffd 0xf823e11e 0xffffffff 0xffffffff
```

### file

Works with the SD card and memory: list files, read raw sectors, write a memory range to a card file, or restart the camera. Commands that delete or format are never sent.

| Command | Class | What it does |
|---|---|---|
| `file pwd` | READ | Prints the shell's working folder |
| `file cd /` | SHELL | Changes the shell's working folder |
| `file reboot` | POWER | Restarts the camera with the cable in: it starts again in the USB Mode that setting 82 holds, a class change with no replug |
| `file ls -l` | READ | Lists the shell's folder through the camera's file system |
| `file dbginfo` | READ | Prints the file system's queues, memory blocks and the SD controller's registers |
| `file rawread <lba>` | READ | Prints one 512-byte card sector in hex |
| `file rawread -c <lba> <sector>` | READ | Prints one sector of a cluster in hex |
| `file memdump EPM2MEM.BIN <memaddr> <memlen>` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>A.BIN be1f4200 2150400` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>B.BIN 605afaf4 1184` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>C.BIN 605d7d48 408` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>D.BIN be016000 883200` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>E.BIN bd73e000 3145728` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>F.BIN 60505f40 512` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>G.BIN 6059a8b0 8192` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>H.BIN 60515000 4096` | CARD | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>I.BIN b7636200 1048576` | CARD | Writes a range of memory to a card file, for factory debugging |

#### `file pwd`

- **Prints:** the device and folder, for example `sd:`
- **Answer fields:** `device and folder` (text): for example `sd:`
- **When to use it:** Check the folder before `file memdump`
- **Changes:** none
- **Evidence:** V lab

`file pwd`, lab 2026-12-07:

```text
> file pwd
sd:
```

#### `file cd /`

- **Prints:** the new folder
- **Answer fields:** `device and folder` (text): the new folder, `sd: /`
- **When to use it:** Before `file memdump`, which writes into this folder
- **Changes:** RAM only: a shell or debug state
- **Evidence:** V lab; V camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder

`file cd /`, camera 2026-12-07:

```text
> file cd /
sd: /
```

#### `file reboot`

- **Prints:** `reboot ... `, then no prompt: the camera leaves USB
- **When to use it:** Developer only: the probe experiments/2026-12-14-usb-reboot/reboot.cam, with the card idle and no recording
- **Changes:** restarts the camera; settings changed since the last save may be lost
- **Evidence:** V code, V lab 2026-12-08 (stock: reached 0x7E5C206E and wdt_set_time(1), no prompt; the lab has no watchdog) (build/hands-free/PLAN.md section A); V camera 2026-12-14: the usb-reboot probe runs and the usb-switch 10-of-10 test: the camera restarted with the cable in and came back in the USB Mode saved (experiments/2026-12-14-usb-reboot/results/camera-run-2.md and camera-run-3.md, on feat/usb-switch and exp/usb-reboot-probe)

`file reboot`, lab 2026-12-08:

```text
> file reboot
reboot ... (the camera leaves USB)
```

#### `file ls -l`

- **Prints:** one row per entry (attributes, cluster, size, date, name), then `status = 0x0000`
- **Answer fields:**
  - `attr` (hex byte): FAT attributes: 0x10 folder, 0x20 file, 0x02 hidden
  - `cluster` (decimal): first cluster (for `file rawread -c`)
  - `size` (decimal, bytes): file size (folders show the cluster size)
  - `YYYY/MM/DD HH:MM:SS` (date and time): the modification time
  - `name` (text): the entry name, `/` after a folder
  - `status =` (4 hex digits): 0x0000 when the listing worked
- **When to use it:** Read the card's files and the newest file name; find EPM2MEM.BIN's cluster after a memdump
- **Changes:** none
- **Evidence:** V lab

`file ls -l`, camera 2026-12-07:

```text
> file ls -l
attr cluster  size     YYYY/MM/DD HH:MM:SS  name
0x10        9   262144 2026/11/12  5:59:48  DCIM/
0x12     2317   262144 2026/ 7/ 7  3:12:24  .SPO/
0x20        6   337920 2026/12/ 7  7:40:46  EPM2LOG.BIN
0x12      161   262144 2026/ 8/30 23:28:50  .TRA/
...
```

#### `file dbginfo`

- **Prints:** blocks `fileclbk`, `filemem_*`, `logsec_sem`, `sdphy` (about 1.7 KiB)
- **Answer fields:** `==== name ==== blocks` (text): the file system's callback job, memory pools, sector semaphore and SD interface state; field meanings mostly unknown
- **When to use it:** Check whether the card is busy (`fileclbk`: `no job`)
- **Changes:** none
- **Evidence:** V lab; V lab 2026-12-07 s10 (fresh boot): 1,773 B of console text, card writes 0

`file dbginfo`, camera 2026-12-07:

```text
> file dbginfo
==== fileclbk ====
no job
==== filemem_medium ====
used block: 0
...
```

#### `file rawread <lba>`

- **Arguments:** `lba` (decimal): a sector number of the card, up to 10 digits; past the card's end the lab answered a status code and wrote nothing
- **Prints:** `status =`, then 32 rows of 16 bytes in hex and as characters
- **Answer fields:**
  - `status =` (4 hex digits): 0x0000 when the sector was read
  - `32 rows` (offset, 16 hex bytes, characters): the first 512 bytes of the sector
- **When to use it:** Read a card sector without the computer, for example sector 0
- **Changes:** none
- **Evidence:** V lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0

`file rawread <lba>`, lab 2026-12-07:

```text
> file rawread 0
status = 0x0000
0000 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00
0010 | 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00
...
```

#### `file rawread -c <lba> <sector>`

- **Arguments:**
  - `cluster` (decimal): a cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab answered a status code or read a sector of the file system, and wrote nothing
  - `sector` (decimal): 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's cluster equal the image)
- **Prints:** `LBA:`, `status =`, then 32 rows of 16 bytes
- **Answer fields:**
  - `LBA:` (decimal): the sector number of the cluster's sector
  - `status =` (4 hex digits): 0x0000 when read
  - `32 rows` (offset, 16 hex bytes, characters): the 512 bytes of the sector
- **When to use it:** Read back the file `file memdump` wrote, so the transcript holds the bytes
- **Changes:** none
- **Evidence:** V lab 2026-12-07 s10

`file rawread -c <lba> <sector>`, camera 2026-12-07:

```text
> file rawread -c 46273 0
LBA: 23821824
status = 0x0000
0000 | 45 2d 50 4d 32 20 20 20  20 20 20 20 20 20 20 20  E-PM2
0010 | b1 5e 06 00 15 15 1e 1e  1e 23 00 00 c1 5e 06 00   ^       #   ^
0020 | 15 15 1e 1e 1e 23 00 00  f2 5f 01 00 f4 01 00 00       #   _
...
```

#### `file memdump EPM2MEM.BIN <memaddr> <memlen>`

- **Arguments:**
  - `file` (fixed): EPM2MEM.BIN, in the card's root after `file cd /`
  - `address` (hex, 8 lower-case digits, no 0x): the range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0
  - `length` (decimal): 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab)
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** Read memory on the camera: dump, then `file ls -l` and `file rawread -c` to bring the bytes back over USB. Once per run
- **Changes:** one card file; after power-off: yes
- **Evidence:** V code 0x7E5C3415; V lab 2026-12-07 s10: 256 B of 0x7E47B368 equal the image and lab RAM; a failed write (status 0x1418, seen on a second card write in one boot) removed the file of that name

`file memdump EPM2MEM.BIN <memaddr> <memlen>`, camera 2026-12-07:

```text
> file memdump EPM2MEM.BIN 7e47b368 256
status = 0x0000
```

#### `file memdump EPM2S<grab>A.BIN be1f4200 2150400`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** A screen grab from a camera script while a menu shows: tools/grab2png.py turns parts A and B into a PNG
- **Changes:** one card file
- **Evidence:** V code 0x7E5C3415 (one write request from the uncached alias, no length limit); V lab 2026-12-08: from a script of runner 2 on armed-2 (Disable IBIS) with the mode screen and two menus showing, 9 dumps in each of 3 runs gave status 0, and the PNG made from parts A and B equals the lab's own screenshot of that moment in every pixel (experiments/2026-12-08-screen-grab/NOTES.md); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>A.BIN be1f4200 2150400`, lab 2026-12-08:

```text
> file memdump EPM2S1A.BIN be1f4200 2150400
status = 0x0000
```

#### `file memdump EPM2S<grab>B.BIN 605afaf4 1184`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The colours of a screen grab (part A holds palette indexes)
- **Changes:** one card file
- **Evidence:** V lab 2026-12-08, as part A: the words equal the display controller's palette registers at each grab; V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>B.BIN 605afaf4 1184`, lab 2026-12-08:

```text
> file memdump EPM2S1B.BIN 605afaf4 1184
status = 0x0000
```

#### `file memdump EPM2S<grab>C.BIN 605d7d48 408`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** Find the buffer that holds the mode screen's picture on a camera: the lab does not fill this table
- **Changes:** one card file
- **Evidence:** V lab 2026-12-08: status 0, the table is all zero in the lab (no picture is played there); not run on a camera

`file memdump EPM2S<grab>C.BIN 605d7d48 408`, lab 2026-12-08:

```text
> file memdump EPM2S1C.BIN 605d7d48 408
status = 0x0000
```

#### `file memdump EPM2S<grab>D.BIN be016000 883200`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The picture behind the mode screen, for a screen grab: tools/shot2png.py reads the JPEG from it
- **Changes:** one card file
- **Evidence:** V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the area's address and size are the memory table's (0x60515000), and the JPEG the lab's picture area held was complete at offset 0xAC840 after the load (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>D.BIN be016000 883200`, lab 2026-12-09:

```text
> file memdump EPM2S1D.BIN be016000 883200
status = 0x0000
```

#### `file memdump EPM2S<grab>E.BIN bd73e000 3145728`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The picture behind a menu as the screen shows it, for a screen grab
- **Changes:** one card file
- **Evidence:** V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the display controller's register +0x3C names one of the two pages while the mode screen shows, and the picture is resized into it (experiments/2026-12-08-screen-grab/NOTES.md section 6); the lab moves no pixel; V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>E.BIN bd73e000 3145728`, lab 2026-12-09:

```text
> file memdump EPM2S1E.BIN bd73e000 3145728
status = 0x0000
```

#### `file memdump EPM2S<grab>F.BIN 60505f40 512`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** Tells which of the two pages of part E the screen shows
- **Changes:** one card file
- **Evidence:** V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word equals the display controller's register +0x3C after each of three picture loads (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>F.BIN 60505f40 512`, lab 2026-12-09:

```text
> file memdump EPM2S1F.BIN 60505f40 512
status = 0x0000
```

#### `file memdump EPM2S<grab>G.BIN 6059a8b0 8192`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The flash address and the length of each ROM picture
- **Changes:** one card file
- **Evidence:** V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; V code 0x7E674DF5 (the copy from flash 0x41040000) and 0x7E6753CC (the reader); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>G.BIN 6059a8b0 8192`, lab 2026-12-09:

```text
> file memdump EPM2S1G.BIN 6059a8b0 8192
status = 0x0000
```

#### `file memdump EPM2S<grab>H.BIN 60515000 4096`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The address and size of each memory area on a camera (Video, MENU_BG): tells where parts D and E must read if a camera's addresses differ from the lab's
- **Changes:** one card file
- **Evidence:** V lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at the mode screen, status 0 in each of 3 runs; the table's addresses of the areas Osd8, Osd16 and Osd256 are the display planes' (experiments/2026-12-08-screen-grab/NOTES.md section 6); V camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for

`file memdump EPM2S<grab>H.BIN 60515000 4096`, lab 2026-12-09:

```text
> file memdump EPM2S1H.BIN 60515000 4096
status = 0x0000
```

#### `file memdump EPM2S<grab>I.BIN b7636200 1048576`

- **Arguments:** `grab` (decimal): 1 to 9: the number of the screen grab in the file name; the address and the length are fixed
- **Prints:** `status = 0x0000` when the file was written
- **Answer fields:** `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown)
- **When to use it:** The picture that playback shows from the area HIGH_ISO, for a screen grab of it (tools/shot2png.py)
- **Changes:** one card file
- **Evidence:** V camera 2026-12-11: part F of guide-shots run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's part I held the picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first buffer at 0xB7636200, size 0x43C80, 71 buffers; V lab 2026-12-11: status 0 in a one-line probe script at live view, 3 runs, and the camera started again

`file memdump EPM2S<grab>I.BIN b7636200 1048576`, lab 2026-12-11:

```text
> file memdump EPM2S8I.BIN b7636200 1048576
status = 0x0000
```

### mec

Shows the shutter mechanism's state and counters.

| Command | Class | What it does |
|---|---|---|
| `mec info` | READ | Prints the shutter mechanism's client, counters and event semaphores |

#### `mec info`

- **Prints:** blocks `--MEC SHUTTER--`, `--MEC PCNT--`, `--MEC SEM--`, `--MEC MONITOR--` (long)
- **Answer fields:** `--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--` (text blocks): the mechanical shutter driver's state; most fields unknown
- **Changes:** none
- **Evidence:** V lab

`mec info`, lab 2026-12-07:

```text
> mec info
--MEC SHUTTER--
Shutter Client [0x00]
--MEC PCNT--
[MEC_PCNT]
...
```

### damage

Prints the number of damage records the camera keeps.

| Command | Class | What it does |
|---|---|---|
| `damage get` | READ | Prints the number of damage records the firmware keeps |

#### `damage get`

- **Prints:** `damage num:` in hex
- **Answer fields:** `damage num:` (8 hex digits): the count of recorded damage events (inferred from the name)
- **When to use it:** Check whether the camera recorded a fault
- **Changes:** none
- **Evidence:** V lab

`damage get`, lab 2026-12-07:

```text
> damage get
damage num: 00000000
```

### res

Lists the resource modes.

| Command | Class | What it does |
|---|---|---|
| `res` | READ | Prints the resource modes |

#### `res`

- **Prints:** one row per resource mode and its number
- **Answer fields:** `RES_MODE_* rows` (name and 8 hex digits): each resource mode and its number
- **Changes:** none
- **Evidence:** V lab

`res`, lab 2026-12-07:

```text
> res
RES_MODE_INT_LANG  00000000
RES_MODE_EXT_LANG  00000001
RES_MODE_SOUND     00000002
...
```

### help

Prints the names of the 54 command families. It is a harmless way to check that the shell answers.

| Command | Class | What it does |
|---|---|---|
| `help` | READ | Lists the 54 command families of the shell |

#### `help`

- **Prints:** `Usr commands:` and the family names
- **Answer fields:** `Usr commands:` (text): the 54 command family names
- **When to use it:** The harmless first line: it proves the USB route works
- **Changes:** none
- **Evidence:** V camera

`help`, camera 2026-12-07:

```text
> help
Usr commands:
        shell  echo  help  lens  aud  cam  bas  pwr  bc
        take  stbd  per  res  app  usb  prm  flash  rec  file
...
```

### echo

Prints its arguments back. Use it to mark a place in a transcript.

| Command | Class | What it does |
|---|---|---|
| `echo <word>` | READ | Prints its argument |

#### `echo <word>`

- **Arguments:** `word` (text): 1 to 32 letters, digits, `_`, `.` or `-`
- **Prints:** the word
- **Answer fields:** `the word` (text): the argument, unchanged
- **When to use it:** Put a marker into a transcript
- **Changes:** none
- **Evidence:** V lab

`echo <word>`, lab 2026-12-07:

```text
> echo marker
marker
```

### mcon

Asks the mode controller, which owns the shooting mode, for settings and for the mode as it numbers them.

| Command | Class | What it does |
|---|---|---|
| `mcon Get_CameraInfo <info>` | READ | Reads a setting through the mode controller |
| `mcon if camera_get` | READ | Prints the mode controller's camera state |
| `mcon if camera_get2` | READ | Prints the shooting mode as the mode controller numbers it |

#### `mcon Get_CameraInfo <info>`

- **Arguments:** `info` (decimal): one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists
- **Prints:** `value:` and the value
- **Answer fields:** `value:` (decimal integer, signed): the setting's value; its meaning is in the Settings table of docs/reference/camera-shell.md
- **When to use it:** The same reading as `app Get_CameraInfo`
- **Changes:** none
- **Evidence:** V lab

`mcon Get_CameraInfo <info>`, lab 2026-12-07:

```text
> mcon Get_CameraInfo 6
value:0
```

#### `mcon if camera_get`

- **Prints:** `value:` (0 in P, 1 after a mode change in the lab)
- **Answer fields:** `value:` (decimal): 0 in P at start, 1 after a mode change in the lab; meaning unknown
- **Changes:** none
- **Evidence:** V lab

`mcon if camera_get`, lab 2026-12-07:

```text
> mcon if camera_get
value:0
```

#### `mcon if camera_get2`

- **Prints:** `value:` and the mode
- **Answer fields:** `value:` (decimal): a mode number; meaning of each number unknown
- **When to use it:** Read the shooting mode (1 P, 2 A, 4 M in the lab); `sdk api A21` reads it in the SDK's numbers
- **Changes:** none
- **Evidence:** V lab

`mcon if camera_get2`, camera 2026-12-07:

```text
> mcon if camera_get2
value:1
```

### sdk

Holds 636 test commands that Olympus wrote. Each calls one function of the camera's software and prints the result, such as the shutter count (`l06`), the firmware versions (`l05`), or whether the card is busy (`F20`). Only the listed queries and two backlight calls are sent.

| Command | Class | What it does |
|---|---|---|
| `sdk api A09 8` | SETTING | The stock SDK call that starts the Backlit LCD timer; the camera does not start it while it is connected over USB |
| `sdk api A11 <bit>` | SETTING | The stock SDK switch for the monitor's backlight; the camera keeps the backlight on for a whole USB session |
| `sdk api <query>` | READ | The SDK test wrappers: each calls one method of the camera's API objects and prints the result |

#### `sdk api A09 8`

- **Prints:** the method's name and its result code
- **Answer fields:**
  - `CameraCommon::startSaveLcd, 0` (text): the method called
  - `result` (API_SUCCESS or API_ERROR_*): the method's result code
- **When to use it:** Probe the Backlit LCD timer in a USB state: read setting 161 first and write the read value back after the probe, because the call writes 8 into it
- **Changes:** the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN)
- **Evidence:** V lab 2026-12-18: in the PC sub-app (GUI 0x6003, PC state 2) `sdk api A09 8` answered CameraCommon::startSaveLcd, 0 / API_SUCCESS and gave the prompt back on webcam-7-pin-hole-wb (Disable IBIS); the level read 1 after 8.0 s, UP and OK each set it to 0 and it read 1 again 8.0 s later (experiments/2026-12-18-usb-backlight/NOTES.md section 4, results/pc-a09.json); whether level 1 is a dim or a dark screen is unknown until a camera run

`sdk api A09 8`, lab 2026-12-18:

```text
> sdk api A09 8
CameraCommon::startSaveLcd, 0
API_SUCCESS
```

#### `sdk api A11 <bit>`

- **Arguments:** `bit` (0 or 1): 0 backlight off, 1 backlight on
- **Prints:** the method's name and its result code
- **Answer fields:**
  - `CameraCommon::ctrlLcdBacklight, 0` (text): the method called
  - `result` (API_SUCCESS or API_ERROR_*): the method's result code
- **When to use it:** Switch the backlight off at the start of an unattended USB session to save battery, and back on (1) at its end
- **Changes:** the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote EPM2LOG.BIN)
- **Evidence:** V lab 2026-12-13: `sdk api A11 0` and `A11 1`, twice each, answered CameraCommon::ctrlLcdBacklight, 0 / API_SUCCESS and gave the prompt back on webcam-2 (Disable IBIS); the lab has no backlight, so that the light goes off is unknown until a camera run (experiments/2026-12-11-usb-live-view/BACKLIGHT.md)

`sdk api A11 <bit>`, lab 2026-12-13:

```text
> sdk api A11 0
CameraCommon::ctrlLcdBacklight, 0
API_SUCCESS
```

#### `sdk api <query>`

- **Arguments:**
  - `query` (name): one of `sdk_queries` (the table below)
  - `arguments` (decimal, optional): only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none
- **Prints:** the method's name, its result code, the values it returns
- **Answer fields:**
  - `Class::method` (text): the API method the query called, for example `Maintenance::getApiVersion`
  - `result` (API_SUCCESS, API_ERROR_*, or a decimal or hex code): the method's result code
  - `NAME value lines` (text and hex or decimal): the values the method returns; `sdk api l06` gives API_MAINTENANCE_* counters in hex (RELEASE is the shutter count)
- **When to use it:** Read state through the camera's API; see the table of queries
- **Changes:** none
- **Evidence:** V lab (NOTES 2)

`sdk api <query>`, camera 2026-12-07:

```text
> sdk api A21
CameraCommon::getModeDialState, 9
API_MODE_DIAL_P
```

#### The `sdk api` queries

Method, usage text, lab run and lab answer come from [sdk-api.tsv](../../data/cam/sdk-api.tsv). The lab answer is cut at 160 characters, and ` / ` separates its lines.

| Query | Method | Arguments | Sent with | When to use it | Lab run | Lab answer |
|---|---|---|---|---|---|---|
| `l01` | getApiVersion | none | no argument | The API version: a harmless sign of life | l01 | Maintenance::getApiVersion, 0 / major , 0 / minor , 0 / revision, 0 |
| `l04` | getShippingInfo | none | no argument | Shipping info; MENU_BUTTON is the gate of the hidden debug menu | l04 | Maintenance::getShippingInfo API_SHIPPING_INFO_DEST_AREA 0x00000000 / Maintenance::getShippingInfo API_SHIPPING_INFO_FLAG 0x00000000 / Maintenance::ge… |
| `l05` | getSystemVersion | none | no argument | Versions of the firmware parts: USER 0x1600 is firmware 1.6; LENS_CPU with a lens | l05 | API_SUCCESS / Maintenance::getSystemVersion 0x00000000 API_VERSION_BOOT 0x0000FFFF / API_SUCCESS / Maintenance::getSystemVersion 0x00000000 API_VERSI… |
| `l06` | getMaintenanceData | none | no argument | The maintenance counters: RELEASE is the shutter count | l06 | API_SUCCESS / Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE 0x00000000 / API_SUCCESS / Maintenance::getMaintenanceData 0x00000000 API_MA… |
| `l07` | getSerialNumber | none | no argument | unknown | l07 | Maintenance::getSerialNumber API_SERIAL_BODY / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 0, 48 / 1, 49 / Maintenance::getSerialNumber API_SERIAL_MC / 0, … |
| `l08` | getDamageInfo | none | no argument | unknown | l08 | Maintenance::getDamageInfo, -268435455 / id, 0 / 0000/00/00 00:00:00 / param, 0 / Maintenance::getDamageInfo, -268435455 / id, 0 / 0000/00/00 00:00:00 / param,… |
| `A06` | getDisplayDeviceState | size aspect size NULL 0 SIZE_INFO 1 aspect NULL 0 ASPECT_INFO 1 | no argument, `1 1` | unknown | A06 1 1 | CameraCommon::getDisplayDeviceState, 0 / API_DISP_OUT_TFT / width = , 720 / height = , 480 / aspect = , 1 |
| `A07` | getWakeUpIssue | none | no argument | unknown | A07 | CameraCommon::getWakeUpIssue, 1 / API_WUI_POWER_BUTTON |
| `A08` | getSleepWakeupIssue | none | no argument | unknown | A08 | CameraCommon::getSleepWakeupIssue / issue, 0 / API_SLP_WUI_UNKNOWN / key , 23 / API_POWER_SLIDE_SW |
| `A12` | getUsbState | none | no argument | The USB state | A12 | CameraCommon::getUsbState, 1 / API_DISCONENCTED |
| `A13` | getCompositeState | none | no argument | unknown | A13 | CameraCommon::getCompositeState, 1 / API_DISCONENCTED |
| `A20` | getKeyState | none | no argument | unknown | A20 | API_POWER_KEY , 0 / API_1ST_RELEASE , 1 / API_2ND_RELEASE , 1 / API_UP_KEY , 1 / API_DOWN_KEY , 1 / API_LEFT_… |
| `A21` | getModeDialState | none | no argument | The shooting mode in the SDK's numbers (P 9, A 10, M 12) | A21 | CameraCommon::getModeDialState, 9 / API_MODE_DIAL_P |
| `A22` | getJogDialState | line line JOG_DIAL_MAIN = 0 JOG_DIAL_SUB = 1 JOG_DIAL_GRIP1_SUB = 2 JOG_DIAL_GRIP2_MAIN = 3 JOG_DIAL_GRIP2_SUB = 4 | no argument, `1` | unknown | A22 1 | CameraCommon::getJogDialState, 0 / API_SUCCESS / JOG_DIAL_SUB: 0 |
| `A27` | getTemperatureState | none | no argument | The temperature state | A27 | CameraCommon::getTemperatureState, 1 / CAMERA_TEMP_SAFE |
| `A29` | getISStatus | none | no argument | unknown | A29 | CameraCommon::getISStatus, 0 / IS_STATUS_IDLE |
| `A34` | getEyeSensorState | none | no argument | unknown | A34 | CameraCommon::getEyeSensorState, 0 / OLY_FALSE |
| `B02` | getSetting | settingID | no argument, `1` | unknown | B02 1 | SettingController::getSetting, 0 / API_SUCCESS / value, 1 |
| `B08` | getSettingCount | settingID | no argument, `1` | unknown | B08 1 | SettingController::getSettingCount, 5 |
| `B22` | getCustomState | cmd bank get bank no (0-) | no argument, `0`, `1` | unknown | B22 1 | SettingController::getCustomState, 0 / OLY_FALSE |
| `B27` | getExposeMode | none | no argument | unknown | B27 | SettingController::getExposeMode, 9 / API_MODE_DIAL_P |
| `E01` | getCurrentDateTime | none | no argument | The camera's clock | E01 | DateCtrl::getCurrentDateTime, 0 / 2026/12/07 12:00:03 / API_SUCCESS |
| `F01` | getExistMedia | none | no argument | Whether a card is in the camera | F01 | MediaCtrl::getExistMedia, 2 / API_MEDIA_SD_CARD |
| `F02` | getCurrentMedia | none | no argument | unknown | F02 | MediaCtrl::getCurrentMedia, 2 / API_MEDIA_SD_CARD |
| `F03` | getMediaStateInfo | none | no argument | unknown | F03 | MediaCtrl::getMediaStateInfo, 0 / isFormat , 0 / isMount , 0 / isProtect , 0 / mediaStatus, 0 / MediaCtrl::getMediaStateInfo, 0 / isFormat , 1 / isMoun… |
| `F06` | isMediaAccess | media API_MEDIA_INTERNAL = 0x01 API_MEDIA_SD_CARD = 0x02 API_MEDIA_EXTERNAL = 0x04 | no argument, `1` | unknown | F06 1 | [HLS]: get UNKNOWN MEDIA ACCESS STATE! / MediaCtrl::isMediaAccess, 0 / OLY_FALSE |
| `F13` | getAvailableShootCount | media resize media API_MEDIA_INTERNAL 1 API_MEDIA_SD_CARD 2 API_MEDIA_EXTERNAL 4 resize API_MEDIA_RESIZE_NONE 0 API_MEDIA_RESIZE_1920_1440 1 | no argument, `1 1` | unknown | F13 1 1 | MediaCtrl::getAvailableShootCount, 0 |
| `F19` | getMountState | target INTERNAL 1 SDCARD 2 PENPAL 4 | no argument, `1`, `2` | Whether the application has the card mounted (argument 2: the SD card) | F19 1 | getMountState result is MOUNT_STATE_UNMOUNTED / MediaCtrl::getMountState, 0 / API_SUCCESS |
| `F20` | isMediaWriting | media API_MEDIA_INTERNAL = 0x01 API_MEDIA_SD_CARD = 0x02 API_MEDIA_EXTERNAL = 0x04 | no argument, `1`, `2` | Whether the card is being written (argument 2: the SD card) | F20 1 | MediaCtrl::isMediaWriting, 0 / OLY_FALSE |
| `M03` | canEndShootingService | none | no argument | unknown | M03 after M01 9 | Shooting::canEndShootingService, 1 / OLY_TRUE |
| `M09` | getCondition | pattern pattern pattern NULL : 0 pattern NORMAL : 1 | no argument, `1` | The exposure and focus the camera chose (argument 1: a normal structure) | M09 1 after M01 9 | Shooting::getCondition, 0 / API_SUCCESS / result , 0 / API_SUCCESS / aeLock , 0 / afLock , 0 / isFocus , 0 / indicator , 0 / INDICATOR_OFF … |
| `M12` | getRecViewInfo | pattern pattern pattern NULL : 0 pattern NORMAL : 1 | no argument | unknown | M12 1 after M01 9 | Shooting::getRecViewInfo, 0 / API_SUCCESS / pictureSize.width , 0 / pictureSize.height , 0 / driveMode , 0 / DRIVE_MODE_INFO_SINGLE / ma… |
| `M16` | getProgress | none | no argument | unknown | M16 after M01 9 | Shooting::getProgress, 0 / API_SUCCESS |
| `M17` | getAvailableShootCount | none | no argument | Shots left and frames waiting to be saved | M17 after M01 9 | Shooting::getAvailableShootCount / available, 13 / waitSave , 0 / cardFull, 0 / cardWarning , 2124024788 |
| `M30` | getDirection | none | no argument | unknown | M30 after M01 9 | Shooting::getDirection, 1 |
| `M35` | getScene | none | no argument | unknown | M35 after M01 9 | Shooting::getScene, 0 / IAUTO_UNKNOWN |
| `M37` | getAflState | none | no argument | unknown | M37 after M01 9 | Shooting::getAflState, 1 |
| `M39` | getAelState | none | no argument | unknown | M39 after M01 9 | Shooting::getAelState, 0 |
| `M57` | getRecViewState | none | no argument | unknown | M57 after M01 9 | Shooting::getRecViewState, 0 / OLY_FALSE / canEnd = OLY_FALSE |
| `M71` | getReleaseSetting | none | no argument | unknown | M71 after M01 9 | Shooting::getReleaseSetting, 0 |
| `M75` | getShootingState | none | no argument | unknown | M75 after M01 9 | Shooting::getShootingState, 0 / API_SUCCESS |
| `M77` | getShootingType | none | no argument | unknown | M77 after M01 9 | Shooting::getShootingType, 0 / result = IOlyApiShooting::SHOOTING_TYPE_NORMAL |

`sdk api l01`, camera 2026-12-07:

```text
> sdk api l01
Maintenance::getApiVersion, 0
major   , 0
minor   , 0
revision, 0
```

`sdk api l04`, camera 2026-12-07:

```text
> sdk api l04
Maintenance::getShippingInfo API_SHIPPING_INFO_DEST_AREA   0x00000002
Maintenance::getShippingInfo API_SHIPPING_INFO_FLAG        0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_DPS         0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_TIME_ADJUST 0x00000001
Maintenance::getShippingInfo API_SHIPPING_INFO_MENU_BUTTON 0x00000000
```

`sdk api l05`, camera 2026-12-07:

```text
> sdk api l05
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_BOOT           0x00001001
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_USER           0x00001600
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_ROM_NUMBER     0x00000000
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_DRIVER    0x00001400
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_SUB_CPU1       0x00000000
API_ERROR_FAIL
Maintenance::getSystemVersion 0xF0000001 API_VERSION_EXTRA_LANG     0x00000000
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_CPU       0x00001004
API_SUCCESS
Maintenance::getSystemVersion 0x00000000 API_VERSION_LENS_CPU_COMM  0x0000101A
...
```

`sdk api l06`, camera 2026-12-07:

```text
> sdk api l06
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE   0x0000339E
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_STROBE    0x00000221
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_CLEANING  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_USF       0x00000707
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIVEVIEW  0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_LIFE_TEST 0x00000000
API_SUCCESS
Maintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_BLUR      0x00002EAB
```

`sdk api A12`, camera 2026-12-07:

```text
> sdk api A12
CameraCommon::getUsbState, 0
API_CONNECTED
```

`sdk api A21`, camera 2026-12-07:

```text
> sdk api A21
CameraCommon::getModeDialState, 9
API_MODE_DIAL_P
```

`sdk api A27`, camera 2026-12-07:

```text
> sdk api A27
CameraCommon::getTemperatureState, 1
CAMERA_TEMP_SAFE
```

`sdk api E01`, camera 2026-12-07:

```text
> sdk api E01
DateCtrl::getCurrentDateTime, 0
2026/12/06 22:23:43
API_SUCCESS
```

`sdk api F01`, camera 2026-12-07:

```text
> sdk api F01
MediaCtrl::getExistMedia, 2
API_MEDIA_SD_CARD
```

`sdk api F19`, camera 2026-12-07:

```text
> sdk api F19 2
getMountState result is MOUNT_STATE_UNMOUNTED
MediaCtrl::getMountState, 0
API_SUCCESS
```

`sdk api F20`, camera 2026-12-07:

```text
> sdk api F20 2
MediaCtrl::isMediaWriting, 0
OLY_FALSE
```

`sdk api M17`, camera 2026-12-07:

```text
> sdk api M17
Shooting::getAvailableShootCount
available, 0
waitSave , 0
cardFull, 2126480644
cardWarning , 1615436652
```

`sdk api M09`, camera 2026-12-07:

```text
> sdk api M09 1
Shooting::getCondition, 0
API_SUCCESS
result      , 0
API_SUCCESS
aeLock      , 0
afLock      , 0
isFocus	   , 0
indicator   , 0
INDICATOR_OFF
flashNotice , 0
OLY_FALSE
exposeOver  , 0
OLY_FALSE
meteringOver  , 0
OLY_FALSE
wbMode      , 0
...
```
<!-- END GENERATED: cam-reference -->

## The commands that are not sent

This list exists so that nobody has to work out again what a refused command does. It includes every other row of `data/cam/family.tsv`, most of them classed from the help text only. The classes mean the following:

| Class | Means |
|---|---|
| READ | Prints state and changes nothing. Not run in the lab, or its output has no bound (`file cat` prints a whole file) |
| SHELL | Changes a debug level, a trace switch or the shell's folder |
| SETTING | Writes a camera setting |
| KEY | Posts a key or gesture event |
| RAM | Changes other RAM state: services, buffers, debug modes |
| ERRLOG | Prints state and also writes a record into the firmware's error log |
| CARD | Writes the card |
| FLASH | Writes flash or the stored settings |
| HW | Drives hardware: shutter, lens, sensor, IS unit, flash, audio, display, power |
| STOP | Powers off, sleeps or keeps the shell |
| HANG | Hung the USB session on the camera |
| U | Not read |

<!-- BEGIN GENERATED: cam-others -->
271 rows by class: CARD 13, ERRLOG 3, FLASH 12, HANG 5, HW 59, KEY 5, RAM 36, READ 53, SETTING 4, SHELL 30, STOP 11, U 40.

| Family | Sub-command | Arguments | Class | Effect | Evidence |
|---|---|---|---|---|---|
| `app` | dbglvl | &lt;hex&gt; | SHELL | sets the app serial debug level | I help text |
| `app` | evtset | &lt;hex&gt; | RAM | passes an event word to 0x7E67D2C7 (app event set) | V code; lab: no visible effect for 2c/30 |
| `app` | evexec | &lt;hex&gt; | RAM | as evstat with d1=1 (exec event) | V code |
| `app` | show modeinfo |  | HANG | prints every info id: current and bank values (about 37 KiB; USB capture keeps the first 16 KiB) | V lab; V lab 2026-12-07 s10 (fresh boot): 36,518 B, more than the 16 KiB capture: over USB only the first part comes back of console text, card writes 0; V camera 2026-12-07 (camera-2, first try): it timed out the USB session |
| `app` | Get_CameraInfo_Simple | &lt;info&gt; | READ | listed in the help; the parser does not accept it and prints the help | V lab |
| `app` | key q |  | HANG | posts the playback (help: QUICKVIEW) key press and release (key 0x87) through 0x7E880EFF | V lab: same call at 0x7E880F0C as the hand key and the same screen; V lab 2026-12-07 s19: after a playback press (app key q, ui key skey 135 0, app evstat 2000087) the lab faulted and the next line got no prompt (results/uses/playback_*.json) |
| `app` | key zu |  | HANG | posts the magnify (help: ZOOMUP) key press and release (key 0x0A) through 0x7E880EFF | V lab: same call at 0x7E880F0C as the hand key and the same screen; V lab 2026-12-07 s13-14: after playback, magnify did not give the prompt back |
| `app` | key e |  | KEY | posts the erase key (0x84) press and release | V lab: same call as the hand key |
| `app` | key mv |  | KEY | posts key 0x160A, which the SDK key table does not list (another model's movie key); no effect in the lab | V lab |
| `app` | key p |  | STOP | posts 0x01000000 then the power key 0x0C press and release | V code |
| `app` | modedial | &lt;val&gt; | RAM | changes the SDK mode dial variable; lab: A21 then read UNKNOWN | V lab (NOTES 3a) |
| `app` | tap u\|d\|l\|r\|f\|t |  | KEY | posts a tap gesture event (a body with an accelerometer) | I help text |
| `app` | dtap u\|d\|l\|r\|f\|t |  | KEY | posts a dtap gesture event (a body with an accelerometer) | I help text |
| `app` | ttap u\|d\|l\|r\|f\|t |  | KEY | posts a ttap gesture event (a body with an accelerometer) | I help text |
| `app` | iauto | &lt;val&gt; | RAM | sets the scene detected in iAUTO | I help text |
| `prm` | setval / setstr | &lt;(cnt&lt;&lt;16)\|tag&gt; &lt;val&gt; | FLASH | writes any prm tag; a FLASH or BKRAM tag is saved | I help text |
| `prm` | set_def | &lt;tag&gt; | FLASH | resets a tag to its default | I help text |
| `prm` | clear | &lt;1..7&gt; | FLASH | clears a whole store (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) | I help text |
| `prm` | dump | &lt;0&gt; | READ | prints the FLASH defaults | I help text |
| `prm` | psave | &lt;bits&gt; | FLASH | saves stores to flash now | I help text |
| `prm` | pload | &lt;bits&gt; | RAM | reloads stores from flash (RAM changes lost) | I help text |
| `prm` | erase | &lt;bits&gt; | FLASH | erases stores | I help text |
| `prm` | fmem | ... | FLASH | flash memory debug | I help text |
| `take` | func | ... | U | take_func: no output without arguments; not read | V lab (no output) |
| `take` | exec | &lt;COM hex&gt; | HW | runs a take command (the capture sequence) | I help text |
| `cam` | poweron | ... | HW | powers the imaging chain (ADJ itself sends it over 0x902B) | I help text |
| `cam` | poweroff | ... | HW | powers it off | I help text |
| `cam` | still | ... | HW | a factory still capture | I help text |
| `cam` | movie | ... | HW | a factory movie path | I help text |
| `cam` | exp | ... | HW | exposure set-up | I help text |
| `cam` | area | ... | HW | sensor area | I help text |
| `cam` | tg | ... | HW | timing generator | I help text |
| `cam` | test | ... | HW | sensor test | I help text |
| `cam` | readyon | ... | HW | capture ready | I help text |
| `cam` | dblcap | ... | HW | double capture | I help text |
| `cam` | dramcap | ... | HW | a capture into DRAM | I help text |
| `cam` | awb | ... | HW | white balance measure | I help text |
| `cam` | expcal | ... | HW | exposure calibration | I help text |
| `cam` | dbglog | ... | SHELL | debug logging switch | I help text |
| `cam` | dbgcsv | ... | SHELL | debug logging switch | I help text |
| `cam` | dbgmon | ... | SHELL | debug logging switch | I help text |
| `cam` | time_m | ... | READ | prints memory or timing | I help text |
| `rec` | trace | &lt;mode&gt; &lt;LV&gt; | SHELL | record trace messages on or off | V lab |
| `rec` | write | &lt;addr&gt; &lt;size&gt; | CARD | writes memory to a file | I help text |
| `rec` | dump | &lt;mode&gt; ... | CARD | dumps image data to the card | I help text |
| `play` | yc | &lt;NO&gt; &lt;work&gt; &lt;dst&gt; | RAM | decodes a picture into memory at given addresses | I help: raw addresses |
| `play` | load | &lt;NO&gt; &lt;dst&gt; | RAM | loads a picture into memory at an address | I help: raw address |
| `lens` | data lens &lt;value&gt; | &lt;0-255&gt; | HANG | prints one block of the lens data (255 all) | V lab 2026-12-07 s10: 255 and 0 without a lens: NO CONNECTED DEVICE; V camera 2026-12-07: lens data lens 255 with a lens mounted timed out the USB session |
| `lens` | data adapter &lt;value&gt; | &lt;0-255&gt; | HANG | prints one block of the adapter data (255 all) | V lab 2026-12-07 s10: 255 without an adapter: NO CONNECTED DEVICE; V camera 2026-12-07: lens data lens 255 with a lens mounted timed out the USB session |
| `lens` | mtdet |  | READ | motor detect polling | I help text |
| `lens` | ssc |  | READ | lens command log | I help text |
| `lens` | zoomdrv |  | READ | focal length data | I help text |
| `lens` | ois |  | READ | lens IS data | I help text |
| `lens` | current |  | READ | current consumption | I help text |
| `lens` | logdump |  | READ | debug log | I help text |
| `lens` | aperture | ... | HW | drives the aperture | I help text |
| `lens` | askdata | ... | HW | lens query command | I help text |
| `lens` | ctrl | ... | HW | LD control | I help text |
| `lens` | com | ... | HW | raw lens command | I help text |
| `lens` | focus | ... | HW | drives the focus | I help text |
| `lens` | mfaf | ... | HW | MF/AF mode and direction | I help text |
| `lens` | reset | ... | HW | mount, sleep, pause | I help text |
| `lens` | mec2 | ... | HW | command timing registers | I help text |
| `lens` | timing | ... | HW | LSEXP/LSLDP timing | I help text |
| `lens` | sync | ... | HW | sync parameters | I help text |
| `lens` | fav | ... | HW | favourite lens data | I help text |
| `lens` | firmup |  | READ | prints lens firmware-update data | I help text |
| `lens` | flash | read\|write | FLASH | reads lens flash (write not supported) | I help text |
| `lens` | lensmem | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | rc | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | plog | ... | RAM | memory test, root check, process log, display flags | I help text |
| `lens` | set | ... | RAM | memory test, root check, process log, display flags | I help text |
| `fcs` | info |  | ERRLOG | prints focus state; also writes a record into the firmware error log (lab) | V lab |
| `fcs` | seq set | &lt;opt&gt; &lt;0\|1&gt; | RAM | disables focus sequence functions | I help text |
| `fcs` | seq info | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq hist | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq dbgfunc | ... | READ | prints focus sequence data | I help text |
| `fcs` | mov size | ... | READ | prints focus sequence data | I help text |
| `fcs` | mov plget | ... | READ | prints focus sequence data | I help text |
| `fcs` | seq histc | ... | SHELL | debug flags and logs | I help text |
| `fcs` | seq histr | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov set | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov set2 | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov func | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logsize | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logstop | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov logstart | ... | SHELL | debug flags and logs | I help text |
| `fcs` | mov cap | &lt;0-5&gt; | RAM | capture mode set | I help text |
| `fcs` | mov exp | &lt;AV&gt; &lt;TV&gt; &lt;SV&gt; | HW | sets a movie exposure value | I help text |
| `exp` | seq set | &lt;opt&gt; &lt;0\|1&gt; | RAM | disables exposure sequence functions (take, release, lv ...) | V lab |
| `exp` | still info\|on\|off\|con |  | SHELL | still exposure info logging | V lab |
| `exp` | log start\|stop |  | SHELL | exposure logging | V lab |
| `exp` | log put |  | CARD | writes the exposure log to a file | V lab |
| `exp` | time enable |  | SHELL | timing log | V lab |
| `exp` | movie | ... | U | not read | I help text |
| `exp` | call | [function] | READ | prints its usage line only: both branches of 0x7E69EEBF end in the usage print 0x7E69EEAF | V code |
| `exp` | 120fps | ... | U | not read | I help text |
| `exp` | zoom | ... | U | not read | I help text |
| `exp` | aperture | ... | U | not read | I help text |
| `ui` | key debug | &lt;0-3&gt; | SHELL | key debug log | V lab |
| `ui` | key pkeyc | ... | READ | key tables | I help text |
| `ui` | key gmat | ... | READ | key tables | I help text |
| `ui` | key gtbl | ... | READ | key tables | I help text |
| `ui` | key gjogtbl | ... | READ | key tables | I help text |
| `ui` | jog start\|stop\|mode\|count\|debug | ... | RAM | control-dial event test | V lab |
| `ui` | led | ... | HW | drives the LED | I help text |
| `ui` | beep | ... | HW | sounds the beeper | I help text |
| `ui` | remo | ... | U | remote control | I help text |
| `pwr` | get_th |  | READ | thresholds (not supported) | V lab |
| `pwr` | set_src | &lt;1 AC\|2 BAT&gt; | HW | sets the power source | I help text |
| `pwr` | inter_start_rec |  | HW | power state step of the camera sequence | I help text |
| `pwr` | rec-seq |  | HW | power state step of the camera sequence | I help text |
| `pwr` | rec-entry |  | HW | power state step of the camera sequence | I help text |
| `pwr` | after-af |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-rec |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-edit |  | HW | power state step of the camera sequence | I help text |
| `pwr` | before-fat |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_play |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_pc |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_start_mov |  | HW | power state step of the camera sequence | I help text |
| `pwr` | inter_end |  | HW | power state step of the camera sequence | I help text |
| `pwr` | src_chk_start |  | HW | power state step of the camera sequence | I help text |
| `pwr` | src_chk_stop |  | HW | power state step of the camera sequence | I help text |
| `pwr` | check tmp/tmpsync |  | HW | power state step of the camera sequence | I help text |
| `pwr` | standby |  | STOP | standby | I help text |
| `pwr` | off |  | STOP | powers off | I help text |
| `dbg` | show |  | ERRLOG | prints the dbg module state; also writes an error record (lab) | V lab |
| `dbg` | start / stop |  | SHELL | starts or stops the stock debug logger | V lab |
| `dbg` | flush |  | RAM | flushes the stock debug logger (DOSMEM_WRITE record; no card write in the lab); not our Debug Log | V lab |
| `file` | cat | &lt;NAME&gt; | READ | prints a file raw (cls, len, the bytes as characters): a NUL ends the captured text, and the print takes as long as the file | V lab 2026-12-07 s10: TEST.TXT 29 B printed; card writes 0. Not in the tool: its output length is the file length |
| `file` | mount | ... | CARD | mounts FAT | I help text |
| `file` | umount | ... | CARD | unmounts (help: power off) | I help text |
| `file` | format | ... | CARD | formats the card | I help text |
| `file` | rm | ... | CARD | removes a file | I help text |
| `file` | rmdir | ... | CARD | removes a folder | I help text |
| `file` | mkdir | ... | CARD | creates a folder | I help text |
| `file` | chmod | ... | CARD | changes attributes | I help text |
| `file` | perf | ... | CARD | performance check (writes) | I help text |
| `file` | chdev | &lt;dev&gt; | RAM | changes the medium | I help text |
| `file` | memload | &lt;NAME&gt; &lt;ADR&gt; [LEN] | RAM | reads NAME (must exist) into memory at (ADR &amp; 0x1FFFFFFF) \| 0xA0000000, LEN bytes (default and cap: the file size) in whole 512-byte sectors; no address check; calls nothing | V code 0x7E5C3701; never sent |
| `art` | frame |  | ERRLOG | prints the art frame revisions; writes error records (lab) | V lab |
| `art` | tsksts / filtlist | &lt;n&gt; | READ | prints art task or filter list | V lab |
| `art` | debug | ... | SHELL | art debug messages | I help text |
| `art` | switch | ... | SHELL | art debug messages | I help text |
| `art` | tout | ... | SHELL | art debug messages | I help text |
| `art` | off | ... | SHELL | art debug messages | I help text |
| `art` | disp | &lt;onoff&gt; &lt;mode&gt; | RAM | art display mode switch | I help text |
| `art` | temp | &lt;flg&gt; | U | not read | I help text |
| `art` | dbgall |  | READ | art debug all | I help text |
| `art` | dump | &lt;mode&gt; | U | dumps debug data | I help text |
| `img` | buff dump\|dumprec\|dumpart\|addr\|addroft\|paddr | ... | READ | prints image buffer state (dump printed nothing in the lab) | V lab |
| `img` | buff alloc\|free\|allocrec\|freerec\|dalloc\|dfree | ... | RAM | allocates or frees image buffers | I help text |
| `mec` | log |  | READ | prints mechanism logs | I help text |
| `mec` | mem |  | READ | prints mechanism logs | I help text |
| `mec` | error |  | READ | prints mechanism logs | I help text |
| `mec` | still | ... | HW | fires the shutter mechanism: mec still [num] [expose_time us] | I help text |
| `mec` | shutter | ... | HW | shutter set / on | I help text |
| `mec` | motor | ... | HW | drives the shutter motor | I help text |
| `mec` | lsnc | ... | HW | not read | I help text |
| `mec` | test | ... | HW | mechanism test | I help text |
| `mec` | init | ... | HW | mechanism init | I help text |
| `mec` | set / dbglog | ... | SHELL | debug flags | I help text |
| `usr` | fast |  | U | starts the USR_FAST step; no output in the lab | V lab |
| `dbgall` |  |  | READ | runs a fixed list: prm getval c082, prm getval c0a2, app show exec | V lab |
| `shell` |  |  | STOP | enters the memory monitor (dump/fill/verify); the U_SHELL prompt did not come back in the lab | V lab |
| `bas` |  | &lt;BASIC line&gt; | FLASH | passes a line to the BASIC interpreter (stores programs; api() calls) | I help text |
| `mcon` | show modeinfo |  | READ | prints mode-controller tables | I help text |
| `mcon` | show enumlist |  | READ | prints mode-controller tables | I help text |
| `mcon` | show enumlist2 |  | READ | prints mode-controller tables | I help text |
| `mcon` | show modeconftbl |  | READ | prints mode-controller tables | I help text |
| `mcon` | modedump |  | READ | prints mode-controller tables | I help text |
| `mcon` | tool getmodeinfo |  | READ | prints mode-controller tables | I help text |
| `mcon` | tool getmodeconf |  | READ | prints mode-controller tables | I help text |
| `mcon` | Set_CameraInfo / Set_CameraUserInfo / *_Simple | &lt;info&gt; &lt;val&gt; | SETTING | writes a setting | I help text |
| `mcon` | if camera_set | &lt;mode&gt; | SETTING | sets the shooting mode of the mode controller (1 P, 2 A, 3 S, 4 M): setting 43 and the settings that follow it (16, 24, 26, 108) and `mcon if camera_get2`, but not the mode dial state (prm tag 0x9954) that the start-up rebuilds the mode from: lab 2026-12-11 (myset-panel-14, a card script and a restart): 3 gave 43 = 5, and after the restart 43 = 3 again, dial 1; sdk api A21 kept P | V lab |
| `mcon` | if camera_start / camera_end | &lt;mode&gt; | RAM | starts or ends the camera mode | I help text |
| `mcon` | if load_mymode / load_custom | &lt;mode&gt; | SETTING | applies a shortcut Myset / custom reset | I help text |
| `mcon` | if save_mymode / clear_mymode / save_custom / clear_custom | &lt;mode&gt; | FLASH | writes or clears a Myset bank | I help text |
| `mcon` | if standard_reset / full_reset |  | FLASH | resets all settings | I help text |
| `sdk` | dbglvl | [N] | SHELL | SDK trace level | V lab |
| `sdk` | 1 | ... | U | not read | I help text |
| `sdk` | 2 | ... | U | not read | I help text |
| `sdk` | help | ... | U | not read | I help text |
| `sdk` | debug | ... | U | not read | I help text |
| `sdk` | dump | ... | U | not read | I help text |
| `sdk` | dbgall | ... | U | not read | I help text |
| `sdk` | dbgstate | ... | U | not read | I help text |
| `sdk` | dbgfw | ... | U | not read | I help text |
| `sdk` | power_info | ... | U | not read | I help text |
| `sdk` | canexec | ... | U | not read | I help text |
| `sdk` | mediastatus | ... | U | not read | I help text |
| `sdk` | showtimer | ... | U | not read | I help text |
| `sdk` | ca | ... | U | not read | I help text |
| `sdk` | dbgseq | ... | U | not read | I help text |
| `sdk` | dbgfunc | [&lt;id&gt; &lt;0\|1&gt;] | RAM | no arguments: prints the function list; with 2: sets a function-enable flag (0x7E987D3C) | V code 0x7E99ABD6 |
| `sdk` | dbgeyefi | ... | U | not read | I help text |
| `sdk` | dbgbm | ... | U | not read | I help text |
| `sdk` | dbgosd | ... | U | not read | I help text |
| `sdk` | dbgsys | ... | U | not read | I help text |
| `sdk` | olyapi_get | ... | U | not read | I help text |
| `sdk` | dbggrid | ... | U | not read | I help text |
| `sdk` | starttimer | ... | U | not read | I help text |
| `sdk` | stoptimer | ... | U | not read | I help text |
| `sdk` | shutdown | ... | STOP | power off or sleep | I help text |
| `sdk` | shutdown_api | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep_api | ... | STOP | power off or sleep | I help text |
| `sdk` | sleep_off | ... | STOP | power off or sleep | I help text |
| `sdk` | charge_sleep | ... | STOP | power off or sleep | I help text |
| `aud` | read_reg / status / log / get_mem / print / get_vol / get_dev |  | READ | from the help text | V lab (help) |
| `aud` | write_reg / reset / poweron / poweroff / video_on / video_off / video_on_wd / sin / play / sound / set_dev / wd |  | HW | from the help text | V lab (help) |
| `aud` | rec / ld_clear / ld_bgm / repeat / set_vol / debug |  | RAM | from the help text | V lab (help) |
| `aud` | cmdtest / test |  | U | from the help text | V lab (help) |
| `bc` | version / getprm / dbginfo |  | READ | from the help text | V lab (help) |
| `bc` | rst / trg / rq / com / exec / aexec / bps / test / setprm |  | HW | from the help text | V lab (help) |
| `bc` | debug_mode / log / mask |  | SHELL | from the help text | V lab (help) |
| `stbd` | state / qlog / size / fls_inf / adget |  | READ | from the help text | V lab (help) |
| `stbd` | con / coff / cpau / cres / cmn / cml / cset / manual / full / redeye / ext / expose / ill / emg / popup / adwait / rc_com |  | HW | from the help text | V lab (help) |
| `stbd` | init / set / prm / prm_h |  | RAM | from the help text | V lab (help) |
| `per` | adc / backup / ccdtemp / rtc gettime |  | READ | from the help text | V lab (help) |
| `per` | gio / pwm / clk / pcnt / adconv / timer / usf / rotate / hproc / ioe / ioec / acc / acc_adj / water / dbgport / sio / cpudma |  | HW | from the help text | V lab (help) |
| `per` | rtc settime |  | SETTING | from the help text | V lab (help) |
| `per` | dbgsup |  | RAM | from the help text | V lab (help) |
| `per` | slp / wdt |  | STOP | from the help text | V lab (help) |
| `usb` | dma / core / pipe0-6 / fifo0-6 / info |  | U | prints USB controller registers; reading a FIFO during a USB session may take data from it | V lab (help) |
| `flash` | addr / dump / log / partinfo / tnan ifread / ndread / stlread |  | READ | from the help text | V lab (help) |
| `flash` | running / speed / oly fmem / tnan ifwrite / iferase / ndwrite / nderase / stlwrite / stlformat |  | FLASH | from the help text | V lab (help) |
| `flash` | trace |  | SHELL | from the help text | V lab (help) |
| `sc` | heapshow / heaplist / timing show |  | READ | from the help text | V lab (help) |
| `sc` | timing start / stop / clear |  | SHELL | from the help text | V lab (help) |
| `cp` | (no help text) |  | U | from the help text | V lab |
| `sdet` | dbginfo |  | READ | from the help text | V lab (help) |
| `sdet` | exec / dbgscnmode / dbgscn / dbggyakkou / dbgaozora / dbghighsat / dbgnear / dbgupport |  | RAM | from the help text | V lab (help) |
| `mov` | get / os / dbginfo / img / gdisp / face / through / print |  | READ | from the help text | V lab (help) |
| `mov` | set / ansh / sdisp |  | RAM | from the help text | V lab (help) |
| `mov` | exec |  | HW | from the help text | V lab (help) |
| `mov` | w / dump / kdg |  | CARD | from the help text | V lab (help) |
| `movp` | info / history / meminfo / debugp |  | READ | from the help text | V lab (help) |
| `movp` | geti / thum / thums / prim / one1 / abort / resume / step / load / clear / area / video / aspect / ap / ab / asf / asb / astp / asbt / asc / ae |  | RAM | from the help text | V lab (help) |
| `movp` | dump |  | U | from the help text | V lab (help) |
| `osd` | dump / watch |  | READ | from the help text | V lab (help) |
| `osd` | exec / set |  | RAM | from the help text | V lab (help) |
| `mdet` | debug / reg / view_st / view_cor |  | READ | from the help text | V lab (help) |
| `mdet` | unit_init / unit_end / unit_status / ems / test |  | RAM | from the help text | V lab (help) |
| `face` | get / get_eye / dump / get_pos / prog |  | READ | from the help text | V lab (help) |
| `face` | start / stop / keep / reset / abort / setting / log / pt / load / set_pos / set_info / mdm / reg / tune_l / tune_g |  | RAM | from the help text | V lab (help) |
| `movc` | timer / exec |  | RAM | from the help text | V lab (help) |
| `bt` | (no output; PENPAL radio) |  | HW | from the help text | V lab |
| `obex` | (no output; PENPAL) |  | HW | from the help text | V lab |
| `acp` | (no output; PENPAL) |  | HW | from the help text | V lab |
| `md3d_dmp` | (prints its name only) |  | U | from the help text | V lab |
| `md3d_hi` | (prints its name only) |  | U | from the help text | V lab |
| `disp` | info / get / histogram |  | READ | from the help text | V lab (help) |
| `disp` | duty / gamma / lpf / bg / layer / crot / hd / buffer / alc / open / close / ContEvf / nora / swivel / sio / i2c |  | HW | from the help text | V lab (help) |
| `disp` | tp (boot_on writes the touch-panel firmware) |  | FLASH | from the help text | V lab (help) |
| `tpc` | (no output; the PTP core: info / ctrl / util) |  | U | from the help text | V lab |
| `efct` | (no output) |  | U | from the help text | V lab |
| `c3d` | (no output) |  | U | from the help text | V lab |
| `buff` | print / bprint / iprint / dump / addr |  | READ | from the help text | V lab (help) |
| `buff` | alloc / free / dalloc / dfree / stlmem |  | RAM | from the help text | V lab (help) |
| `buff` | trace / btrace / itrace |  | SHELL | from the help text | V lab (help) |
| `api` | show dbglvl |  | READ | from the help text | V lab (help) |
| `api` | dbglvl func\|prm\|all |  | SHELL | from the help text | V lab (help) |
| `api` | layer on\|off / dispif |  | RAM | from the help text | V lab (help) |
| `sync` | show upd / show lc |  | READ | from the help text | V lab (help) |
| `sync` | osd off / upd ... / lc ... |  | RAM | from the help text | V lab (help) |
| `spc` | cat / print_prm / read_config / chk_* |  | READ | from the help text | V lab (help) |
| `spc` | dbg / dbg_lv |  | SHELL | from the help text | V lab (help) |
| `spc` | init / set_state / set_connected |  | RAM | from the help text | V lab (help) |
| `spc` | connect / disconnect / isdio ... |  | HW | from the help text | V lab (help) |
| `spc` | write_mode / write_lock / write_ssid / write_key / write_config / remount / protect |  | CARD | from the help text | V lab (help) |
<!-- END GENERATED: cam-others -->

### The 636 `sdk api` commands

Every command is in [data/cam/sdk-api.tsv](../../data/cam/sdk-api.tsv) with its method, handler, usage text, emulator answer, and class. Most classes come from the method name, so read each row before relying on it. This generated table counts commands by group and API class.

<!-- BEGIN GENERATED: cam-sdk-groups -->
| Group | API class | Commands | QUERY | ACTION-SAFE | ACTION-DESTRUCTIVE | NEEDS-HARDWARE | DEAD | Allowed |
|---|---|---|---|---|---|---|---|---|
| `A` | CameraCommon | 40 | 17 | 11 | 4 | 8 | 0 | 11 |
| `B` | SettingController | 28 | 12 | 10 | 6 | 0 | 0 | 4 |
| `C` | BackGroundCtrl | 5 | 1 | 4 | 0 | 0 | 0 | 0 |
| `D` | SoundCtrl | 11 | 3 | 3 | 5 | 0 | 0 | 0 |
| `E` | DateCtrl | 7 | 6 | 1 | 0 | 0 | 0 | 1 |
| `F` | MediaCtrl | 20 | 13 | 3 | 4 | 0 | 0 | 7 |
| `G` | PixelMapping | 2 | 1 | 0 | 1 | 0 | 0 | 0 |
| `H` | ModeCheck | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `I` | PowerSupplyControl | 2 | 1 | 1 | 0 | 0 | 0 | 0 |
| `J` | LevelCtrl | 5 | 0 | 0 | 2 | 3 | 0 | 0 |
| `K` | KeyCtrl | 9 | 1 | 7 | 1 | 0 | 0 | 0 |
| `L` | TouchPanel | 5 | 0 | 0 | 0 | 5 | 0 | 0 |
| `M` | Shooting | 94 | 32 | 38 | 4 | 20 | 0 | 13 |
| `N` | PlayCommon | 18 | 11 | 3 | 4 | 0 | 0 | 0 |
| `O` | PlaySingleFrame | 28 | 7 | 17 | 3 | 1 | 0 | 0 |
| `P` | PlayIndex | 14 | 6 | 7 | 1 | 0 | 0 | 0 |
| `Q` | PlaySelect | 9 | 4 | 5 | 0 | 0 | 0 | 0 |
| `R` | PlayMovie | 10 | 0 | 10 | 0 | 0 | 0 | 0 |
| `S` | PlayRecord | 5 | 1 | 3 | 1 | 0 | 0 | 0 |
| `T` | ReservePrint | 15 | 4 | 9 | 2 | 0 | 0 | 0 |
| `U` | PlaySlideShow | 8 | 1 | 7 | 0 | 0 | 0 | 0 |
| `V` | PlaySound | 4 | 0 | 4 | 0 | 0 | 0 | 0 |
| `W` | PlayCalendar | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| `X` | PlayLightBox | 15 | 4 | 7 | 4 | 0 | 0 | 0 |
| `Y` | EditResize | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `Z` | EditTrimming | 8 | 2 | 5 | 1 | 0 | 0 | 0 |
| `a` | EditAspect | 7 | 2 | 4 | 1 | 0 | 0 | 0 |
| `b` | EditColor | 5 | 1 | 3 | 1 | 0 | 0 | 0 |
| `c` | EditRedEyeAdjust | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `d` | EditShadowAdjust | 4 | 1 | 2 | 1 | 0 | 0 | 0 |
| `e` | EditBeautyAdjust | 6 | 1 | 3 | 2 | 0 | 0 | 0 |
| `f` | EditRaw | 10 | 1 | 6 | 3 | 0 | 0 | 0 |
| `g` | EditImageOverlay | 14 | 5 | 8 | 1 | 0 | 0 | 0 |
| `h` | SelectOverlay | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| `i` | SelfAdjust | 14 | 10 | 2 | 2 | 0 | 0 | 0 |
| `j` | LifeTest | 4 | 2 | 1 | 1 | 0 | 0 | 0 |
| `k` | not printed | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| `l` | Maintenance | 12 | 9 | 0 | 3 | 0 | 0 | 6 |
| `m` | EasyPrint | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| `n` | CustomPrint | 34 | 0 | 0 | 0 | 34 | 0 | 0 |
| `o` | DeviceLink | 4 | 2 | 2 | 0 | 0 | 0 | 0 |
| `p` | Bluetooth | 34 | 0 | 0 | 0 | 34 | 0 | 0 |
| `q` | SystemCommon | 55 | 0 | 30 | 18 | 0 | 7 | 0 |
| `r` | OSDControl | 21 | 1 | 15 | 5 | 0 | 0 | 0 |
| `s` | OSDEffect | 3 | 0 | 3 | 0 | 0 | 0 | 0 |
| `t` | FlashAir | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
<!-- END GENERATED: cam-sdk-groups -->

## Safety

`epm2mod camera` validates every line before opening a USB session, and if a line is refused, nothing is sent. Before a run, any `{NAME}` that a `recall` step reads from the state store is filled in and checked in full. Any `{NAME}` that a `save` step sets during the run is checked against the denylist and must match the allowlist for some allowed value. Each line is checked in full again after substitution, and if that check fails, the run stops at that line (earlier lines were already sent).

`allow.json` is the allowlist, and `family.tsv` is the list of every shell sub-command with its class. Three guards apply in order:

1. **Computer denylist** (`NEVER` in `cli/src/epm2mod/camshell.py`). Always overrides the allowlist.
2. **Allowlist** ([data/cam/allow.json](../../data/cam/allow.json)). Every line must match a pattern whose rules depend on its class:
   - **READ and SHELL** lines are read-only and accept any argument matching their pattern (`app Get_CameraInfo` accepts 736 `info_ids`, and `file cd` accepts only `/`).
   - **SETTING, KEY, and CARD** lines modify state and accept only emulator-validated values or values read back from the same camera earlier in the run. `file memdump` allows only fixed lengths inside validated RAM ranges. Screen capture dumps (`EPM2S1A.BIN` to `EPM2S9H.BIN`) are allowed in card scripts and over MTP, and refused in USB mode Storage ([camera scripts](../dev/camera-scripts.md#copy-the-screen-to-the-card)).
3. **PTP guard.** Allows only `OpenSession`, `CloseSession`, op `0x902B` (`15`, `1`), and op `0x902A` (`47`).

Guard state resets per run so a second run in the same session can write a second memory dump. Magnify (`key 10`), and playback through `app key q` or `app evstat`, are on the denylist because they stopped the emulator shell. The playback key's own lines, `ui key skey 135 0` and `ui key skey 135 1`, are allowed.

The guard also refuses `ui key skey 1024 1`. Key code 1024 is the level of the USB cable. When this line was sent in playback with the cable in, the camera dropped off USB and froze until its battery was taken out (camera, webcam-17, 2026-12-26). The emulator doesn't show this.

The guard checks single lines rather than sequences, so a sequence of allowed keys can still walk camera menus and change any setting or write a card file. The card runner adds its own refusals on top of `epm2mod camera`. It refuses values read earlier in the run (allowing only values in `settings`), refuses `file memdump` (except screen captures), refuses keys other than shutter halves and Fn, and writes to its own flag.

The computer denylist is generated from `NEVER` (a "Myset" is one of four saved sets of settings):

<!-- BEGIN GENERATED: cam-never -->
| Refused lines (regular expression) | Why |
|---|---|
| `^file (memload\|mount\|umount\|format\|rm\|rmdir\|mkdir\|chmod\|perf\|chdev)\b` | memload copies a card file into any RAM address with no check; the others format the card, remove or change files and folders, unmount the card or switch the medium |
| `^file memdump(?! EPM2MEM\.BIN [0-9a-f]{8} \d{1,4}\Z)(?! EPM2S[1-9][A-I]\.BIN [0-9a-f]{8} \d{3,7}\Z)` | memdump writes a card file and replaces a file of the same name; only the forms of the allow-list are sent |
| `^(rec (write\|dump)\|play (yc\|load))\b` | rec writes memory or image data to card files; play decodes or loads a picture into raw memory addresses |
| `^sdk api (F07\|F10\|N10\|O14\|B12\|B13\|B19\|B20\|G01\|J05\|i0[12]\|j01\|k0[12]\|l09\|l1[01]\|A0[12]\|q)` | F07 formats the card, F10, N10 and O14 erase pictures, B12 and B13 reset the settings, B19 and B20 overwrite a Myset, G01 runs pixel mapping, J05 calibrates the level, i01 and i02 run a self adjustment, j01 starts the life test, k01 and k02 store or erase a BASIC script in flash, l09 clears the damage record, l10 and l11 update the firmware, A01 never gives the shell back, A02 powers off, the q group drives tasks, timers and raw memory copies |
| `^prm (setval\|setstr\|set_def\|clear\|psave(?! 8\Z)\|pload\|erase\|fmem)` | writes, clears, erases or reloads the parameter stores; some of them are kept in flash (only `prm psave 8`, the power-off save of the MODE bank, is allowed) |
| `^flash` | reads and writes the flash memory that holds the firmware and the stored settings |
| `^:` | a bare colon switches the console to the S_SHELL pass-through, outside the guarded shell |
| `^(bas\|shell\|pwr off\|pwr standby)\b` | bas stores BASIC programs in flash; shell enters the memory monitor and does not give the prompt back; pwr off and pwr standby stop the camera |
| `^mcon if (standard_reset\|full_reset\|save_\|clear_)` | resets all settings, or writes or clears a Myset bank |
| `^(app key (zu\|q)\|ui key skey 10 [01]\|app evstat 20[01]00(0a\|87))\Z` | playback through app key q or evstat faulted the lab, so the next line got no prompt; magnify (key 10) after playback stopped the lab's shell (the playback key's own two lines, ui key skey 135 0 and 1, are an allow-list entry with their camera record) |
<!-- END GENERATED: cam-never -->

### Adding a command

Follow these steps to test a new command in the emulator and add it to the allowlist:

1. Find the command in `epm2mod camera commands --search WORD`. Run it in a fresh emulator boot, and verify the prompt returns, `app tool getmodeinfo` is unchanged, and nothing was written to the card.
2. Add its class, evidence, and `tool_line` in [data/cam/family.tsv](../../data/cam/family.tsv). Only `READ`, `SHELL`, `SETTING`, and `KEY` rows qualify (plus the allowed `memdump` forms).
3. Add an entry to `lines` in `data/cam/allow.json` with all required fields below, set the command's status in `data/cam/shell-status.tsv` to `allowed`, and run `uv run epm2mod repo generate`.
4. Test it on the camera in a single-line script first. If it stops responding on hardware, mark it class `HANG` in `family.tsv`, remove it from `allow.json`, and add it to the refused tests in `cli/tests/component/test_camshell.py`.

Required fields for each entry in `allow.json`:

| Field | Contents |
|---|---|
| `line` | Pattern with placeholders from `camshell.placeholders` (such as `<info>`) |
| `class` | `READ`, `SHELL`, `SETTING`, `KEY`, or `CARD` |
| `what`, `evidence` | Effect and evidence matching `family.tsv` |
| `args` | List of `name`, `type`, and `range` |
| `why` | What the firmware uses the command for, or `"unknown"` |
| `use` | When to use it in this project, or `"unknown"` |
| `output` | What it prints |
| `example`, `example_source` | Short sample output and `"camera"` or `"lab"` with date |

### Replay a script in the emulator

Use `labreplay.py` to preview a script for `camera run` in the emulator before running it on hardware. Check it first with `uv run epm2mod camera run /path/to/script.txt --dry-run`. The replay needs the emulator (`uv run epm2mod repo init`), a P-mode state from `emulator/mkstate`, and a card folder with the test RAW from `emulator/testraw/`:

```sh
export E101_STATE=/path/to/state-p.json E101_CARD=/path/to/card E101_RTC=2026-12-07T12:00:00
uv run python experiments/2026-12-07-sdk-api/scripts/labreplay.py /path/to/script.txt /path/to/script-lab.txt
```

The emulator has no lens, sensor, or USB, so battery and counters return constants.

## How the shell works

This section explains how the shell works underneath for developers who change `epm2mod camera`.

The shell is `U_SHELL`, Olympus's name for its internal command interpreter. It reads one line of text and dispatches on the first word across 54 command families (listed by `help` on camera). Each family contains sub-commands such as `app` (application settings and key events), `prm` (parameter store), `file` (SD card I/O), and `sdk` (SDK wrappers).

`sdk api` exposes 636 thin wrappers across 45 API groups (`A21`, `l06`). Each wrapper parses decimal arguments, calls one API object method, and prints the result. Because the GUI calls the same objects, `sdk api l06` reads counters through the camera's own code (verified for five wrappers, inferred for the rest).

The USB interface is the factory PTP (the Picture Transfer Protocol, which cameras use over USB) responder `ADJ`, which has no password or setting gate (code). A command reaches `U_SHELL` through five paths. The drawing shows the ones that Olympus's firmware and the card runner use:

```text
 computer: epm2mod camera ─┐
                        │ USB, camera in USB mode Storage
                        │ PTP inside Olympus SCSI commands 0xC0-0xC4
                        ▼
                 ADJ (factory PTP responder)
                 op 0x902B sub-op 15: run a line ──┐
                 op 0x902A sub-op 47: read text ◄┐ │
                                                 │ ▼
 emulator: sdkrun.mjs ──── serial console ───► U_SHELL parser (0x7E503CB7)
 card runner: EPM2CMD.BIN ─ card script ─────►   │ app  prm  file  lens  pwr  sdk api ...
                                                 │
                                   16 KiB capture of the console text
```

1. **USB Storage mode (camera).** The computer wraps PTP operations inside Olympus SCSI vendor commands `0xC0` to `0xC4`. `OpenSession` opens the session. Op `0x902B` (parameters `15` and `1`) runs one line up to 127 characters and captures output. Op `0x902A` (parameter `47`) reads up to 16,383 bytes back. `CloseSession` ends the session.
2. **Emulator.** `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` sends lines to the emulator serial console.
3. **Serial UART (code).** The firmware reads a hardware console port (board pads unknown).
4. **USB mode MTP (camera).** EPM2Mod builds with the USB operations (`usb-tools-5` and later) answer ops `0x902B` and `0x902A` on the camera's still-image interface, with no SCSI wrapper.
5. **Card runner (camera).** Custom Menu J → **Run Custom Script** executes compiled scripts from `EPM2CMD.BIN` ([camera scripts](../dev/camera-scripts.md)).

For background research, see [experiments/2026-12-07-sdk-api/NOTES.md](../../experiments/2026-12-07-sdk-api/NOTES.md).

### What works in USB mode Storage

This table summarizes what succeeds and what fails when the camera is connected in USB mode Storage:

| Over USB Storage | Result | Evidence |
|---|---|---|
| Run a shell line and read its answer | Yes | Camera |
| Read and set a setting by info ID | Yes (ISO set to 200 and back) | Camera (camera-1) |
| Read counters, versions, battery, tasks, settings table | Yes | Camera (camera-2) |
| Read memory (`file memdump` + `file rawread`) | Yes | Camera (camera-2) |
| Read lens identity (ID, serial, firmware) | Yes | Camera (camera-3) |
| List card files (`file ls -l`) | Yes | Camera |
| Press keys | No (`app key m` had no effect) | Camera (camera-1) |
| Take photos | No (card unmounted and no PTP capture op) | Camera and code |
| Read lens data block (`lens data lens 255`) | No (USB timeout) | Camera (camera-3) |
| Print more than 16 KiB (`app show modeinfo`) | No (USB timeout) | Camera (camera-2) |
| Copy a file | No (no PTP file read on this route; card disk can mount again after the session) | Code; mount inferred |

In USB Storage mode, the host computer owns the card so the camera application sees `MOUNT_STATE_UNMOUNTED` and 0 shots left (camera). The shell can still access the card through its own filesystem layer.

For USB mode MTP, see [USB modes](../dev/camera-automation.md#usb-modes).

## Open questions and limits

These known gaps and hardware limits apply to the shell and `epm2mod camera`:

- Why `lens data lens <n>` stops responding is unknown.
- `file ls -l` has no output cap. At about 56 bytes per entry, a folder with 290 or more files exceeds the 16 KiB capture (inferred). Whether it truncates or times out is unknown.
- `app show modeinfo` prints about 36 KB and times out over USB (class `HANG`).
- Settings written with `app Set_CameraInfo` alone reset on the next mode change (emulator). Whether writing both Set commands persists across power-off is inferred.
- Asynchronous SDK calls return `API_ERROR_UNRESPONSIVE` in the emulator and are untested on hardware.
- SDK setting IDs (`sdk api B02`) do not map directly to `info_ids` (an `info_id` is a setting's number, and the mapping is unknown).
- In Olympus's firmware, `ADJ` answers only in connection types 0, 5, and 6 (code). MTP is type 4, so the shell needs an EPM2Mod build there.
