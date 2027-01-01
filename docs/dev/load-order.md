# Load order, space, and costs

When the Olympus PEN E-PM2 starts, it copies its firmware into RAM in stages rather than all at once. Early code runs before the rest of the firmware is in memory. If your patch jumps into a region that has not loaded yet, the CPU reads random memory noise and the camera crashes. If that crash happens early enough, the camera can no longer reach its own updater, leaving no recorded way to recover.

This has happened twice. One build crashed at every start in the emulator, before it reached a camera, and one released build crashed cold starts on a contributor's camera (issue #6). To prevent it, follow one rule: put new code in segment 2 or 3 and hook it from there, or keep both the hook and its target in early-loaded memory (see [section 2](#2-placement-rule)).

Before you flash a build, run `emulator/hookcheck.py` (or `epm2mod build make`) to verify that no early-loaded patch jumps to late-loaded memory. On hardware, test only after a cold start with the battery out or two minutes off, because a short power-off leaves old segments in RAM. Use these related pages when you need more detail:

- [code-space-map.md](../reference/code-space-map.md) for each free byte range
- [firmware-map.md](../reference/firmware-map.md) for what each address does
- [feasibility.md](feasibility.md) for what the hardware allows
- [firmware-format.md](../reference/firmware-format.md) for the firmware file layout
- [README.md](../../emulator/boot/README.md) for the start-up tests

All numbers below describe a snapshot from 2026-11-25 on build `film-tables-fix` (a firmware image made from a list of patches in `data/builds/`, pinned and camera-tested that day). Later builds differ. Emulator timings are simulated times rather than real camera times, and history lives in the linked experiment notes.

Evidence labels show how each claim was checked:

- **V**: verified by bytes, disassembly, an emulator run, a camera log, or a stopwatch
- **I**: inferred from code or timing
- **U**: unknown

## 1. Segments

This section shows when each part of the firmware enters RAM and what code runs in between. You need this timeline to know whether a hook (a patch that redirects an existing firmware address to your own code) executes before or after its target is in memory.

Block 0 (the main program, the part of the firmware file that holds the code, 14,155,712 B at runtime address `0x7E421020 + file offset`) copies into RAM in stages. All rows are **V static** ([code-space-map.md](../reference/code-space-map.md) §1):

| Region | Runtime range | Size (B) | Copied by | When on the camera |
|---|---|---|---|---|
| pre-reset | 0x7E421020–0x7E430000 | 61,408 | the loader outside block 0 | before the reset code runs |
| kernel range | 0x7E430000–0x7E4C9800 | 628,736 | reset code, site 0x7E421228 | just after the timer's zero |
| data image, SRAM image | 0x7E8DA000–0x7E8F3114, 0x7F14B000–0x7F14B820 | 102,676, 2,080 | reset code | after the kernel copy |
| segment 1 | 0x7E4FE000–0x7E881000 | 3,682,304 | boot task (CPU0 task 1), site 0x7E44A080 | before Usr0 |
| segment 2 | 0x7E8F5800–0x7ECB1000 | 3,913,728 | task Usr1 (0x52, priority 11), site 0x7E504C18 | started by Usr0 on a normal start only |
| segment 3 | 0x7ECCB800–0x7F034000 | 3,573,760 | Usr1, site 0x7E504D6B | after segment 2 |
| usr1-third | 0x7F100000–0x7F119000 | 102,400 | Usr1, site 0x7E504FCD | after segment 3 |
| overlays A, B | 0x7F05C000–0x7F06B000, 0x7F080000–0x7F0EB800 | 61,440, 440,320 | Usr2, on demand | not at start |
| not loaded | the rest of block 0 | 1,586,842 | nobody | never in RAM |

**Early-loaded** means the pre-reset range, the kernel range, the two init images, and segment 1. **Late-loaded** means segment 2, segment 3, and usr1-third.

Blocks 1 through 3 (languages, fonts, Grainy Film texture, and frame overlays in [firmware-format.md](../reference/firmware-format.md)) are not part of these copies. When the firmware reads them is **U**.

