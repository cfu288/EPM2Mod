# Emulator harness

This folder provides two emulator workflows backed by our `om-emu` fork (`emulator/om-emu`, branch `e101` at [github.com/cfu288/om-emu](https://github.com/cfu288/om-emu)):

- **Function and scenario harness (this file).** Executes single block-0 functions or multi-task firmware scenarios on stock versus patched images and verifies that only intended outputs change.
- **Full boot ([boot/README.md](boot/README.md)).** Boots full E-PM2 firmware from reset on both cores. It draws menus and runs `boot-test` and `update-path-test`.

Evidence labels: **V** ran in the emulator and checked against a Python model or notes; **I** inferred.

## Setup

Initialize the submodule and Node version:

```sh
uv run epm2mod repo init
```

- `emulator/om-emu` runs unmodified (all E-PM2 support lives in the fork; see `emulator/om-emu/docs/e101-boot-spec.md`). Override its path with `OM_EMU_DIR` (defaults in `emuenv.py`).
- Node must match `.nvmrc` (found automatically via `tools/node.sh` or overridden with `OM_EMU_NODE`).
- Stock descrambled block 0 lives at `build/blocks/OLY_E_101_1600_0000_0000.BIN.block0.bin` (sha256 `1b7c4bb1…71468d`).

The fork exposes `OM_EMU_MODEL=E101` through `emu/bin/debug.mjs`. Unmodeled MMIO reads fault with reason 2 (**V**) and `scenario.py` intercepts them.

## Files

| File | Purpose |
|---|---|
| `omemu.py` | Driver talking JSON-lines to `emu/bin/debug.mjs --serve`. Supports `Emu.call()`, stub breakpoints, exec tracing, allowed-range checks, and stack-pointer balance verification |
| `patchblock.py` | Applies `data/specs/*.json` specs via `epm2mod` to build a patched block 0 and reports modified runtime ranges |
| `cases.py` | Single-function test cases: entry, allowed ranges, stubs, input rows, and Python reference models |
| `emurun.py` | CLI: `list`, `run CASE`, `diff CASE --patch SPEC...` or `--image BLOCK0` (exit 1 on any mismatch or fault) |
| `bootmem.py`, `scenario.py`, `osmodel.py`, `liveview.py`, `hookcheck.py`, `scenarios/scen_guard.py`, `scenarios/scen_log_gate.py`, `scenarios/scen_log_restart.py` | Multi-task scenario harness and static load-order checker. Run the two log scenarios by hand for a build that changes the `film_stage` gate or `T_GUI` |
| `specs/rec-limit-3600.json` | Test-only spec changing the 1740 s movie limit to 3600 s |
| `filmcheck.py` | Verifies stock art codes and loaded film simulation routing and job-block packing (`uv run python emulator/filmcheck.py data/builds/NAME.json`, ~35 s). Run before offering builds that change film structure or loader |
| `artbkt-test`, `testraw/PB130001.ORF` | Emulates RAW Data Edit ART BKT on `PB130001.ORF` and checks saved JPEGs and EXIF names (~1 min). Run before offering builds with `raw-edit-art-bkt` |
| `emuenv.py` | Shared paths for `om-emu`, Node, and unpacked images |
| `boot-test`, `update-path-test`, `bootcheck.py`, `emu-run`, `mkstate`, `e101/`, `boot/` | Full-boot tools ([boot/README.md](boot/README.md)) |

## Single-function usage

```sh
python3 emulator/emurun.py list
python3 emulator/emurun.py run rec_limit
python3 emulator/emurun.py diff rec_limit --patch emulator/specs/rec-limit-3600.json
python3 emulator/emurun.py diff curve_select --patch data/specs/film-portra.json --json /tmp/out.json
python3 emulator/patchblock.py data/specs/film-portra-xp.json -o /tmp/xp.block0.bin
```

To call `om-emu` directly (for example `memcpy` at `0x7E5081FA`):

```sh
cd emulator/om-emu && OM_EMU_MODEL=E101 node emu/bin/debug.mjs \
  --image ../../build/blocks/OLY_E_101_1600_0000_0000.BIN.block0.bin \
  --entry 0x7D000000 --write 0x7D000000=ddfa815001a008 \
  --write 0x7D200000=000102030405060708090a0b0c0d0e0f \
  --reg a0=0x7D300000 --reg a1=0x7D200000 --reg d0=16 --reg sp=0x7D100000 \
  --stop 0x7D000007 --read 0x7D300000:20
```

The harness reserves scratch RAM at `0x7D000000–0x7D2FFFFF` (stack at `0x7D100000`). All other RAM starts zeroed without `.data` preloaded.

## Single-function cases

| Case | Entry | Rows | Stubs | Result |
|---|---|---|---|---|
| `memcpy` | 0x7E5081FA | 7 | none | Matches model; guard bytes, `d2`, `a2` preserved (**V**) |
| `strlen` | 0x7E508346 | 5 | none | Matches model (**V**) |
| `rec_limit` | 0x7E6EDE08 | 48 | 4 (`0x7E6ED536`, `0x7E457C75`, `0x7E6D13E0`, `0x7E6D1429`) | Matches model on stock and patched (**V**); `rec-limit-3600.json` changes exactly the 6 rows clamped at 1740 s on 64 GiB |
| `curve_select` | 0x7E56E837 | 229 | none | All 52 modeled rows match (**V**); `film-portra.json` changes Portrait plus art codes 9, 13, 55, 129, and 133 (**V**); `film-portra-xp.json` changes only art codes 85 and 87 |
| `rate_table` | 0x7E6EE4D5 | 18 | none | Peak/average writes to `0xA0753564/68` match table immediates (**V**) |
| `enc_param_check` | 0x7EEA338C | 23 | none | Accept/reject matches image cap (**V**) |
| `enc_rate_fields` | 0x7EEA57D4 / 0x7EEA5C4C | 22 | as `qp_setup` | Bitrate fields and 6/2 class match model (**V**) |

## Scenario runs

A scenario executes top-level routines or multiple firmware tasks with persistent RAM across calls:

| File | Purpose |
|---|---|
| `bootmem.py` | Loads `.data` (`0x7E8DA000–0x7E8F3114 → 0x602A9B40`) and reset word tables from `tools/freespace.py`'s load model |
| `scenario.py` | `Scenario` runner: calls, tasks, stubs, probes, settings map, MMIO overrides, write watches, call traces, backtraces |
| `osmodel.py` | Python model of uITRON `Oly*` event flags, queues, semaphores, sleep, and timers |
| `liveview.py` | `LiveView` harness running static constructors, 12 init functions, and 10 mov/art tasks across frame events |
| `hookcheck.py` | Static load-order check decoding built early-loaded bytes and rejecting unpinned transfers to segments 2 or 3 |

Example live-view scenario:

```python
import sys; sys.path.insert(0, "emulator")
from liveview import LiveView
from scenario import RAM_AND_IMAGE, diff_pcs, diff_writes, patch_ranges

lv = LiveView("/tmp/scratch/pinned.block0.bin", log_writes=RAM_AND_IMAGE)
lv.settings[38017] = 119          # Picture Mode: Key Line
lv.settings[17601] = 1            # art filter type I
lv.start()
f = lv.frame()
print(f.summary()); print(f.path()); print(f.events); print(f.faults)
```

Compare two images with `diff_writes` and `diff_pcs`. See `emulator/scenarios/scen_guard.py` for a full peaking guard scenario (run manually before offering builds that change peaking).

## Limits

- **No hardware modeling.** Device register writes are logged and dropped. Image-processor jobs complete instantly with zeroed buffers.
- **Cooperative kernel model.** Tasks run until blocked with no preemption or interrupts so task races cannot appear.
- **Static `hookcheck.py` scope.** Sees only constant-target branches and rewritten stock pointers (not indirect register jumps or new data reads).
- **Full block mapped.** Single-function cases map the entire block at `0x7E421020`, whereas boot copies only up to `0x7E881000` (later parts load as overlays). A case reading above `0x7E881000` can see bytes that are not loaded at run time.
- **No proof of hardware safety.** Passing emulator tests verifies only the exercised code paths under simulated inputs.

`uv run python tools/freespace.py check SPEC...` runs both the load-order and SRAM-caller checks (`epm2mod build make` invokes it automatically for untested builds).
