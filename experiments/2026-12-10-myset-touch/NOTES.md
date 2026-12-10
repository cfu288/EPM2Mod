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
