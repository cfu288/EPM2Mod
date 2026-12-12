# Camera API layers

The `epm2mod camera` commands communicate with the camera over USB through four layers. Each layer uses the layers below it. Stream and page data are read with `link.peek` directly.

| Layer | Module | What it holds |
|---|---|---|
| 0, link | `camlink`, `camshell`, `macptp` | The USB transport (Storage or MTP), PTP sessions, and the text guard |
| 1, primitives | `camprim` | One typed function per allow-listed shell command, firmware operation, and memory word |
| 2, recipes | `camrecipes` | Proven sequences of primitives with bounded waits |
| 3, features | `camh264`, `camlive`, `camtether`, `cli` | `camera live`, `tether`, `control`, `run`, and `snapshot` |

## Use it

Open the camera with `camlink.open_shell`. Over MTP it sends live 0x101 first, so the camera starts shooting with the movie card writes off until `close`. Run the example from the repository root with `uv run python`. Then call a primitive with the link, or
a recipe with a `Cam`:

```python
import json
from epm2mod import camlink, camprim, camrecipes, camshell

allow = camshell.AllowList.load(json.load(open("data/cam/allow.json")))
link = camlink.open_shell(allow)
try:
    print(camprim.pwr(link, "level"))
    print(camrecipes.read_shutter_count(camrecipes.Cam(link)))
finally:
    link.close()
```

`camlink.open_link` opens the link without the shell's MTP start. Use it for `peek` and `live` only.

## Layer 0, link

Higher layers interact with it through `camlink.Transport`, which exposes `peek`, `live`, `has_op`, `shell`, `read`, `events`, and `close`.

- `PtpTransport.shell` checks each line with `camshell.Guard` before sending it.
- `LiveSession` checks the parameters of `peek` and `live` and the PTP read operations.
- Each call holds the transport's lock; a recipe is not atomic across multiple calls.

## Layer 1, primitives

`camprim` provides one function for each entry in `lines` in [data/cam/allow.json](../../data/cam/allow.json). Every function takes the link as its first argument, followed by typed parameters:

- an `IntEnum` for a code (`Key` or `LiveMode`),
- a `Literal` for a fixed word (`pwr(link, "level")`),
- an `int` or a `str` for a number or name.

When one function covers several entries, it takes the differing word as a `Literal`. For example, `app_key(link, "m")` covers the eight `app key` entries.

Each function returns a parsed result. It is an `int` or a tuple or a frozen dataclass such as `LensInfo` or `Sector`. The factory debug dumps (`cam dbginfo`, `rec dbginfo`, and others) return a `Dump` holding the response lines. Because most of their fields are unknown, a dataclass would invent names without supporting evidence.

### How allow.json validates layer 1

The `@command("pwr level")` decorator registers a function in `camprim.COMMANDS`. The tests in `cli/tests/test_camprim.py` validate that registry against allow.json:

- Every entry in `lines` has exactly one function, and every function names at least one entry.
- Each function sends one line that matches its entry's pattern and passes the guard.
- Each function parses its entry's `example`.
- `Key` holds the codes from `keys`, and `LiveMode` holds `camlink.LIVE_PARAMETERS`.
- Any value outside allow.json is rejected with `PermissionError` without sending anything—for example, an unlisted info id, a setting value the emulator never showed, or a sector above 7.

The functions are hand-written and validated rather than generated. Because the `returns` field of allow.json is prose, a generator cannot produce a parser from it. allow.json remains the single source of the rules.

### Firmware operations and memory words

The firmware operations are `peek(link, address, length)` and `live(link, LiveMode)`. `LiveMode.END_SESSION` (0x200) ends our session.

Every memory word read by a feature has a function and an address constant:

