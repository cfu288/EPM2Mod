# Give the console commands back: what our builds took, where the code could go (2026-12-09)

Owner, 2026-12-09: reusing Olympus's exposure debug code was a bad decision; reverse it so the console commands are
part of the developer API (release blocking). Then widened: every stock console and `sdk api` command must answer
in the emulator as on stock.

Labels: **V** verified (bytes, an emulator run), **I** inferred, **U** unknown. "p7" is
`build/myset-panel-7-no-stabilizer.BIN` (the release candidate lineage). Runs are in the emulator unless named.

## 1. What myset-panel-7 changes in console code (V, byte diff against stock)

| Area | Bytes changed | What it was | Our users |
|---|---|---|---|
| Exposure debug code, segment 1, 0x7E69E299-0x7E69EEAF | 1,713 in 33 runs | `exp movie aeprm` help, the `exp still on` capture and its still printer, the `exp still info` dispatcher call and text routines | lss-core 646, iso-low-play 304, spot-core-2 291, artbkt-names 219, snap-focus 117, myset-log-2 88, peaking-mf-2 61, stock-films-structure-4 16, small edits 4 |
| Their format strings, segment 1, 0x7E7DF7EA-0x7E7DFD18 | 687 | the text of `exp still info` | iso-low (ISO menu numbers and picker items) 712 |
| `sdk api` handlers, segment 2, 0x7E9A171D-0x7E9BFA7E | 4,958 | 38 handlers: m01-m04, n13-n27, p13-p32 | card-runner-10 2,166, custom-menu-rows-9 1,394, myset-modescreen-3 658, myset-panel-4 652, card-looks-10 129, iso-low-play 64 |
| `sdk` name and help list, segment 2, 0x7EBF1090-0x7EBF3BAD | 9,647 in 579 runs | help and history text of `sdk` commands | interval-frames-240 3,592, level-adjust-row 1,906, log-menu-4 1,399, stock-films-structure-4 980, custom-menu-rows-9 936, card-looks-10 336, myset-button-2 279, peaking-colours 284, snap 496, others |
| `sdk api` table words, 0x7EBF9754-0x7EBF9B10 | 126 | the 38 handler words, pointed at a stub | the specs above |
</content>
</invoke>

## 2. Which commands are broken today (V)

Method: `build/exp-debug/scripts/watchrun.mjs` (local, a copy of the sdk-api console runner with read watchpoints),
one fresh boot per command on the desktop, `:` then the command, 3 s boot, up to 5 s for the prompt. The command
list (1,546 lines) is the 55 top-level commands, every subcommand their help lists, the 26 commands `dbgall` runs,
the 636 `sdk api` commands and each again with its argument count of ones (`data/cam/sdk-api.tsv`). Table:
`out/console-inventory.tsv` (local, not committed; no console text). Stock: 1,543 ran, 1,524 gave the
prompt back. p7 was run for the 141 lines our bytes can reach; numbers, addresses and heap pointers are masked
before the comparison.

| Command | Stock | p7 |
|---|---|---|
| `sdk api` m01-m08, n13-n22, n24-n27, p13-p32 (41 commands, 61 lines with their arguments) | usage text or the API answer | nothing: the table word points at a stub |
| `exp movie aeprm` | its help text | nothing |
| `exp still on`, a shot, `exp still info` | the four blocks of the still exposure (build/exp-debug, earlier today) | nothing |
| `sdk 1 dispHistory` and `dbgall` | starts with the header `[DebugBlock]:debug Event Reception History` | the header is missing: its string is at 0x7EBF1090, under stock-films-structure-4's BK21 |
| the other 77 of the 141 | | equal |

## 3. Candidate space (V unless marked)

Rule (owner, 2026-12-09): run what reads a candidate and record it before proposing it; prefer space with no reader.

- **54 string pools** (`out/pools.tsv`, local, from `experiments/2026-11-13-reclaim-space/scripts/deadstr.py 256`):
  no 4-byte window of block 0 at any alignment points into them, and a read watchpoint on all four address aliases
  of all 54 saw **no read** in boot, in each of the 1,543 commands, and in a session with a card, menus and a shot.
  The watch works: the same run saw `exp still info` read its format strings 3,906 times. Sizes: segment 1
  29,991 B, segment 2 22,469 B, segment 3 2,113 B. Of these, the api_tft pool 0x7E7D6717 (2,790 B) is now ISO LOW's.
- **The `sdk` name list is dead except its first string**: no read of 0x7EBF10A2-0x7EBF3BAD in 1,543 commands, but
  `sdk 1 dispHistory` prints the string at 0x7EBF1090. The ledger row that calls the whole list unreferenced is wrong
  for its first 18 bytes.
- **0x7E50C46E (169 B) is not free**: the sleep routine calls it at 0x7E50A323 (`freespace.py area`, operands FAIL).
- **G2, 0x7E440010-0x7E448000 (32,752 B of 0xFF, kernel range)**: no read or write in boot, menus, a shot and
  `dbgall` (this run, access watch) and earlier in boot, update path, menus and playback
  (`experiments/2026-11-21-firmware-dive/NOTES.md` §1). I: the low part of CPU1's vector page; keep its first
  bytes 0xFF. Never used by a build.
- **The 0xFF gap after segment 2, 0x7ECB1003-0x7ECCB800 (108,541 B)**: not loaded today. A probe build
  (`seg2-grow-probe`, local) raised the segment-2 copy end at 0x7E504BF4 from 0x7ECB1000 to 0x7ECB9000: markers at
  0x7ECB1010 and 0x7ECB8FF0 were in RAM after the boot, `boot-test` PASS, `update-path-test` PASS (segment 2 is not
  loaded on the update path, so a fault there is recovered by a card update). No access to that RAM on stock (access
  watch). U: the camera's flash reader limit for the larger copy, and the start-up time it adds.

