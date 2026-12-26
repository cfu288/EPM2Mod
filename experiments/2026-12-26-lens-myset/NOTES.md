# Link a Myset to a lens (GitHub issue 187)

Date: 2026-12-26. Base build: `data/builds/webcam-17.json`. Status: built as
`data/builds/myset-lens-1.json` and tested in the emulator. No camera has run it.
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

Each transition has a permanent ID, `lens_mysets/...`. Tests name the IDs they check. Section 2.4, section 3 and the
code leave the prefix out.

Source of a transition: **issue** (issue 187), **owner** (2026-12-26), **existing** (shipped Myset behavior:
`docs/guide/mysets.md`), **#99** (branch `feat/myset-cycle`), or **coordinator** (settled on 2026-12-26 by the coordinating
session from precedent or the issue, not by the owner). Q is the number in section 3.

"Select" means: switch the linked Myset on, with the shooting mode and settings saved in it.

### 2.1 A lens is attached

| ID | Situation when a linked lens is attached | Result | Source |
|---|---|---|---|
| `lens_mysets/attach-linked` | Live view in P, A, S or M | select | issue |
| `lens_mysets/attach-over-lens-myset` | Another Myset is on, chosen by a lens | select | issue |
| `lens_mysets/attach-over-chosen-myset` | Another Myset is on, chosen by Fn, the movie button or the top menu | select | issue (17mm, 45mm example) |
| `lens_mysets/attach-already-on` | The linked Myset is already on | stays on, changed settings are kept | coordinator, Q1 |
| `lens_mysets/attach-in-other-mode` | iAUTO, ART or SCN | nothing now, select on return to P, A, S or M | owner, Q2; the wait is the coordinator's reading |
| `lens_mysets/attach-in-movie-mode` | Movie mode | nothing now, select on return to P, A, S or M | owner, Q2; the wait is the coordinator's reading, Q3 |
| `lens_mysets/attach-while-recording` | A movie records | nothing now, select after the movie | coordinator, Q4 |
| `lens_mysets/attach-outside-live-view` | Playback, a menu open, an exposure or interval shooting | nothing now, select on return to live view | coordinator, Q4 |
| `lens_mysets/reattach-same-lens` | The same lens is taken off and put back in live view | select | coordinator, Q5 |
| `lens_mysets/attach-row-off` | Mysets by Lens is Off | nothing changes | issue |
| `lens_mysets/attach-unlinked` | Any of these, with a lens that has no link or no contacts | nothing changes, and a Myset that is on stays on | issue; owner |

Taking a lens off changes nothing by itself (issue: only attaching selects).

### 2.2 Start, sleep and wake

| ID | Event | Result | Source |
|---|---|---|---|
| `lens_mysets/start-same-lens` | Start with the lens from power-off | everything stays as it was left | issue |
| `lens_mysets/start-other-linked` | Start with another lens that has a link | select | issue |
| `lens_mysets/start-other-unlinked` | Start with another lens that has no link | nothing changes | issue; owner |
| `lens_mysets/start-no-lens-then-same` | Start with no lens, then attach the lens from power-off | nothing changes | coordinator, Q6 |
| `lens_mysets/start-no-lens-then-other` | Start with no lens, then attach another linked lens | select | issue |
| `lens_mysets/wake-same-lens` | Sleep and wake with the same lens | nothing changes | coordinator, Q7 |
| `lens_mysets/wake-other-lens` | Lens changed during sleep | select, as at a start | coordinator, Q7 |

### 2.3 I change the mode or a link by hand