- `mov_task_state` and `mov_task_function` (MOV_TASK),
- `movrec_stop_words` (MOVREC and the AVSCA stop word),
- `gui_state`, `media_state`, `recorder_limit`, `card_write_switch`, `stream_address`, and `shown_page`,
- `find_samples` and `video_samples` (the encoder's video sample objects).

The PTP object reads (`storages` and `object_info` and `card_files`) stay in `camlink`. They are read-only and guarded by `LiveSession.READ_OPS`.

### The guard stays in camshell

`camshell.Guard` remains the single place that rejects a line. Because primitives send their lines through `link.shell`, the guard checks every call. It loads its patterns, setting values, and memdump limits from allow.json, and stays in place for three reasons:

- Some rules depend on the run—a value returned by the camera earlier, one memdump per run, and the shell's folder—which types cannot represent.
- `camera run` scripts and card scripts are plain text and need a text check.
- The first test of [How allow.json validates layer 1](#how-allowjson-validates-layer-1) proves that every line accepted by the guard belongs to a primitive, so a text script cannot send any line that no primitive sends.

Each `PtpTransport` has its own guard, keeping run state scoped to a single connection. The `NEVER` list, the allow-list loader, the script runner, and the snapshot parser all stay in `camshell`.

## Layer 2, recipes

A recipe takes a `Cam`, which holds the link, `say` (one output line), `wait`, `clock`, and `log`. `log` records the time and reason for each start, first end and `press_movie_button` press. Every wait in a recipe is bounded.

| Recipe | What it does | Proof of the same lines |
|---|---|---|
| `start_recording` | Sends `mov exec 1` only in MOV_TASK state 2 with function 0x7E6C48D0 | Camera 2026-12-12 (movx1) |
| `stop_recording` | Sends the first end in state 6 with function 0x7E6C506C and the second end in state 10 with function 0x7E6C5758, then waits for state 2 | Camera 2026-12-12 (movx3) |
| `finish_end`, `start_after_stop` | Finishes an incomplete end, then starts; after a photo, ends the old recording first | Camera 2026-12-12 (movx4) |
| `restart_segment` | Ends the recording with both ends, then starts again at once | Camera 2026-12-12 (run1000 and run1100) |
| `press_movie_button`, `return_to_live_view` | Holds the movie button for 0.5 s; leaves the focusing or photo state | Camera 2026-12-11 and 2026-12-12 |
| `press_keys`, `focus`, `take_photo` | Sends `ui key skey` levels 0.25 s apart | Camera 2026-12-12 (a photo during `camera live`) |
| `read_setting`, `set_setting`, `set_usb_mode`, `enable_debug_log` | Gets or sets a single id; a Set reads the stored value back | Camera 2026-12-07 and 2026-12-11; Debug Log: myset-panel-11 |
| `snapshot_settings`, `restore_settings` | Reads the settings table and writes saved values back | Camera (the table). Restore: the same Set lines ran through `camera run` in the release runs |
| `read_battery`, `read_shutter_count`, `read_lens` | Parsed reads | Camera 2026-12-07 |
| `dump_memory`, `read_build_label`, `wait_card_idle` | The cable recipes from [camera-shell.md](camera-shell.md#recipes) | Camera 2026-12-07 |

A proof names the camera run of the same lines in the same order. These Python functions have not run on a camera yet.

`restore_settings` takes the link's guard and tells it that the saved values came from this camera, as `recall` does in `camera run`. Take the snapshot in an earlier connection: a restore straight after the reads in the same connection stopped with a stale status tag (camera 2026-12-11). The recipes in [recipes.md](recipes.md) that require the card runner remain script steps.

## Layer 3, features

The features send the lines of the golden file below:

- `camh264.Recorder` keeps its stream checks (that the encoder is writing and samples are found) and calls the layer 2 movie recipes for every start, stop, and restart.
- `camlive.Controls` and `camlive.start_session` call primitives and recipes.
- `camera run` and `camera snapshot` stay on the `camshell` text path.

The golden file `cli/tests/golden/camera-transcripts.json` holds the transcripts that the features must produce. It was written from the camera-tested code of `camh264` and `camlive` before they used the layers. For each recorder, session start, and control test, it captures four kinds of events in order:

- the shell lines,
- the `live` parameters,
- the reads of state words (every `peek` except stream and page data),
- the said lines.

`cli/tests/test_camgolden.py` runs the same tests and compares their output against this file. The duration of each movie line is timed by the real clock, so it is left out. Run it with `uv run python -m unittest cli/tests/test_camgolden.py`. When a camera-tested change alters what a feature sends, write the file again and review its difference:

```sh
EPM2MOD_WRITE_GOLDEN=1 uv run python -m unittest cli/tests/test_camgolden.py
```

## Error model

| Error | When |
|---|---|
| `PermissionError` | The guard refuses a line; nothing is sent |
| `camprim.ReplyError` | A reply fails to parse, or a read-back does not match the value written; subclass of `errors.UnavailableError` (exit status 6) |
| `errors.UnavailableError` | The link fails or the camera does not reply; also raised when a `mov exec` line gets no reply within 15 s |
| `camlink.StartError` | A feature cannot start, or `restart_segment` fails; the message names both the cause and the fix |

A movie recipe returns `False` if it did not send its line because the movie task did not reach the required state within the wait. The recorder then tries another path. If the first end succeeded and the second end was not sent, `stop_recording` returns `False`. `restart_segment` then raises `camlink.StartError` and sends nothing more. Any later start goes through `movie_ready`, which sends nothing until the movie task is ready.

The `mov_exec` primitive does not check the movie task's state, and a command sent in the wrong state never receives a reply; use the recipes instead. Although the state check and the send are not atomic, only the recorder sends movie commands, and the camera changes state on its own only when a recording stops.

## Review log

Each round sent blind reviewers the goal and the code or the note, not the author's reasoning.

| Round | Found | Change |
|---|---|---|
| Design | No error model for timeouts, the guard's rules and run state not stated, `end_session` not placed | Error model, guard and lock sections; `LiveMode.END_SESSION` |
| 1 | Dead recorder methods, a parser copied from `camshell`, loose hex parsing, no length check in `dump_memory`, no way to open a link in this note | Removed or reused; stricter parsing; the length check; [Use it](#use-it) |
| 2 | Page reads not through `shown_page`, false sentences in this note, no command to rewrite the golden file | Fixed |
| 3 | No behaviour difference from the camera-tested code. Four false sentences in the documents, two unused imports | Fixed |
