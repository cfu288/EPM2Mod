# A touch on a Myset row of the mode screen (myset-panel-12)

Date: 2026-12-10. The owner's report on myset-panel-11, the release build: "myset touch targets on the menu don't
work". Labels: **V** verified (firmware bytes read here, or a lab run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0.

## 1. How the stock mode screen takes a touch

| Fact | Label |
|---|---|
| The mode screen is GuiTouch panel 24: binding table 0x7EFE42EC, descriptor RAM 0x602BCAC4, area table 0x7EFE3570 in 720 x 480 points. Area 26 is the MENU icon (x 0-109, y 420-479); 27 ART, 28 iAUTO (x 120-239, y 0-479), 29 SCN, 30 movie; 31-34 P, A, S, M (x 480-599, split at y 180, 280, 380); 35 SETUP | V bytes. That panel 24 is this screen: I (15a: SS_MENU_MAIN TOP_MENU opens panel 24) |
| Press (map 0): area 27-35 run handler 4, 0x7EDDEB21 -> 0x7EDDEB3C, which maps the area to a code 41-49 (table 0x7EFEDC9C) and posts event 0x9A45 with it. The mode screen state's slot 0x7EDB3239 (vtable word 0x7EFD3D0C) calls 0x7EDFDE77 with the code, which moves the cursor to the place (table 0x7F00E174: 41-49 -> entries 2-10) and does nothing when it is there already | V code; the event-to-slot link I |
| Tap (map 3): handler 2, 0x7EDDEAB1, checks that the point is still in the area (0x7EDE13B4) and posts OK 0x900C. OK confirms the entry under the cursor (0x7EDFDCC4). So one tap selects and loads, as for P, A, S or M | V code |
| The press point {u16 x, u16 y} is stored before the action, at +26 of the touch panel object *(0x602B5EB4) (TOUCH listener 0x7EDE040E -> 0x7EDE147B -> 0x7ECED894); the hit test 0x7ECFF6A6 reads x then y | V code |

**Cause (V lab, section 3):** the Myset rows stand on area 28, one column. A press on any row gives code 42; the
cursor goes to the place or stays; the tap's OK loads the Myset that the place already holds (the highlighted one).
On myset-panel-11 the lab loads that Myset for every row.

## 2. The fix: myset-touch (`gen/myset/touch.s`, `gen/myset/mkspec_touch.py`)

TOUCH replaces the call of 0x7EDFDE77 in the slot (0x7EDB3248, `call TOUCH,[d2,d3,a2,a3],40`, 7 bytes as before).
With code 42, the cursor already on the place (entry 3), the place holding a Myset and two or more Mysets saved, it
reads y, finds the cell as panel2.s draws it (height 394 / n, the first top 480 - n x height; y above it is the first
cell), makes that cell's Myset the place's (E1: mode 16+k, text 604+k) and calls the screen's update, as the arrow
keys do. Then it calls 0x7EDFDE77 as before, and the tap's OK loads the row's Myset. Every other press is the stock
path: with the cursor on another place the press on the place's label moves the cursor there and the tap loads the
label's Myset.

285 B in the string pool 0x7E79944E-0x7E79A16B after log-pc-off's code (`tools/freespace.py area`: USABLE-DATA,
console-restore and log-pc-off run code there on the camera; 905 B of the free run left). hookcheck: the code is
entered only from late code.

Debug Log: `myset_touch` (2831) at each press on a place: what.result (picked, elsewhere, no_myset, one_saved,
no_point, other_place), the code, the cell, the rows; touch.y, the saved Mysets, the place's mode after the press.
Dictionary `data/logdict/events-76a0f6d2ff15d57e.json`.

## 3. Lab test (`scripts/touch.sh`, `scripts/touch-probe.mjs`)

