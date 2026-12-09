> The research report behind this build, as written on 2026-12-06 before the build. `myset-coverage/` was a scratch folder
> and is not in the repository; the scripts that the build uses are in `scripts/`. [NOTES.md](NOTES.md) section 2 corrects it:
> there are 24 per-mode bank lists, not 25, so a setting costs 26 words (52 B), and Spot Hilight went to setting 402.

# Which of the mod's settings does a Myset keep? (2026-12-06)

Question: "As part of the Myset work, are there other features we've added that make sense to add to a Myset? That
may not be handled today."

Labels: **V** verified (firmware bytes read here, or an emulator run named here), **I** inferred, **U** unknown.
"Emulator" is the boot lab with the pinned image `build/snap-focus.BIN` (sha256 `0a4ba875…8a2a`), no lens, no card,
the stand-in for start check 15. Addresses are stock v1.6, block 0. Nothing here was run on a camera. No file in the
repository was changed; scripts, states and screenshots are in `myset-coverage/` beside this file.

## 1. Answer

- A Myset keeps a setting only when its id is in one of two fixed lists in the firmware. The mod's own rows sit on
  "dormant" settings, and no dormant setting is in the lists. So a Myset does **not** keep Peaking, Lowest S/S
  Setting, the three Spot Metering rows, Preset MF distance, the interval settings or Debug Log (V emulator).
- It **does** keep the film simulation choice (Picture Mode), Light Box, Level Gauge, Fn Function = Preset MF (menu
  recall only) and ISO LOW, because these use stock settings (V emulator).
- **A defect in the pinned build:** a menu recall of Myset *n* writes *n* into setting 660. The mod uses 660 for
  **Spot Hilight**. After Reset/Myset → Myset1 → Yes the row Spot Hilight reads On, whatever it was (V emulator,
  `myset-coverage/o/c1/07-spot.png`).
- Six rows should travel with a Myset and do not: Peaking, Lowest S/S Setting, Spot, Spot Hilight, Spot Shadow
  and Preset MF distance. Olympus's later bodies store every one of them in a custom mode (section 5).
  The change is data only, in place, 54 bytes per setting, no new code (section 6; proven in the emulator with the
  lists edited in RAM).

## 2. How a Myset decides what it stores (V code)

