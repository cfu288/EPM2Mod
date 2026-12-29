# Is it worth merging the original om-emu into our fork?

Date: 2026-12-29. A trial merge on a desktop computer. No camera was used. Nothing was pushed or sent.

Labels: **V** = measured or read in this work; **I** = inferred; **U** = unknown. **Fork** is our om-emu, branch `e101`,
commit `39a1becf0`. **Upstream** is flatpanda/om-emu, branch `main`, commit `9aa22f3d`. **E101** is the code of the
E-PM2. The **boot lab** is our part of om-emu that starts the E-PM2 firmware from its reset (`emu/src/boot/`).
A **body** is one camera model in om-emu.

## 1. Answer

1. Merge it, for the speed. The emulator suite takes 4 min 39 s in place of 15 min 1 s, with the same 392 passes (V).
2. The merge changed no result that we compared: test outcomes, 3,202 menu screens, the start and update tests (V).
3. The camera features that upstream added do not work on the E-PM2 (V, section 6). Speed and one cache checker do.
4. The fork is 1,317 commits behind, and upstream made 859 commits in the last two weeks (V). A later merge costs more (I).

## 2. The trial

| What | Where |
|---|---|
| Trial merge | branch `e101-upstream-merge`: merge commit `5849c47e`, then `f817d4e7` |
| Patch for upstream | branch `offer/vector-page` on upstream `main`: commit `6ea4ca9f` |

A plain merge gives conflicts in 14 files (V). The choices that are not obvious:

- `emu/bin/boot.mjs` and `emu/test/test_boot.mjs` exist on both sides. Upstream's start the OM-1 only, so they cannot
  replace ours. Ours are now `emu/bin/e101boot.mjs` and `emu/test/test_e101boot.mjs`.
- Upstream's machine now advances time by itself and lets some processor faults pass. Our boot lab has its own clock and
  must stop at a fault. `bootlab.mjs` therefore asks for `time: null` and `cpuFaults: 'strict'`. Without the first,
  events came about 1.5 times late (V).
- Upstream's address function refuses an address that the body's table does not list. The function emulator
  (`emu/bin/debug.mjs`) then does not start on E101. `node emu/bin/port.mjs E101` makes the table again in 4 min 20 s.
- Thirteen of upstream's rules that read facts from a firmware file cannot read E101. `facts_unread` in `models.mjs` names
  each one with the reason. The rule must still fail on E101, or the port stops. All other rules run on E101.
- The address table for E101 now holds only places that E101's own code proves (section 5).

## 3. Results

Build `webcam-19`, 12 workers, `nice -n 19`. The fork's first run shared the computer with another suite (23 min 9 s).
The table has its second run, which shared the computer with only short jobs.

| Check | Fork | Trial merge |
|---|---|---|
| Release set, all starts, 20 workers | 2,017 passed, 10 min 18 s | 2,017 passed, 4 min 9 s |
| Emulator suite | 392 passed, 9 skipped, 15 min 1 s | 392 passed, 9 skipped, 4 min 39 s |
| Processor time of the suite | 11,769 s | 3,536 s |
| `boot-test`, `webcam-19` | pass, 3.4 s | pass, 1.8 s |
| `boot-test`, stock | pass, 3.4 s | pass, 1.5 s |
| `update-path-test` | pass, 7.1 s | pass, 2.2 s |
| `hookcheck.py` | pass, 9.0 s | pass, 8.6 s |
| `filmcheck.py` | pass, 21 s | pass, 20 s |
| `gen/usb-lcd/cells.py` | 432 of 432 | 432 of 432 |
| `gen/frame-list/check.py` | 100 frames, 0 failures | 100 frames, 0 failures |
| `scen_guard.py`, four `scen_log_*.py`, `artbkt-test`, `liveview.py` | reference | same results. `artbkt-test` times differ by up to 2 ms |
| Menu crawl, 3,202 screens | reference | every picture byte-identical |
| `gen/usb-screen/lab.mjs` on `webcam-13`, an old build that fails it | 12 of 30 lines fail | the same 12 fail |
| Boot lab's own tests | 11 of 11, 7 of 7 | 11 of 11, 7 of 7 |
| om-emu's `test-pure.mjs` | 8 failures, all E101 facts | runs to its end, 16 failures, all E101 facts (section 4) |

