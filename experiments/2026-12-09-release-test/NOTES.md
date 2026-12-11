# Release test: two camera scripts for the release candidate (2026-12-09)

The release ships myset-panel-6 with the card runner. This test runs every feature since v2026.11.30 that a script
can check, on the release candidate itself, in three runs after one flash. The criterion ids are those of the plan
`docs/release-tests/myset-panel-6.md` (branch `feat/cli-groups`). The sheet with the owner's steps is local:
`build/release-test/SHEET.md`. Evidence labels: lab (the emulator), camera, code.

## 1. What is where

| File | What |
|---|---|
| `scripts/release-1.src` | Run 1: myset-panel-6's camera script with stop 6 held 10 s and Fn Function set before stop 6. 2047 B compiled, the limit is 2048, so nothing more fits |
| `scripts/release-2.src` | Run 2: the Myset button, the rows, Preset MF, ISO LOW, the new films. 1002 B compiled |
| `scripts/release-3.src` | Run 3: playback, after its `camera-only` line (section 5). 703 B compiled, 558 B of them camera only |
| `scripts/release_check.py` | The host checks: one `PASS ID` or `FAIL ID` line per criterion, as `script read` prints them |
| `host/arm-1.txt` to `host/arm-3.txt`, `host/after.txt` | The cable scripts. The arm scripts read the shutter count and the settings table before they arm; the after script reads both again |
| `expected.json` | What each run may change: settings, shutter count, pictures, dump files |

The release look pack (`epm2mod films set`): ART1 Portra 400, ART2 Velvia, ART4 Gold 200, ART5 Superia 400 (as
myset-panel-6's, so run 1's B50 names stay right), ART6 Nostalgic Neg., ART7 Classic Neg., ART8 Bleach Bypass. sha256
`fa7d950a43149ba061e715e9bb2e1407a75d4ad5d28878bb9f9a6c0bb69ea199`.

## 2. Coverage, one line per spec added since v2026.11.30

| Spec | Criteria | How |
|---|---|---|
| `card-runner-2` (to `card-runner-10`) | PRE, and every other script criterion | Both runs end with status 0 |
| `custom-menu-rows-7` (to `-9`) | C1, HLP, STK | C1: the row is switched On at its place. HLP: stop 6, 10 s on the row, the menu planes equal the emulator replay's in every pixel. STK: stop 7, Button Function, the same |
| `card-looks-10` (the help sentence) | HLP | As above |
| `iso-low` | ISO | Run 2: ISO LOW (`set 6 1280`), the `iso_set` event (lab), one ART BKT shot: `iso_frame` with Sv 0x0500 on four frames (camera), every JPEG has EXIF ISO 100 (host) |
| `iso-low-play` | ISOP | Run 3, camera only: one RAW at ISO LOW; in playback three INFO presses pass the information display; the `iso_playback` event with ISO 100 (the script). Stops 1 to 3 dump the playback screens for the record, with no comparison |
| `myset-button-2` | FN, REC, FNF, BTN, MOV | FN: Fn to Myset1, `myset_press` on and off, the values back. REC: the record button (◉ Function) set to Myset1 by its picker, `press.key == 0x22`, on and off, set back to its value from before. FNF: Myset1 on, Fn Function to Live Guide: `myset_check` and the mode from before. BTN: run 1. **MOV not covered** (section 4) |
| `myset-coverage` | ROWS, DROP | ROWS: Myset1 saved with Peaking White and Preset MF distance 1m, outside Red and 2m: with Fn on both read the Myset's, after it the outside values; the other four rows read their saved values. DROP: Picture Mode changed to ART2 inside Myset1 reads ART1 the next time Myset1 is on. Only two of the six rows have values a script may set (Peaking and Preset MF distance), so only those two differ in and out |
| `myset-log-2` | FN, ROWS | The `myset_press`, `myset_save`, `myset_check` events |
| `myset-modescreen-2` (to `-3`) | C2 to C8, C11, PNL, GRB, BTN | Run 1, as on myset-panel-6 |
| `artbkt-names` | B50, LOOK | Run 1: the four bracket names (`bkt_name`). Run 2: the three new films' first words in `bkt_name` (camera), and the exact names in the JPEGs' ImageDescription (host) |
| `raw-edit-film-name` | RAW | Run 3, camera only: Custom1's Picture Mode set to ART6 (setting 509 = 105), RAW Data Edit with Custom1: the `iso_frame_tone` record of a RAW development (script), and the one JPEG's ImageDescription is exactly `Nostalgic Neg.` (host) |
| `snap-focus`, `snap-menu` | PMF | Run 2: `get 451 == 0` (2m) outside the Myset; Fn Function to Preset MF by its picker (`get 47 == 621`); one press: the focus mode in use (setting 25) reads MF and `snap_drive` is written (camera); stop 8 dumps live view; the second press: setting 25 and AF Mode as before. The label's picture is not compared: the emulator has no lens and shows `PreMF: no lens` |
| `log-menu-4` | LINES, GATE | Run 1, as on myset-panel-6. The `pk_stats` count depends on the scene; the bound stays 10 or more in 30 s (myset-panel-4: 38, myset-panel-6: 40) |

