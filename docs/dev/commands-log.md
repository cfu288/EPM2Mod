# Log commands

Use `uv run epm2mod log ACTION` to decode a camera Debug Log (`EPM2LOG.BIN`) and compact event dictionaries from older builds. For how to enable logging on the camera, see [Debug Log](../user/debug-log.md). For the binary format and event dictionary layout, see [logging.md](../reference/logging.md). For every option, see the [command-line reference](../reference/cli.md#epm2mod-log).

## log decode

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

Each session is one camera power-on. The firmware writes events to a ring buffer in RAM and flushes them to the card periodically. Because the ring buffer can overflow before a flush, `gaps` reports any lost records. `firmware errors` counts error records written by Olympus firmware (a few at start-up are normal).

The last line summarizes event counts (see [logging.md](../reference/logging.md) for event definitions). The build ID identifies the event dictionary of the build that wrote the log so `log decode` can load the matching dictionary.

To output every record as JSON, add `--json`:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN --json > /path/to/log.json
```

## log compact

When an event list changes and produces a new build ID, keep a copy of the old list as `data/logdict/events-BUILDID.json` ([logging.md](../reference/logging.md)). To save space, compact that copy so each event and table definition is stored once in `data/logdict/definitions.json`:

```sh
uv run epm2mod log compact data/logdict/events-1cb4a101dfc0829c.json --dry-run
```

```text
would write data/logdict/events-1cb4a101dfc0829c.json
would write data/logdict/definitions.json
```

Omit `--dry-run` to write the compacted files. Running `log compact` on an already-compact file makes no changes. `log compact` refuses the active dictionary `data/logdict/events.json` (exit status 7) because the generator scripts in `gen/` read it directly.