The E101 lab has no touch controller. The probe drives the same entry the press does: it writes the press point
where the listener stores it, then makes the next UP key's call of its slot (0x7EDB2AC0, a slot of the same vtable
called by the same dispatcher, V lab: the UP key runs it) enter the touch slot 0x7EDB3239 with a1 = the code. The
slot reads only a1 (V code). The tap is the OK key (I: the tap posts 0x900C, the OK key's event). The result is the
dial state after OK (prm tag 0x9954: 53-56 Myset1-4, 49 iAUTO).

| Case | myset-panel-11 | myset-panel-12 |
|---|---|---|
| 4 saved: rows 1-4 (y 130, 230, 330, 430), the text line (y 40), row 2 after two ▼ | rows 2-4 and the ▼ case load the highlighted Myset: FAIL | 53, 54, 55, 56, 53, 54: PASS |
| 3 saved (Myset2-4): rows 1-3 | rows 2, 3 FAIL | 54, 55, 56 |
| 2 saved: rows 1, 2 | row 2 FAIL | 53, 54 |
| The cursor on P, press on the place's label | 53 | 53 (result elsewhere) |
| The cursor on the place, press on P (code 45) | P (1) | P (1, result other_place) |
| 1 saved (Myset2) | 54 | 54 (one_saved) |
| None saved: the place is iAUTO | 49 | 49 (no_myset) |

panel-11: 7 FAIL, exit 1. panel-12: 15 PASS, exit 0, each with its `myset_touch` record.

## 4. What only the camera shows

That the screen is panel 24 and the touch reaches the slot as in section 1; the tap's OK; the point's coordinates on
the real panel. The camera check is criterion TCH of `experiments/2026-12-09-release-test/NOTES.md` section 7.

## 5. The place's label after a Myset is left: myset-label (myset-panel-13)

**The defect (owner, panel-12 run, log session 6):** after Myset1 was left by choosing P on the mode screen, the
screen opened again with the label "My1" over iAUTO, which reads as Myset1 still being on.

**Where the label comes from (V code, V lab):** OPEN's SETE1 (myset-modescreen) makes the place's record E1 the Myset
that is on, else the one shown last time, else Myset1, so that OK on the place loads one. With the cursor on another
place PANEL (myset-panel-4, moved to 0x7E813A26 by console-restore) writes E1's name into widget 16 and shows it
(`call 0x7EDC1851` at 0x7E813AAA). E1 is right for OK and for the list; it is wrong for a label that says what is on.

**The fix:** SHOWL in place of that call. It asks getModeDialState (CameraCommon vt+68, the call GMD2 uses): 16-19 =
Myset1-4 on. Then it writes that Myset's name (panel2.s's "My1"-"My4") and shows the label; with no Myset on it
hides the label, so the picture's own "iAUTO" shows. Why not a neutral word: the firmware's 34 language tables have
no text "Myset" alone (only "Myset1"-"Myset4" and "Reset/Myset", V: every text of the English table read), and the
owner's rule was a firmware text or else iAUTO's own label. The cells and the text line on the place are unchanged.
Because the label follows the mode that is on, every way out of a Myset clears it. 79 B after TOUCH in the same pool;
Debug Log `myset_label` (2832): shown, the mode dial state. Dictionary `events-177ffd2fb69fe54a.json`.

**Lab (`scripts/label.sh`):** after each way in or out, MENU, then the last `myset_label` record and the screen's box
at plane x 128-226, y 209-259:

| Case | panel-12 | panel-13 |
|---|---|---|
| No Myset on | box shows (My1) | none |
| Myset1 on by OK on the place / Myset3 by a touch on its row / Myset1 by Fn | box shows | My1 / My3 / My1 |
| Left by the screen's keys (▼ to A, OK) / MENU, OK / a touch on P / Fn | box shows (FAIL) | none |
| A touch load and leave change no Myset bank 1-8 | PASS | PASS |

panel-13: 9 of 9 PASS; panel-12: 8 FAIL (it has no `myset_label`, and its box shows in every case). `touch.sh` on
panel-13: 15 of 15 PASS.

## 6. The settings that release12's run 1 changed (35, 46, 69, 80, 111, 318, 566, 616, 665)

`app tool getmodeinfo` prints per id: GetInfo, GetUser, then 0x7E67FBFD(id, 0) and (id, 1), then 0 (V: printer
0x7E6FD8C6). In the lab the same ids change in Myset bank 0, plane 1, after one load of a Myset and one leave, on
panel-11 by keys and on panel-12 by touch alike (V lab: 9 entries each, bank 0 only; banks 1-8, the user plane and
the working set unchanged). Bank 0 is where a Myset keeps the settings from before it (GMD2's PREV reads it), so
entering a Myset writes it: stock behaviour of the Myset modes, not of the touch path. release11's run 1 did the same
loads and showed no change because bank 0 already held the same values; release12's arm found Myset1 on (its current
values are Myset1's: 2 = 170, 9 = 1, 85 = 31, 111 = 100, 384 = 2, 385 = 1), so the run's first leave and later
entries wrote other values. The fourth column is that bank's plane 1 (I: the column-to-bank mapping from the lab's
equal ids).

## 7. The list at every cursor place: myset-list (myset-panel-14)

**The defect (owner, camera, 2026-12-10, myset-panel-13):** with Mysets for iAUTO On, the mode screen opens with
iAUTO's picture (or no label) in the place of iAUTO. The saved Mysets show only after the arrow keys move the cursor
onto the place, so a touch on a row works only after the keys.

**Cause (V code, V lab):** PANEL (panel2.s) draws the cells only when the entry under the cursor is 3 (the place);
for any other entry it draws myset-label's label or nothing. TOUCH (touch.s) passes through unless the cursor is on
entry 3, so a press with the cursor on P moves the cursor to the place and the tap loads E1, the Myset the place held.

### Acceptance criteria (written before the build)

"On" means: the mode dial state is Myset1-4 (prm 0x9954 53-56; getModeDialState 16-19, the same state).