| ID | Event | Result | Source |
|---|---|---|---|
| `lens_mysets/leave-on-mode-screen` | MENU, OK while a lens-selected Myset is on | back to the mode and settings from before the Myset | existing |
| `lens_mysets/leave-by-button` | Fn or the movie button is set to the Myset that is on | one press leaves it, back to the mode and settings from before | existing |
| `lens_mysets/other-myset-button` | Fn or the movie button is set to another Myset | nothing happens, as shipped | owner, Q8 |
| `lens_mysets/choose-other-myset` | Another Myset is chosen on the top menu | that Myset is on until a linked lens is attached | issue |
| `lens_mysets/left-by-hand` | I left the lens-selected Myset by hand | it stays off until a linked lens is attached | issue |
| `lens_mysets/myset-cycle` | Myset Cycle is pressed while a lens-selected Myset is on | the next saved Myset; after the last one, the mode from before | #99 |
| `lens_mysets/link` | Link Lens | the link is stored and Mysets by Lens turns On | issue |
| `lens_mysets/link-attached-lens` | Link Lens in P, A, S or M | select when live view returns | owner, Q9 |
| `lens_mysets/row-on-attached-lens` | Mysets by Lens set to On with a linked lens attached, in P, A, S or M | select when live view returns | owner, Q9 |
| `lens_mysets/link-moves` | Link a lens that another Myset has | the link moves | issue |
| `lens_mysets/link-replaces` | Link another lens to a linked Myset | the old link is replaced | issue |
| `lens_mysets/unlink-while-on` | Unlink Lens while that Myset is on | the Myset stays on until I leave it | coordinator, Q10 |
| `lens_mysets/row-off-while-on` | Mysets by Lens set to Off while a lens-selected Myset is on | the Myset stays on until I leave it | coordinator, Q10 |
| `lens_mysets/row-off-keeps-links` | Mysets by Lens set to Off | the links are kept | issue |
| `lens_mysets/set-keeps-link` | Set on a linked Myset | the link is kept | issue |
| `lens_mysets/reset-removes-link` | Reset on a linked Myset | the link is removed | issue |
| `lens_mysets/reset-while-on` | Reset on the Myset that is on by the lens | it stays on until I leave it | coordinator, Q10 |
| `lens_mysets/reset-full` | Reset, Full | links removed, Mysets by Lens Off | coordinator, Q11 |
| `lens_mysets/reset-basic` | Reset, Basic | links and the row are kept | coordinator, Q11 |

### 2.4 Facts that only a camera can settle

- Whether the handler that applies a new shooting mode (0x7ECD5270) runs when a lens is attached: U. Its lens entry is V in the firmware.
- How soon after a start the lens reports its model: U. A late report looks like
  `start-no-lens-then-same`, so that transition must not select.
- Whether the lens state goes to "no lens" during sleep: U. If it does, `wake-same-lens` needs a guard against `reattach-same-lens`.

## 3. Questions

Settled by the coordinating session, not by the owner:

- Q1 (`attach-already-on`): the changes made in the Myset are kept.
- Q3 (`attach-in-movie-mode`): the Myset waits for P, A, S or M.
- Q4 (`attach-while-recording`, `attach-outside-live-view`): the Myset switches on when live view returns.
- Q5 (`reattach-same-lens`): the same lens put back selects its Myset again.
- Q6 (`start-no-lens-then-same`): the lens from power-off counts as the same lens. Provisional: a camera must show how
  late a lens reports.
- Q7 (`wake-same-lens`, `wake-other-lens`): waking works like a start.
- Q10 (`unlink-while-on`, `row-off-while-on`, `reset-while-on`): the Myset stays on until I leave it.
- Q11 (`reset-full`, `reset-basic`): Reset, Full removes the links and sets the row to Off. Reset, Basic keeps both.

Decided by the owner on 2026-12-26:

- Q2 (`attach-in-other-mode`, `attach-in-movie-mode`): "Lens myset only applies to pasm." In iAUTO, ART, SCN and movie
  mode nothing happens at the attach. The coordinating session reads this as a wait: the Myset switches on when the
  camera is back in P, A, S or M with that lens.
- Q8 (`other-myset-button`): "why would you change fn behavior". Fn and the movie button stay as shipped.
- Q9 (`link-attached-lens`, `row-on-attached-lens`): yes, at once. The Myset switches on when live view returns.

## 4. Menu

The row Mysets by Lens is the sixth row of Shooting Menu 1, Reset/Myset, below Myset4 (chosen by the coordinating
session on 2026-12-26). The links are made and shown on that page, and its tables are in segment 3, which is a RAM copy.

**Departures from the issue as first written:**

- The issue puts the row in Custom Menu B. Button/Dial. That table is in segment 1, and no free run in segment 2 or 3 holds a
  longer copy of it (1,410 bytes).
- With no lens attached, or with no data in the Myset, Link Lens is missing from the page. The firmware's list skips an entry
  that cannot be chosen, and does not draw it gray (V, emulator).