## 4. Where each displaced piece can go

Load order decides it ([load-order.md](../../docs/dev/load-order.md) §2): code that runs on an early path stays
early (segment 1 or the kernel range); late code must stay late, because `emulator/hookcheck.py` fails any new
transfer from early code to late code.

| Pieces | Bytes | Must be | Fits in |
|---|---|---|---|
| lss-core, spot-core-2, peaking-mf-2, myset-log-2, the ISO LOW log, BKNAME, snap-focus TXT and its text, stock-films' 16 B, myset-coverage | 1,746 | early: exposure, metering, live view, SetUser at start, still recording | the segment-1 pool 0x7E813170 (3,424 B); no transfer from this code goes late (V, hookcheck's decoder on p7) |
| iso-low's ISO menu numbers and items | 712 | early (data) | the segment-1 pool 0x7E79944E (3,357 B) |
| custom-menu-rows-9's item table, card-looks-10's 129 B | 1,523 | data, either | a segment-1 pool |
| card-runner-10 (2,166 B in one piece), myset-modescreen-3 (658), myset-panel-4 (652), PLAYISO (64) | 3,540 | late code | needs a 2,166-B late hole. The late pools that are free are all smaller (largest 1,210 B, after binary data). Moving interval-frames-240's list (3,592 B, data) out of the name list frees one, but no segment-1 pool holds 3,592 B: it needs G2 or the grown segment 2 |
| BK21 (14 B, stock-films-structure-4) | 14 | late | the name list's free bytes |

So every command can be given back, with one new area: G2 for the 3,592-B interval list (data only), or the grown
segment 2 for everything late. Each needs the owner's agreement, because neither has held a byte on a camera.

## 5. The work it takes

Each displaced piece is assembled by its generator at fixed addresses, and many generators build on the output of
the ones before (gen/run.sh). Historical specs must stay byte-equal (their builds are recorded with a sha256), so the
move needs a new revision of about 15 specs and new base build descriptions for the chain: lss-core, spot-core,
peaking-mf, snap-focus, iso-low (three specs), artbkt-names, myset-log, myset-coverage, myset-modescreen,
myset-panel, card-runner, card-looks, custom-menu-rows, interval-frames, stock-films-structure, lv-closeup-texts.
The tools need two changes: freespace and hookcheck derive the load ranges from site bytes, so G2 or the grown
segment 2 must enter their load model; and the ledger rows of the given-back areas must be removed so nothing is
placed there again. Binary relocation of the built code is not a shortcut: our code calls nearby stock code with
16-bit displacements, which do not reach from a new place.

One fix comes with the move: ISOEXP sits at the entry of the stock capture 0x7E69E86F, which `exp_cal_still` calls
at 0x7E693E2E. Given back, the capture must run again, so that call is redirected to the moved ISOEXP, which then
jumps to the stock capture.

## 6. myset-panel-8 (later the same day)

Owner: move into dead segment-1 space only (no loader change, no G2), give every console command back.

- `gen/console-restore/mkspec.py` writes `console-restore`, the last spec of `data/builds/myset-panel-8.json`. It
  copies 11 pieces of myset-panel-7 unchanged into five dead segment-1 pools, fixes 145 transfers and 42 pointers,
  writes the stock bytes back and adds W (22 B) so that `exp_cal_still` runs the ISO LOW log and then the restored
  `exp still on` capture. The pieces and their new places are in the generator.
- Found on the way: myset-log-2 had turned off four GUI debug prints and used their code. That dropped the header of
  `sdk 1 dispHistory` (bisected over the spec list). Its routines moved too.
- Found on the way: a jump back from a hook into the middle of a stock function (PLAYISO, BK21, the mode screen's
  returns) is a real transfer. The first version of the generator kept only targets at function starts and missed 7.
- Tool changes: `emulator/hookcheck.py` lets late code sit in segment 1 when only late code (or another such run)
  enters it, with a test; `tools/buildlint.py` uses the same rule; `cli/src/epm2mod/spec.py` keeps only stock bytes
  under the kept-byte rule, with a test; `tools/freespace.py` skips NUL padding after a string in its predecessor
  check; 18 dead segment-1 pools are `checked` in `tools/space-ledger/candidates.tsv`.
- Disable IBIS `2aa7a0016bc3c07aa6076df4a2b16d3eceb39f547c57c96f53599a1b48ce225c`, standard
  `8b45ca3f13e496a8859f22efe23a6f95ebc5102baa47546ad1e80348598c9905`, label 2027.01.11. Free-space check PASS,
  load-order check PASS, boot-test PASS, update-path-test PASS.
- Console, 130 boots of 12 lines each, the same chunks on stock and on panel-8: 1,673 of 1,686 lines equal. The
  other 13: `bc dbginfo` shows the IBIS state of the Disable IBIS variant (equal with the standard variant), and 12
  lines (`sdk dbgall`, `sdk dbgfw`, `dbgall`, `sdk shutdown_api`, `sdk api M09` with arguments, the `sdk api l10`
  chunk) that myset-panel-7 gives the same way: event order, timing and the flash exposure bias. Stock against stock
  gives 0 differences in those chunks.
- Menu comparison on the desktop (`tools/menu-check.sh`): every difference is declared.
