# Log commands

You cannot watch the firmware run while you use the camera. When you switch on the Debug Log, EPM2Mod's event log, the firmware records what it does and writes a binary file named `EPM2LOG.BIN` to your SD card. Use `uv run epm2mod log ACTION` to turn that binary file into readable text or JSON so you can see what happened during real use or a crash.

To switch the log on, see [Debug Log](../user/debug-log.md). To read the log over USB without taking the card out, see [camera-shell.md](camera-shell.md#camera-log). For `script read`, which judges a script's log, see [camera-scripts.md](camera-scripts.md). For the binary format, event dictionary layout, and event definitions, see [logging.md](../reference/logging.md), and see the [command-line reference](../reference/cli.md#epm2mod-log) for every option.

## log decode

`log decode` reads a binary `EPM2LOG.BIN` file and prints a summary of what the firmware recorded. Because the log is binary, it needs the dictionary (the list of event names) from the build that wrote the file. `log decode` finds that matching dictionary using the build ID, a checksum of the event list, in the log.

Copy `EPM2LOG.BIN` from your SD card and decode it:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN
```

```text
2978 records, 2 sessions, build id 34775ddcf8f5f0af
session 1: 0.2 s, 7 records (CPU 0: 7); cold start (new ring); ...
session 2: 327.9 s, 2971 records (CPU 0: 1370, CPU 1: 1601); RAM was kept; no flush at the end
gaps: 4 (2374 records lost)
firmware errors: 8
...
events: mv_enc 1523, mv_frame 1119, shoot_cbs 106, gui_state 86, film_stage 66, ...
```

Each session represents one camera power-on. While the camera runs, the firmware writes events to a ring buffer in RAM, a fixed piece of memory where new records overwrite the oldest ones, and flushes (copies) them to the SD card periodically. If the ring buffer overflows before a flush, `gaps` reports how many records were lost. `firmware errors` counts error records written by Olympus firmware, where a few errors at start-up are normal.

The last line summarizes event counts, and you can look up the event definitions in [logging.md](../reference/logging.md).

To output every record as JSON instead of a summary, add `--json`:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN --json > /path/to/log.json
```

## log compact

Use `log compact` only if you change the firmware event list. When an event list changes and produces a new build ID, keep a copy of the old list as `data/logdict/events-BUILDID.json` as described in [logging.md](../reference/logging.md).

To save space, compact that copy so each event and table definition is stored once in `data/logdict/definitions.json`:

```sh
uv run epm2mod log compact data/logdict/events-1cb4a101dfc0829c.json --dry-run
```

```text
would write data/logdict/events-1cb4a101dfc0829c.json
would write data/logdict/definitions.json
```

Omit `--dry-run` to write the compacted files. Running `log compact` on an already-compact file makes no changes. `log compact` refuses the active dictionary `data/logdict/events.json` with exit status 7 because the generator scripts in `gen/` read it directly.