- With a menu language whose word for "Set" is longer than 4 letters, a linked Myset shows the focal length alone. "Übernehmen
  100-400mm" does not fit in the field (V, screenshot).

In the menu crawl, 8 of 3,205 screens differ from webcam-17: the page Reset/Myset and the picker of its sixth row (V,
emulator).

## 5. Where things are

| What | Place | Evidence |
|---|---|---|
| Rule and links | string pool 0x7EC1067A-0x7EC108F0, segment 2 | no pointer, and no read in the emulator |
| Menu code | string pool 0x7EC11FFB-0x7EC121A3, segment 2 | the same |
| Texts and page tables | string pool 0x7EC3943F-0x7EC396D2, segment 2 | the same |
| Text ids 1804 to 1812 | Anti-Shock 20 to 28 s, which the menu does not offer | I: no menu table names them |
| Row | setting 37, in the Reset, Full list, Off by default | V, emulator |
| Links, last lens, Myset held | 0x60404400, 40 bytes, in the settings memory's unused tail | V, emulator: kept over a restart |

What can change the links:

- Loading a look pack: no. The loader writes 0x603F8000 to 0x60402074 at most (V, its generator asserts the limits).
- Reset, Full: it sets the row to Off and clears the Mysets. A link of a cleared Myset has no effect, and Set removes it.
- `epm2mod camera snapshot` does not save the links, and `camera restore` does not write them. Restoring a snapshot puts the
  row and the Mysets back and leaves the links as they are on the camera (I, from the code). The command does not say
  so.
- Stock firmware or an older build does not read the links, and they stay in the memory (I).
- Losing power before the camera is switched off: the links are lost, as other settings are (I).

## 6. Emulator test plan

Cases: `cli/tests/regression/test_lens_mysets.py`. A comment above each case names the transitions that it checks.
The lab has no lens. A case writes the lens's model to RAM and runs the handler that the lens event starts.
Pass: each case passes from every start setting, the cases of `test_mysets.py` pass on the build, and `hookcheck.py`,
`boot-test` and `update-path-test` exit 0 on both variants.

Result on 2026-12-26 (sha256 a3f5d21d..., Disable IBIS variant a1c29e17...): 1,189 of 1,189 runs of the two files passed on
the standard build. `hookcheck.py`, `boot-test` and `update-path-test` passed on both variants.

These transitions have no emulator case:

- `lens_mysets/attach-while-recording`: the lab does not record. Camera, step 6.
- `lens_mysets/wake-same-lens` and `lens_mysets/wake-other-lens`: the lab does not sleep. Camera, steps 7
  and 9.
- `lens_mysets/myset-cycle`: the feature is on another branch.

## 7. In-camera test plan

One run, two lenses (17mm and 45mm) and 5 lens swaps. The run needs a person for the swaps. Before the run: save the settings,
set Debug Log to On, save Myset1 and Myset2 with different exposure compensation, and set the mode to P. At the end the
log must hold exactly the records named here. `what` and `mode` are fields of `myset_lens`.

| Step | Do | Pass |
|---|---|---|
| 1 | With the 17mm on, choose Link Lens for Myset1 and go back to live view | `myset_link` linked, then `myset_lens` what 3; Myset1 is on |
| 2 | Swap 1: attach the 45mm in live view | `myset_lens` what 7, then what 2 with reason 3; Myset1 stays on |
| 3 | Choose Link Lens for Myset2 | `myset_lens` what 3; Myset2 is on |
| 4 | Swap 2: attach the 17mm in live view, touch nothing | `myset_lens` what 3, reason 3; Myset1 is on within 3 s |
| 5 | Leave Myset1 on the mode screen for P. Switch off and on 3 times | what 1 each time, or what 8 and then 1; the mode stays P |
| 6 | Swap 3: during a movie, take the 17mm off and attach the 45mm, then end the movie | what 3 after the movie, Myset2 is on |
| 7 | Leave Myset2 for P. Let the camera sleep, then wake it | no record with what 3; the mode stays P |
| 8 | Swap 4: attach the 17mm while the camera is off, then switch on | what 3; Myset1 is on |
| 9 | Swap 5: attach the 45mm during sleep, then wake the camera | what 3; Myset2 is on |

Step 5 also answers how late a lens reports after a start, and step 7 whether sleep looks like taking the lens off.