The **Debug Log** (EPM2Mod's event log, written to the card as `EPM2LOG.BIN`) records start-up timings relative to timer zero, which is the reset code's fourth step before the kernel copy (**V static**). Names starting with `T_` belong to the project's own routines:

| Event | Time | Label, source |
|---|---|---|
| First firmware error record (T_ERR, hook in the pre-reset range) | 19.5 ms | V log, `experiments/2026-11-15-log/evaluation-1.md` §2.1 |
| `boot` (T_BOOT, at Usr0's entry 0x7E503DD4) | 101 ms | V log, same |
| `pk_heap_mode`, `lv_values` (Usr0) | 209 ms, 215 ms | V log, same |
| `seg_loaded` (first line of T_CTOR, after the segment-3 copy) | 0.33 s body B, 0.362–0.365 s body A | V log, [slow-boot notes](../../experiments/2026-11-24-slow-boot/NOTES.md) §4, `experiments/2026-11-21-firmware-dive/build.md` |
| First color stage job (`film_stage`) | 1.6–2.9 s | V log, slow-boot notes §8 |
| First GUI state 0x1001, live view 0x5000 | 0.5–2.2 s, 1.8–3.7 s | V log, slow-boot notes §4 |

Here is what runs before each copy finishes, including the start-up tasks `Usr0` and `Usr1`:

- **Before segment 1 loads.** Reset code and the kernel run. EPM2Mod has one hook here (`T_ERR` at `0x7E426D4B` jumping to kernel-range code, **V static**).
- **Between segment 1 and Usr1's copies (about 0.1 s to 0.33 s).** All of `Usr0` and quick start run. `Usr0` sets `Flg-ThroughStart` at `0x7E504A47` before starting `Usr1`. Task `USR_FAST` (priority 6) starts **live view** (the camera's real-time screen preview) and preempts `Usr1` (priority 11) without waiting for the copies (**V static**, `experiments/2026-11-21-firmware-dive/NOTES.md` §2). Live-view code in segment 1 can therefore run before segments 2 and 3 are in RAM (**V** on a contributor's camera, issue #6).
- **After each Usr1 copy.** `Usr1` runs the constructor walker `0x7E44B6B0` (the routine that runs, one after another, the start-up functions listed in a table). The last entry of segment 3's constructor table is the earliest point guaranteed to run after segments 2 and 3 are loaded (**V emulator**).

The segment copies take about 1 ms in the emulator and about 0.1–0.2 s on the camera (**I**, from `lv_values` at 0.21 s and `seg_loaded` at 0.33 s). Because the emulator (`om-emu`, which runs the firmware without a lens, sensor picture, or USB device) has no live view, it cannot trigger a race in this window (**V** in slow-boot notes §3).

After a short power-off, RAM still holds the segments from the previous session, so an early jump into uncopied late-loaded space can succeed by accident. After a long power-off (45 s or more in issue #6), RAM holds noise (**V** for log ring RAM in [feasibility.md](feasibility.md), **I** for code segments). Races in this window appear only on cold starts on bodies whose live view starts early. Why bodies differ is **U**.

On the **update path** (the start-up path when you hold OK with an update file on the card to flash firmware), the reset code, kernel, `Usr0`, updater (`0x7E5434EA–0x7E544A9F` and `0x7E8808C0–0x7E880E84`), and file system run. `Usr1` never runs, so segments 2 and 3 never load (**V static** and **V emulator** via `emulator/update-path-test`). Mod hooks that run on the update path are `T_ERR`, `T_BOOT`, `lv_values`, and peaking heap hooks (**V emulator** in slow-boot notes §1). Any crash inside `Usr0` makes the updater unreachable with no recorded recovery ([feasibility.md](feasibility.md)).

## 2. Placement rule

Use this rule to decide where to place new code and which addresses you can safely hook. A **transfer** is any `jmp`, `call`, jump-table word, task entry word, or stored code pointer. The same rule covers data reads because early code reading late-loaded data reads noise in the same window.

| From | To | Verdict |
|---|---|---|
| anywhere | pre-reset, kernel range, segment 1 | **Always safe** for the load order. V static: these are in RAM before any code that can use them |
| segment 2, segment 3 | segment 2, segment 3, or early-loaded space | **Always safe**: late code runs only after its own copy. One limit: segment-2 code that runs from the constructor walk after the segment-2 copy must not use segment 3 (I) |
| early-loaded | late-loaded, where the code shows that the path starts only from late-loaded code | **Safe by proof.** Example: the entry words of tasks `0x90` and `0x91` (kernel data) point into segments 3 and 2, and only `T_GUI` in segment 2 starts those tasks (V static) |
| early-loaded | late-loaded, where the path needs something the application does (a capture or a movie frame) | **Safe by inference.** The reading of the code can be wrong, so record it in §5 (I) |
| early-loaded | late-loaded, on a path that `Usr0`, the quick start, or live view can take | **Unsafe.** It works on a start that kept RAM and on bodies with a late live view, and restarts the camera on others. On a path that `Usr0` takes, it crashes at every start and on the update path |
| early-loaded | late-loaded, accepted because the camera's logs show the code runs later | **Safe by timing only.** This is the unsafe row with a measured margin from two bodies and from starts in P. Treat each such row as an open risk (§5) |
| anywhere | overlays, not-loaded space | **Unsafe** unless the code loads the overlay first. No spec does this (V) |

To stay safe, place new code in segment 2 or 3 and hook it from segment 2 or 3. If you hook an early-loaded function, place its routine in early-loaded space too. For start-up code, use an entry in segment 3's constructor table.

`emulator/hookcheck.py` enforces this rule by decoding every constant transfer from patched early-loaded bytes to late-loaded code. It fails on any transfer not already present in the pinned build. Section 5 documents the pinned build's known transfers. Even a provably safe new early-to-late transfer fails `hookcheck.py` until you move the hook or review it with the owner.

### Worked example 1 peaking-direct-2 withdrawn 2026-11-14

Hook `0x7E7149B6` sat in the segment-1 heap mode chooser and jumped to `0x7EBF1F74` in segment 2. The boot task calls that function during `Usr0` (16.4 ms in the emulator, before segment 2 loads at 25.8 ms). `emulator/boot-test` caught the crash before flashing (**V emulator**, [camera log](../camera-log/2026-11-14-peaking-direct-2.md)). Moving the routine to the kernel range fixed it (`peaking-direct-3` and `-4`).

### Worked example 2 issue 6 peaking-mf

In releases `2026.11.20-rc.3` to `2026.11.20`, hook `0x7E6ECF91` (segment 1 at the end of live-view struct refresh `0x7E6ECCAF`) jumped to `T_A` in the kernel range. `T_A` called `T_R` and jumped to `T_MF` at `0x7ECB0B81` in segment 2 (1,151 B before the end of the segment-2 copy). On cold starts, a contributor's camera crashed and restarted with RAM populated in about 10 s (**V** on contributor's camera, not seen on owner's two bodies).

Three checks missed it:

- `emulator/hookcheck.py` previously decoded each **spec** (one patch specification) independently instead of the built image. Because `peaking-mf` patched bytes written by an earlier spec, the check missed the jump. Fixed on 2026-11-25 (**V**).
- `emulator/boot-test` and `update-path-test` passed because the emulator has no live view (**V**).
- Camera testing ran on the owner's two bodies where the race did not occur (why bodies differ is **U**, §1).

`peaking-mf-2` fixed it by moving `T_MF` (61 B) into segment 1 (slow-boot notes §8).

## 3. Space

This section shows how many free bytes remain in each memory region of `webcam-19` so you can pick a home for new code. **Proven** means a camera-tested build executes code there, and **Static** means `tools/freespace.py` passes every static check without camera code execution yet.

Sources are `tools/freespace.py check` and `area` (**V tool** on 2026-12-31), slow-boot notes §8, `experiments/2026-11-21-firmware-dive/NOTES.md` §1, and `experiments/2026-11-13-reclaim-space/README.md`. Totals in [code-space-map.md](../reference/code-space-map.md) are from an earlier build.

| Region | Area | Size | Used by the mod | Free, proven | Free, static only | Reclaimable, and the cost of a mistake |
|---|---|---|---|---|---|---|
| kernel range | blank run 0x7E4C90CA–0x7E4C9800 | 1,846 | 1,828: `log-menu-4` 763, `peaking-direct-4` 420, `peaking-colours` 292, `peaking-fast` 149, `interval-frames-240` 128, `custom-menu-rows-9` 73, others 3 | **18**, in small pieces | 0 | G2 0x7E440010–0x7E448000, 32,752 B of 0xFF: no access in the emulator (V); it is CPU1's vector page (I). The copy's end word can grow by 26,624 B. A mistake in either can stop every start and the update path |
| segment 1 | exp debug printers 0x7E69E9EA–0x7E69EEAF | 1,221 | 1,220: Olympus's code, which `console-restore` puts back | **1** | 0 | 238 B of code with one caller each. A mistake shows on the update path too |
| segment 1 | blank tail 0x7E880F5C–0x7E881000 | 164 | 126: `snap-focus` 82, `snap-menu` 44 | **38** | 0 | none |
| segment 1 | seven string pools between 0x7E793D4B and 0x7E813ED0 | 12,014 | 9,776: `console-restore` 8,729 (code and data moved out of the console commands), `myset-touch` 285, `card-runner-end-7` 195, `myset-list` 185, `usb-tools-12` 136, others 246 | the tool's verdict is "data"; `webcam-19` runs code in them (V camera) | 2,238, longest run 612 at 0x7E7DFAB4 | none |
| segment 2 | `sdk` name list 0x7EBF1090–0x7EBF3BAD | 11,037 | 10,843: `interval-frames-240` 3,584, `level-adjust-row` 1,906, `log-menu-4` 1,393, `stock-films-structure-4` 966, `custom-menu-rows-9` 883, `usb-tools-12` 658, others 1,453 | **194**, in small pieces | 0 | the `sdk` shell handlers 0x7E9A171D–0x7E9BFA7E, 123,745 B: dead once their table words point at a stub (V static). A mistake is recovered by a card update |
| segment 2 | blank tail 0x7ECB0888–0x7ECB1000 | 1,912 | 1,893: `interval-timelapse-v2` 831, `stock-films-structure-4` 761, `card-looks-11` 240, `snap-focus` 48, `usb-tools-12` 13 | **19** | 0 | |
| segment 2 | Bluetooth strings 0x7EBB1F4C–0x7EBB304C | 4,352 | 4,314: `lss-menu` 2,936, `snap-focus` 617, `raw-edit-art-bkt-3` 596, `build-label` 93, `raw-edit-film-name` 69, others 3 | **38** | 0 | |
| segment 3 | seven runs of dead 3D helpers, and the blank tail 0x7F033B7C–0x7F034000 | 8,393 | 8,098: `card-looks-11` 4,702, `stock-films-structure-4` 1,352, `snap-focus` 908, `gauge-info` 335, `usb-lcd` 255, `snap-menu` 216, others 330 | the tool's verdict is "data"; `card-looks-11` runs code in two of them (V camera) | 295 | as segment 2 |
| not loaded | 1,586,842 B | | 0 | 0 | 0 | needs a longer load range: U |

`webcam-19` changes 45,015 bytes in total (**V**, `epm2mod install`).

**Space pressure is in early-loaded space.** Only 18 B remain in the kernel range. Segment 1 has 39 B proven free, and 2,238 B in its string pools that pass only the static checks. Late-loaded space has 251 B proven free plus 124 KB reclaimable via one table edit. Moving the color-stage hook `0x7E56C6A5` into segment 1 needs 219 B (`TODO.md`). The safest next early-loaded candidate is a run in a string pool (such as 612 B at `0x7E7DFAB4`) rather than touching G2 because a mistake there risks a feature instead of boot (**I**).

## 4. Speed and stability

This section records what EPM2Mod's patches cost in start-up time, live-view frame time, RAM, and flash writes. Use these numbers to budget new hooks and avoid overflowing memory or slowing down the viewfinder.

### Start-up time

- Stock versus modded camera boot time is not measured directly. In the emulator, the first GUI state (31.3 ms) and live view start (293.2 ms) are identical for stock and `peaking-mf` (**V emulator** in slow-boot notes §3).
- `T_CTOR` applies stored film simulations in `Usr1` after the segment copies. It takes 68 ms on the camera (`seg_loaded` 0.362 s to `film_applied` 0.430–0.433 s) and 17 ms in the emulator (**V log** in `experiments/2026-11-21-firmware-dive/build.md`). Live view still starts at 1.8–3.7 s (**V log**).
- `T_ERR`, `T_BOOT`, the heap, `lv_values`, and Lowest S/S hooks run a few tens of instructions each (unmeasured on camera). With Debug Log Off, each probe costs about 25 instructions (**I** in `experiments/2026-11-18-log-menu/design.md`).
- `boot-test` flags shifted timestamps as `TIMES MOVED`. It caught a loader task that delayed start-up by 5.5 ms (fixed by changing priority from 11 to 13, **V emulator** in `experiments/2026-11-17-card-looks/design.md`).

### Per frame in live view

- Red peaking takes a median of 100 ms per frame (range 85–126 ms), including 36 ms in peaking code. White peaking takes 100 ms with 0 ms in peaking code. The firmware budgets 85 ms per frame for at most 10 fps (**V log** in [camera log](../camera-log/2026-11-15-peaking-fast.md) and `experiments/2026-11-14-focus-peaking/NOTES.md` §17).
- Full-time peaking in MF (`peaking-mf`) was reported "smooth enough" by the owner (exact fps unrecorded).
- Unmeasured on camera: `T_A` per struct refresh (about 30 instructions in the function harness, **V emulator**), the `spot-core-2` window hook, the two color-stage hooks, and the Lowest S/S hooks.

### RAM

All mod RAM sits in the gap between the kernel range and segment 1 (`0x7E4C9800–0x7E4FE000`):

- **Film tables.** `0x7E4D1000` with `0x3200` B per entry across 12 entries (153,600 B, **V camera** 2026-11-18).
- **Debug Log.** `0x7E4F9000–0x7E4FD2C0` (17,088 B) holds two 512-record **ring buffers** (fixed-size memory buffers that overwrite their oldest entries when full), `PST` (128 B), and a 512 B block buffer. A ring fills in about 100 s of peaking (**V static** and **V log**, `experiments/2026-11-15-log/NOTES.md`).
- **Card runner and frame list.** The card runner takes `0x7E4F6800–0x7E4F7198` (`card-runner-10`). The frame list of `frame-list` takes `0x7E4F7200–0x7E4F7408` (520 B), written through the uncached mirror. RAM is not cleared at start, so `F_LIST` starts the count at 0 when the magic word is missing. No stock code names an address in `0x7E4F6000–0x7E4F9000` as an immediate (**V static**, a scan of every aligned and unaligned word). In the emulator lab, no byte of `0x7E4F7198–0x7E4F9000` changes from reset to a USB plug (**V lab**, `gen/frame-list/lab.mjs`). The lab has no movie, so camera task `047c` checks the range around one.
- **Heaps.** Peaking forces image-work heap mode 1 while latched. The save guard preserves the previous mode while a still block is in use (**V code**, focus-peaking notes §12 and §18).
- **Task stacks.** Tasks `0x90` and `0x91` (two tasks that Olympus's firmware contains but never starts, which EPM2Mod uses) each take `0x800` B from the kernel pool (peak stack use unmeasured). `T_CTOR` uses 128 B of `Usr1`'s `0x800` B stack (**V static**).
- Extending the kernel load range (§3) would overwrite this gap with `0xFF` at every reset (**V emulator**, firmware-dive notes §1).

### Flash and EEROM and card writes

- The mod performs no flash or card writes at start-up (**V specs**, slow-boot notes §1).
- **EEROM settings bank.** **Load Looks** saves the look pack (`EPM2LOOK.BIN`) into the 53,680 B unused tail of the camera's non-volatile settings memory (**EEROM**) using bank save `0x7E680272` whenever bytes change. That writes the full 64 KiB bank to the alternating copy (**V code**, `experiments/2026-11-17-card-looks/design.md`). Flash wear is unassessed.
- **SD card.** The firmware writes `EPM2LOG.BIN` only when **Debug Log** is **On** upon entering a menu, playback, or power-off (**V log**).

### Failures seen and what caught each

| Failure | Cause | Caught by | Would have caught it earlier |
|---|---|---|---|
| `slots7-code`, `slots7-kind`, `remap7-code` (2026-11-12): live view froze in three filters | live view's own art tables disagreed with `art_GetFilterType` | camera | `emulator/filmcheck.py` and `liveview.py`, written after |
| `peaking-direct-1` (2026-11-14): slow, two crashes | heap not in mode 1 | camera | a scenario run (S-series), written after |
| `peaking-direct-2` (2026-11-14): crash at every start | example 1 | `boot-test`, before any flash | |
| `peaking-direct-3` (2026-11-14): crash on one film entry | a spec overwrote one byte of another spec's handler | camera | `epm2mod build make` refuses it since (a byte that an earlier spec covers and keeps) |
| Restart at a focus-ring turn after a shot (2026-11-16) | heap re-divided under a still block in use | a user report and the log's ring | a scenario with a capture; the emulator takes no pictures |
| ART BKT crash at frame 1 (`films-start-texts-artbkt`, 2026-11-21) | a call to FILMNAME at card-looks-7's address, which card-looks-8 had moved | camera | `emulator/artbkt-test`, written after |
| Slow cold start (issue #6) | example 2 | users, on other bodies | the built-image `hookcheck.py`, against the build before it; a cold start on a body that shows it |
| Wrong menu texts outside English; a wrong look curve on the card path | English-only text patches; a handler that was not the identity | emulator crawls; a camera round | |

No boot loop and no failed firmware update have been recorded (**V**, `docs/camera-log/`).

## 5. Open risks

Some existing hooks cross from early-loaded code into late-loaded memory and rely on timing or application state rather than load order. Check this list before you add a similar transfer or change how film tables and color stages run.

`emulator/hookcheck.py data/builds/film-tables-fix.json` reports 62 transfers from early-loaded to late-loaded code (**V tool**). Two are safe by proof (entry words for dormant tasks `0x90` and `0x91`, which only `T_GUI` in segment 2 starts). The remaining 60 come from `stock-films-structure-4` (50 safe by timing only and 10 by inference). The previous allowlist evidence is in git (`git show f41e8fd:emulator/hookcheck-allow.tsv`).

| Risk | What is known | Probe |
|---|---|---|
| **25 jump-table words of the hidden art values 111, 112, 114, 115, 118** (0x7E7FF034–0x7E7FF0A4, 0x7E807858–0x7E8078C8, 0x7E854A50–0x7E854A6C) | Fixed in `film-tables-fix` (`stock-films-structure-4`): the words point at stubs in segment 1. V harness: 210 of 210 cases with segments 2 and 3 not copied, no fault, no instruction in late-loaded space. V camera, 2026-11-25: the five film simulations in P and ART, starts after 2 min off and with the battery out, no fault in the log. Not seen on a body that shows issue #6 (`experiments/2026-11-25-film-tables/NOTES.md`) | none |
| **48 jump-table words of the color stage** (0x7E78AEBC–0x7E78CB40) and **the two color-stage hooks** 0x7E56C6A5, 0x7E546160 | First color stage 1.6–2.9 s after the start, 1.28 s after the copies, on the owner's bodies in P (V log). Not measured: a start with the shutter held, wake from sleep, a body that shows issue #6. The function harness reaches both hooks' jumps directly (V emulator) | The same camera run: the log's first `film_stage` against `seg_loaded`. No extra flash |
| **10 hooks of the ART BKT frame composer** 0x7E5A75AE | Runs when an ART bracket picture is taken (V static); a capture needs the application (I) | Camera: ART BKT On, shutter held during a cold start. Low priority |
| **4 hooks of `movie-ab`** (not in this build) | movie frames only (I); never on the camera | with that build's camera test |
| The GUI state word before the first GUI state holds noise after a cold start | `peaking-mf-2` reads it: no lines until the first GUI state if it reads 0x5101 (I) | seen or not in the cold-start run above |
| Segments kept in RAM hide a race | a test start after a short power-off proves nothing about the load order (V, issue #6) | every load-order camera test uses 2 min off, or the battery out |
| The emulator's copy takes 1 ms and it has no live view | it cannot show a race between live view and Usr1 (V) | a function harness with late-loaded RAM filled with noise, as `experiments/2026-11-24-slow-boot/scripts/emu_cold.py` |

In a 2026-11-25 emulator trial (**V emulator**), each of the 70 early-loaded jumps and calls entering patched bytes ran with three late-loaded RAM fills: as built, `0xFF`, and random bytes. On `cold-start-fix`, only the 13 known jumps reached late-loaded space (42 of 57 returned cleanly). On `spot-af-2` and `peaking-mf`, three entries reached `0x7ECB0B81`, including hook `0x7E6ECF91`. Because simulated registers and RAM differ from real camera state, a clean run covers one path only.

## 6. What the checks cover and what they miss

Automated checks catch most bad jumps before you flash, but they still have blind spots. Read both lists so you know what `hookcheck.py` guarantees and what you must still verify on a cold-started camera.

State: 2026-11-25. For check layers, see [conventions.md](conventions.md#checks).

Implemented:

- **Every changed build runs the load-order check.** `epm2mod build make` runs `freespace.py check` (which invokes `emulator/hookcheck.py`) on candidates. `tools/ci.sh` runs it on every camera-tested build (**V tool**).
- **Comparison against the pinned build.** Any early-to-late transfer not in the pinned build fails. `spot-af-2` (which introduced issue #6 via `0x7E4C93A4 → 0x7ECB0B81`) fails on that transfer (**V tool**).
- **Partial pointer rewrites.** `hookcheck.py` inspects every 4-byte word overlapping a patched early-loaded range and fails if a stock early pointer now targets late-loaded space (**V tool**, covered by unit tests).

Not implemented:

- **Indirect register jumps and late-loaded data reads** from new code are invisible to static checks.
- **Automated cold-RAM harness runs** per hook require realistic initial state to cover multiple paths.
- **Reachability call graph** from `Usr0`, `USR_FAST`, and live view (`build/map/calls.tsv`) is not automated yet.
- **Hardware testing on a body that reproduces issue #6.**