| Step | Where | What it does |
|---|---|---|
| Storage | prm tag 0x85D4: 9 banks × 2 planes × 701 words | Bank 0 is the backup of the current settings, 1–4 the menu's Mysets, 5–8 the copies a button or the dial loads. Only ids 0–700 exist in a bank: every accessor returns at `cmp 700` (0x7E67FBD3, 0x7E67FC02, 0x7E67FC58) |
| Which list | 0x7E6FFF86(bank) | banks 1–4 → **list A**, 415 ids at 0x7E84E194. Bank 0 and 5–8 → **list B**, 428 ids at 0x7E84E4D2 |
| Save | 0x7E700E89 → 0x7E706CBB(bank, mode, group) | for each id **of the list**: working bank[id] := user value (plane 0 or 1 by the mode's bank list). Then 0x7E67FB90 copies the whole working set (tag 0x8B64, 1,402 words) into the Myset bank. For bank 0 the save is 0x7E706B75, which walks the **per-mode bank list** (25 lists of 440 `{id, plane}` at 0x7E834A4C, index 0x7E83EF4C) and not list B |
| Recall | 0x7E700DAE → 0x7E67FB54 (bank → working set) → 0x7E7001CA → 0x7E706BDB | for each id **of the list**: user value := working bank[id]. The stored tags follow (seen: tag 0x9F91 after the recall) |
| Menu recall only | load_custom 0x7E6FCE7C, at 0x7E6FCEE7–0x7E6FCF01 | after the load: `mcon set(660, n)`, n = 1–4 (the call 0x7E6FCC72 at 0x7E6FCF01). The button and dial path (load_mymode 0x7E6FCDE8) does not do this |

**The membership rule: a setting is in a Myset when its id is in list A (menu Mysets) or list B (button, dial and the
backup). There is no per-setting flag and no tag range.** Both lists are plain u16 arrays; their lengths are immediates
in the code (0x7E706D12 `mov 415`, 0x7E706D1F `mov 428`).

The lists differ in 37 ids (`myset-coverage/lists.py`):

- Only in A (menu recall): 47, 48, 49, 54, 55, 56 (button functions; 47 = Fn Function, 48 = ◉ Function), 342, 343,
  427, 428, 557, 629.
- Only in B (button, dial): 43 and 109 (the shooting mode and its group), 279, 371–381, 395–398, 425, 426, 465–468,
  471.

So a menu recall brings back the button functions and keeps the shooting mode; the Myset button brings back the
shooting mode and does not touch 47, 48, 49, 54, 55, 56 (V lists; the first half V emulator, section 4).

### Check against the manual

E-PM2 manual, "Menu directory", printed p. 111–114, read as page images (`myset-coverage/manual/p111.png` –
`p114.png`); column *1 is "Can be added to [Myset]".

| Menu item | Manual *1 | List | Emulator |
|---|---|---|---|
| Picture Mode (p. 111) | ticked | 111 in A and B | restored |
| Full-time AF, MF Assist (p. 112) | ticked | not looked up by id | restored |
| Button Function (p. 112) | ticked | 47, 48 in A | 47 restored (menu recall) |
| ▶ Info, LV-Info (p. 113) | ticked | 257, 273 in A and B | restored |
| ISO (p. 113) | ticked | 6 in A and B | restored |
| Reset Lens (p. 112) | not ticked | not looked up by id | **not** restored |

The manual and the lists agree on every item tested (V).

## 3. The mod's settings

"Dormant" = a stock setting that no stock code reads, taken over for a row
(`experiments/2026-11-18-look-editor/settings.md`). All are in the MODE store, u8, with a full-reset default.

| Feature | Setting (id, tag) | Default | Read by | In list A / B |
|---|---|---|---|---|
| Film simulation choice | Picture Mode, 111, 0x9481 (stock) | 2 Natural | stock; `raw-edit-art-bkt` | A, B |
| Look pack (EPM2LOOK.BIN, loaded) | not a setting: the EEROM settings bank's unused tail, 53,680 B | – | the loader at start | – |
| Load Looks row | 449, 0xD7B1 (dormant) | 1 Off | the loader (an action row) | no |
| Peaking (Off, White, Red, Yellow, Blue: one row) | 458, 0x8971 (dormant) | 3 White | peaking code | no |
| Lowest S/S Setting | 653, 0x9F11 (dormant) | 0 Auto | `lss-core` | no |
| Spot Metering: Spot / Spot Hilight / Spot Shadow | 593, 0x94D1 / **660, 0x9F91** / 621, 0x9821 (dormant) | 0 Off | `spot-core` (TAGS table) | no |
| Level Gauge (LV-Info row) | 273, 0x30A1 (stock id, E-PL6 row) | 0 Off | stock LV-Info code | A, B |
| Level Adjust (calibration) | menu action 2213 (> 700: no bank value); the offsets are written by `api_adj_Set_Slope_Adjust`, store **U** | – | stock level code | no |
| Interval shooting: Time Lapse Settings, Frame, start wait, interval, movie | 482–486, 0xDE11–0xDE51 (stock ids, E-PL6 wiring) | 0, 99, 1, 1, 0 | stock interval code | no |
| Light Box | 257, 0x9171[4] (stock id, E-PL5 row) | 0 Off | `light-box-switch` | A, B |
| Snap focus: Fn Function = Preset MF | 47, 0x8612 (stock), a new code in its list | 15132 | stock key handler | A only |
| Snap focus: Preset MF distance | 451, 0xD7D1 (dormant) | 0 (shown as 2m) | `snap-focus` | no |
| Debug Log | 447, 0xD791 (dormant) | 0 Off | log code | no |
| Disable IBIS | **not a setting**: a build variant (`no_stabilizer`). The stock Image Stabilizer setting is ticked in the manual (p. 111) | – | – | – |
| ISO LOW (candidate, `exp/iso-low`) | a new value 0x0500 of the stock ISO setting, 6, 0x810A | 0 Auto | stock exposure code | A, B |
| Myset button (candidate, `exp/myset-button-2`) | the button's function 47–56 (stock); "a Myset is on" = mode dial tag 0x9954 = 53–56 (not a bank id); the mode from before = 43 in bank 0 | – | GMD2, FIX | 47, 48 A only; 43 B only |

The scan of all 701 ids against the firmware's tables is `myset-coverage/o/scan.tsv` (made with
`experiments/2026-11-18-look-editor/scripts/settings_scan.py`). None of the 23 free dormant settings of
`settings.md` is in list A or B (V).