Invariance (owner, 2026-12-09, "making sure that other things do not change"), host checks over both runs:

| Id | Check |
|---|---|
| SHUT | The shutter count (`sdk api l06`, RELEASE) read by the arm and by the after script rises by 1 per run: runs 1 and 2 take one ART BKT shot each, run 3 one RAW: one exposure per run |
| SETS | Every info id of `app tool getmodeinfo` whose values differ between the arm's and the after script's table is in `expected.json`. A write of the value an id already holds is no change, so the check is "no undeclared change", not "every declared id changed" |
| CARD | Card lists (`SIZE PATH`, macOS's hidden files left out) before the arm and after the run: nothing deleted; written only EPM2LOG.BIN, EPM2MEM.BIN (the arm's label read), the run's dumps, and under DCIM 5 JPEGs (run 1), 4 (run 2) or 1 (run 3, the development), and at most one ORF (run 3: its RAW) |
| LOG | One session holds `cmd_start`; it has one `boot` record, no `fw_error` but the two stock DMA codes 0x19000C02 and 0x19000C03 (every start, also on myset-panel-6), and the decoded text has no `gap` marker |

The declared settings of `expected.json` are the ids the scripts write with `set`, 48 (the record button's function,
written by its picker), 25, 57 and 78 (changed with them in the emulator replays), and the cable scripts' 82, 447 and
448. Ids that only the camera changes (counters of a shot, for example) are unknown until the first run: SETS then
names them, and they are added here with the reason.

## 3. Lab results (myset-panel-6, Disable IBIS image `c544b591…`)

| Check | Result |
|---|---|
| `script.py check release-1.src` | exit 0, PASS: 413 operations, 2047 B, three runs end 0 |
| `script.py check release-2.src` | exit 0, PASS: 288 operations, 1002 B, three runs end 0 |
| `epm2mod cam run --dry-run` of the three cable scripts | exit 0 each |
| `release_check.py --selftest` | ok |
| `release_check.py` on myset-panel-6's camera dumps of stops 6 and 7 against release-1's replay | STK PASS (0 pixels differ: Fn reads My1 in both); HLP FAIL, 59,761 pixels in (217, 126)-(676, 467): the camera's dump at 3.5 s has no help box, the replay at 10 s has it |
| `cli/tests/test_camshell.py` | 59 tests OK, after two tests that used 1280 as an unlisted ISO value took 1300 |
| `epm2mod generate --check` | up to date |

New allow-list values, with their lab evidence (`data/cam/allow.json`):

| Setting | Values | Evidence |
|---|---|---|
| 6 ISO | 1280 (LOW) | lab: the live control's ISO, one step right of AUTO, wrote 1280 (exploration e1, `get 6`) |
| 451 Preset MF distance | 0 (2m), 1 (2.5m), 6 (1m) | lab: the row's picker, one down, three up, two down, each OK, wrote 1, 6, 0 (exploration e3) |

