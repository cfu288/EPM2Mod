# Myset button, fourth candidate: the log records what a Myset does, and the icons come back

Date: 2026-12-06. A candidate, not flashed. Build `data/builds/myset-button-4.json`, spec `data/specs/myset-log.json`,
log dictionary `data/logdict/events-a15871c38dfeaa17.json`, sha256
`c8066b27259ddcb6edc249f0304454abf3d9c82181ff455d2244db25d368f33c`.
Firmware screen: **Body : 1.6  EPM2Mod 2026.12.17**.

Base build: [../2026-12-06-myset-coverage/NOTES.md](../2026-12-06-myset-coverage/NOTES.md) (`myset-button-3`, sha256
`ea6cbce8…2560`, flashed on 2026-12-06: `docs/camera-log/2026-12-06-myset-button-3.md`).

Labels: **V** verified (firmware bytes read here, or an emulator run named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0. "Emulator" is the boot lab with the built image, no lens, no picture, and the
stand-in for start check 15 (`../2026-12-04-myset-latch/NOTES.md` section 1). "dial" is the mode dial state (prm tag
0x9954: 1–4 = P, A, S, M, 53–56 = Myset1–4). Nothing here was run on a camera.

## 1. What the camera run asked, and what was built

The owner's run of `myset-button-3` (Fn = Myset1): the button works and Preset MF distance travels with the Myset;
icons of the live view go missing after a press ("esp, wb, single, 4:3 which comes back when a setting is hit"); and
"Spot highlight not consistently set or unset with myset 1 toggled with fn". The log of that run holds no setting
value, so nobody can say what Spot Hilight held at each press.

| # | Goal | Built | Label |
|---|---|---|---|
| G1 | The Debug Log shows what the Myset does | Eight events (section 3): each press that reaches the latch, each mode change, menu recall, save and start, the check that leaves a Myset, the values of the six rows from four stores at each of them, and every write of the settings 402 and 660 with its caller. Limits: section 3.3 | V emulator |
| G2 | The icons come back after a press | The end of the held function, which runs at the key's release, sets the GUI's flag "show the shooting icons" again (section 2). 22 B in place | V emulator; I camera |
| G3 | Everything `myset-button-3` did still works; nothing changes without a Myset button | The base build's scenarios give the same result on both images; the menu crawl differs in the Firmware label only (section 6) | V emulator |

Left out of G1: nothing that was asked. Narrower than asked in two places (section 3.3): the active value's writes
are logged for 402 and not for 660, and a press that the firmware refuses before the latch leaves no record.

## 2. Why the icons went missing

| Finding | Evidence | Label |
|---|---|---|
| The stock firmware shows the icons at the left (flash, metering, AF mode) and at the right (white balance, drive, aspect) for 3 s and then hides them. It starts the 3 s at each start of live view: power-on, the return from a menu or from the mode screen, the end of the live control | Stock image in the emulator, GUI log names `RECINFO => 3sec TIMER - START`, `3sec TIMER - END`, `RECINFO => 3sec ICON OFF`: `results/stock-icons-3-seconds.png` | V emulator; U camera |
| The request comes from two GUI flags. 0x602B4AD0: the icon state is to be set. 0x602B4ACC: 1 = start the 3 s (request 1), 0 = icons off at once (request 2). The function 0x7ECD5889 reads them when the state "live view" (0x5100) is entered; 0x7ECE3DCD acts on the request | code read | V |
| The shooting state's handler 0x7ECD5270(reason) sets 0x602B4ACC from a table by reason (0x7EED3BDC): 0 for the reasons 0, 3, 5, 6, 7, 9 and 1 for the others. After it has changed the shooting mode it sets the flag to 1 (0x7ECD5469) | code read, table dumped | V |
| A press of the Myset button: LATCH calls the handler with reason 0, the mode changes, the flag is 1. Then the key is released. LATCH had marked the function active as the stock function does, so the stock end of the held function runs (0x7ECD924A). It calls the handler with reason 7, which clears the flag. Live view is entered with request 2: the icons are off, with no 3 s | emulator, base image, GUI log names of one press: `RECINFO => 3sec TIMER - START` in the first half, `RECINFO => 3sec ICON OFF` after `endMyset`. `results/icons-base-build.png` | V emulator |
| The camera's own log of 2026-12-06 has the same two halves per press: the callbacks 167 and 155 and the states 0x5000, 0x5100, twice, 0.05 to 0.5 s apart. The emulator's first half ends in state 0x590F and not 0x5100 | `build/fw-test/myset-button-3/EPM2LOG.BIN` (local), last session; emulator log `results/proof-timeline.txt` | V for the records; why the state differs: U |
| The icons that the owner names are the icons that the emulator loses | owner's words; `results/icons-base-build.png` | V |

**The fix.** In the end of the held function, the two log calls before the handler call are gone, and after the
handler call come `mov 1,d0; mov d0,(0x602B4ACC)`, the two instructions the handler itself runs after a mode change.
Only the four Myset function codes reach this function, and only after LATCH has switched (it marks the function
active only then). So after a press the icons show for 3 s and then hide, as after the mode screen's OK.

**What the emulator can show, and whether it transfers.** The emulator draws these icons with the firmware's own
code and reproduces the fault with the base image. With this image every icon present before a press is present
after it, on and off: `scripts/iconcmp.py` finds no differing pixel in the two icon columns (base image: 2,164 and
2,814 pixels differ). That is V for the emulator. For the camera it is I: the fix sits on the release path, which the
camera's log shows as the emulator's, but the camera's first half ends in another GUI state than the emulator's, and
nobody has seen the 3 s rule on the camera. The base notes said the emulator also loses icons after a stock record
button press: in this session's run (record button = REC, no card) the icons stayed, so that was not repeated.

## 3. The log

### 3.1 Events

Ids 2816 to 2823, level info, written only with Debug Log On. Field names are the keys of `args` in
`uv run epm2mod log FILE --json`; `names` gives the text of a value (`P`, `Myset1`, `Fn`, the store).

| Event | `args` | When |
|---|---|---|
| `myset_press` | `mode.dial`, `mode.last`; `press.myset` (1–4), `press.outcome` (`on`, `off`, `refused_never_saved`, `refused_wrong_mode`, `no_change`), `press.before`, `press.after` (dial), `press.key` (0x2E = Fn, 0x22 = record button; L-Fn: U) | A press reached the latch; written when the latch is done. After `on` and `off` the `myset_mode` record and its rows come just before it; after another outcome four `myset_rows` follow it |
| `myset_mode` | `mode.dial`, `mode.last`; `zero` | The shooting state's handler changed the shooting mode: a press, the mode screen's OK, or the check below |
| `myset_recall` | `mode.*`; `loaded.myset` (53–56), `loaded.result` | Reset/Myset → Myset n → Yes, after the stock load |
| `myset_save` | `mode.*`; `saved.myset` (53–56), `saved.result` | Reset/Myset → Myset n → Set, after the stock save |
| `myset_start` | `mode.*`; `zero` | The handler's first run after a start (or after Debug Log was set to On) |
| `myset_check` | `mode.*`; `to_mode` (API number: 9–12 = P, A, S, M) | A Myset is on and no button holds it: before the mode changes. `myset_mode` follows |
| `myset_rows` | `a.peaking`, `a.lss`, `a.spot`, `a.hilight`; `b.shadow`, `b.distance`, `b.old660`, `b.store` | After each record above: one per store |
| `set_write` | `what.id` (402, 660), `what.store` (`user`, `active`), `what.value`; `caller` | A write of the setting |

`mode.dial` is the dial now, `mode.last` the dial at the Myset record before (0 = none since the start).

`myset_rows` holds the stored numbers of the settings 458, 653, 593, 402, 621, 451 and 660. `b.store`: 0 = the
values the menus show (user plane), 1 = the active values (the tags the camera works with), 16 = bank 0, which holds
the settings from before a Myset while one is on, 21–24 = the bank of Myset1–4. The order after an event is 0, 1, 16
and then the Myset's bank: the Myset that is on, or the one the press, recall or save names.

### 3.2 Reading a log

```sh
uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
uv run python experiments/2026-12-06-myset-button-4/scripts/read_myset_log.py /path/to/log.json
```

One line per start, press, mode change, recall and save, with the six rows as the menus show them (On/Off, the
distance, the shutter speed), the Myset's stored values and the values from before, a line `THE ACTIVE VALUES
DIFFER` when the menu values and the active values are not equal, and one line per `set_write` with the function
that made it. `--session N` takes one session. The function names come from the table `KNOWN` in the script and from
the strings of `build/map/` (`python3 tools/fwmap.py build`) when it is there.

### 3.3 What is logged, and what is not

| Asked | Done | Label |
|---|---|---|
| Each press of a button whose function is a Myset entry: button, time, dial before and after, on, off or refused | Each press that reaches the latch. The firmware's start checks run before the latch (a card that is being written, a lens fault, a magnified view and others), and in movie mode the Fn dispatcher is not reached: such a press has no record (emulator: a press in movie mode gives none) | V emulator |
| The six rows at each press, menu recall, save, start and when the check acts, from the working settings and the Myset's bank | Yes, from four stores | V emulator |
| Each write of 402 and 660 by any code, with the caller | A hook in SetUser 0x7E67FC78 (the user plane: every write of 402 and 660) and one in Set_CameraInfo 0x7E67F882 after its lock test (the active value: 402 only). Not logged: the copy of all 701 menu values to their active values (0x7E67FC9C) and three callers at 0x7E680108, 0x7E68014F and 0x7E680198, which call the body 0x7E67F899 directly; a write of the tag's RAM that goes through no setter. The rows records show the active value after such a write, without a caller | V code; V emulator for the logged writes |

Why Set_CameraInfo's hook is so small: section 4.2.

## 4. Where the code went, and what it replaced

### 4.1 Segment 3: the GUI's debug print code (464 B)

The area of segment 2 where the mod's code runs has 184 B free with a longest run of 10 B, so the new code needed
another place. The GUI has four debug print functions with about 970 call sites. Each asks a test function "is this
log on" (0x7ECE6408, 0x7ECE6417 → 0x7ECE6426) and prints only when it gives 1.

| Change | Bytes | Why the code behind it is dead |
|---|---|---|
| 0x7ECE6327 `beq` → `bra` (0x7ECE631E) | 1 | The branch over the print is always taken |
| 0x7ECE633D `beq` → `bra` (0x7ECE6333) | 1 | The same |
| 0x7ECE6353 `beq` → `bra` (0x7ECE634A) | 1 | The same |
| 0x7ECE638A `bne 0x7ECE638F` → `bne 0x7ECE638C` (0x7ECE6368) | 1 | Both ways go to the `ret` |

The test still runs, so the functions take the same number of instructions as before when the log is off. With
these four bytes nothing reaches 0x7ECE6329–0x7ECE632F, 0x7ECE633F–0x7ECE6346, 0x7ECE6355–0x7ECE6364,
0x7ECE638F–0x7ECE6407, and the helpers 0x7ECE627C, 0x7ECE62DE, 0x7ECE64B3 and 0x7ECE64FE, which only the print
branches call (V: every `call`, jump and branch of the stock listing with a target in these ranges comes from inside
them or from one of the four gates; no word of block 0 holds an address in them). Whether the test ever gives 1 on a
camera is U; if it does, the only loss is the GUI's console print.

| Code | Bytes | Where it is |
|---|---|---|
| MLOG, ROWS | 180 | 0x7ECE64B3 (was 0x7ECE64B3 and 0x7ECE64FE, 182 B) |
| M_PRESS, M_FIX | 153 | 0x7ECE627C (was 0x7ECE627C and 0x7ECE62DE, 162 B) |
| M_CHANGED, M_FIXACT, M_RECALL, M_SAVE | 99 | 0x7ECE638F (the print half of 0x7ECE6368, 121 B) |
| GETDIAL | 16 | 0x7ECE6355 (the print branch of 0x7ECE634A, 16 B) |
| The list of the seven settings (data) | 16 | 0x7ECD9330, in the 25 B that the icon fix leaves unreached |

Call sites, each 7 or 8 B in place:

| Site | Was | Now |
|---|---|---|
| Fn dispatcher table, codes 2263–2266 (0x7EED5268 …) | LATCH | M_PRESS, which calls LATCH with a frame of the dispatcher's shape and then writes the record |
| 0x7ECD5334, handler 0x7ECD5270 | `call FIX` | `call M_FIX`: `myset_start` once, then FIX |
| 0x7ECD5469, handler, after a mode change | `mov 1,d0; mov d0,(0x602B4ACC)` | `call M_CHANGED`: the same two instructions, then `myset_mode` |
| 0x7EBF280A, FIXB (segment 2) | `call 0x7ECD363D` | `call M_FIXACT`: `myset_check`, then the same call |
| 0x7EB927F8, loadCustom MyMode (segment 2) | `call mcon_if_load_custom` | `call M_RECALL`: the same call, then `myset_recall` |
| 0x7E9E7D61, the Myset save (segment 2) | `call mcon_if_save_mymode` | `call M_SAVE`: the same call, then `myset_save` |
| 0x7ECD931A, end of the held function | two log calls, then the handler | the handler, then the icon flag (section 2), 22 B |

With Debug Log Off MLOG returns before it reads a setting. RAM: PST+120 and PST+121 of the log's state block (the
dial at the last Myset record, the dial when the press came), cleared at every start.

### 4.2 Segment 1: `set_write` (88 B, two hooks)

The settings setters are in segment 1, so their hooks and the routine are there too: 88 B in the free run
0x7E69ED32–0x7E69ED8A of the reclaimed `exp` debug printers, where `lss-core` and `spot-core-2` run on the camera. The
routine calls only `log_put` in the kernel range and the function it is in (`emulator/hookcheck.py`: 0 new transfers).
1 B of the run is left.

| Hook | Replaced | Cost for another id |
|---|---|---|
| 0x7E67FC78 SetUser(id, value), 6 B | `mov d1,a1; mov d0,d1; exthu d1; cmp 0,d1` | 6 instructions |
| 0x7E67F88E, in Set_CameraInfo 0x7E67F882 after its lock test, 8 B | `exthu d2; mov d3,d1; mov d2,d0; call 0x7E67F899` | 3 instructions |

**The start is sensitive to time spent here.** A start with an empty settings store calls SetUser 1,544 times and
Set_CameraInfo 1,282 times in the first 2 s (emulator count). The first form of these hooks spent about 13
instructions per call, and a form with a hook in the body 0x7E67F899 (2,218 calls) spent 3. Both made
`emulator/boot-test` fail: one application event (5652) came four places earlier at 22 ms, and two more events were
taken at 238 ms (27464 and 26792). The form above passes. So the order of the start's events depends on a delay of
about 0.1 ms in these functions (V emulator, empty store; with saved settings the body runs 23 times). That is why
the hook is at Set_CameraInfo's entry path and logs 402 only, and why the body has no hook.

### 4.3 Space after this build

Segment 2's proven area: 184 B free, longest run 10 B (unchanged). Segment 1's proven area: 7 B. The GUI print code:
2 + 9 + 22 B at the ends of the three runs, 7 B at 0x7ECE6329, 8 B at 0x7ECE633F, 9 B at 0x7ECD9340. The test function
0x7ECE6426 (141 B) is still stock: it would be free too if the four functions did not call it, at the cost of a
changed timing of every GUI log call.

## 5. Capacity

- The log has one ring of 512 records per CPU. It goes to the card when the GUI enters a menu (not the mode screen
  that MENU opens first, but SETUP behind it), playback, or power-off and sleep. A full ring overwrites its oldest
  records, and the decoder then shows a `gap`.
- Records of one press, emulator: on 16 (4 `gui_state`, 4 `shoot_cbs`, 2 `set_write`, `myset_mode`, 4 `myset_rows`,
  `myset_press`), off 14. The camera's log of 2026-12-06 has 12.4 records per press without the new events (it adds
  `film_stage`): so on the camera about 20.4 for on and 18.4 for off (I).
- **Limit: 24 presses between two flushes** (512 / 20.4 = 25). A refused press costs 5 new records, a menu recall 6,
  a save 5, a start 4 or 5; a recall and a save are in the menu, which flushes.
- The test sheet has at most two presses between two menu visits or the power-off.
- The file stops at 4 MiB. The owner's file has 0.33 MiB; one sheet run adds about 10 KiB.

## 6. Emulator results on the built image

All on sha256 `c8066b27…`. The lab's keys: `CUSTOM2` is Fn, `CUSTOM1` the record button.

| Run | Result | File |
|---|---|---|
| The owner's kind of session with Debug Log On and a card (`scripts/proof.sh`): Spot Hilight On, Off, Myset1 → Set, On outside; Fn, Fn; Fn, On inside, Fn, Fn; Reset/Myset → Myset1 → Yes; power off with My1 on; start; Fn | The decoded log tells it without a note: save with Spot Hilight Off; on → Off; off → On; on, the row's write to On, off → On, on → Off (the change inside is dropped); recall → Off and 660 = 1; start in Myset1 → Off; off → On. 21 `set_write` with their callers; 254 records, 2 sessions, no gap | `results/proof-timeline.txt`, `results/proof-EPM2LOG.BIN`, `results/proof-screens.png` |
| Refused presses: record button = Myset2 (never saved), Fn = Myset1 | record button in P: `refused_never_saved`; with My1 on: `refused_wrong_mode`; a press in movie mode: no record | `results/refused-timeline.txt` |
| A Myset left without the button: MENU, OK; MENU, ▼, OK; Fn Function → Live Guide with My1 on | `myset_mode` Myset1 → P, Myset1 → A; `myset_check` (to A) and then `myset_mode` | `results/left-without-button-timeline.txt` |
| Icons, base image and this image: start, Fn, Fn, MENU and OK (`scripts/iconcmp.py` against the screenshot before the press) | base image: both presses lose icons (exit 1). This image: no pixel differs after on, off and the mode screen's OK (exit 0) | `results/icons-base-build.png`, `results/icons-this-build.png` |
| Stock image: the icons 2 s and 6 s after the start, after the mode screen's OK and after the live control | shown, then hidden after 3 s, each time | `results/stock-icons-3-seconds.png` |
| The base build's scenarios, `../2026-12-06-myset-coverage/scripts/base-scenarios.sh`, Debug Log Off | every line as the base build's: press, press, long press; menus and playback with My1 on; power cycles; Myset1 → Reset; two buttons; the mode screen; Reset → Basic and Full; a changed Fn Function; a Myset saved before Fn was set; the first candidate's stranded state; the never-saved Myset2 and the dial forced to 54 | `results/base-scenarios.txt` |
| The six rows with a Myset (state of the base notes: A in Myset1, B outside), read from the log | on: A in the menu values and the active values, B in bank 0; off: B | `results/refused-timeline.txt`, `results/left-without-button-timeline.txt` |
| No Myset button (Fn = Live Guide, record button = REC, no Myset saved), base image and this image, Debug Log Off: Fn, MENU, A, ART, A, record button | the same dial states (1, 2, 51, 2) and settings, and the three screenshots are equal byte for byte | none kept |
| The camera sheet's paths with a card | as the sheet says | `results/sheet-dry-run.png` |
| Menu crawl `p-nocard-shallow`, base image against this image (`crawldiff.py`) | exit 0: of 357 screens one differs, the Firmware label | `results/firmware-label-base-left.png` |

## 7. Checks (2026-12-06)

| Check | Exit |
|---|---|
| `uv run epm2mod make myset-button-4` | 0 |
| `uv run epm2mod make myset-button-4 --disable-ibis` | 0 (sha256 `55543976…f1f5`) |
| `uv run python tools/freespace.py check --build data/builds/myset-button-4.json` (and `--no-stabilizer`) | 0, 0 |
| `uv run python emulator/hookcheck.py data/builds/myset-button-4.json` | 0 (0 new transfers) |
| `emulator/boot-test data/builds/myset-button-4.json` | 0 |
| `emulator/update-path-test data/builds/myset-button-4.json` | 0 |
| `uv run python -m unittest discover -s cli/tests` (with `test_log_reads_the_records_of_the_myset_log`) | 0 |
| `uv run epm2mod generate --check` | 0 |
| `gen/run.sh --check` | 0 |
| Menu crawl `p-nocard-shallow`, base build against this build (`crawldiff.py`) | 0: of 357 screens one differs, the Firmware label |
| `scripts/iconcmp.py` on this image's screenshots (before, on, off, mode screen OK) | 0 |

`tools/freespace.py` checks the 88 B in segment 1 and the edits in segment 2's area. The code in the GUI's print
bytes is outside the ledger's areas, so the tool does not check it; section 4.1 gives the hand check. No row was
added to `tools/space-ledger/`: the bytes are dead only in a build that has this spec's four gates.

## 8. Known defects and doubts

- The icons show for 3 s after a press and then hide. The emulator says the stock firmware hides them 3 s after
  every start of live view; nobody has confirmed that on the camera (section 2).
- The fix is proven in the emulator only. The camera's press differs from the emulator's in one GUI state.
- A press that a start check refuses, and a press in movie mode, leave no record. A press in iAUTO, ART and SCN was
  not driven with the log on.
- `set_write` does not see the copy of all menu values to the active values, three callers of Set_CameraInfo's body,
  and the active value of 660 (section 3.3).
- The start's event order in the emulator depends on about 0.1 ms in the settings setters (section 4.2). This build
  passes the boot test; a later change in these two hooks can fail it again.
- `myset_start` is written at the handler's first run with the log on, so after Debug Log is set to On in a session
  it comes then, not at the start.
- `press.key` for L-Fn is not known: the lab cannot press it.
- With Debug Log Off the wrappers still run: a few instructions per press, mode change, recall and save, and six or
  three per settings write.
- The GUI's debug prints are off for good. Whether the stock firmware ever prints them on a camera is U.
- Each event reads up to 28 settings and uses about 150 B of stack more, in the GUI task and, for recall and save, in
  the task that runs the camera commands. No fault in the emulator; the tasks' stack room was not measured.
- The build description has `first_code`: the GUI print bytes have not held the mod's code on a camera before.
- Every defect and doubt of the base builds stands (their sections 9 and 6), among them: a Myset saved before
  `myset-button-3` sets the six rows to their defaults until it is saved again.
- The commit hooks print style warnings for comments of the scripts.

## 9. What only the camera can show

1. The icons after a press: shown, and for how long.
2. Whether the icons hide by themselves 3 s after a return from the menu (the stock rule the emulator shows).
3. What Spot Hilight holds at each press: the log of the sheet below answers it.
4. Whether stock code writes setting 402: a `set_write` with a caller the reader does not name.
5. The start with the two hooks in the settings setters (timing).

## 10. Camera test sheet

Build `myset-button-4`, sha256 `c8066b27259ddcb6edc249f0304454abf3d9c82181ff455d2244db25d368f33c`. A card in the
camera, any lens, about ten minutes. Keys: ▲ ▼ ◀ ▶ are the arrow pad, OK its center button. "To live view" means:
press **MENU** until the monitor shows the live picture. Before the flash: if **My1** shows above the mode letter,
press **Fn** so that it is gone. The log records the settings: there is nothing to read or to write down but what
the icons do.

| # | Do | Expected | Another result means |
|---|---|---|---|
| 1 | **MENU**, ▶ (SETUP), **OK**, ▼ to the gears tab (**Custom Menu**), ▶, ▼ to **J. Utility**, ▶, ▼ to **Debug Log**, ▶, ▲ or ▼ to **On**, **OK**. To live view. Then **MENU**, ▶, **OK**, ▼ to the wrench tab (**Setup Menu**), ▶, ▼ to **Firmware**, **OK** | Debug Log shows **On**. Firmware reads **Body : 1.6  EPM2Mod 2026.12.17**. To live view | Another date: the flash did not take. Stop |
| 2 | **MENU**, ▶, **OK**, ▼ to the gears tab, ▶, ▼ to **B. Button/Dial**, ▶ (**Button Function**), ▶ (**Fn Function**), ▶, ▲ or ▼ to **Myset1**, **OK**. To live view | With **Myset1** selected the text reads "Press to switch to this Myset." / "Press again to return." | |
| 3 | **MENU**, ▶, **OK**, ▼ to the gears tab, ▶, ▼ to **E. Exp/ISO**, ▶, ▼ to **Spot Metering**, ▶, ▼ (**Spot Hilight**), ▶, ▲ or ▼ to **Off**, **OK**. To live view. Then **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼ (**Myset1**), ▶ (**Set**), **OK**. To live view | The Myset1 row shows **Set** | |
| 4 | The path of step 3 to **Spot Hilight**, ▶, ▲ or ▼ to **On**, **OK**. To live view. Watch the icons at the left (flash, metering, AF mode) and at the right (white balance, drive, aspect) for five seconds | The icons are there and go away after about three seconds | They stay: the three seconds are the emulator's and not the camera's. Note it and go on |
| 5 | Press **Fn**. Watch the same icons for five seconds. Press **Fn** again and watch again | **My1** appears above the mode letter, then goes. After each press the icons are there, and they do what they did in step 4 | Icons missing right after a press: the fix does not work on the camera. Note which icons, and after which press. Nothing happens at Fn: step 2 or 3 failed |
| 6 | Press **Fn** (My1). The path of step 3 to **Spot Hilight**, ▶, ▲ or ▼ to **On**, **OK**. To live view. Press **Fn**. Press **Fn** | My1 goes at the first of the two presses and comes back at the second | |
| 7 | **MENU**, ▶, **OK**, ▶, ▼ to **Reset/Myset**, **OK**, ▼ (**Myset1**), **OK**, ▲ (**Yes**), **OK**. To live view | After Yes the monitor shows Shooting Menu 1. Live view has My1 | |
| 8 | **ON/OFF**, wait five seconds, **ON/OFF**. Then press **Fn** | Starts with My1. After Fn: no My1 | Starts without My1: note it |
| 9 | **ON/OFF**. Copy `EPM2LOG.BIN` from the card | | |

Flash: `epm2flash myset-button-4 c8066b27259ddcb6edc249f0304454abf3d9c82181ff455d2244db25d368f33c`. Go back:
`epm2flash myset-button-3 ea6cbce8f93fb445f6cfda7bcf74d716c6f2d9b1d3320231fd432a11ec2b2560`.

Paths are from an emulator run on this image with a card: `results/sheet-dry-run.png` (steps 1 to 3 and 7 in order;
its Firmware picture is the language list, because the run pressed ▼ too often; the Firmware screen is
`results/firmware-screen.png`, where the lab shows Body : 0.0). Rows are named where a card or the camera's own state
changes a list: with a card Shooting Menu 1 starts at Card Setup, and J. Utility has Eye-Fi above Load Looks. The
Spot Hilight list has two items and wraps. The session is the one of `scripts/proof.sh` (section 6).

## 11. Method

- `scripts/mkspec_button4.py WORKDIR` writes the spec, the dictionary and the build description from
  `scripts/mysetlog.s`. It asserts that every byte it replaces is as the base build has it and that the code runs
  are stock bytes there.
- `scripts/lab.sh IMAGE.BIN STATE_IN STATE_OUT OUTDIR TOKEN…` runs `scripts/probe.mjs`, the base notes' probe with
  `WLOG` (every watched write with its value), `COUNT` (how often an address runs), `EVLOG` (the application events)
  and `CARDOUT` (the card's files after the run). Run the scripts with bash: zsh does not split their variables.
- `scripts/proof.sh IMAGE.BIN STATE NAME` is the session of section 6. With a card the Shooting Menu 1 list starts at
  Card Setup, so Reset/Myset is one ▼ lower than without.
- `scripts/iconcmp.py BEFORE.png AFTER.png…` compares the two icon columns.
- The GUI's own log names (`GUILOG=regex` of the probe) gave the icon finding: they name each step of a press.
- The four dead ranges were checked against the stock listing `build/map/linear.txt` (every transfer with a target
  in them) and against every 4-byte word of block 0. The listing is not in the repository.
- A two-item list of the menu wraps: ▼ on Off gives On, ▼ on On gives Off.