## 4. Emulator proof

Method: value A, Shooting Menu 1 → Reset/Myset → Myset1 → Set, value B, Reset/Myset → Myset1 → Yes, read the menu
row and the stored value. Keys: `MENU RIGHT OK RIGHT OK DOWN RIGHT OK` saves, `MENU RIGHT OK RIGHT OK DOWN OK UP OK`
recalls (the dialog opens on No). "user" is the settings plane the menus show (tag 0x8B54).

### 4.1 Through the menu rows (pinned image)

Runs `a1`, `a3` (values A and the save), `b1` (values B), `c1` (recall and every page). Screenshots:
`myset-coverage/o/a1/sheet.png`, `o/a3/sheet.png`, `o/b1/sheet.png`, `o/c1/sheet.png`.

| Row | A | B | After the recall | Result |
|---|---|---|---|---|
| Picture Mode (control, ticked) | Natural | Pop Art (ART 1) | Natural (user 111 = 2) | saved and restored |
| Full-time AF (control, ticked) | On | Off | On | saved and restored |
| MF Assist (control, ticked) | On | Off | On | saved and restored |
| Reset Lens (control, not ticked) | Off | On | On | not restored: the method tells the two apart |
| Preset MF distance | 3.5m | 5m | 5m (user 451 = 3) | **not restored** |
| Peaking | Red | Yellow | Yellow (user 458 = 4, tag 0x8971 = 4) | **not restored** |
| Lowest S/S Setting | 40 | 25 | 25 (user 653 = 5, tag 0x9F11 = 5) | **not restored** |
| Spot | On | Off | Off | **not restored** |
| Spot Shadow | On | Off | Off | **not restored** |
| Spot Hilight | Off | Off | **On** (user 660 = 1, tag 0x9F91 = 1) | **written by the recall** |
| Debug Log | On | Off | Off | not restored |

Light Box and Level Gauge, `round-info.sh` (`o/info-sheet.png`): both On, save, both Off, recall → both **On**
(user 257 = 1, 273 = 1): saved and restored.

ISO LOW on `build/iso-low.BIN` (sha256 `7b410def…f2a6`), runs `i1`, `i2` (`o/i2/sheet.png`): ISO LOW, save, ISO 200,
recall → live view shows **ISO LOW** (user 6 = 1280): saved and restored.

Setting 660 alone, run `r2`: 660 = 0, save, recall → 660 = 1, with no row touched.

### 4.2 By value (pinned image), `round-poke.sh`

Value A written into the user plane, save in the menu, value B, recall in the menu.

| Id | A → B → after | Result |
|---|---|---|
| 111 Picture Mode | 1 → 3 → 1 | restored |
| 47 Fn Function | 44 → 15132 → 44 | restored (menu recall) |
| 257 Light Box, 273 Level Gauge | 1 → 0 → 1 | restored |
| 482–486 interval | 1, 50, 5, 7, 1 → 0, 20, 2, 3, 0 → 0, 20, 2, 3, 0 | not restored |
| 451, 593, 621, 653, 458, 447 | → B | not restored |
| 446, 448 (free dormant) | → B | not restored |
| 660 | 1 → 0 → 1 | the recall's own write (4.1) |
| 25 | 2 → 0 → 0 | no result: 25 is the focus mode in use, a written value does not hold. Full-time AF and MF Assist are the AF controls |

