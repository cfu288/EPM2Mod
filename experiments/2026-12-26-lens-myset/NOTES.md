# Link a Myset to a lens (GitHub issue 187)

Date: 2026-12-26. Base build: `data/builds/webcam-17.json`. Status: built as
`data/builds/myset-lens-3.json` and tested in the emulator. No camera has run it. It replaces myset-lens-1 and myset-lens-2, in
which two reviews found faults (section 8). Do not flash either of them.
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

The camera keeps four things. `last` is the last lens that the rule acted on and survives power-off. It is a lens, "none", or
"waiting": the next lens counts as just attached. `attached` is the lens that the rule acted on in this session, or none.
`links` holds one lens for each Myset. `by lens` marks that the Myset that is on was chosen by a lens.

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
| `lens_mysets/attach-outside-live-view` | Playback, a menu open or an exposure | nothing now, select on return to live view. With a menu open, the camera itself goes back to live view at the lens event | coordinator, Q4 |
| `lens_mysets/attach-in-interval` | Interval shooting | nothing between two shots, select after the last one | coordinator, Q4 |
| `lens_mysets/swaps-while-waiting` | Several lenses are attached during such a wait, and the camera may miss that a lens was off | the lens that is on when the wait ends decides. If it is linked: select, also when it is the lens from before the wait | review, finding 3 |
| `lens_mysets/unlinked-while-waiting` | The last lens of such a wait has no link | nothing changes | review, finding 3 |
| `lens_mysets/off-while-waiting` | The camera is switched off during such a wait | the wait goes on after the start, with the lens that is on then | review, finding 3 |
| `lens_mysets/reattach-same-lens` | The same lens is taken off and put back in live view | select | coordinator, Q5 |
| `lens_mysets/reattach-outside-live-view` | The same lens is taken off and put back in playback or with a menu open | select on return to live view, if the camera reported that the lens was off | Q4 and Q5 together |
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
| `lens_mysets/reattach-while-off` | The lens is taken off, the camera is switched off, and the same lens is put back before the start | nothing changes, as at `start-same-lens`: a lens that only goes changes nothing in the memory of the links, because a power-off can take it away too | provisional: the camera may also report "no lens" while it switches off |
| `lens_mysets/off-in-playback` | The lens is taken off and put back, or another lens is attached, in playback, and the camera is switched off there | the wait goes on after the start, as at `off-while-waiting` | second review, C |
| `lens_mysets/start-after-row-on` | Mysets by Lens is set to On, and the camera is switched off before live view returns | select at the start | review, finding 1 |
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
| `lens_mysets/row-on-attached-lens` | Mysets by Lens set to On with a linked lens attached, in P, A, S or M | select when live view returns, also when I left that lens's Myset by hand, and also after Off and On in one visit to the menu | owner, Q9 |
| `lens_mysets/swap-on-page` | The lens changed after the page of a Myset opened, and then OK on Link Lens or Unlink Lens | no link changes, and the log has a record | review, finding 4 |
| `lens_mysets/store-not-signed` | The memory of the links holds something else, for example on a camera that never had the feature | no lens is linked, and no Myset counts as chosen by a lens | review, finding 5 |
| `lens_mysets/no-links-yet` | Mysets by Lens is On, and no link was ever made | the feature writes nothing to the settings memory until the first Link Lens | second review, 8 |
| `lens_mysets/link-moves` | Link a lens that another Myset has | the link moves | issue |
| `lens_mysets/link-replaces` | Link another lens to a linked Myset | the old link is replaced | issue |
| `lens_mysets/unlink-while-on` | Unlink Lens while that Myset is on | the Myset stays on until I leave it | coordinator, Q10 |
| `lens_mysets/row-off-while-on` | Mysets by Lens set to Off while a lens-selected Myset is on | the Myset stays on until I leave it | coordinator, Q10 |
| `lens_mysets/row-off-neutral` | Mysets by Lens is Off | the feature writes nothing to the settings memory or the log. Exception: `by lens` is cleared once, when I leave a Myset that a lens switched on (`row-off-while-on`) | review, finding 8 |
| `lens_mysets/row-off-keeps-links` | Mysets by Lens set to Off | the links are kept | issue |
| `lens_mysets/set-keeps-link` | Set on a linked Myset | the link is kept | issue |
| `lens_mysets/reset-removes-link` | Reset on a linked Myset | the link is removed | issue |
| `lens_mysets/reset-while-on` | Reset on the Myset that is on by the lens | it stays on until I leave it | coordinator, Q10 |
| `lens_mysets/reset-full` | Reset, Full | links, `last` and `by lens` removed at once, Mysets by Lens Off | coordinator, Q11 |
| `lens_mysets/reset-basic` | Reset, Basic | links and the row are kept | coordinator, Q11 |

