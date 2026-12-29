# Structured log

The Debug Log is EPM2Mod's binary event log, written to `EPM2LOG.BIN` on the SD card when **Debug Log** is On in Custom Menu J. When a feature misbehaves or the camera crashes, the log is your record of what the firmware did and when. To avoid disturbing what it observes, the firmware writes 16-byte binary records into a ring buffer in RAM (a fixed piece of memory where new records overwrite the oldest), never touches the card during an event, and stores no text. A dictionary on your computer maps those numeric IDs and arguments to readable names.

Most readers only need to decode `EPM2LOG.BIN` with `epm2mod log decode`, which prints a summary report or raw JSON with `--json`. See [log commands](../dev/commands-log.md) for CLI options, [Debug log](../user/debug-log.md) to switch logging on, [camera log](../dev/commands-camera.md#camera-log) to read the log over USB, and [camera scripts](../dev/camera-scripts.md) for tests judged from the log.

The pinned build includes `data/specs/log-menu-4.json`, which puts the log specs behind the **Debug Log** switch (Off by default) and was first pinned in `data/builds/log-menu.json`. For design notes and camera test results, see [experiments/2026-11-15-log/NOTES.md](../../experiments/2026-11-15-log/NOTES.md) and [log-menu design](../../experiments/2026-11-18-log-menu/design.md).

## Read a log

Copy `EPM2LOG.BIN` from the card to your computer to inspect sessions, errors, and feature activity. You can print a human-readable summary or export JSON for filtering.

```sh
cp /path/to/card/EPM2LOG.BIN /tmp/scratch/
uv run epm2mod log decode /tmp/scratch/EPM2LOG.BIN
uv run epm2mod log decode /tmp/scratch/EPM2LOG.BIN --json > /tmp/scratch/log.json
```

The default report summarizes sessions, lost records, firmware errors, and flushes, along with event counts, screens, and feature activity. See [evaluation-1.md](../../experiments/2026-11-15-log/evaluation-1.md) for an example analysis.

With `--json`, each event record has this shape:

```json
{"seq": 100, "cpu": 0, "session": 1, "time_us": 34432550, "event": "shoot_cbs", "level": "info", "args": {"cbs": 136, "result": "0x00000000"}, "names": {"cbs": "capture starts (inferred)"}, "build": "d1ddd46b4dac2414"}
```

- `seq`: Record number on its CPU.
- `session`: Camera boot count in the file, starting at 1. Firmware errors can appear at 19 ms after power-on, before the boot task runs at 101 ms.
- `time_us`: Microseconds since power-on from the shared timer.
- `names`: Human-readable labels from dictionary tables for arguments or bitfields (`argument.field`). `args` always keeps the raw number.
- `recovered: true`: A record that survived in RAM across a restart and flushed in the next session. These are typically the last events before a crash.
- `unknown: true`: An event ID missing from the dictionary, shown with raw arguments when no matching build dictionary exists in `data/logdict/`.
- `marker`: Non-record stream markers:
  - `gap`: Lost records with a count.
  - `ring_restart`: RAM was cleared at startup.
  - `repeat`: Duplicate records in the file, emitted once.
  - `damaged`: Invalid records dropped because of a sequence mismatch or unknown ID in a known build.
  - `truncated` or `garbage`: Incomplete or corrupt block data.
  - `dictionary_mismatch`: No dictionary in `data/logdict/` matches the block's build ID. Pass `--dict FILE` from that build's commit.

The `boot` event argument `ring_found` (`session` in build `d1ddd46b4dac2414`) counts how often the boot hook found a valid ring in RAM. On a normal power-on, early firmware error records create the ring first so `ring_found` is `1`. A warm restart that preserves RAM gives `2` or higher.

Filter JSON output with `jq`:

```sh
jq -c '.events[] | select(.level == "error")' /tmp/scratch/log.json
```

## Record format

The firmware writes fixed-size binary records into RAM so logging adds minimal overhead and never blocks. Each record is 16 bytes, little-endian:

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | Event ID |
| 2 | 2 | Sequence number: low 16 bits of the record count on this CPU |
| 4 | 4 | Timestamp: raw 30-bit timer channel 9 (`0x98900074`), counting down at 1 MHz |
| 8 | 4 | `arg0` |
| 12 | 4 | `arg1` |

Each CPU keeps its own 512-record ring buffer in RAM, where new records overwrite the oldest ones. `log_put` never calls the file system and never blocks.

In `log-menu`, the ring header stores the bitwise complement of the record count at offset `+24`. If the count and complement do not match, `log_put` starts a fresh ring and the flush task skips it. Older builds checked only a magic word, which allowed stale RAM slots to flush after bit flips during power-off.

## File format

A flush task copies completed records from RAM to `EPM2LOG.BIN` on the SD card without blocking the code that logged them. It appends 512-byte blocks, each with a 32-byte header and up to 30 records followed by zero padding:

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | Magic `EPLG` |
| 4 | 1 | Format version (`1`) |
| 5 | 1 | Record size (`16`) |
| 6 | 1 | CPU number |
| 7 | 1 | Header size (`32`) |
| 8 | 8 | Build ID: first 8 bytes of SHA-256 of dictionary event definitions |
| 16 | 4 | Sequence number of the first record |
| 20 | 4 | Record count in this block |
| 24 | 4 | Records lost on this CPU since the ring started |
| 28 | 4 | Count of boot hooks that found an existing ring in RAM (CPU 0) |

The flush runs when the GUI enters a menu, playback, or power-off, provided `isMediaWriting` reports the card is idle and the look-loader task is idle. Logging stops when `EPM2LOG.BIN` reaches 4 MiB. Delete the file to continue.

The flush writes whole 512-byte sectors because stock `fileif_fwrite` reads a sector before modifying part of it. That read fails past the end of the file, whereas sector-aligned appends need no read. A zero-byte write retries three times at 100 ms intervals. Because `fileif_fclose` ignores failed directory updates, the next flush checks the file size and rewrites dropped records (`not_saved`).

## Dictionaries and older builds

Because the camera stores no text, the decoder uses JSON dictionaries on your computer to translate event IDs and argument values into names. A build ID (the first 8 bytes of the SHA-256 hash of the dictionary's event definitions) ties each block in `EPM2LOG.BIN` to the dictionary of the build that wrote it.

`data/logdict/events.json` holds three kinds of entries:

| Key | Purpose | Affects build ID |
|---|---|---|
| `events[].id`, `name`, `level`, `args` | Firmware encoding and decoder layout | Yes |
| `events[].doc`, `spec`, `feature` | Documentation notes | No |
| `events[].names`, `tables`, `film_entries` | Value labels | No |

- `tables` maps a table name to `{value: text}` entries. Keys can be decimal (`"259"`), hexadecimal (`"0x5B00"`), or a 256-value wildcard (`"0x5Bxx"`).
- `names` maps an argument (`"state"`) or field (`"latch.C"`) to a table name.
- `film_entries` is legacy metadata kept only in older seven-simulation dictionaries.
- Inferred names state `(inferred)` in their text. You can update `doc` text, `names`, or `tables` without changing the build ID.

Changing an event `id`, `name`, `level`, or `args` changes the build ID. Before making such a change, preserve the old event list for any flashed build:

1. Copy `format`, `record_size`, and `events` (omit `tables`) to `data/logdict/events-BUILDID.json`.
2. When no generator writes the copy and no script reads it as plain JSON, compact the file with `uv run epm2mod log compact data/logdict/events-BUILDID.json`.

Compacting moves shared definitions into `data/logdict/definitions.json`. `epm2mod log decode` reads both full and compact dictionaries and matches each block by build ID. Unit tests verify that each filename matches its content's build ID and that patch specs reference a known dictionary.

The build `myset-panel-14` writes build ID `292f62eee74e996a` (`data/logdict/events-292f62eee74e996a.json`). `data/logdict/events.json` has build ID `b51eb85720bb3c66` (`data/specs/snap-focus.json`) and omits the `iso_*` events.

## Add an event and a probe

To instrument a new firmware behavior, define an event in the dictionary and hook a probe (a small piece of code that logs one event) at an instruction site. Follow these steps to add, generate, and test the new probe:

1. **Add the event to `data/logdict/events.json`**: Pick the next ID in the feature's 256-ID block (1 for core, 256 for peaking, 512 for picture mode, 768 for level gauge, 1024 for interval, 1280 for film simulations, 1536 for shooting, and 1792 for card looks). Set `name`, `level`, `spec`, `doc`, and up to two `args`. Each argument specifies `name` and `format` (`hex`, `dec`, `sdec`, or `addr`), plus optional `fields` (`name`, `shift`, `bits`, `format`, and `enum`).
2. **Choose a hook site**: Pick at least 5 bytes of whole instructions with no branch target after the first byte. A displaced `call` is allowed, but no other PC-relative instruction is allowed. Kernel or segment-1 sites use `PROBES_K`, and segment-2 or segment-3 sites use `PROBES_U`.
3. **Write the trampoline in `mkspec_log.py`** and add an entry to `HOOKS`:

      ```asm
   T_NAME:
       movm [other],(sp)        # saves d0, d1, a0, a1, mdr, lir, lar
       mov ...,d1               # arg0
       mov ...,a0               # arg1
       mov %(event_name)d,d0
       call log_put,[],0
       movm (sp),[other]
   %(displaced_NAME)s
       jmp %(back_NAME)s
   ```

   Preserve every register and CPU flag. Load arguments with `mov`, `movbu`, or `movhu`, or save PSW in `d2` as `T_GUI` does. Add a test case for the new hook in scenario S17 (`experiments/2026-11-15-log/scripts/scen_log.py`).

   For per-frame code, use `log_chg` (`a1` = gate) to log only when `arg0` changes. Use `log_cnt` (`a1` = gate) to log a fixed count after another probe budgets the gate. Each gate uses 8 bytes in `PST`.
4. **Generate, build, and check**:

      ```sh
   python3 tools/oetool.py unpack build/iso-low-4.BIN /tmp/scratch/pinned
   uv run python experiments/2026-11-15-log/scripts/mkspec_log.py /tmp/scratch/pinned /tmp/scratch/asm
   uv run epm2mod build make debug-log
   python3 emulator/hookcheck.py data/specs/log-core.json data/specs/log-probes.json
   ```

   `gen/log-menu/mkspec.py` writes `data/specs/log-menu-4.json` for the pinned build. The generator rejects unaligned sites, disallowed PC-relative instructions, and internal branch targets.
5. **Preserve older dictionaries**: If your change alters the build ID and the previous build was flashed, save its dictionary first.
6. **Add name tables**: Define a table for any enumerated argument so JSON and summary output show readable labels.

Each probe uses 31–66 bytes of code and 5–10 bytes at the hook site plus 0 or 8 bytes of RAM. One `log_put` call runs about 40 instructions with interrupts disabled on that CPU.

## Components

The logging system spans dictionary files, spec generators, firmware patch specs, and the CLI decoder. Use this table to locate each part:

| Part | Where | What it does |
|---|---|---|
| Dictionary | `data/logdict/events.json` | Event IDs, names, levels, argument formats, and value name tables. The camera stores no text |
| Flashed build dictionaries | `data/logdict/events-BUILDID.json` | Event lists preserved for builds that ran on a camera |
| Definitions | `data/logdict/definitions.json` | Deduplicated event and table definitions referenced by compact dictionaries |
| Prototype generator | `experiments/2026-11-15-log/scripts/mkspec_log.py` | Reads the dictionary and writes `log-core.json` and `log-probes.json` |
| Release log generator | `gen/log-menu/mkspec.py` | Writes `data/specs/log-menu-3.json` and `data/specs/log-menu-4.json` using `gen/log-menu/mkspec_log.py` and symbols from `data/specs/card-looks-8.json` |
| Log core | `data/specs/log-core.json` | `log_put`, `log_chg`, `log_cnt`, flush task, and core boot/error/GUI events |
| Probes | `data/specs/log-probes.json` | One hook and trampoline per feature event |
| Peaking timing probe | `data/specs/log-peaking-time.json` | `pk_stats` (one record per 8 runs of Key Line pass 9), written by `mkspec_log.py --peaking-time`. Writes the build ID of `data/logdict/events.json` into the block header |
| Peaking guard probe | `data/specs/log-peaking-guard.json` | `pk_guard` (one record per peaking latch hold after a shot), written by `mkspec_log.py --peaking-guard`. Writes the build ID of `data/logdict/events.json` into the block header |
| Decoder | `cli/src/epm2mod/eventlog.py`, `cli/src/epm2mod/logsummary.py`, `epm2mod log decode` | Reads `EPM2LOG.BIN` and dictionaries to print a summary or JSON |
