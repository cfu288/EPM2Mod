# Link a Myset to a lens (GitHub issue 187)

Date: 2026-12-26. Base build: `data/builds/webcam-17.json`. Status: design. No feature code exists yet.
Each claim is marked V (verified, with the place), I (inferred) or U (unknown).

## 1. User stories

1. I link my 17mm to Myset1 and my 45mm to Myset2, so that changing the lens also changes my settings.
2. I attach a lens that I did not link, and my settings stay as they are.
3. I choose another Myset by hand, and it stays until I attach a linked lens again.
4. I switch the camera off and on with the same lens, and everything is as I left it.
5. I change the lens while the camera is off, and it starts in the Myset of the new lens.
6. I see in the Reset/Myset list which lens each Myset belongs to.
7. I switch the feature off for a day, and my links are still there when I switch it on again.

## 2. State machine

The camera keeps four things. `last` is the last lens seen and survives power-off. `attached` is the lens seen in this
session, or none. `links` holds one lens for each Myset. `by lens` marks that the Myset that is on was chosen by a lens.

Source of a cell: **issue** (issue 187), **owner** (2026-12-26), **existing** (shipped Myset behavior:
`docs/guide/mysets.md`), **#99** (branch `feat/myset-cycle`), **coordinator** (settled on 2026-12-26 by the coordinating session from
precedent or the issue, not by the owner), or **open** (with the owner, not built). Q is the number in section 3.

"Select" means: switch the linked Myset on, with the shooting mode and settings saved in it.

### 2.1 A lens is attached

| Cell | Situation | Lens with a link | Lens with no link, or with no contacts | Source |
|---|---|---|---|---|
| A1 | Live view in P, A, S or M | select | nothing changes | issue |
| A2 | Another Myset is on, chosen by a lens | select | that Myset stays on | issue; owner |
| A3 | Another Myset is on, chosen by Fn, the movie button or the top menu | select | that Myset stays on | issue (17mm, 45mm example); owner |
| A4 | The linked Myset is already on | stays on, changed settings are kept | stays on | coordinator, Q1 |
| A5 | iAUTO, ART or SCN | open | nothing changes | open, Q2 |
| A6 | Movie mode | nothing now, select on return to a still mode | nothing changes | coordinator, Q3 |
| A7 | A movie records | nothing now, select after the movie | nothing changes | coordinator, Q4 |
| A8 | Playback, a menu open, an exposure or interval shooting | nothing now, select on return to live view | nothing changes | coordinator, Q4 |
| A9 | The same lens is taken off and put back in live view | select | nothing changes | coordinator, Q5 |
| A10 | Mysets by Lens is Off | nothing changes | nothing changes | issue |

Taking a lens off changes nothing by itself (issue: only attaching selects).

### 2.2 Start, sleep and wake

| Cell | Event | Result | Source |
|---|---|---|---|
| B1 | Start with the lens from power-off | everything stays as it was left | issue |
| B2 | Start with another lens that has a link | select | issue |
| B3 | Start with another lens that has no link | nothing changes | issue; owner |
| B4 | Start with no lens, then attach the lens from power-off | nothing changes | coordinator, Q6 |
| B5 | Start with no lens, then attach another linked lens | select | issue |
| B6 | Sleep and wake with the same lens | nothing changes | coordinator, Q7 |
| B7 | Lens changed during sleep | select, as at a start | coordinator, Q7 |

### 2.3 I change the mode or a link by hand

| Cell | Event | Result | Source |
|---|---|---|---|
| C1 | MENU, OK while a lens-selected Myset is on | back to the mode and settings from before the Myset | existing |
| C2 | Fn or the movie button is set to the Myset that is on | one press leaves it, back to the mode and settings from before | existing |
| C3 | Fn or the movie button is set to another Myset, and a lens chose the Myset that is on | open | open, Q8 (the shipped button does nothing here) |
| C4 | Another Myset is chosen on the top menu | that Myset is on until a linked lens is attached | issue |
| C5 | I left the lens-selected Myset by hand | it stays off until a linked lens is attached | issue |
| C6 | Myset Cycle is pressed while a lens-selected Myset is on | the next saved Myset; after the last one, the mode from before | #99 |
| C7 | Link Lens | the link is stored and Mysets by Lens turns On | issue |
| C8 | Link Lens, or Mysets by Lens set to On, with the linked lens attached | open | open, Q9 |
| C9 | Link a lens that another Myset has | the link moves | issue |
| C10 | Link another lens to a linked Myset | the old link is replaced | issue |
| C11 | Unlink Lens, or Mysets by Lens set to Off, while that Myset is on | the Myset stays on until I leave it | coordinator, Q10 |
| C12 | Mysets by Lens set to Off | the links are kept | issue |
| C13 | Set on a linked Myset | the link is kept | issue |
| C14 | Reset on a linked Myset | the link is removed | issue |
| C15 | Reset on the Myset that is on by the lens | it stays on until I leave it | coordinator, Q10 |
| C16 | Reset, Full | links removed, Mysets by Lens Off | coordinator, Q11 |
| C17 | Reset, Basic | links and the row are kept | coordinator, Q11 |

### 2.4 Facts that only a camera can settle

- Whether the handler that applies a new shooting mode (0x7ECD5270) runs when a lens is attached: U. Its lens entry is V in the firmware.
- How soon after a start the lens reports its model: U. A late report looks like B4, so B4 must not select.
- Whether the lens state goes to "no lens" during sleep: U. If it does, B6 needs a guard against A9.

## 3. Questions

Settled by the coordinating session, not by the owner:

- Q1 (A4): the changes made in the Myset are kept.
- Q3 (A6): the Myset waits for a still mode.
- Q4 (A7, A8): the Myset switches on when live view returns.
- Q5 (A9): the same lens put back selects its Myset again.
- Q6 (B4): the lens from power-off counts as the same lens. Provisional: a camera must show how late a lens reports.
- Q7 (B6, B7): waking works like a start.
- Q10 (C11, C15): the Myset stays on until I leave it.
- Q11 (C16, C17): Reset, Full removes the links and sets the row to Off. Reset, Basic keeps both.

With the owner. No code is written for these, and each gets one place in the code:

| Question | Options | Recommended by the author | Recommended by the coordinator |
|---|---|---|---|
| Q2 (A5): a linked lens is attached in iAUTO, ART or SCN | select, or wait for P, A, S or M | select | wait: leaving the Myset cannot return to iAUTO |
| Q8 (C3): Fn is set to another Myset | switch to it, or do nothing as shipped | switch | switch, only when a lens chose the Myset that is on |
| Q9 (C8): linking, or the row set to On, with the linked lens attached | at once, or at the next attach | next attach | at once: My1 in live view confirms the link |

With the limit "a lens chose the Myset", Q8 needs the mark `by lens`, which Q10 needs too. The limit itself is one comparison (I).

## 4. Menu: the Set/Reset page takes a third entry

V in the emulator on webcam-17: the page is a list (ids 96 to 99, one for each Myset) with a count and an item table in
segment 3. With count 3 and a third item, DOWN reaches it and it draws like the other two. An item whose state word is 0
is skipped, not drawn gray. **Departure from the issue's wording:** when the Myset has no data or no lens is attached,
Link Lens is missing from the list. The issue says it is not available. OK passes the item number to
0x7EDED36B, which saves for 0, resets for 1 and does nothing for 2: that is the place for the link.

The value beside a Myset in the list is a text id for each row, so "Set 17mm" needs four text ids of its own. Not built
yet: I.