Menu facts the explorations found (lab, three starts each):

- A picker opens on the current value and wraps at both ends. A walk is therefore relative to the value it opens on:
  each walk starts from a value the script set, or (the record button) from the camera's REC, which myset-panel-6's
  Button Function dump shows on this camera.
- Fn Function picker from Myset1, down: Myset2, Myset3, Myset4, Backlit LCD, ⊞/◉, Exposure, Live Guide (7), Preset MF
  (8), Digital Tele-converter, Magnify, HDR BKT, ISO, WB, Off, then AEL/AFL. Up from Myset1: RAW, MF, Home, AF Area
  Select, Preview, AEL/AFL.
- ◉ Function picker from REC, down: Preview, One Touch WB, AF Area Select, Home, MF, RAW, Test Picture, Myset1 (8),
  Myset2 (9). Setting 48 is ◉ Function: 44 is REC, 2263 Myset1 (lab).
- From Custom Menu A's rows, two MENU presses return to live view; from Button Function, three.
- From live view, the top menu needs about 3 s before its keys move the cursor (`wait 3` after MENU); with no wait
  the keys went to live view (e1).
- The movie place on the top menu is five places right of P/A/S/M; OK there gives GUI state 0x5300; setting 43 does
  not change in movie mode.
- The focus mode in use is setting 25 (as LINES reads it); AF Mode (291) does not change when Preset MF switches to MF.

## 4. Not covered, and why

- **MOV (Fn in movie mode): a defect.** In the lab, with Fn Function Myset1, one press of Fn in movie mode stops the
  GUI: no event for any later key (MENU, INFO, Fn), and the emulator camera does not start again after the run
  (exploration e4, three starts). With Fn Function AEL/AFL the same press gives its events and MENU opens the top
  menu (exploration e5). So the press reaches something in the Myset path that the stock function does not. The
  myset-button-4 notes record only that such a press writes no `myset_press` record; nobody pressed a key after it.
  On the camera this is unknown. MOV stays out of the script, because the check refuses a script after which the
  camera does not start. **Recommendation: find the cause in the lab before the release;** a user who presses Fn in
  movie mode with Fn set to a Myset may have to take the battery out.
- **The Myset stays on after a restart:** the runner cannot switch the camera off; the camera test of 2026-12-07
  stands (`docs/camera-log/2026-12-06-myset-button-4.md`).
- **The help box on the camera:** the runner cannot wait on a state, so stop 6 waits 10 s. On myset-panel-6 the box
  was not open 3.5 s after the last key (0.6 s of pace plus 3.5 s). Why the camera is slower than the lab is unknown.
  If HLP fails at 10 s too, the next probe is a byte of the help state (the controller's data slot 99 holds "help
  line shown", NOTES of myset-panel section 2) dumped with `file memdump EPM2MEM.BIN`.

## 5. Run 3 and the `camera-only` line (coordinator, 2026-12-09)

The playback key faults the emulator, so `script.py check` could not pass a script with it. A source may now hold one
line `camera-only "REASON"`, as the first line of a step (`gen/card-runner/source.py`). The check then:

- compiles the whole file for the card, as before;
- replays in the emulator, from the three starts, only the operations before the line: the same bytes up to there, so
  the offsets of the records are the same, and every end-of-run check (restart, settings, card files, screens of the
  two starts) applies to that part;
- makes every expect from that step on a `camera` one;
- lets a shell line press the playback key (`ui key skey 135 0` and `1`, `PLAYBACK` in `script.py`) only after the
  line. Before it, and in a source without it, the guard refuses the key as before. The camera's deny-list applies to
  the whole file; the playback key is not on it. Tests: `cli/tests/test_gen_card_runner.py`,
  `test_playback_only_after_camera_only`.

The check prints the part it does not replay: `camera-only from line 44 (...): 44 operations, 558 B not replayed`.

**The keys of run 3's camera part** come from the playback harness `emulator/boot/artbkt.mjs` (stand-ins for the
image engine, a test RAW on the card), run on myset-panel-6's Disable IBIS image with the release look pack:

| Keys | Screen (harness) |
|---|---|
| playback | the RAW |
| OK | the menu RAW: RAW Data Edit (highlighted), Image Overlay, Protect, voice, Rotate, print order |
| OK | RAW Data Edit: Current (highlighted), Custom1, Custom2, ART BKT, No |
| DOWN, RIGHT | Custom1's settings column; its Picture Mode item shows Custom1's Picture Mode |
| OK | Yes / No, Yes highlighted |
| OK | the development; then Reset / No, Reset highlighted |
| DOWN, OK | No: back to playback |

With Custom1's Picture Mode at ART6 the harness wrote one JPEG whose ImageDescription is `Nostalgic Neg.`. Not run in
the harness: the INFO presses before OK (run 3 presses INFO three times to pass the information display), and the
playback key to leave playback.

Custom1's Picture Mode, from the harness's log of every setting write: on the strip, each step writes tag 0xDF31 (and
0xDF41, the companion); from Natural, RIGHT ten times wrote 3, 4, 5, 6, 100, 101, 102, 103, 111, 105 (ART1 to ART6
with the look pack; ART5 holds 111). The strip wraps (from Natural, LEFT twenty times ended on Vivid, a list of 19), so
a walk from an unknown value is not repeatable: run 3 sets the value. Infos 509 and 510 are tag 0xDF31 [0] and [1],
511 and 512 tag 0xDF41 (`experiments/2026-11-08-feature-map/audit/claims-A10-1.md`); that 509 is Custom1 is inferred
from the index, and run 3's RAW checks it.

Image quality is setting 10: LN 1 (the lab's start value), RAW 4 (Shooting Menu 1, the quality row, Still Picture,
two up from LN, OK: `get 10` read 4; exploration e7). The live control opens on the item used last (WB in one lab
state, drive in another), so the scripts use Shooting Menu 1's values and `set`.

New allow-list values: 10 (1, 4), 509 (105), 511 (0), each with this evidence.

## 6. Set to myset-panel-7 (2026-12-09)

The release ships myset-panel-7: myset-panel-6 with `lv-closeup-texts`, which gives the row LV Close Up Mode of Custom
Menu D its own name and help again. `epm2mod release` makes a release candidate only from a camera-tested pinned build,
so these three runs on myset-panel-7 (Disable IBIS `4e7204f4…`) are its camera test; the release candidate is that
build with the release's date as its label. The script commands now live in `epm2mod script` (the `camera-only` marker
and `--looks` moved with them). On the desktop, `epm2mod script stage … --build myset-panel-7 --disable-ibis --looks
EPM2LOOK.BIN` passed for all three from the three starts, with the same files as for myset-panel-6 (the stamp is the
same): release-1 2047 B `a2a48fc2…`, release-2 1070 B `82f548d1…` (with MOV), release-3 703 B `fc7b1fa5…` (camera-only
from line 44). The emulator's screen dumps of run 1 equal those of myset-panel-6 byte for byte; the references in
`build/release-test/lab/` are the myset-panel-7 runs.

## 7. Set to myset-panel-12: TCH, a touch on the Myset rows (2026-12-10, camera only)

myset-panel-12 is myset-panel-11 with `myset-touch` (`experiments/2026-12-10-myset-touch/NOTES.md`): a touch on a
Myset row of the mode screen loads that row's Myset. The runner cannot touch the screen, so TCH is a hand check after
run 3, read from the same EPM2LOG.BIN with `epm2mod log`. Before it: Custom Menu, B. Button/Dial, Mysets for iAUTO:
On; Custom Menu, J. Utility, Touch Screen Settings: On; Debug Log On (as in the runs). Run 1 leaves Myset1 to Myset4
saved.