All rows are V. Each of the 401 suite tests has the same outcome in both runs. Times inside the emulated camera differ by up to 16 ms.

## 4. What broke

| Failure | Cause | Which side is right |
|---|---|---|
| The start failed on a missing board fact, `lv_bank` | New fact, our E101 entry had none | Our entry had to follow. Fixed |
| Late events | Two clocks counted the same instructions | Merge fault. Fixed |
| The function emulator did not start | Old address table | Our table had to follow. Fixed |
| `test-pure.mjs`: 116 failed checks of the address gate | 96 were outdated entries in upstream's list of exceptions, 20 were addresses without a place | Ours to correct. Fixed: 3,195 of 3,195 pass |
| `test-pure.mjs` stopped at E101 | Upstream's tables of expected values had no E101 row | Ours to add. Fixed with rows read in the firmware |
| `test-pure.mjs`: two `globalThis.process` lines in `mem.mjs` | Our data cache model read the environment in `src/` | Upstream's rule. Fixed: `host/boot.mjs` reads it |

These checks still fail on E101. No expected value was changed to make a check pass (V).

- Eight failed in the fork too: `prop_store`, `board.vsc`, `touch_panel`, `lens`, `errlog`, `card`, `card detect`, `resLoader`.
- Eight are new checks of upstream: `touch_shoot` (in two tests), `rec_image`, `backgroundSync`, `release`, `nvram`,
  `buttonMap` and the image library's table of kinds. Upstream's rules do not read the E-PM2's older code for them.
  All serve the session player, which does not start on E101.

## 5. The address table

om-emu names each address by its place in the OM-1 firmware and translates it for each body. The first
table of the merge differed from the fork's for 118 of these.

| Result | Count | How we know |
|---|---|---|
| The fork's table was right | 20 | 14: one of upstream's rules finds the place in E101's code. 5: the firmware prints the task's name beside the identifier. 1: same instructions and texts (V) |
| The merge's first table was right | 1 | 54 of 70 instructions are the same, from the first one on (V) |
| Both were wrong | 22 | 13: a printed task name shows another place. 9: E101 has no task with that name (V) |
| Not settled | 75 | Neither place matches well enough (U). Code reads 50, and only comments name 25 |

The other addresses came from the same map, so an address on which both tables agree is not proved by that.
The table now gives out only places that a rule or a reader found in E101's code, and 12 constants that are not firmware addresses.
It marks all others as "no place". Code that uses one stops at once: a hook or a call is refused with the name of the
address, and a read or a write is a processor fault (V). In the first merged table, 20 addresses without a place kept the
OM-1's address in silence.

The code that reads the 50 is the session player's: `camapp.mjs`, `take.mjs`, `menu.mjs`, `play.mjs`, `cpu2.mjs`,
`shoe.mjs`, `display.mjs` and `playui.mjs` in `emu/src/lab/`. The session player does not start on E101.

Nothing that EPM2Mod runs needs an address without a place (V). The boot lab has its own addresses, and the function
emulator is called with E101 addresses. An om-emu session player on E101 would need them.

## 6. What the E-PM2 gets

| Upstream feature | On E-PM2 firmware | Label |
|---|---|---|
| Speed (inner loop in WebAssembly) | 2,000 ms of the stock start: 0.42 s in place of 1.41 s. The suite: 3.2 times faster | V |
| Data cache checker (`emu/src/core/dcache.mjs`) | Works with a small driver. It names a planted cache fault and its address. 0 reports on stock and `webcam-19`, and 0 on `webcam-13` | V |
| Card write-protect switch | No. The rule `cardProtect` finds no pin in the E101 firmware | V |
| Saving the card and settings between sessions | No. These belong to upstream's session player, which does not start on E101 (fact `icons` missing). Our boot lab has its own card and settings store | V |
| Focus peaking, ART and SCN in the viewfinder, live view, playback of movies | No, same reason. The fork's session player did not start on E101 either | V |
| Gaps in the boot lab: live view, capture, movies, mechanism timing | Still open. Upstream's start from reset is for the OM-1 only | V |

