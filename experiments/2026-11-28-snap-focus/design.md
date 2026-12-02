# Snap Focus: design and acceptance criteria (2026-11-28)

Labels: **V** = verified (firmware bytes, emulator run, manual text), **I** = inferred, **U** = unknown.
Addresses are runtime addresses of E-PM2 firmware 1.6, block 0. "Segment" is the load segment of
`emulator/hookcheck.py`.

## 1. Goal

A focus mode like the Ricoh GR's Snap: the lens goes to a preset distance and the half-press does not focus, so a
street photographer can shoot at once with a known zone of sharpness. The owner agreed to this design on 2026-11-28,
with one constraint: the feature is riskier than a menu change, so it is **Off by default**. The Fn button keeps its
stock function until the user assigns Snap to it.

## 2. The design

| Part | What it does |
|---|---|
| Switch | Button Function → Fn Function gets a new entry **Snap**, next to MF. Fn toggles Snap on and off, as Fn = MF toggles MF |
| In Snap | The lens drives to the stored distance; the half-press does not focus |
| Distance picker | In Snap, ◀ opens a picker: 1, 1.5, 2, 2.5, 3.5, 5 m, ∞ and **H** (hyperfocal for the current aperture and focal length). Set with the focus ring or ▲▼, then OK |
| Touch | A touch on the screen focuses (AF) and shoots once, without leaving Snap |
| Live view | Shows the distance and the zone of sharpness, e.g. `SNAP 2.5 m · 1.3 m–∞` |
| Settings | One Custom Menu row **Snap Focus**: distance, unit (m / ft), distance display (On / Off / Snap only) |
| Return | After power-on, playback and a lens change, the lens drives back to the snap distance |
| Not in scope | Full Press Snap (the GR's quick full press that skips AF) |

### 2.1 Firmware basis

| Fact | Address | Label |
|---|---|---|
| The lens state `lens_info_get(0)`; 0 when no lens answers (a lens without contacts) | 0x7E51FD09 (segment 1), state 0x604F657C | V |
| The focus distance `obj_dst`, u32, written by the status parsers as the packet's u16 × 5 (0xFFFF → −1). Olympus and Panasonic replies both fill it | 0x604F6588; parsers 0x7E523915, 0x7E52128F | V (code), I (unit mm) |
| Aperture `av_effect` (u16, 1/256 EV) and focal length `focal_length_official.current` (u32) | 0x604F658C, 0x60503968 | V (address), I / U (unit) |
| The lens command `LENS_FOCUS_MODE_DST_ABS` (3): drive focus to a distance in mm, 0xFFFFFFFF = ∞ (the lens shell's help) | help text 0x7E73D5EF; async call 0x7E531C9F, sync 0x7E531B7F (segment 1) | V |
| The async call takes a request {+0 callback, +8 command, +12 value}; for command 3 it divides the value by 5. Its completion 0x7E531CFD writes the reply's distance to request + 52 and calls the callback with the status | 0x7E531C9F, 0x7E531CFD | V |
| The lens shell `lens focus 3 VALUE` does this with a 104-byte request from the lens pool and frees it in its callback | 0x7E525A26, callback 0x7E525ABA | V |
| The Fn dispatcher: a 32-slot hash table {code − 21, handler}; MF is code 88 in slot 6, handler stub 0x7ECD7B18 → MF toggle 0x7ECD8F7D. Nine slots are empty | 0x7ECD7A61, table 0x7EED5254 (segment 3) | V |
| Fn Function is setting 47 (prm 0x8612); its value list has 21 codes | list 0x7E84951E, record 0x7E84AA68 (segment 1) | V |
| The focus mode in use is prm 0xC021 (MF = 1) | | V |
| On the M.Zuiko 17mm the lens firmware has a DST_ABS handler with distance-to-position tables | `experiments/2026-11-15-lens-17mm/NOTES.md` | V |
| Does a lens obey DST_ABS while live view runs? Do Panasonic lenses? | | **U**: the probe |

## 3. Acceptance criteria

Each criterion is checked in the emulator (E) or on the camera (C). The emulator has no lens and no AF.

| # | Criterion (what the user sees) | Check |
|---|---|---|
| 1 | Out of the box nothing changes: Fn keeps its stock function, no Snap text on the screen, the Custom Menu row reads its defaults | E: screenshot comparison against the pinned build; C |
| 2 | Custom Menu → B. Button/Dial → Button Function → Fn Function lists Snap next to MF; choosing it is kept after power-off | E (menu, saved state); C |
| 3 | With Fn = Snap, pressing Fn switches Snap on: the lens goes to the stored distance and the screen shows `SNAP` with the distance; pressing Fn again returns to the earlier AF mode | E (the request is posted, the screen); C (the lens moves) |
| 4 | In Snap the subject at the stored distance is sharp: a photo of a tape at 1 m, 2.5 m and 5 m is sharpest at the stored mark, with an M.Zuiko lens | C |
| 5 | In Snap a half-press does not refocus; a full press shoots at once | C |
| 6 | ◀ opens the distance picker; ▲▼ or the focus ring change the value, OK stores it and the lens moves; H gives the hyperfocal distance for the aperture and focal length in use | E (picker, values); C (the lens moves) |
| 7 | The zone of sharpness on the screen changes with the aperture and the focal length (CoC 0.015 mm), and reads ∞ when the far limit passes the hyperfocal distance | E (computed values for set inputs); C (the values follow the aperture and zoom) |
| 8 | A touch on the screen focuses and shoots once; afterwards the camera is still in Snap at the stored distance | C |
| 9 | After power-off and on, after playback, and after a lens change, the lens is back at the snap distance | C |
| 10 | A lens without contacts or a lens that does not obey: Snap shows the distance, the camera does not freeze, and shooting works | C |
| 11 | The Custom Menu row Snap Focus sets the distance, m / ft and the display (On / Off / Snap only); the display follows it | E; C |
| 12 | Every other function is as on the pinned build: boot, update path, MF and peaking, Debug Log | E: boot-test, update-path-test, hookcheck, crawl; C |

## 4. The probe: three unknowns in one flash

The probe answers, on the owner's working camera (build artbkt), the unknowns that decide whether criteria 3, 4, 6, 7
and 9 can be built:

1. Does the lens move to 1000 mm on a `DST_ABS` request sent while live view runs, and what does it answer?
2. What are the raw `obj_dst`, focal-length and `av_effect` values at known distances, focal lengths and apertures?
3. Does the value follow the focus ring, and does the live-view panel refresh by itself while it changes?

Its build, checks and test sheet are in [NOTES.md](NOTES.md).

## 5. The feature, after probes 1-3 (2026-11-29)

### 5.1 What the probes settled

| Input | Source | Label |
|---|---|---|
| Drive the lens to a distance | `LENS_FOCUS_MODE_DST_ABS` through 0x7E531C9F: 1000 mm gives obj_dst 1005, status 0, from any start (M.Zuiko 17 mm, 5 jumps in 3 sessions) | V |
| The focus distance | obj_dst 0x604F6588, about mm from the sensor; -1 or a large value at the far end | V |
| The live aperture | setting 3001 of the getter 0x7E67F822 = Av x 256 (1536 f/8, 761 f/2.8), follows the dial without a half-press | V |
| The focal length | focal_length_w 0x604F67DC, mm (17 on the 17 mm) | V |
| Other lenses | stock code never sends DST_ABS (only the lens shell and the factory module), so each lens's own firmware decides | V (code), U (each lens) |

### 5.2 Comparison with other cameras (rule 17)

| Camera | How the user sets the distance | How the user switches it on | What the screen shows |
|---|---|---|---|
| Ricoh GR III | a menu setting, Snap Focus Distance: 1, 1.5, 2, 2.5, 5 m, ∞ | Snap is one of the focus modes; an Fn button can toggle it | the snap distance and a depth-of-field bar |
| Fujifilm X100 series | the focus ring in MF | the focus-mode switch | a distance scale with a depth-of-field bar |
| Leica Q | the focus ring (with a distance scale on the lens) | the ring's AF lock | the distance in MF |

Decisions that follow, and what they change from section 2:

- **The distance is a menu setting, not a ◀ picker.** On the E-PM2, ◀ selects the AF target, so taking it in live view
  breaks a stock control. The GR also sets the distance in the menu. (Changes the owner's 2026-11-28 design; the owner
  agreed on 2026-11-29.)
- **One row switches Snap on and holds the distance.** Custom Menu A. AF/MF, a new row **Snap Focus**: Off (default),
  1 m, 1.5 m, 2 m, 2.5 m, 3.5 m, 5 m, ∞, H. With a value other than Off, Fn assigned to MF toggles Snap in place of
  plain MF. No new Fn function entry, so Fn's stock list stays as it is.
- **No m / ft and no display setting in v1.** The GR has neither switch on its snap row (I); the distance shows only
  while Snap is on.
- **The touch shutter stays as in stock MF** (it shoots without AF). "Touch AF once" from section 2 is dropped from v1:
  stock MF has no such path to reuse (U). The owner agreed on 2026-11-29.

**Owner decision, 2026-11-29: follow Olympus's own Preset MF.** This replaces the decisions above for the next build:
Fn = MF goes back to stock; a new Fn Function entry **Preset MF** switches to MF and drives the lens to the preset
distance, and a second press returns to the AF mode before; the row becomes **Preset MF distance** (1m, 1.5m, 2m,
2.5m, 3.5m, 5m, INF, Hyperfocal; no Off, since the function does nothing until a button has it); the live-view label
uses Olympus's short name, `PreMF 2m sharp 1.7-2.5m`, `PreMF: no lens`, `PreMF: lens not supported`. Sources:
OM SYSTEM OM-1 Mark II manual, "Preset MF distance"
(https://learning.omsystem.com/OM-1MarkII/zz_html_manual/en/preset_mf_distance_76.html); OM-3 manual, same item
(https://learning.omsystem.com/OM-3/zz_html_manual/en/preset_mf_distance_75.html); Ricoh GR III firmware notes, the
Fn function "Set SNAP". Not yet built: see 5.8.

### 5.3 Acceptance criteria (v1, what the user sees)

| # | Criterion | Check |
|---|---|---|
| A1 | Out of the box nothing changes: Snap Focus reads Off, Fn = MF behaves as stock | E: screenshot comparison with light-box-dial; C |
| A2 | Custom Menu A shows the row Snap Focus with Off, 1 m, 1.5 m, 2 m, 2.5 m, 3.5 m, 5 m, ∞, H; the value is kept after power-off; the names read the same in every menu language | E; C |
| A3 | Snap Focus 2 m and Fn = MF: Fn switches to MF, the lens goes to 2 m, and the top left of live view reads `SNAP 2 m` with the zone of sharpness (for example `1.4 m–3.5 m`); Fn again returns to AF and the text goes | E (FAKELENS); C |
| A4 | H: the lens goes to the hyperfocal distance for the aperture and focal length in use (CoC 0.015 mm; f/8 on 17 mm: 2.4 m) and the screen reads `SNAP H 2.4 m · 1.2 m–∞`; turning the aperture dial in Snap H moves the lens to the new hyperfocal distance | E (computed values); C |
| A5 | In Snap a half-press does not refocus; a full press shoots at once | C (stock MF) |
| A6 | A lens that does not answer, refuses the request, or ends more than 25 % from the target: the screen reads `SNAP not available`, the camera stays in MF where the lens is, and shooting works | E (no lens); C |
| A7 | After power-off and on, and after playback, with Snap on: the lens goes back to the snap distance | C |
| A8 | Everything else as on light-box-dial: boot, update path, MF, peaking, Debug Log | E: boot-test, update-path-test, hookcheck; C |

### 5.4 What building it needs (not done)

| Part | Work | Blocker |
|---|---|---|
| The row | custom-menu-rows-6: 85 rows, the item table 16 B earlier (0x7EBF1FC0), the child list 8 B longer in place | Debug Log's value -> text list would move from 0x7EE3CE9C to 0x7EE3CEA4-0x7EE3CEEC and overlap page 594's child list at 0x7EE3CEE4 (spot-menu). One of the two lists has to move to a free run in segment 3 first (U: which run; `docs/reference/code-space-map.md`) |
| The setting | a dormant u8 setting: 442 (0x6901), 451 (0xD7D1) or 37 (0x8461) (`experiments/2026-11-18-look-editor/settings.md`, tier 1) | none (R + E) |
| The picker | its own list panel and descriptor: the dormant pairs 450/595, 285/107, 273/203 (`rows.md`), dynamic check not done | U |
| The texts | 9 value texts, the label and the help in every language blob (the method of lss-menu, `gen/lss-menu/mkspec.py`) | the free text ids (U) |
| The code | the probe's T_SNAP (read the setting, the distance or H, send DST_ABS), the probe's label method (text and zone), the check of A6, and a re-drive at live-view start for A7: about 600-700 B | the free run 0x7EBB2D18-0x7EBB2FEC holds 724 B (V); tight |
| H | N from setting 3001 (a 1/3-stop table of f-numbers, f/1 to f/32, 62 B) and H = f² / (N · 0.015 mm) with one division | none |

### 5.5 Draft guide text (after the camera test, rule 15)

> **Snap Focus.** Shoot street pictures without waiting for AF: the lens goes to a distance you choose, and
> everything from about half that distance to about twice it is sharp. Custom Menu A, Snap Focus, choose a distance
> (or H for the widest zone at the aperture you use). Set the Fn button to MF. In live view, press Fn: the lens moves
> and the screen shows the distance and the zone. Press Fn again to go back to AF. Some lenses cannot do this; the
> screen then says so and the camera stays in MF.

### 5.6 The build snap-focus (2026-11-29)

`gen/snap-focus/mkspec.py` (assembly in `gen/snap-focus/snap.s`) writes three specs and `data/builds/snap-focus.json`
(light-box-dial with them; sha256 `6f3de3b8aaf03b9436659c769910e08bcdb1bfc0e4f8954e2a11783d1e5e3f26`, after the review of 5.7). How 5.4's
open parts were settled:

| Part | Done with | Label |
|---|---|---|
| The row | `custom-menu-rows-6`: custom-menu-rows-4 plus Snap Focus at index 8 of group A (after Peaking), in the layout of `custom-menu-rows-5` (light-box build, camera-tested): item table at 0x7EBF1FC0, Debug Log's value list at the free run 0x7EE3CF04, so nothing reaches page 594's child list | V (emulator), layout V (camera, light-box) |
| The setting | 451 (prm 0xD7D1, default 0 = Off) | V (emulator) |
| The picker | list 654 (panel 651's Myset3 list, unreachable): descriptor re-keyed, its 9 records rewritten in place with 8; value -> text list at 0x7EE40760 | V (emulator) |
| The value texts | stock numeric kinds: kind 4 `{n, unit}` (the stock "5min") and kind 11 `{a, b, unit}` (the stock "3.5fps"), unit text 1768 "m"; Off is text 1371, H text 1954 | V (emulator: Off, 1m, 1.5m, 2m, 2.5m, 3.5m, 5m) |
| The texts in every language | 1510 label, 1474 help, 1768 "m", 1954 "H" (E-M5 texts: Multi Function, Half Way Rls With IS, Release Lag-Time, ISO LOW; in no E-PM2 row): T_UPD writes them into the loaded language's pointer array at each refresh, as the film loader writes its own (the EVF texts 1494-1509 are all in use) | V (emulator, English) |
| The code | 1,153 B in four segment-2 runs (0x7EBB2D18, 0x7EBF1F50, 0x7EBF2E98, 0x7ECB0FD8), tables at 0x7EE3CF4C, texts and formats at 0x7EE46F10, the label's record at 0x7EE46C3C | V (free space, boot-test, update-path-test, hookcheck 0 new transfers) |

Emulator (`scripts/snapshots.mjs`; FAKELENS=1 is a lens that goes where it is asked, FAKELENS=refuse one that stays,
no FAKELENS no lens; focal length 17 mm, the lab's aperture setting 3001 = 512, f/2): the row and its list
(`results/feature-row-off.png`, `feature-list.png`, `feature-list-2m.png`, `feature-row-2m.png`); Fn Function = MF
(`feature-fn-mf.png`); in AF no label (`feature-lv-af.png`); Fn: code 88, T_SNAP, DST_ABS 2000 mm, reply status 0,
check result 2, label `SNAP 2.0m  1.7-2.5m` (`feature-lv-snap-2m.png`); Fn again: AF, no label
(`feature-lv-af-again.png`); H: DST_ABS 9630 mm, `SNAP H 9.6m  4.8m-inf` (`feature-lv-snap-h.png`); a lens that stays:
`SNAP not available` three refreshes after the reply (`feature-lv-not-available-refused.png`); no lens:
`SNAP not available` at once (`feature-lv-not-available-nolens.png`, made with the first build bf5f2ecd, same code
path). Log lines: `results/feature-emu-runs.txt`. The camera font has no "∞" (it drew "a"), so the label writes "inf".

Not checked in the emulator: the help text, the H item at the bottom of the list (it scrolls), another menu language,
A7 after a real power-off, the timing of the check on the camera (the lab refreshes the panel about once a second).

### 5.7 After the blind UX review (2026-11-29)

The review of 5.6's screens asked for six changes; all are in the build (sha256 above):

| # | Change | How |
|---|---|---|
| 1 | Stock indicators lost after Fn | Not ours: light-box-dial, with no Snap code, shows the same in the emulator. The full set (flash, metering, S-AF, WB, frame, 4:3, ---) is drawn right after a menu closes and the short set after the Fn MF toggle, in AF and MF alike (`results/feature-lightbox-dial-lv-af.png`, `-lv-mf.png`, `-lv-af-again.png`). The label is a separate child of the panel and only sets its own text and visibility |
| 2 | Two error texts | `SNAP: no lens` (state 3: lens_info_get gives no lens) and `SNAP: lens not supported` (state 4: the lens refuses, or the reported distance is more than a quarter off; INF: under 10 m). Fn still toggles MF and AF |
| 3 | The chosen value as in the menu | the label prints the row's value from a string table with `%s` (`SNAP 2m`, `SNAP 1.5m`, `SNAP INF`); the firmware's wide sprintf 0x7ED37429 takes `%s` (V, emulator) |
| 4 | No "inf" | a far limit at infinity, or at 100 m or more, is written `4.8m+`; the list has `INF` (text 1353), which drives the lens to 100 m |
| 5 | The zone labelled | `SNAP 2m sharp 1.7-2.5m`, `SNAP H 9.6m sharp 4.8m+`, `SNAP INF sharp 8.8m+`. One space before "sharp", and whole metres from 10 m (`2.0-13m`, `SNAP H 20m sharp 10m+`), so the longest case clears the face-detection icon: 12 mm at f/2 and 3.5 m gives `SNAP 3.5m sharp 2.0-13m`. The stock text styles differ in colour only, not width (tried 0x0A-0x20) |
| 6 | Hyperfocal in the list | the list item reads `Hyperfocal` (text 1476); the row's value list and the label keep `H` |

The check accepts a far end (-1) only for INF; for a finite distance a lens that reports only the far end shows
`SNAP: lens not supported`. Code moved: HCM to 0x7EE53D04 and the number formatter NS to 0x7EE46F10 (segment-3 runs of
the uncalled 3D-engine cluster, first code like the segment-2 runs).

### 5.8 Preset MF: what the Fn Function list needs (research, 2026-11-29)

| Fact | Evidence | Label |
|---|---|---|
| The Fn dispatcher 0x7ECD7A61 looks codes up in a 32-slot table {code - 21, handler} at 0x7EED5254 with linear probing; slots 22, 24, 26-30 are empty (key 0, the default handler 0x7ECD7BE8), so one more code fits | table dump | V |
| The mode controller's value list of setting 47 (prm 0x8612) has 21 codes at 0x7E84951E (segment 1): 2246, 44, 106, 85, 2133, 88 (MF), 22, 2263-2266, 286, 15130, 2254, 15132, 34, 2267, 477, 6, 9, 2000; its record 0x7E84AA68 holds the pointer (+4) and the byte count 42 (+12). A new code needs this list moved (a segment-1 data edit) | bytes | V |
| The Fn Function picker is a spin page with an icon, a label and a help text per code (Live Guide, Exposure, the underwater buttons, Digital Tele-converter, ... MF); the help texts come in per-button variants (MF: 1420, 1421, 1422) in the table at 0x7F01DF68 {text, 0, 1007, 0} | emulator `results/fnpicker-live-guide.png`, `-exposure.png`, `-underwater.png`, `-tele.png`; table dump | V (screens), I (variants per button) |
| Swapping MF and RAW in the mode controller's list in RAM did not change the picker's first entries: the picker has its own code list (not found yet) | emulator | I |
| Which buttons share the function list (Fn, REC, the arrow keys) | | U |

Still to find before a build: the GUI's code list for the picker and its icon and label entries, the help table's
index, and the buttons that share them. The probe: dump the picker page's data (its page class from the Button
Function page's child list) in the emulator and follow it to the code list; then add a code there, in the mode
controller's list (moved), in the help table and in a free dispatcher slot, and check the picker and a press in the
emulator.

### 5.9 The Preset MF build (2026-11-29)

`gen/snap-focus/mkspec.py` now makes the owner's Preset MF (5.2). Build `data/builds/snap-focus.json`, label
2026.12.07, sha256 `f71aedaae7d8ff84a2927f0171783db18e80e1ba4eda57e28c8c550be68b173b`.

**What 5.8 left open, found:**

| Fact | Evidence | Label |
|---|---|---|
| The Fn Function picker is menu list 3 of the list table 0x7F00D710: descriptor 0x7F005E20 {setting 47, title 1086, 21 records, 0x7F00538C}. A record is 16 B {help text, 513, label text, 0, 0, icon, code, 0}; the help text is per button (Fn: 1141 "Change to the MF mode.") | table dump; the picker's screens | V |
| The other buttons have their own lists: list 4 ◉ Function (setting 48, 23 records, right after Fn's), list 5 ▶ Function (setting 53, 6), list 6 ▼ Function (setting 51, 7), list 7 L-Fn Function (setting 56, 21). MF is in the Fn, ◉ and L-Fn lists | table dump; `results/premf-button-function-stock.png` | V |
| All customisable keys (Fn, ◉, the four arrows, L-Fn) go through one press handler 0x7ECD7A02 (event table 0x7EEDCF20) and the Fn dispatcher 0x7ECD7A61; the key picks the setting, the setting holds the code. ◉ set to 88 or 2319 in the emulator runs the same handler as Fn | event table; emulator (◉ = CUSTOM1) | V |
| The Button Function page shows a value from the table 0x7EFF0460 {setting, value, 1 icon / 2 text, id}, 762 records, end -15 | table dump; emulator (empty value before the record was added) | V |
| The stock MF toggle starts the GUI's MF state. Its key-release handlers 0x7ECD8FD2 and 0x7ECD9029 end that state only when the key's code is 88; with another code the GUI stays in the state and takes no key (the first emulator build: Fn and MENU dead after one press) | GUI log; emulator | V |

**How the build adds the entry** (code 2319: `(2319 - 21) & 31` = slot 26, empty; no menu or controller table holds 2319):

| Part | Done with |
|---|---|
| Fn Function list | list 3 grows to 22 records in place; Preset MF after Magnify (label 1354, help 1769, no icon); list 4 moves 16 B (descriptor re-pointed), list 5 moves to 0x7EBF2F6C. Screens of ◉ and ▶ Function are pixel-equal to light-box-dial |
| Mode controller | setting 47's code list (record 0x7E84AA68) moves to segment 1 at 0x7E880FB0 with 2319 after 2267. After MF, as in the menu, the list's bytes decode as a `call` for `emulator/hookcheck.py`; after Magnify they do not |
| Fn dispatcher | slot 26 of 0x7EED5254: {2298, T_PMF}. T_PMF = the stock MF toggle, then the drive; it returns the toggle's result |
| MF state | the 12 release words of the two event tables point at REL1 and REL2, copies of the stock handlers that read 2319 as 88 |
| Button Function value | the record {47, 84, icon 47} of 0x7EFF0460 (84 is not in the Fn list, so no value reaches it) becomes {47, 2319, text 1354} |
| Texts | 1354 "Preset MF" (Mode Dial Function's help; panel 651 is unreachable), 1769 (help of Release Lag-Time, no E-PM2 row), 1510 "Preset MF distance", 1474 the row's help; written into the language table at each live-view refresh as before |
| The row | list 654: 1m, 1.5m, 2m, 2.5m, 3.5m, 5m, INF, Hyperfocal, with the stored values 6, 7, 0, 1, 2, 3, 4, 5 |
| Fn = MF | slot 6 of the dispatcher is stock again |

**Default 2m.** Value 0 is 2m, so every camera reads 2m without a change of the ROM default: setting 451 is
dormant and holds 0 on cameras that never had this row. 2m on the owner's 17 mm keeps about 1.3 to 4.8 m sharp at f/5.6
and 1.1 to 11.8 m at f/8 (CoC 0.015 mm): the width of a sidewalk to the far side of a street, the usual street
distance. 1m is too close for a zone; INF and Hyperfocal are landscape settings.

**Behaviour.** Fn = Preset MF: a press switches to MF and drives; a press in MF returns to the AF mode the stock toggle
kept. While Preset MF is on, the first live-view refresh after a menu or playback drives again when the row changed.
The state is RAM only: after power-off the camera is in MF with no label, and the next press returns to AF (I, the
stock toggle; not checked in the emulator).

**Emulator** (`scripts/premf-runs.sh`, log `results/premf-emu-runs.txt`; FAKELENS as in 5.6, 17 mm, f/2):

| Screen | File |
|---|---|
| Row, default 2m; list at 2m, INF, Hyperfocal; row H; list and row 1m (stored value 6) | `premf-row-2m-default.png`, `premf-list-2m.png`, `premf-list-inf.png`, `premf-list-hyperfocal.png`, `premf-row-h.png`, `premf-list-1m.png`, `premf-row-1m.png` |
| Button Function stock (Live Guide), Fn Function at Preset MF with its help, Button Function after OK; Fn = MF and the entry after Preset MF | `premf-button-function-stock.png`, `premf-fn-function-live-guide.png`, `premf-fn-function-preset-mf.png`, `premf-button-function-preset-mf.png`, `premf-button-function-mf.png`, `premf-button-function-hdr-bkt.png` |
| Fn = Preset MF: AF, press (code 2319, DST_ABS 2000, `PreMF 2m sharp 1.7-2.5m`), press (AF, no label), press (MF again), after MENU | `premf-lv-af.png`, `premf-lv-2m.png`, `premf-lv-af-again.png`, `premf-lv-2m-after-menu.png` |
| Fn = MF: code 88, stock toggle only, no label, back to AF | `premf-fn-function-mf.png`, `premf-fn-mf-stock-lv-mf.png`, `premf-fn-mf-stock-lv-af.png` |
| Readouts: 1.5m, Hyperfocal 17 mm and 25 mm, INF, 3.5m on 12 mm (the longest), no lens, lens that stays | `premf-lv-1.5m.png`, `premf-lv-hyperfocal-17mm.png`, `premf-lv-hyperfocal-25mm.png`, `premf-lv-inf.png`, `premf-lv-3.5m-12mm.png`, `premf-lv-no-lens.png`, `premf-lv-not-supported.png` |
| ◉ and ▶ Function pickers equal to light-box-dial | `premf-rec-function-as-pinned.png`, `premf-right-function-as-pinned.png` |

Not added: Preset MF on ◉ and L-Fn (the same three edits on lists 4 and 7, their controller lists and two value
records). Not checked in the emulator: other menu languages, a real power-off, the L-Fn key, the other 23 `cmp 88`
sites of segments 2 and 3 (none ran on these paths).

### 5.10 After the blind UX review of Preset MF (2026-11-29)

Build sha256 `e7268aa7859002901999c4e7db7e80deeec5f235171c3bf3c23123a0bd265a02` (label 2026.12.07). It replaces 5.9's
build, which was not flashed.

| # | Review point | Change | Emulator |
|---|---|---|---|
| 1 | An error left the camera in MF | A press that switched to MF switches back when the drive fails: at once for no lens or no request (T_PMF: the stock toggle again), and at the next refresh for a refusal or a distance more than a quarter off (MFX: 0x7ECD9042(0), the call the stock toggle makes to return to AF). The error text stays in AF until the next press, a menu or playback | no lens: C021 1 → 0 in the same press, `PreMF: no lens`; a lens that stays: C021 0 after the check, `PreMF: lens not supported` (`premf-lv-no-lens.png`, `premf-lv-no-lens-again.png`, `premf-lv-not-supported.png`, `-later.png`) |
| 2 | After a power-off the camera is in MF with no label, and the next press went to AF | The label means Preset MF is on. In MF without the label a press applies the preset without the toggle (the toggle's GUI update 0x7ECD8659 only); in MF with the label (or its error) a press returns to AF | MF with the state cleared (as after a restart): press → no toggle, `PreMF 2m 1.7-2.5m`; press → AF (`premf-lv-restart-apply.png`, `premf-lv-restart-af.png`) |
| 3 | The row showed H | The row shows Hyperfocal (text 1476, as the list); the label keeps H. Text 1954 is no longer written | `premf-row-hyperfocal.png` |
| 4 | Help text | "Fn: Switch to MF at the Preset MF distance; press again for AF." | `premf-fn-function-preset-mf.png` |
| 5 | Label width | Every label over the row values, f/1.2-f/22 and 7-300 mm (`scripts/premf-widest.py`): the longest with "sharp" was `PreMF H 4615m sharp 2308m+`, 26 characters, one more than the label's 25-character text buffer, and drawn it runs into the face-priority icon (x 359; `premf-width-with-sharp.png`). "sharp" is dropped: the widest real label `PreMF H 4615m 2308m+` ends at x 307, the bound `PreMF H 8888m 8888m+` at 317, `PreMF 3.5m 8.8-8.8m` at 277, `PreMF: lens not supported` at 334 (`premf-width-*.png`, `results/premf-emu-runs.txt`, `scripts/premf-label-columns.py`) | V (emulator) |

Preset MF stays after Magnify in the Fn Function list (`premf-fn-function-magnify.png`, `-preset-mf.png`,
`-hdr-bkt.png`): after MF, the mode controller's moved code list decodes as a `call` to late-loaded space in
`emulator/hookcheck.py`, a false transfer the hard check refuses (5.9).

Code moved for space: T_PMF to 0x7EE3CEA4 (after the Custom Menu child list), its drive and error check PMF2 to
0x7EE3CFBC (after the tables), PMF3-PMF5, TOG and MFX into the `.dt` run, and the text 1476 to the `.dx` run.
Not checked in the emulator: a real restart (the state was cleared by hand), whether 0x7ECD9042(0) from a live-view
refresh redraws the AF indicator on the camera (in the emulator the short indicator set shows after it, as after the
stock toggle).

### 5.11 The camera test of 5.10, the cause of the missing entry, and a shorter path (2026-12-02)

**Camera result** (owner, working body, Firmware screen 1.6 EPM2Mod 2026.12.07, build e7268aa7): Fn = MF works as
stock (PASS). The Fn Function list has no Preset MF: Magnify is followed by HDR BKT (FAIL). The owner: the setup path
fails as UX even if it worked. Debug Log `build/fw-test/snap-focus/EPM2LOG.BIN` (on the build machine), session 81
(build id b51eb857): boot, live control, menus, 4 pictures, power-off; no firmware error from the build; the pictures
went through art filter 75, a film simulation in an ART entry.

**Cause.** The picker shows an entry only when the mode controller lets the setting take its value:

| Fact | Evidence | Label |
|---|---|---|
| The picker (0x7EDC8F19) asks for each record `0x7EE01F3E(47, code)` and stores the answer per index (0x7EDCDD5C); ▲ and ▼ (0x7EDC8D04, 0x7EDC8DF2) skip each index whose answer is not 1 | disassembly | V |
| The answer comes from the mode controller's rule resolver (0x7E9C9F24 → 0x7E9E778F → 0x7E6FCC32 → 0x7E7007F4). Setting 47 has 25 rules (index 0x7E825DA8, rules 0x7E81BFB0): each is a condition on other settings and a map {value → value}; a value mapped to 2000, or missing from the map of a rule that applies, is not selectable | `scripts/rules47.py`, `results/rules47.txt`; emulator below | V |
| Code 2319 is in no map. Rules 13-24 apply when Picture Mode (setting 111) is one of the 12 ART entries (100-109, 119, 120) and hide only RAW (22) and 2337 | `results/rules47.txt` | V |
| Emulator, build e7268aa7: the lab state has Picture Mode 2 (no rule applies): every entry selectable (`results/fnavail-a.txt`). With Picture Mode 101 (an ART entry): 2319 and 22 not selectable, the rest selectable (`results/fnavail-b.txt`) | `scripts/fnavail.mjs`, hooks at 0x7EE01F51/53 | V |
| The owner's camera was in an ART entry (a film simulation), so a rule applied and the entry was hidden | Debug Log: pictures through art 75 | I |

**Fix.** Preset MF takes code 621 in place of 2319. 621 is in all 25 maps and each rule treats it exactly as MF (88):
selectable where MF is, hidden where MF is (iAUTO, SCN, movie rules). No stock Fn Function list, dispatcher slot (its
slot 24 is empty) or value record has 621; the only stock `cmp 621` sites compare GUI page ids (0x7EDF77DE and the
page factory 0x7EDCBE97), not setting 47. Emulator, new build, Picture Mode 101: 621 selectable, RAW hidden as stock
(`results/fnavail-c.txt`). Label V for the emulator; the camera test settles it.

**The path, counted.** Presses and distinct menu screens, measured in the emulator from live view (P, S-AF); exits
with MENU. The menu opens on its top screen, ▶ selects SETUP, OK opens Shooting Menu 1; ▼▼▼ reaches the Custom Menu
tab: 6 presses and 5 screens before any Custom Menu page. The Fn Function picker shows one entry at a time and opens
at the current function; a camera starts with Live Guide (the emulator's first-boot state, I). Live control: OK opens
it at the last item (WB in the lab), AF Mode is 8 × ▼ further, its list is S-AF, C-AF, MF, S-AF+MF, C-AF+TR. The
Custom Menu must be shown (Setup Menu → Menu Display) for every design but (a); that step is not counted (U: its
count on a camera that hides it).

| Design | First setup to a picture at 2 m | Preset MF on | Back to AF | Change the distance (to 1.5m) | Risk |
|---|---|---|---|---|---|
| 5.10, flashed (Preset MF after Magnify, distance row 9th in A) | 18 presses, 8 screens (hidden in ART entries: not possible) | 1 (Fn) | 1 (Fn) | 21 presses, 7 screens | as built |
| (a) PreMF as an AF Mode value (OM-1 style) | 13 presses, 1 screen (live control), no setup | 13 the first time, then 5 (OK ▶▶▶ OK) | 5 | 14 presses, 7 screens | a new value of AF Mode (setting 291): 38 constant references in segments 1-3 and the derived focus mode 0xC021 that the AF and lens tasks read; the mode controller's list and rules of 291 (segment 1 data); a new live-control icon. Not feasible at an acceptable risk now |
| (b) Preset MF next to MF, distance row under AF Mode | 24 presses (▲ × 9 from Live Guide), 8 screens; 16 from Fn = MF | 1 | 1 | 14 presses, 7 screens | data edits as built |
| **(b2) Preset MF next to Live Guide, distance row under AF Mode (chosen)** | **16 presses + Fn + shutter, 8 screens** | **1** | **1** | **14 presses, 7 screens** | data edits as built |
| (c) the distance row with Off turns Fn into Preset MF | 14 presses, 7 screens | 1 | 1 | 14 presses, 7 screens | changes what Fn does from another menu; the owner chose Olympus's explicit Fn entry over this on 2026-11-29 (5.2) |

Chosen: (b2). It has the fewest presses for everything a user repeats (1 to switch on, 1 to switch back, as the GR's
Fn = Snap), the same first setup as (a) within 3 presses plus Fn, the shortest distance path, and only data edits in
segments 2 and 3 and one moved segment-1 list, as the build that ran on the camera. Live Guide is the neighbour
because the picker shows one entry at a time: an entry is found by how far it is from where the picker opens, and a
camera opens it at Live Guide. The distance row is the second row of A, right under AF Mode, so the user who looks
for focus settings finds it.

**Build** `data/builds/snap-focus.json`, label 2026.12.08, on the pinned build raw-edit-film-name-2 (custom-menu-rows-6
in place of -4, then snap-menu and snap-focus). raw-edit-film-name's code took 0x7EBB2F00-0x7EBB2F45 out of the run
the probes used, so DRIVE is split (its start in the run after it, `.so`; its end DRV2 in `.sn`), and TXT, a leaf with
no calls that only T_UPD calls, moved to segment 1's free run 0x7E69ECB8 (the exp debug printers, where lss-core and
spot-core-2 run): segments 2 and 3 have no free run left that the code-space ledger allows. The mode controller's list
keeps 621 after Magnify (the order of that list is not what the picker shows).

sha256 `1807774cf951584fc4df7db7f15a466ea89cb686ffb9f9940a2da0511aa0c4ba`. Checks: free space PASS (first code),
boot-test PASS, update-path-test PASS, hookcheck 0 new transfers; screenshot comparison with raw-edit-film-name-2:
only Custom Menu A differs (the new row); Custom Menu, B. Button/Dial, Button Function and the ◉, ▶ and L-Fn Function
pickers are equal. Every screen of the path: `results/path2/` (setup-*, distance-*; the whole Fn Function list in an
ART entry: `fn-function-list-art-entry.png`).

**Blind review** (a novice persona, the task "set up snap focus at 2 m from a fresh camera and take a picture, then go
back to normal AF", the screens of the path in order and the user text; `results/path2/review-steps.md`).
Round 1: yes with changes. Its counts: setup to a picture 18 presses and 8 screens, on 1, back 1, distance 14 presses
and 7 screens (as the table). Changes made: the Fn help names where the distance is set ("Fn: MF at the distance set
in Custom Menu A. Press again for AF."); the user text names the full menu and the gear tab instead of "SETUP", says
"snap focus", says how to show the Custom Menu, how to leave the menu, and what the two numbers of the label are.
Kept: the label `PreMF 2m 1.7-2.5m` (the owner's choice of Olympus's short name, 5.2; "sharp" does not fit, 5.10) and
the row name "Preset MF distance" (Olympus's).
Round 2 (the new help and guide): yes with changes. Its counts: setup 18 presses (16 when the menu is left with a
half-press), 8 screens; on 1; back 1; distance 14 presses, 7 screens. One point slowed: step 2 of the guide named
menus where step 1 had given presses; it now gives presses (▼ once, ▶ three times, ▼ once, OK). Round 3: converged;
left cosmetic: the distance line should say it starts from the gear tab of step 1 without its last ▶, and the picker
shows one entry, not a list. Draft guide text for after the camera test: `results/path2/review-steps.md`, last section.
Not reviewed: the Menu Display step on a camera that hides the Custom Menu (no emulator state for it).

**Camera test of 1807774c** (owner, working body, 2026-12-02): "Seems to work"; the log is in
`build/fw-test/snap-focus-2/` on the build machine (not yet read). The owner keeps the name Preset MF and asked for
the help to say snap focus and exactly where the distance is set. Help text now, three lines as stock help texts wrap
(the longest stock line, Live Guide's, is 32 characters): "Fn: Snap focus: MF at / Custom Menu A > Preset MF /
distance. Press again for AF." (`results/path2/fn-function-preset-mf-help-3.png`). For room, the text Hyperfocal moved
from `.dx` to `.du`, after TXT in segment 1's free run (`results/path2/distance-list-hyperfocal-3.png`). Build sha256
`ee619a20a70c2de8979ed6b09c656cf8ca4c9bd555c8ea7de063518bdeb9d6b2`: free space PASS, boot-test PASS,
update-path-test PASS, hookcheck 0 new transfers.

**Help text, owner's choice** (2026-12-02): one sentence, "Fn snaps focus to the Preset MF distance in Custom Menu
A.", in three lines that keep the names whole ("Fn snaps focus to the / Preset MF distance in / Custom Menu A.";
`results/path2/fn-function-preset-mf-help-4.png`). It replaces the help above. Build sha256
`0a4ba87533e60d40125da6657f194ba74c83da7318e8f50f4f138c5caba38a2a`: free space PASS, boot-test PASS,
update-path-test PASS, hookcheck 0 new transfers.