### 2.4 When the lens data is valid, and when the rule runs

**The lens data** (V, code). The lens driver keeps the id at 0x604F67B0 (6 bytes), then the name, and the focal lengths at 0x604F67DC.
One packet handler (0x7E5213EC or 0x7E522A61, both called from 0x7E52E711) writes all three. The word 0x604F651E gets the value
1 at one place, 0x7E51CBE7, which is the last step of the lens's start. So the data is complete when the word is 1. When the
lens goes, the driver clears the word first and the data after it. The code therefore reads the word, the model, the focal
lengths, and the word again, in one routine. A lens with no contacts never gets the 1 (I).

**The lens event** (V, code and emulator). The driver runs 0x7E520C91 right after the word is 1 (0x7E51CBF4) and when the
lens goes (0x7E51C779). That posts the app event 0x04060060, which becomes OLY_TROUBLE_LENS, and the mode handler runs with
reason 3.

**The mode handler** 0x7ECD5270, where the rule runs, has these callers (V, from the GUI's state tables):

| GUI state | At a lens event | At the end |
|---|---|---|
| Live view 0x5100, half press 0x5104, touch AF 0x5109, panorama 0x5200, movie mode 0x5300, Live Guide 0x5400, 3D 0x5500, interval standby 0x5B00 | runs | |
| Menu 0x57xx | the camera closes the menu, then it runs (V, emulator) | runs |
| Exposure, self-timer and bulb 0x5101 to 0x5107, recording 0x5301 to 0x5304 | does not run | runs when the exposure or the movie ends |
| Interval shooting 0x5B01 to 0x5B04 | does not run | can run after the review of each shot |
| Playback 0x3xxx | does not run | runs on return to live view |

Because it can run between two shots, the rule waits in 0x5B01 to 0x5B04. A second hook, in the app event task at 0x7E96DD79,
sees the lens event in every state. It keeps "the lens was off" for the cases where the handler does not run.

**Sleep** (V, 17 sleeps in three of the camera's own logs, 13 of them with a wake). After one minute the GUI state goes 0x0002, 0x2000, 0x2002, and
stays at 0x2002 while the camera sleeps. On waking it goes 0x0002, 0x1000 to 0x1003, 0x0002, 0x5000 and 0x5100, in the same
session of the log and with no boot record. A power-off ends in 0x2001, and the next record is a boot. So a lens that goes
in any GUI state below 0x3000 goes because of a power-off, a sleep or a wake, and the wake then works as a start.

**A recording** (V, the same logs) is GUI state 0x5301. The next state, 0x5302, is its end.

**The event does not say what happened** (V, code). The driver posts it with the value zero, and the hook reads the lens as it is
when the app takes the event. If a lens goes and comes back before that, both events show the lens attached, and the same lens
put back then selects nothing. The driver's own code is in segment 1, so the log has no record from there. The script of
section 7 reads the attached word and the model about three times a second during each change instead.

**The model** is the first four of the id's six bytes: maker, an unknown byte, model and variant. ExifTool's table of Olympus
lenses uses only maker, model and variant to name a lens. It lists byte 5 as 0 or 2, and says that the same lenses have both
(V, Olympus.pm, LensType). The lens tables of the firmware read only the first four (V, code: 0x7E521681, 0x7E521BDA, 0x7E5233DA,
0x7E5235DD, 0x7E52377D). With six bytes, two copies of one lens could be two lenses. The log keeps the last two bytes.

**Only a camera can settle these** (U). The run of section 7 logs each one:

- How soon after a start the lens reports its model. A late report looks like `start-no-lens-then-same`.
- Whether the lens event comes at each removal, also in playback and while a movie records.
- Whether taking the lens off ends a movie or wakes the camera.
- Whether the lens goes and comes back during sleep, and in which GUI state the camera reports it.
- Whether the last shot of an interval makes the mode handler run, so that a Myset that waits switches on without another key.
  The run of section 7 does not test this: it needs one more lens change.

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
| Rule and store | string pool 0x7EC1067A-0x7EC108F0, segment 2 | no pointer, and no read in the emulator |
| Links, Reset, Full and the lens event | string pool 0x7EC1280E-0x7EC129B6, segment 2 | the same |
| Menu code | string pool 0x7EC11FFB-0x7EC121A3, segment 2 | the same |
| Texts and page tables | string pool 0x7EC3943F-0x7EC396D2, segment 2 | the same |
| Text ids 1804 to 1812 | Anti-Shock 20 to 28 s, which the menu does not offer | I: no menu table names them |
| Row | setting 37, in the Reset, Full list, Off by default | V, emulator |
| Links, last lens, Myset held, signature "MLN1" | 0x60404400, 44 bytes, in the settings memory's unused tail | V, emulator: kept over a restart |

What can change the links:

- Loading a look pack: no. The loader writes 0x603F8000 to 0x60402074 at most (V, its generator asserts the limits).
- Reset, Full: yes. The app's reset (0x7E9E7C53) empties the store right after the settings, and only when the camera did not
  refuse the reset (V, emulator). The console command that resets the settings calls the settings routine directly
  (0x7E6FDEE3), so it leaves the links (V, code).
- Anything else in that memory: without the signature the feature reads the store as empty, and with the row Off it does not
  write to it. The first Link Lens writes an empty store with the signature. Until then a copy in RAM stands for it.
- `epm2mod camera snapshot` does not save the links, and `camera restore` does not write them. Restoring a snapshot puts the
  row and the Mysets back and leaves the links as they are on the camera. Both commands say so when the row is On in the
  snapshot. A computer can read the store over the cable. A restore writes only by parameter tag (`prm setval`). No tag
  covers this memory (V, emulator: none of the 1,800 entries of the tag table reaches it). Writing it would need
  a new firmware command.
- Stock firmware or an older build does not read the links, and they stay in the memory (I).
- Losing power before the camera is switched off: the links are lost, as other settings are (I).

## 6. Emulator test plan

Cases: `cli/tests/regression/test_lens_mysets.py`. A comment above each case names the transitions that it checks.
The lab has no lens. A case writes the lens's model to RAM and runs the routine that the lens driver runs, 0x7E520C91. All that
follows is the firmware. A Myset counts as on when the mode, the settings that only it has, and the badge in live view
are right.
Pass: each case passes from every start setting, the cases of `test_mysets.py` pass on the build, and `hookcheck.py`,
`boot-test` and `update-path-test` exit 0 on both variants.

Result on 2026-12-26 (myset-lens-3, sha256 be3ea503..., Disable IBIS variant d2db69af...): 657 of 657 runs of the lens cases
and 847 of 847 runs of the Myset cases passed on the standard build. `hookcheck.py`, `boot-test` and `update-path-test`
passed on both variants. The cases for the findings of section 8 failed on the build that had the fault: six on
myset-lens-1 and six on myset-lens-2.

These transitions have no emulator case:

- `lens_mysets/attach-while-recording`: the lab does not record. Camera, step 6.
- `lens_mysets/wake-same-lens` and `lens_mysets/wake-other-lens`: the lab does not sleep. A case runs the lens event with
  the GUI state of sleep. Camera, step 9.
- `lens_mysets/myset-cycle`: the feature is on another branch.

## 7. In-camera test plan

One run with two lenses, for example 17mm and 45mm. The script `cli/tests/on_request/test_lens_swaps.py` presses the keys,
reads the log and the settings over the cable, and judges each step. A person only changes the lens, and in steps 8 and 9 also
switches the camera off and on, when the terminal says so. That is 4 changes to the other lens and 1 time the same lens off and on.

Before the run: save the settings with `epm2mod camera snapshot`, attach the first lens, set Debug Log to On and Sleep to 1min,
have two Mysets with no data, and leave no lens linked. If a lens is linked, or a Myset counts as switched on by a lens, the script
stops before it changes anything in the menus, and names what it found.

**A Myset is on** when the log of the step has these records in this order:

1. what the step begins with (see the table)
2. the request of the lens rule, with the model of the expected lens and the number of its Myset
3. a mode change to that Myset, with no other mode change before it

No other Myset may be asked for in the step. After that, the mode, the exposure compensation, the ISO and the badge read over
the cable must be the Myset's.

| Step | The person | The script | The order begins with | Also needed |
|---|---|---|---|---|
| 1 | | Link Lens on Myset A | one `myset_link` record with this lens and Myset A | the row reads On, and A is the only link in memory |
| 2 | | leaves for P, sets Mysets by Lens to Off, then On | the menu | after Off: the row reads Off, mode P, nothing asked for. After On: the row reads On, and the link is still there |
| 3 | takes the lens off and attaches the same one | leaves for P before it | the report "no lens", then the report of this lens | |
| 4 | attaches the second lens in live view | changes the exposure compensation in Myset A before it | the same two reports, then "no link" for the second lens | nothing asked for, no mode change, and the changed value still there, so that A was not loaded again |
| 5 | | Link Lens on Myset B | one `myset_link` record with the second lens and Myset B | both links in memory |
| 6 | attaches the first lens while a movie records | leaves for P, starts and ends the movie | the recording's first state, the two reports, and the recording's end | nothing asked for before the end, and one movie file |
| 7 | | leaves for P, restarts the camera 3 times | a new boot record | the first lens that the rule saw is the first one, "same lens as at power-off". Mode P, nothing asked for |
| 8 | attaches the second lens with the camera off | | a new boot record | the first lens that the rule saw is the second one, and no menu was open before |
| 9 | pulls the cable out, lets the camera sleep and wakes it, lets it sleep again, attaches the first lens, wakes it, and plugs the cable in | leaves for P before it, reads the log from the card | a sleep (0x2002) and a wake, a run of the rule with the second lens and nothing asked for, then another sleep and wake | Myset A asked for and on before the camera is switched off |

For steps 8 and 9 the order holds no report of the lens, because it is not known whether the camera sends one before the rule
runs at a start (U). The request itself names the lens.

**No verdict.** When the log lost a record during a step, or a start left no boot record, the step has no verdict. The run then goes
on, and its result is "not run", never "passed".

**The end.** The script takes the two links and Mysets away with Reset. It does so also after an error or Ctrl-C. When the cable is
lost, it asks for the camera and tries once more. Then it compares the 44 bytes of the store with those from before, and the
terminal names what is left and the menu path that removes it. After a good run that is the last lens: it does nothing without a link, and
only Reset, Full removes it.

**Not in the run:**

- A lens without contacts, because it is not known that the owner has one.
- A lens change between two shots of an interval, and the same lens off and on in playback before a power-off. Each needs one more lens
  change than the run has.

The report keeps the log records of each step with their times, and for each lens change what the script read in the camera's memory
meanwhile. These answer the open points of section 2.4: step 7 shows how late a lens reports, step 6 whether the lens
change ended the movie, and step 9 what the lens does in sleep. If the memory shows "no lens" and the log has no report of
it, the camera took the event only after the next lens was on.

**Tests of the script.** `cli/tests/unit/test_lensjudge.py` gives each judge a good log and broken logs made by hand. Every broken log
fails, and each thing that a judge asks for is missing from at least one of them. `cli/tests/integration/test_lens_swaps_lab.py` runs
steps 1 to 5, 7 and 8 on the firmware, with step 6 in playback. It also stops the run after the first link with an error, Ctrl-C and
a lost cable, and starts it with a link on the camera. No camera has run the script.

## 8. Reviews

A blind review of myset-lens-1 found nine points.

| Finding | Result |
|---|---|
| 1. Off, then On, with the same lens does nothing | fixed: `row-on-attached-lens`, `start-after-row-on` |
| 2. Reset, Full keeps the links | fixed: `reset-full` |
| 3. Lens changes during a wait can be lost | fixed: `swaps-while-waiting`, `unlinked-while-waiting`, `off-while-waiting` |
| 4. The page can link or unlink a lens that it did not show | fixed: `swap-on-page` |
| 5. The store has no signature | fixed: `store-not-signed` |
| 6. The lens data may be incomplete | refuted for the order of the writes, and the code now reads the attached word twice; times are open (section 2.4) |
| 7. When the handler runs was not known | settled by the state tables; fixed for interval shooting: `attach-in-interval` |
| 8. Off is not neutral | fixed: `row-off-neutral` |
| 9. Four bytes may not name one model | refuted (section 2.4); the log keeps the other two |

A second blind review, of myset-lens-2, found no fault that can stop a start or an update. Its points:

| Finding | Result |
|---|---|
| A. A camera run that stops halfway leaves links | fixed in the script (section 7, "The end") |
| B. The lens event does not say whether a lens went or came | open: only a camera shows whether it matters. The script records it (section 2.4) |
| C. A lens change in playback is lost at a power-off there | fixed: `off-in-playback` |
| D. The end of an interval may not run the mode handler | open (section 2.4) |
| E. A signed store is trusted | kept: nothing but the feature writes there |
| F. The focal lengths were read outside the checked look at the lens | fixed |
| 8. On with no link writes to the settings memory | fixed: `no-links-yet` |
| The camera script passes broken results | fixed (section 7) |

One more fault came up on the way. If the camera reports in 0x0002 or 0x1000 to 0x1003 that the lens is gone, myset-lens-2 takes it
as removed by hand. The wake then switches its Myset on again. Fixed: `wake-same-lens`.