### 4.3 The Myset button (`build/myset-button-2.BIN`, sha256 `00844e37…de9b`), `round-button.sh`

Fn = Myset1. Values A, save, values B, Fn (dial 53), Fn (dial 1).

| Id | B → Myset on → Myset off |
|---|---|
| 111, 257, 273 | B → A → B |
| 482, 483, 451, 593, 621, 653, 458, 447 | B → B → B (not in the Myset) |
| 660 | 0 → 0 → 0 (the button path does not write it) |

### 4.4 What the emulator cannot show

- The look pack: Load Looks needs a card with a pack; not run. That the pack is outside the Myset banks is **I**
  (it is not a setting id; banks hold ids 0–700 only).
- Level Adjust: the lab has no tilt input; where the offsets are stored is **U**. Not a setting id, so not in a
  Myset (**I**).
- Snap focus switched on (the lens at the distance) while a Myset is recalled: no lens in the lab. **U**.
- Interval shooting running; any picture.
- Rows shown for 660 = 2, 3, 4 (after Myset2–4): not run. `spot-core` tests the value against 0, so 2–4 act as On
  (**I**, from `gen/spot-core/spot.s`).

## 5. Should it travel with a Myset?

Nearest stock setting: E-PM2 manual p. 111–114; PEN-F manual p. 158–164 (*1 "Can be added to [Assign Custom Modes]",
`manual/penf-pdf158.png`, `160`, `162`, `164`); E-M1 Mark III manual p. 309, 312, 313 (`manual/em1m3-crops.png`).

| Setting | Should it | Reason | Stock treats the nearest setting |
|---|---|---|---|
| Film simulation choice | yes (it is) | the heart of a "favourite" | Picture Mode ticked (E-PM2 p. 111) |
| Look pack | no | a property of the camera: one pack, 53 KB, for all four Mysets. A Myset names an ART entry, and shows whatever simulation the loaded pack has there | no stock equal |
| Peaking | **yes** | a manual-focus Myset wants the lines on, an AF one does not care | MF Assist ticked (E-PM2 p. 112); Peaking and Peaking Color ticked (PEN-F p. 160, E-M1 III p. 309, 312) |
| Lowest S/S Setting | **yes** | street or sport needs 1/250, a tripod Myset does not | ISO-Auto Set ticked (E-PM2 p. 113); Lowest S/S Setting ticked (E-M1 III p. 313) |
| Spot, Spot Hilight, Spot Shadow | **yes** | how the camera meters is a per-situation choice | Metering ticked (E-PM2 p. 113); the three Spot Metering rows ticked (PEN-F p. 162) |
| Preset MF distance | **yes** | 2 m for the street, Hyperfocal for landscape | Preset MF distance ticked (E-M1 III p. 309) |
| Fn Function = Preset MF | yes for a menu recall (it is) | the reporter's "favourite" includes the buttons | Button Function ticked (E-PM2 p. 112) |
| Level Gauge | yes (it is) | a screen choice per situation | LV-Info ticked (E-PM2 p. 113) |
| Level Adjust | no | a property of the body | Level Adjust not ticked (PEN-F p. 164) |
| Interval settings | no | a session task, not a way of shooting; Time Lapse Settings On in a Myset could arm a sequence at a button press (I) | Intrvl. Sh./Time Lapse not ticked (PEN-F p. 158) |
| Light Box | yes (it is); harmless | a playback preference | ▶ Info ticked (E-PM2 p. 113) |
| Debug Log | no | a developer switch for the session | no stock equal |
| ISO LOW | yes (it is) | an ISO value | ISO ticked (E-PM2 p. 113) |
| Disable IBIS | not a setting | – | – |

Nothing that is in a Myset today should come out.

## 6. What a change would take

### 6.1 Spot Hilight and setting 660 (a defect, wanted with or without the Myset work)

