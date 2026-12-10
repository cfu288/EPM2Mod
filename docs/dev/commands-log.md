# The log commands

`uv run epm2mod log ACTION` reads the Debug Log that a camera writes to its card (`EPM2LOG.BIN`) and keeps the event
dictionaries of older builds small. How to switch the log on is in [Debug Log](../user/debug-log.md). The file format
and the event dictionary are in [logging.md](../reference/logging.md). Every option is in the
[command-line reference](../reference/cli.md#epm2mod-log).

## log decode

Copy `EPM2LOG.BIN` from the card, then:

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

A session is one power-on. The log is a ring in the camera's memory that is written (flushed) to the card from time
to time, so records can be lost: `gaps` counts them. `firmware errors` are records that Olympus's firmware writes; a
few at start-up are normal. The last line counts each event; the events are listed in
[logging.md](../reference/logging.md). The build id names the list of events (the event dictionary) of the build that wrote the log, and the command
finds that list by it. For every record
as JSON, add `--json`:

```sh
uv run epm2mod log decode /path/to/EPM2LOG.BIN --json > /path/to/log.json
```

## log compact

When a change to the event list changes the build id, a copy of the old list is kept as
`data/logdict/events-BUILDID.json` ([logging.md](../reference/logging.md)). Make the copy compact, so that each event
and table is kept once in `data/logdict/definitions.json`:

```sh
uv run epm2mod log compact data/logdict/events-1cb4a101dfc0829c.json --dry-run
```

```text
would write data/logdict/events-1cb4a101dfc0829c.json
would write data/logdict/definitions.json
```

Run it after you keep such a copy. Leave out `--dry-run` to write the files. A file that is compact already stays the same. The current dictionary
`data/logdict/events.json` is refused (exit status 7: a wrong input), because the scripts in `gen/` read it as it is.
