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
| `PermissionError` | The guard refuses a line, a peek address or a value; nothing is sent |
| `camprim.ReplyError` | A reply fails to parse, or a read-back does not match the value written; subclass of `errors.UnavailableError` (exit status 6) |
| `errors.UnavailableError` | The link fails or the camera does not reply; also raised when a `mov exec` line gets no reply within 15 s |
| `camlink.StartError` | A feature cannot start, or `restart_segment` fails; the message names both the cause and the fix |
| `camrecipes.CameraStateError` | A recipe read the camera state by peek and the state does not allow the command now; nothing is sent. The subclasses are in [the reference](#reference) |

Layer 1 does not check the camera state: `mov_exec` in the wrong state never receives a reply, and a photo during a `mov exec` recording hung the camera every time (2026-12-12). Layers 2 and 3 hold every state check:

- A movie line waits until the media-writing flag 0xA02B0D08 reads 0 twice in a row after a 1 (`CLEAR_READS`). Else it raises `CardBusy`.
- A movie start needs MOV_TASK state 2 with the ready function, else `RecordingNotReady` with the state and function read. A start within 5 s of a photo whose save was not seen raises `PhotoPending`.
- A movie end needs state 6 or 10 with the matching function, else `RecordingNotReady`.
- A movie start and a photo need a shooting screen (GUI state 0x5000 to 0x5FFF), else `NotInLiveView`.
- `take_photo` raises `DirectRecordingActive` while a recording that its `Cam` started with `mov exec` runs. Photos into button-started recordings go.

A movie recipe returns `False` only when the camera answered the line without taking it. `camh264.Recorder` says a refusal during a stop and goes on to check the encoder; the other refusals end the run with the error's message. `camera live` answers a refused control with HTTP 409 and the message, and says it.

The user commands (`camera live`, `tether`, `control`, `snapshot`) reach movie, photo and power commands only through layers 2 and 3. `cli/tests/test_camlayers.py` fails when `cli`, `camlive`, `camh264` or `camtether` calls a layer-1 action primitive or writes its raw line. `camera run` sends a script's lines unchecked: only the allowlist applies.

## Reference

Generated from the docstrings by `uv run epm2mod repo generate`. `cli/tests/test_camlayers.py` checks that each function's `Raises:` section names exactly the errors that its code and its calls can raise.

<!-- BEGIN GENERATED: cam-layers -->
### Layer 1, `camprim`

| Function | Returns | What it does | Raises |
|---|---|---|---|
| `command(*lines: str)` | `Callable[[F], F]` | Register the decorated function as the one that sends the allow-list entries `lines`. | `ValueError`: an allow-list line that already has a function. |
| `app_evstat(link: Transport, word: int)` | `None` | Post an event word to the application (0x0200xxxx press, 0x0201xxxx release of a key in `Key`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `app_show_dbglvl(link: Transport)` | `int` | The application's serial debug level. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `app_show(link: Transport, what: Literal['exec', 'imdfunc', 'hist', 'evque'])` | `Dump` | The application's execution slots, immediate requests, debug history or event queue. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `get_camera_info(link: Transport, info: InfoId)` | `int` | A setting's current value (column 1 of the settings table). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `get_camera_user_info(link: Transport, info: InfoId)` | `int` | A setting's stored value (column 2), the one a mode change brings back. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `set_camera_info(link: Transport, info: InfoId, value: int)` | `int` | Write a setting's current value; return the value the camera answered. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `set_camera_user_info(link: Transport, info: InfoId, value: int)` | `int` | Write a setting's stored value; return the value the camera answered. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `app_key(link: Transport, letter: AppKey)` | `None` | Post one of the application's factory key letters. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `getmodeinfo(link: Transport)` | `dict[InfoId, tuple[int, ...]]` | The settings table: info id -&gt; (current, stored, bank 0, bank 1, unknown). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `getmodeconf(link: Transport)` | `dict[InfoId, tuple[int, ...]]` | The mode configuration: info id -&gt; two numbers of unknown meaning. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_getval(link: Transport, tag: PrmTag)` | `PrmValue` | Read a prm tag (the firmware's store of parameters). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_getstr(link: Transport, tag: PrmTag)` | `str` | Read a prm tag as a string. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_getval_def(link: Transport, tag: PrmTag)` | `int` | A prm tag's default value. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_getstr_def(link: Transport, tag: PrmTag)` | `str` | A prm tag's default string. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_getdevice(link: Transport, tag: PrmTag)` | `int` | The number of the store that holds a prm tag. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `prm_chkload(link: Transport)` | `tuple[str, ...]` | The load code of each prm store (meaning unknown). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `debug_dump(link: Transport, what: DumpCommand)` | `Dump` | A factory debug dump of a task's state (`take dbginfo`, `cam mem` ...). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `play_dbglv(link: Transport)` | `DebugLevels` | The playback debug level and dump level. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `timed_shell(link: Transport, line: str, timeout: float)` | `str` | `link.shell(line)` from a thread, at most `timeout` s. | `UnavailableError`: no answer in time (the camera answers no USB operation until it is switched off), or as the link.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent. |
| `mov_exec(link: Transport, n: Literal[1, 2], timeout: float \| None = None)` | `MovReply` | Post MOV_CMD_RECORD_START (1) or MOV_CMD_RECORD_END (2) to the movie task, waiting at most `timeout` s (default `LINE_WAIT`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `mov_through(link: Transport)` | `ThroughFlags` | The movie live view's start flag and running flag. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `lens_confdata(link: Transport, part: Literal['lens', 'adapter'])` | `LensInfo` | The mounted lens's or adapter's identity. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `lens_switch(link: Transport, name: LensSwitch)` | `int` | A lens driver word: focus limit switch, LLPSW, lens power or polling (1 while polling). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `ui_key(link: Transport, key: Key, bit: Literal[0, 1])` | `KeyEvent` | Set a key's level in the key task, which posts the event as for a hand press (0 pressed, 1 released). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `ui_power_factor(link: Transport)` | `int` | What switched the camera on (0x0C seen over USB; meaning of the values unknown). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `pwr_vbat(link: Transport)` | `BatteryAdc` | The battery voltage as raw 16-bit and 8-bit ADC readings (not volts). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `pwr(link: Transport, name: PwrWord)` | `int` | A power word: `vac` and `tmp` raw ADC, `get_src` the source (0x200 battery), `level` percent. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `pwr_pbhtmp(link: Transport)` | `int \| None` | The battery holder temperature; None on this body, which has no such sensor. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_pwd(link: Transport)` | `str` | The shell's working folder, for example `sd:`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_cd_root(link: Transport)` | `str` | Change the shell's folder to the card's root; return the new folder (`sd: /`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_ls(link: Transport)` | `tuple[FileEntry, ...]` | The entries of the shell's folder. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_rawread(link: Transport, lba: int)` | `Sector` | One 512-byte card sector. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_rawread_cluster(link: Transport, cluster: int, sector: int)` | `Sector` | Sector `sector` (0 to 7) of cluster `cluster`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_memdump(link: Transport, address: Address, length: int)` | `int` | Write `length` bytes of block 0's RAM from `address` to EPM2MEM.BIN in the shell's folder; the status. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `file_memdump_grab(link: Transport, grab: int, part: GrabPart)` | `int` | Write part `part` of screen grab `grab` (1 to 9) to the card; the status. Card scripts only: over the USB cable the guard refuses it. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `damage_get(link: Transport)` | `int` | The count of damage records the firmware keeps. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `res(link: Transport)` | `dict[str, int]` | Each resource mode and its number. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `shell_help(link: Transport)` | `tuple[str, ...]` | The command families of the shell. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `echo(link: Transport, word: str)` | `str` | Print `word` (1 to 32 letters, digits, `_`, `.` or `-`); return the answer. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `mcon_get_camera_info(link: Transport, info: InfoId)` | `int` | A setting's value read through the mode controller. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `mcon_camera_get(link: Transport, which: Literal['camera_get', 'camera_get2'])` | `int` | The mode controller's camera state (`camera_get`) or its number of the shooting mode (`camera_get2`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `sdk_api(link: Transport, query: SdkQuery, arguments: str = '')` | `SdkReply` | Call one SDK test wrapper (`query` from `sdk_queries`, `arguments` from `sdk_query_args`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `counters(reply: SdkReply)` | `dict[str, int]` | The maintenance counters of `sdk api l06` by name (RELEASE is the shutter count). | nothing |
| `peek(link: Transport, address: Address, length: int)` | `bytes` | `length` bytes of camera RAM from `address` (uncached view, even address, at most 2 MiB). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `live(link: Transport, mode: LiveMode)` | `int` | Send 0x9487 live with `mode`; return the camera's answer code. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `word(link: Transport, address: Address)` | `int` | The 32-bit word at `address`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `mov_task_state(link: Transport)` | `int` | MOV_TASK's state number. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `mov_task_function(link: Transport)` | `int` | MOV_TASK's state function. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `movrec_stop_words(link: Transport)` | `dict[str, int]` | The words of `STOP_WORDS`, by name. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `gui_state(link: Transport)` | `int` | The camera's GUI state. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `media_writing(link: Transport)` | `bool` | True while the camera writes a photo to the card (`MEDIA_WRITING`). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `media_state(link: Transport)` | `int` | The media state the movie start check reads: the override when it is set, else the card's (0xF000 ready). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `recorder_limit(link: Transport)` | `int` | The recorder's frame limit (frames; 47850 on the camera, 2026-12-11). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `card_write_switch(link: Transport)` | `int` | The card-write switch word: 0 off, else 1 + the movie writes skipped. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `stream_address(link: Transport)` | `int` | The pool table's word that holds the H.264 stream's start (0 until a recording made it). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `shown_page(link: Transport)` | `int` | The address of the video page the display shows. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `find_samples(peek: Callable[[int, int], bytes])` | `int` | Return the address of the video encoder's first sample object, found in the framework heap. | `UnavailableError`: when the heap holds no row of 60 video samples (the camera does not record).<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent. |
| `sample_row(peek: Callable[[int, int], bytes], first: int)` | `bool` | True when `first` still starts `VIDEO_SAMPLES` video sample objects (their class words), in one peek. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `video_samples(peek: Callable[[int, int], bytes], first: int)` | `dict[int, VideoSample]` | Frame number -&gt; its sample, from one `peek` (`link.peek`) of the 60 samples from `first`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |

### Layer 2, `camrecipes`

| Function | Returns | What it does | Raises |
|---|---|---|---|
| `movie_ready(cam: Cam, wait_for: float = 10.0)` | `bool` | True once MOV_TASK is in state 2 with the ready function, looked at every `POLL` for `wait_for`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `past_start(cam: Cam, wait_for: float = 10.0)` | `int` | MOV_TASK's state once it is not 5 (starting), or 5 after `wait_for`. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `send_start(cam: Cam)` | `MovReply \| None` | Send the movie task's start once it is ready (`movie_ready`); None when the allow-list refused it. | `NotInLiveView`: the camera is not in live view.<br>`RecordingNotReady`: MOV_TASK was not ready (state 2 with `MOV_FN_READY`) within `MOV_READY_WAIT` s.<br>`UnavailableError`: as the link, or when the line gets no answer in `camprim.LINE_WAIT` s.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.<br>`PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent. |
| `start_recording(cam: Cam)` | `bool` | Start a movie recording with the movie task's own command; True when the movie task took it. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.<br>`PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.<br>`NotInLiveView`: the camera is not in live view; nothing was sent.<br>`RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent. |
| `second_end(cam: Cam)` | `bool` | The stock stop's second end: sent once MOV_TASK waits for it in state 10 with `MOV_ENDED`; True once MOV_TASK is ready again. | `RecordingNotReady`: MOV_TASK did not wait for the second end within `MOV_READY_WAIT` s.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s.<br>`UnavailableError`: the link failed or the camera did not answer.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent. |
| `stop_recording(cam: Cam)` | `bool` | End a recording as the stock stop does: the first end in state 6 with the recording function (after waiting out state 5), then `second_end`. True when both ends were taken and MOV_TASK is ready again. | `RecordingNotReady`: MOV_TASK is not recording (state 6 with `MOV_FN_RECORDING`), or it did not wait for the second end.<br>`UnavailableError`: the link failed or the camera did not answer.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent. |
| `finish_end(cam: Cam)` | `None` | Before a start after the encoder stopped by itself: run what is left of the stock end, so that MOV_TASK is in state 2. | `UnavailableError`: the link failed or the camera did not answer.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.<br>`RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent. |
| `start_after_stop(cam: Cam)` | `bool` | Start a recording after one ended (by itself or by a stop): finish its end, start, and when MOVREC still ran the old recording (after a photo), end it as the stock stop does and start again. True when started. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.<br>`PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.<br>`NotInLiveView`: the camera is not in live view; nothing was sent.<br>`RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent. |
| `restart_segment(cam: Cam)` | `None` | End the recording and start a new one (a new movie file): `stop_recording`, then `start_after_stop` at once. After both ends MOV_TASK is in state 2 and the encoder has stopped, so there is nothing to wait out. After a failed end nothing more is sent. | `StartError`: the end or the start was not taken.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer.<br>`CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.<br>`PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.<br>`NotInLiveView`: the camera is not in live view; nothing was sent.<br>`RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent. |
| `stop_words(cam: Cam)` | `dict[str, int]` | MOVREC's stop words and MOV_TASK's function and state, said in one line (when a recording stopped by itself). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `key_line(press: KeyPress)` | `str` | The shell line of a key level (`camprim.ui_key`). | nothing |
| `press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25)` | `list[str]` | Send key levels `gap` s apart, never cut in half by Ctrl-C; return the answers. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `focus(cam: Cam)` | `list[str]` | A half press of the shutter button: the camera focuses. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `take_photo(cam: Cam)` | `list[str]` | A full press of the shutter button: the camera takes a photo, written to the card as usual. | `NotInLiveView`: the camera is not in live view.<br>`DirectRecordingActive`: a recording that this `Cam` started with `mov exec` still runs (MOV_TASK state 6 or 10): end it first (`camh264.Recorder.photo` does).<br>`UnavailableError`: the link failed or the camera did not answer.<br>`PermissionError`: the allow-list refused the line, the address or the value; nothing was sent. |
| `press_movie_button(cam: Cam, why: str)` | `None` | Press and release the movie button as a hand does (0.5 s held); say each line and its answer. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `return_to_live_view(cam: Cam, wait_for: float)` | `int` | Bring the camera to plain live view (a GUI state of `LIVE_VIEWS`) within `wait_for` s; return the state. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `read_setting(cam: Cam, info: camprim.InfoId, stored: bool = False)` | `int` | A setting's current value, or its stored value. Proof: camera-1, 2026-12-07. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `set_setting(cam: Cam, info: camprim.InfoId, value: int)` | `int` | Write a setting as a menu change does (stored, then current) and read the stored value back. | `PermissionError`: a value that the allow-list does not list for `info` and that was not read in this run.<br>`ReplyError`: the value read back differs.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `set_usb_mode(cam: Cam, mode: UsbMode)` | `int` | Set USB Mode. Storage: the camera connects as a disk without its USB screen. Proof: camera 2026-12-11. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `enable_debug_log(cam: Cam)` | `int` | Switch the Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `snapshot_settings(cam: Cam)` | `dict[camprim.InfoId, tuple[int, ...]]` | The settings table: id -&gt; (current, stored, bank 0, bank 1, unknown). Proof: camera 2026-12-07. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `restore_settings(cam: Cam, saved: Mapping[camprim.InfoId, Sequence[int]], ids: Iterable[camprim.InfoId], guard: Guard)` | `None` | Write back the stored and current values (columns 2 and 1 of `saved`, a `snapshot_settings` table) of `ids`; each stored value is read back. | `PermissionError`: a value that the allow-list does not list for its id and that was not read in this run.<br>`ReplyError`: the value read back differs.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `read_battery(cam: Cam)` | `Battery` | The battery level and voltage. Proof: camera 2026-12-07 (snapshot). | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `read_shutter_count(cam: Cam)` | `int` | The number of pictures the camera has taken (RELEASE of `sdk api l06`). Proof: every release run. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `read_lens(cam: Cam)` | `LensInfo` | The mounted lens's identity. Proof: camera-3, 2026-12-07. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `dump_memory(cam: Cam, address: camprim.Address, length: int)` | `bytes` | Read `length` bytes of block 0's RAM from `address` through a card file: `file cd /`, `file memdump`, the file's cluster from `file ls -l`, then `file rawread -c` for each sector. Once per connection (the guard allows one memdump per run). | `PermissionError`: a range or a length that the allow-list does not allow, or a second dump.<br>`ReplyError`: a status other than 0 or no file of that size.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `read_build_label(cam: Cam)` | `str` | The firmware's build label (`EPM2Mod ...`), to check that a flash took. Proof: camera 2026-12-07. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`ReplyError`: the answer did not parse.<br>`UnavailableError`: the link failed or the camera did not answer. |
| `power_off(cam: Cam)` | `None` | Refuse: there is no clean power-off over USB (`CONNECTED_OFF`). Kept so callers get the reason. | `StartError`: always. |
| `wait_card_idle(cam: Cam, timeout: float = 15.0)` | `bool` | True once the camera does not write a photo to the card (`camprim.media_writing`), looked at with peek every `POLL` for at most `timeout` s; after a 1 it takes `CLEAR_READS` reads of 0 in a row. Nothing is sent to the shell meanwhile. False after `timeout` (said): the caller then sends nothing. The GUI state is not a condition yet: a `mov exec` start in GUI state 0x5302 worked (camera movx4), and whether the flag covers the whole save is still to be measured with a peek-only camera probe. | `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.<br>`UnavailableError`: the link failed or the camera did not answer. |

### The recipes' state errors

Each is a `camrecipes.CameraStateError` (a `camlink.StartError`). Its `read` holds the words that the recipe read by peek, and its `todo` says what to do.

| Error | When |
|---|---|
| `CameraStateError` | A recipe refused to send: the camera's state, read by peek, does not allow the command now. Nothing was sent. |
| `CardBusy` | The camera writes to the card (the media-writing flag read 1): only peeks may go now. |
| `PhotoPending` | A photo's full press was sent and its save has not been seen yet: no movie start. |
| `DirectRecordingActive` | A recording started with `mov exec` runs: no photo into it (every one hung the camera, 2026-12-12). |
| `NotInLiveView` | The GUI state is not a shooting screen (`LIVE_VIEW_STATES`): no movie start and no photo. |
| `RecordingNotReady` | MOV_TASK is not in the state a movie line needs: a start needs state 2 with `MOV_FN_READY`, a first end state 6 with `MOV_FN_RECORDING`, a second end state 10 with `MOV_ENDED`. |
<!-- END GENERATED: cam-layers -->

## Review log

Each round sent blind reviewers the goal and the code or the note, not the author's reasoning.

| Round | Found | Change |
|---|---|---|
| Design | No error model for timeouts, the guard's rules and run state not stated, `end_session` not placed | Error model, guard and lock sections; `LiveMode.END_SESSION` |
| 1 | Dead recorder methods, a parser copied from `camshell`, loose hex parsing, no length check in `dump_memory`, no way to open a link in this note | Removed or reused; stricter parsing; the length check; [Use it](#use-it) |
| 2 | Page reads not through `shown_page`, false sentences in this note, no command to rewrite the golden file | Fixed |
| 3 | No behaviour difference from the camera-tested code. Four false sentences in the documents, two unused imports | Fixed |