| Id | Criterion |
|---|---|
| L1 | Mysets for iAUTO On, two or more saved: the mode screen opens with the list of saved Mysets in the place of iAUTO, with the cursor on P, A, S, M, ART, SCN, movie, SETUP or the place |
| L2 | One saved: its row shows the same way. None saved: the place is stock iAUTO |
| L3 | With the cursor on the place: the strip, the row that OK loads in blue, as before |
| L4 | With the cursor elsewhere, the Myset that is on is marked in a way that is not the cursor's (no white strip, no blue); with no Myset on, no row is marked. Also while the cursor moves through the list, the Myset that is on stays marked |
| L5 | A touch on a row loads that Myset in one tap, wherever the cursor is; the press picks the row, the tap's OK loads it, the screen closes and live view shows the Myset. A touch on P, A, S, M, SCN, ART, movie or SETUP is stock |
| L6 | A tap on the row of the Myset that is on: the screen closes, nothing is loaded again |
| L7 | Keys unchanged: ▲▼ on the place move between rows, OK loads |
| L8 | Every way out of a Myset clears the mark: Fn, MENU-OK, a key or touch choice of another mode |
| L9 | A load and a leave change no Myset bank 1-8 |
| L10 | The Debug Log records each list draw (rows, the mark, the cursor), each touch decision (row or pass-through reason) and each load |

### The change (`gen/myset/list.s`, `gen/myset/mkspec_list.py`)

- PANEL: the branch to the label path after `cmp 3` (0x7E813A53) becomes two nops: LIST runs for every cursor place.
  The label (widget 16) is hidden at LIST's start, so myset-label's SHOWL no longer runs.
- COLOR replaces PANEL's choice of a cell's text colour (0x7E813B57, 11 B) and also sets the cell's background each
  draw. Cursor on the place: background white (4); the row that OK loads blue (30), the Myset that is on black (16),
  the others gray blue (20). Cursor elsewhere: myset-panel-1's list, camera-tested 2026-12-09: a row dark gray
  0x44474C (11) with white text (22), the Myset that is on that list's "row in use", pale blue white 0xDAE4FD (19)
  with black text (16). The firmware's own mode screen has no list state for this: the stock picture draws an
  unselected place as white letters on the photo, which would not cover the picture's "iAUTO".
- HINTL replaces PANEL's hint test (0x7E813BF9, 7 B): the "My ▲▼" hint shows only with the cursor on the place.
  It writes `myset_list` (2833): list.mode (getModeDialState), list.entry, list.current (E1's mode), list.rows;
  the Mysets listed.
- TOUCH: the `beq` past the jump out when the cursor is not on the place (0x7E799586) becomes `bra`. The press
  picks the row and sets E1 before the stock routine moves the cursor; the tap's OK loads E1. `myset_touch` gives
  `picked` for such a press; `elsewhere` no longer occurs.

185 B after SHOWL in the pool 0x7E79944E-0x7E79A16B (from 0x7E7996D6; 641 B of the free run left). hookcheck: the
code is entered only from late code (PANEL). Dictionary `data/logdict/events-292f62eee74e996a.json`.

### Lab (`tools/release-test/lab/list.sh`, Disable IBIS images)

36 cases: the list on open with the cursor on P, A, S, M, movie, SETUP and the place (picture: each row's background
and text colour; log: `myset_list`); one and none saved; the mark after a load by keys, by Fn and by a touch, and
none after a leave by Fn, MENU-OK and the keys; a touch on each row with the cursor on P, A, S, M and SETUP, at
row 1's bottom edge (y 185) and row 2's top and bottom edges (y 186, 283), with 1, 2, 3 and 4 saved; after each
load the screen is closed (no cell on the live view picture) and the dial state is the Myset's; a tap on the Myset
that is on loads nothing (no `myset_mode`); a touch on P from S and from the place; the keys; the banks.

| | myset-panel-13 | myset-panel-14 |
|---|---|---|
| `list.sh` | 9 PASS, 27 FAIL, exit 1 (the stock paths pass) | 36 PASS, exit 0 |
| `touch.sh` (without its case of a touch with the cursor elsewhere, now in list.sh) | 14 PASS, exit 0 | 14 PASS, exit 0 |

After a load the screen opens next with the cursor on the Myset's own shooting mode (P in the lab, where the Mysets
were saved in P), as the stock screen opens on the mode in use, with that Myset marked. `label.sh` fails on
myset-panel-14 by design: no `myset_label` record and no label.

### Unknown until the camera run

The look of the dark list and the pale row on the real panel (the lab has no picture behind the screen); that the
press with the cursor elsewhere reaches TOUCH as in section 1 (the panel-12 camera run pressed the rows only with the
cursor on the place); flicker while the cursor moves. Criteria LIST and TCH of `docs/release-tests/myset-panel-14.md`.