| Option | Bytes and where | A mistake costs | Proof |
|---|---|---|---|
| **a. Move Spot Hilight to another free dormant setting** (for example 402, 0x6281, or 37, 0x8461) | data only, in the mod's own tables: the tag word in `spot-core`'s TAGS (2 B) and the row, list descriptor and value record that `spot-menu` re-keys. No new bytes | a wrong row; a normal card update recovers. The stored Spot Hilight value starts again at Off | run `r2` and the menu round: Spot Hilight stays as set after a menu recall of each Myset; the menu crawl and screenshot comparison |
| b. Remove stock's write | the `call` at 0x7E6FCF01 (5 B, segment 1 code) to no-ops | segment 1 code; no stock code reads 660 (settings.md), so stock loses nothing (I) | the same |

Option a first: it stays out of stock code. Camera probe to see the defect: set Spot Hilight Off, Shooting Menu 1 →
Reset/Myset → Myset1 → Yes, then Custom Menu E → Spot Metering: Spot Hilight reads On.

`settings.md` lists 660 as "no stock reference at all". The write was missed because its trace had no Myset recall.
The other ids were checked here: of the 164 call sites of the mode controller's set (0x7E6FCC72), only this one names
an id the mod uses (V, `myset-coverage/callers.py`, constants within 40 B before the call).

### 6.2 The six rows that should be in a Myset

Least change first.

| # | Change | Bytes and where | Status |
|---|---|---|---|
| 1 | **List edit.** Put each id in place of a member id that no stock code names, in list A, list B and each of the 25 per-mode bank lists | 27 words = **54 B per setting, in place**, segment 1 data (0x7E834A4C–0x7E84E82A). Six settings: 324 B changed, **0 new bytes** | proven in RAM (below) |
| 2 | Move each row to a member setting that no stock code names | data in the mod's tables plus the tag constants in `lss-core`, `spot-core`, the peaking code and `snap-focus`: flashed, working code would move, and every stored value resets | not tried; no gain over 1 |
| 3 | Make the lists longer | both lists and 25 bank lists moved (about 46 KB of tables) and the length immediates and pointers in segment 1 code changed | not sensible |

Member ids that no stock code names (code references 0, no operation hook, no conflict or dependency rule, no menu;
`o/scan.tsv`): 106, 542, 552, 617, 620, 622, and 88, 168, 571, 640, 641, 648–651 (wider types). This is a static
result (**I**). Before use, each needs the runtime trace of `settings.md` with a Myset save, a menu recall and a
button press added.

**Emulator proof of the list edit** (the lists changed in RAM after the start, `listedit.py`; 653, 458, 451, 593,
621 in place of 106, 542, 552, 617, 620):

| Run | Result | Label |
|---|---|---|
| `round-listedit.sh`: A, save, B, menu recall | all five back at A, and their tags follow (0x9F11 = 5, 0x8971 = 2, 0xD7D1 = 3, 0x94D1 = 1, 0x9821 = 1); Debug Log (not edited) stays B | V |
| `round-modechange.sh`: P → ART → P | the values hold, as on the pinned image | V |
| `round-button-listedit.sh`, lists A and B only | Myset on gives A; **Myset off leaves A** (B expected). The backup in bank 0 is written from the per-mode bank list, where the ids are not | V: lists A and B alone are a defect |
| the same with the 25 bank lists edited too | on gives A, off gives **B** | V |

Not shown, needs a built image: a power cycle, Reset → Basic and Full, `boot-test`, `hookcheck.py` (no hook is added),
`update-path-test`. The rows would not be reset by Reset → Basic (they are in no standard-reset list), as today.

What a mistake costs: the lists are read by the settings code at a Myset save or recall, a mode change and the
start. An id above 700 is ignored by the accessors (V, the `cmp 700` checks); a wrong id below it saves or restores
the wrong setting. No code is moved or added. Recoverable by a normal card update. Segment 1 is the load segment the
project ranks last, so the built image should pass the emulator runs above before a flash.

Free space, measured on the pinned build today (`tools/freespace.py check --build data/builds/snap-focus.json`: PASS;
`freeruns.py`): 463 B free in the area 0x7EBF1090–0x7EBF3BAD (longest run 64 B), 35 B in 0x7EBB1F4C–0x7EBB304C.
None of it is needed.