Our data cache model changes the value that a program reads, as the camera does. Upstream's reports the access and
changes nothing. The USB labs need the first kind, so upstream's does not replace our four commits. None of our 14 commits
becomes unnecessary. The changes to `facts.mjs` inside `fb4fb34e` do.

## 7. Upkeep

- After the merge, our difference from upstream is 27 files, 4,066 lines added and 22 removed. 1,848 of the lines are the
  generated address table. About 1,900 more are files that only we have (V).
- The recurring conflicts are in `mem.mjs`, `intc.mjs`, `cores.mjs`, `models.mjs`, `ports.mjs`, `port.mjs` and the test
  lists. In the span that we merged, upstream changed `mem.mjs` 17 times, `intc.mjs` 13 and `cores.mjs` 19 (V).
- Each sync needs `port.mjs E101` again, because upstream adds addresses.
- The data cache model is the largest change in a shared file: 115 lines in `mem.mjs`.
- A sync each month would be some hours of work (I). It was not timed.

## 8. Is any of it worth sending to upstream?

Upstream has the MIT license and takes outside pull requests. The maintainer merged several by hand, some with changes (V, read
only). A new body or a large addition needs an issue first. The rules are in upstream's `AGENTS.md` and its pull request template.

| Our commits | Sort | Reason |
|---|---|---|
| `91a54402` vector page of the second core | Ready | Upstream has no option for it. Branch `offer/vector-page`, 2 files, 21 lines added |
| `39048a44` `kick_cross` and the mask listener | After changes | Not solved upstream. No body there uses it, so it needs the E101 entry to be tested |
| `656c1405`, `5539caec`, `dae99353`, `d4881f02`, `73e1be38`, `fb4fb34e`, `291b4ab9` the E-PM2 | After changes | Needs an issue, and the checks of section 4 that still fail. Upstream lists E101 as "No work planned" |
| `5f8dc1f5`, `59f4e6cf`, `682f3d5e`, `e0ce95a6` data cache model | Only for us | Upstream has its own model, with another purpose |
| `39a1becf` USB receive stand-in | Only for us | It belongs to the boot lab |

`offer/vector-page` on upstream `main`: `test-pure.mjs --facts` passes, with 90 checks not run because their firmware is not here. `pubaudit.mjs` is
clean: no firmware bytes, private paths or addresses (V). Upstream's `golden.mjs check` is identical (V).
It removes about 20 of our 4,066 lines, so it does not make the next sync easier. The E-PM2 entry would remove
nearly all of them, and is the only patch that would.

Our 14 commits carry a personal email address. Upstream asks for a GitHub noreply address.

## 9. Not checked

- The camera. The emulator's results were compared with each other, not with a camera.
- Builds other than `webcam-19`, except the `webcam-13` lab.
- CI, and the browser parts of upstream.
- Which side was right for the addresses that section 5 calls unknown.

## 10. Repeat it

`OM` is a clone of the trial branch, with the stock firmware in `OM/fw/old/`.

```sh
# in this repository, with emulator/om-emu at the trial branch and emulator/boot/forkcli.mjs calling e101boot.mjs
cd cli
uv run --no-sync pytest --on emulator --starts one --build webcam-19 -q -n 12 -p no:cacheprovider
cd ..
uv run python emulator/boot-test build/webcam-19.BIN
uv run python emulator/update-path-test build/webcam-19.BIN
uv run python emulator/hookcheck.py data/builds/webcam-19.json
NO_CACHE=1 emulator/boot/crawl-all.sh p-nocard-full data/builds/webcam-19.json

# in OM
node emu/bin/port.mjs E101
node emu/test/test_e101boot.mjs
node emu/bin/test-pure.mjs --facts
```

The rename changes one line in each of `emulator/boot/forkcli.mjs`, `emulator/emuenv.py`, `cli/src/epm2mod/init.py` and
`cli/tests/integration/test_shell_inventory.py`. Comments name the old file in `emulator/bootcheck.py` and in five files
in `emulator/boot/`: `crawl.mjs`, `play.mjs`, `shot.mjs`, `stage2-boot.mjs` and `update-boot.mjs`.
