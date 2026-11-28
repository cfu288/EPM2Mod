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