### 6.3 Button Function inside a Myset

The UX study's finding stands and is now explained: list A holds the button functions, list B does not.

- A menu recall of a Myset saved before the button was set removes the Myset button; the candidate's FIX then leaves
  the Myset (V, `exp/myset-button-2` notes).
- The Myset button itself never changes a button function, so it cannot switch itself off (V lists).
- So Fn Function = Preset MF comes with a menu recall and not with the Myset button. A "favourite" switched by the
  button cannot give Fn a second role. Adding 47 to list B would let a Myset take the button away from itself: leave it.

## 7. Summary

| Feature | Setting | In a Myset today | Should it be | What it would take |
|---|---|---|---|---|
| Film simulation | Picture Mode 111 | yes (V) | yes | – |
| Look pack | EEROM tail | no (I) | no | – |
| Load Looks | 449 | no (V list) | no | – |
| Peaking | 458 | **no** (V) | **yes** | list edit, 54 B in place |
| Lowest S/S Setting | 653 | **no** (V) | **yes** | list edit, 54 B in place |
| Spot | 593 | **no** (V) | **yes** | list edit, 54 B in place |
| Spot Hilight | 660 | **no, and a menu recall sets it On** (V) | **yes** | move it off 660 (data), then list edit, 54 B |
| Spot Shadow | 621 | **no** (V) | **yes** | list edit, 54 B in place |
| Preset MF distance | 451 | **no** (V) | **yes** | list edit, 54 B in place |
| Fn Function = Preset MF | 47 | menu recall yes (V), button no (V list) | as it is | – |
| Level Gauge | 273 | yes (V) | yes | – |
| Level Adjust | adjustment store | no (I) | no | – |
| Interval shooting | 482–486 | no (V) | no | – |
| Light Box | 257 | yes (V) | yes | – |
| Debug Log | 447 | no (V) | no | – |
| Disable IBIS | build variant | not a setting | – | – |
| ISO LOW | ISO 6 | yes (V, iso-low image) | yes | – |
| Myset button | 47–56; dial tag 0x9954 | button functions: menu recall only (V) | as it is | – |

### Recommendation

1. **Fix Spot Hilight now**, apart from the Myset work: move it off setting 660. Every menu recall of a Myset turns
   it On in the pinned build.
2. **Add the six rows to the Myset lists** in the same build as the Myset button: Peaking, Lowest S/S Setting, Spot,
   Spot Hilight, Spot Shadow, Preset MF distance. Data only, 324 B in place. Edit all 27 lists per setting: lists A
   and B alone break "Myset off".
3. **Leave** the look pack, Load Looks, Level Adjust, the interval settings, Debug Log and the button functions.
4. In the Myset guide, say that a Myset keeps the film simulation's entry and not the pack.

Camera run, one flash: each of the six rows set, a Myset saved, the rows changed, then a menu recall and the Myset
button on and off, with the rows read after each; a power cycle with the Myset on; Reset → Basic.

## 8. Files

All under `myset-coverage/`.

| File | What |
|---|---|
| `probe.mjs`, `m.sh` | the lab driver (the issue-40 probe plus `user`, `pokeuser`, `tags`, `userdump`) and its wrapper |
| `lists.py`, `listedit.py`, `callers.py` | the two lists; the RAM edit; call sites of a function |
| `round-poke.sh`, `round-button.sh`, `round-info.sh`, `round-listedit.sh`, `round-modechange.sh`, `round-button-listedit.sh` | the runs of sections 4 and 6 |
| `o/a1`, `o/a3`, `o/b1`, `o/c1` | the menu round (`sheet.png` in each) |
| `o/info-sheet.png`, `o/i2/sheet.png` | Light Box and Level Gauge; ISO LOW |
| `o/scan.tsv`, `o/mconset-callers.txt` | the settings table scan; the callers of the mode controller's set |
| `manual/` | the manual pages as images |
| `st/` | emulator states (`p0` = the pinned image in P) |