| Tap | Where | Expected on the camera | Expected in the log |
|---|---|---|---|
| 1 | MENU; ▶ until the four rows My1 to My4 show on the place of iAUTO; tap **My3** | live view with My3 | `myset_touch` result picked, code 42, rows 4, cell 2, mode 18; then `myset_screen` choice, mode 18 |
| 2 | MENU; tap **P** | live view in P, no My badge | `myset_touch` result other_place, code 45; `myset_screen` choice, mode 9 |
| 3 | MENU; the cursor is on P and the label My3 stands over iAUTO; tap **the label** | live view with My3 | `myset_touch` result elsewhere, code 42, mode 18; `myset_screen` choice, mode 18. Then MENU, tap P to leave |

TCH passes when the three taps give these screens and records. If tap 2 does nothing as well, the touch screen is
off or the screen takes no touch: that is not this fix's fault, and the log has no `myset_touch` record.

## 8. Set to myset-panel-13: TCH with the label, in two phases (2026-12-10)

myset-panel-13 is myset-panel-12 with `myset-label`: the label over iAUTO names the Myset that is on, and with none on
it is hidden so the picture's iAUTO shows (`experiments/2026-12-10-myset-touch/NOTES.md` section 5). The camera run
has two phases, so that SETS of run 1 stays apart from what the taps change:

1. Run 1 as before: arm (`host/arm-1.txt`), the run, plug in, `host/after.txt`.
2. TCH with the cable out: the setup and the three taps of section 7, then one more MENU (expected: the label over
   iAUTO is gone, since tap 3's MENU, tap P left Myset3). Plug in, `host/after-taps.txt` (the same reads as
   `after.txt`).

Added log criteria: after tap 1 (My3 on) the next MENU writes `myset_label` shown 1, mode 18; after the final MENU
`myset_label` shown 0. Loading and leaving a Myset writes Myset bank 0 (the settings from before it; NOTES of
myset-touch section 6), so the taps' SETS may list ids of that bank; banks 1 to 8 must not change.

## 9. Set to myset-panel-14: TCH and LIST, the taps with the cursor elsewhere (2026-12-10)

myset-panel-14 is myset-panel-13 with `myset-list`: the place of iAUTO shows the saved Mysets at every cursor place,
the Myset that is on is marked, and a touch on a row loads it from any cursor place
(`experiments/2026-12-10-myset-touch/NOTES.md` section 7). The flow is as in section 8: run 1, after, then the taps
with the cable out, then after-taps. Before the taps the camera is switched off and on, so the screen opens as a user
finds it. Run 1 leaves Myset1 to Myset4 saved, Mysets for iAUTO On, Touch Screen Settings On and Debug Log On.

| Tap | Where | Expected on the camera | Expected in the log |
|---|---|---|---|
| 1 | MENU | the cursor on the shooting mode; My1 to My4 in the place of iAUTO, dark gray, no row pale | `myset_list` entry not 3, mode of the shooting mode |
| | tap **My3** | live view with My3 | `myset_touch` picked, cell 2, mode 18; `myset_screen` choice 18; `myset_mode` dial 55 |
| 2 | MENU | My3 pale, the others dark | `myset_list` mode 18, entry not 3 |
| | tap **My2** | live view with My2 | `myset_touch` picked, cell 1, mode 17; choice 17; `myset_mode` dial 54 |
| 3 | MENU; tap **My2** (pale) | live view with My2 | `myset_touch` picked, cell 1, mode 17; choice 17; no `myset_mode` (lab: nothing is loaded again) |
| 4 | MENU; tap **P** | live view in P, no My badge | `myset_touch` other_place, code 45; choice 9; `myset_mode` dial 1 |
| 5 | MENU | My1 to My4 dark, no row pale; shutter button halfway | `myset_list` mode 9, entry not 3 |

LIST (`release_check.py --list EPM2LOG.BIN`) and TCH (`--tch`) read the log of run 1 and the taps.
