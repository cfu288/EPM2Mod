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

#### `command`

```python
camprim.command(*lines: str) -> Callable[[F], F]
```

Register the decorated function as the sender for the allow-list entries `lines`.

Internal to this module: every shell primitive uses this decorator, and the tests verify that each allow-list line has exactly one function. Do not call it from feature code.

Arguments:

- `lines`: The allow-list lines (including their `<placeholders>`) sent by the decorated function.

Returns: The decorator, which registers the function in `COMMANDS` and returns it unchanged.

Errors:

- `ValueError`: An allow-list line already has a registered function.

Example:

```python
>>> @command("pwr level")
... def level(link): ...
```

Camera: None: a Python registry; sends nothing.

#### `app_evstat`

```python
camprim.app_evstat(link: Transport, word: int) -> None
```

Post an event word to the application (0x0200xxxx to press or 0x0201xxxx to release a key in `Key`).

Press or release a single key by its event word when `app key` has no letter for it (the movie key, the shutter halves). Prefer `camrecipes.press_keys` for keys, and never post the ON/OFF words (use `camrecipes.power_off` instead).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `word`: 0x0200xxxx (press) or 0x0201xxxx (release) for a key in `keys`.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> app_evstat(link, 0x2001205)
```

Camera: `app evstat <keyword>`: Posts any event word through 0x7E880EFF(d1=0) to the app event entry 0x7E880F0C, just as `app key` does; key words use 0x0200xxxx for press and 0x0201xxxx for release. Evidence: verified in the firmware code; verified in the emulator lab on 2026-12-07, where the press and release words for every key in `keys` reached 0x7E880F0C and returned the prompt.

#### `app_show_dbglvl`

```python
camprim.app_show_dbglvl(link: Transport) -> int
```

Return the application's serial debug level.

Check the debug level before reading a trace.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `debuglevel=`: The application's serial debug level (0 on the camera and in the lab).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> app_show_dbglvl(link)
0
```

Camera: `app show dbglvl`: Prints app state. Evidence: verified in the emulator lab.

#### `app_show`

```python
camprim.app_show(link: Transport, what: Literal['exec', 'imdfunc', 'hist', 'evque']) -> Dump
```

Return the application's execution slots, immediate requests, debug history, or event queue.

Use this to check whether the application is busy with a request after an action.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `what`: Which command to send: 'exec' sends `app show exec` (prints app state); 'imdfunc' sends `app show imdfunc` (prints app state); 'hist' sends `app show hist` (prints app state); 'evque' sends `app show evque` (prints app state).

Returns: For 'exec': `[n]`: the slot number. `flag`: 1 while the slot is running a request (inferred). `funcno`: the function number of the slot's last request (meaning of each number unknown). `packet_addr`: RAM address of the request's packet, or 00000000 when none. `semaphore lines`: the state of each semaphore (meaning unknown). For 'imdfunc': `imdfunc last point->`: index of the last request (inferred). `[n]`: the slot number. `flag`: 1 while the slot is busy (inferred). `req_qname`: the request queue's name (meaning unknown). `com`: command code (meaning unknown). `packet_addr`: RAM address of the request's packet. For 'hist': `-- app debug history --`: header; no entries were seen on the camera or in the lab. For 'evque': `state event list`: address of the queue. `start, end`: the read and write positions. `data`: the slot array. `max`: slot count (0x12c = 300). `count`: number of waiting events. `n 0x...`: one entry per slot, showing an event word received by the application (0x0200xxxx for key press, 0x0201xxxx for key release).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> app_show(link, 'exec')
Dump(lines=('[0]flag=0, funcno=25[0x00000071], packet_addr=00000000', '[1]flag=0, funcno=35[0x00 ...
```

Camera: `app show exec`: Prints app state. Evidence: verified in the emulator lab. `app show imdfunc`: Prints app state. Evidence: verified in the emulator lab. `app show hist`: Prints app state. Evidence: verified in the emulator lab. `app show evque`: Prints app state. Evidence: verified in the emulator lab; verified in the emulator lab on 2026-12-07 s10 (fresh boot): 5,276 B of console text, 0 card writes.

#### `get_camera_info`

```python
camprim.get_camera_info(link: Transport, info: InfoId) -> int
```

Return a setting's current value (column 1 of the settings table).

Read a single setting by its info id before and after an action. Prefer `camrecipes.read_setting`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 ids from 0 to 1034 listed by `app tool getmodeinfo`.

Returns: `value:`: The setting's value; see the Settings table in the camera API reference for its meaning.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> get_camera_info(link, 6)
0
```

Camera: `app Get_CameraInfo <info>`: Reads a setting by its project info id (0x7E67F822). Evidence: verified in the emulator lab; verified on the camera on 2026-12-07 (camera-1: info 6).

#### `get_camera_user_info`

```python
camprim.get_camera_user_info(link: Transport, info: InfoId) -> int
```

Return a setting's stored value (column 2), which is restored after a mode change.

Use this to check that a setting will survive a mode change. Prefer `camrecipes.read_setting` with `stored=True`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 ids from 0 to 1034 listed by `app tool getmodeinfo`.

Returns: `value:`: The stored value (column 2 of `app tool getmodeinfo`).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> get_camera_user_info(link, 6)
0
```

Camera: `app Get_CameraUserInfo <info>`: Reads the user-bank value of an info id. Evidence: verified in the emulator lab.

#### `set_camera_info`

```python
camprim.set_camera_info(link: Transport, info: InfoId, value: int) -> int
```

Write a setting's current value and return the value the camera replied with.

Use this to set ISO or Debug Log for a test and then restore it. Used alone, the value is lost on the next mode change. Prefer `camrecipes.set_setting`, which writes both values and verifies them.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: An id from `settings` that defines `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode).
- `value`: A value from `settings` for that id, or a value this camera returned from a Get earlier in the run (signed: the camera returned -85 for setting 2), with no leading zeros.

Returns: `value:`: The written value, read back from the current value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> set_camera_info(link, 6, 1536)
1536
```

Camera: `app Set_CameraInfo <setting>`: Writes a setting's current value by info id through 0x7E67F882 with no range check (verified in the firmware code). In the lab, 6 (ISO) and 447 (Debug Log) read back immediately; the GUI shows the value the next time it draws the item; 447=1 followed by MENU wrote EPM2LOG.BIN on iso-low-3. Used alone, the value is lost on the next mode change (in the lab, P→A→P restored the old ISO). Evidence: verified in the emulator lab on 2026-12-07 (every value in `settings` for 6 and 447 was set and read back in both stores); verified on the camera on 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); verified in the emulator lab on 2026-12-08 (iso-low-4, in the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448, and 449 (0, 1) were each set and read back in both stores, and a menu diff of the 701 user values showed the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On), and 414 0 (ART BKT, Pop Art Off); verified in the emulator lab on 2026-12-08 (runner-2, via the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1), and 111 (101) were each set in both stores and read back, kept by a Myset, and still stored after a restart, with 2 170, 85 31, 384 2, and 385 1 being values the GUI wrote via keys; verified in the emulator lab on 2026-12-08 (armed-1, Disable IBIS, typed on the lab console in the PC sub-app after plugging in): 448 2 was set and read back in both stores, survived the power-off from unplugging, remained stored on restart, ran once on the first live view, and read back as 1 in both stores afterward; with 448 = 2, the row shows no value and its picker opens on Off; 82 0 and 82 255 were set and read back in both stores, the camera restarted with 82 = 0 stored, and plugging in then went straight to Storage with no selection screen. On a camera: not run.

#### `set_camera_user_info`

```python
camprim.set_camera_user_info(link: Transport, info: InfoId, value: int) -> int
```

Write a setting's stored value and return the value the camera replied with.

Use together with `app Set_CameraInfo` to make a change behave like a menu change. Prefer `camrecipes.set_setting`, which writes both values and verifies them.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: An id from `settings` that defines `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode).
- `value`: A value from `settings` for that id, or a value this camera returned from a Get earlier in the run (signed: the camera returned -85 for setting 2), with no leading zeros.

Returns: `value:`: The written value, read back from the stored value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> set_camera_user_info(link, 447, 1)
1
```

Camera: `app Set_CameraUserInfo <setting>`: Writes the stored (user) value of the setting; the GUI writes both values (observed in a lab diff of a live control ISO change), and with both set, the ISO survived a mode change. Evidence: verified in the emulator lab on 2026-12-07 (every value in `settings` for 6 and 447 was set and read back); verified in the emulator lab on 2026-12-08 (iso-low-4, in the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448, and 449 (0, 1) were each set and read back in both stores, and a menu diff of the 701 user values showed the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On), and 414 0 (ART BKT, Pop Art Off); verified in the emulator lab on 2026-12-08 (runner-2, via the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1), and 111 (101) were each set in both stores and read back, kept by a Myset, and still stored after a restart, with 2 170, 85 31, 384 2, and 385 1 being values the GUI wrote via keys; verified in the emulator lab on 2026-12-08 (armed-1, Disable IBIS, typed on the lab console in the PC sub-app after plugging in): 448 2 was set and read back in both stores, survived the power-off from unplugging, remained stored on restart, ran once on the first live view, and read back as 1 in both stores afterward; with 448 = 2, the row shows no value and its picker opens on Off; 82 0 and 82 255 were set and read back in both stores, the camera restarted with 82 = 0 stored, and plugging in then went straight to Storage with no selection screen. On a camera: not run.

#### `app_key`

```python
camprim.app_key(link: Transport, letter: AppKey) -> None
```

Send one of the application's factory key letters.

Use this in a lab script to navigate a menu path. Over USB Storage, the camera ignored the command (camera-1, 2026-12-07: sent MENU twice with no change on the monitor).

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `letter`: The key letter to send: 'o' sends `app key o` (posts an OK key press and release, key 0x04, through 0x7E880EFF); 'u' sends `app key u` (posts an up key press and release, key 0x05, through 0x7E880EFF); 'd' sends `app key d` (posts a down key press and release, key 0x06, through 0x7E880EFF); 'l' sends `app key l` (posts a left key press and release, key 0x07, through 0x7E880EFF); 'r' sends `app key r` (posts a right key press and release, key 0x08, through 0x7E880EFF); 'm' sends `app key m` (posts a MENU key press and release, key 0x89, through 0x7E880EFF); 'i' sends `app key i` (posts an INFO key press and release, key 0x1205, through 0x7E880EFF); 'zd' sends `app key zd` (posts an Fn key press and release, key 0x0B, through 0x7E880EFF; help lists ZOOMDOWN, and the SDK table names key 0x0B CUSTOM_KEY).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> app_key(link, 'o')
```

Camera: `app key o`: Posts an OK key press and release (key 0x04) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key and produces the same screen. `app key u`: Posts an up key press and release (key 0x05) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key. `app key d`: Posts a down key press and release (key 0x06) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key. `app key l`: Posts a left key press and release (key 0x07) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key. `app key r`: Posts a right key press and release (key 0x08) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key. `app key m`: Posts a MENU key press and release (key 0x89) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key and produces the same screen. `app key i`: Posts an INFO key press and release (key 0x1205) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key and produces the same screen. `app key zd`: Posts an Fn key press and release (key 0x0B; help lists ZOOMDOWN, and the SDK table names key 0x0B CUSTOM_KEY) through 0x7E880EFF. Evidence: verified in the emulator lab; makes the same call at 0x7E880F0C as the physical key.

#### `getmodeinfo`

```python
camprim.getmodeinfo(link: Transport) -> dict[InfoId, tuple[int, ...]]
```

Return the settings table mapping each info id to (current, stored, bank 0, bank 1, unknown).

This captures a settings snapshot and is the command sent by `epm2mod camera snapshot`. Diffing two dumps identifies which id a menu action changed. Prefer `camrecipes.snapshot_settings`.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `@S`: Start of the table. `@D<id>`: Info id, from 0 to 1034 (736 rows). `column 1`: Current value currently in use by the camera; written by `app Set_CameraInfo` and the menus. `column 2`: Stored value restored on a mode change; written by `app Set_CameraUserInfo` and the menus. `column 3`: Bank 0 copy in flash; a bank save (mode change, power-off, or Myset save) copies the stored value here for ids that the current mode's bank list assigns to bank 0. `column 4`: Bank 1 copy in flash; works the same way for ids in bank 1 (scene, ART, and some P/A/S/M groups). `column 5`: Always 0 so far; meaning unknown. `@E`: End of the table; a snapshot missing this marker is truncated.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> getmodeinfo(link)
```

Camera: `app tool getmodeinfo`: Prints @D<id>,<cur>,... for all 736 info ids (about 12 KiB) as a settings snapshot. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, 0 card writes.

#### `getmodeconf`

```python
camprim.getmodeconf(link: Transport) -> dict[InfoId, tuple[int, ...]]
```

Return the mode configuration mapping each info id to two numbers of unknown meaning.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `@S, @E`: Start and end markers. `@D<id>,<a>,<b>`: An info id and two numbers of unknown meaning (camera: 40,0,2 and 692,25,4).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> getmodeconf(link)
{40: (0, 2), 692: (25, 4)}
```

Camera: `app tool getmodeconf`: Prints the mode configuration. Evidence: verified in the emulator lab.

#### `prm_getval`

```python
camprim.prm_getval(link: Transport, tag: PrmTag) -> PrmValue
```

Read a prm tag (the firmware's store of parameters).

Read a parameter the project knows by tag, for example 0x0db1 (the ship flag).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `tag`: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

Returns: `Cnt:`: number of elements of the tag. `Addr:`: RAM address of the tag's value. `-- [n] =`: element n of the value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> prm_getval(link, '0x0db1')
PrmValue(count=1, address=1614497600, elements=(0,))
```

Camera: `prm getval <num>`: Reads a prm tag value. Evidence: verified in the emulator lab.

#### `prm_getstr`

```python
camprim.prm_getstr(link: Transport, tag: PrmTag) -> str
```

Read a prm tag as a string.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `tag`: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

Returns: `str = [...]`: the tag read as a string; empty for the tags that ran.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> prm_getstr(link, '3505')
''
```

Camera: `prm getstr <num>`: Reads a prm string. Evidence: verified in the emulator lab.

#### `prm_getval_def`

```python
camprim.prm_getval_def(link: Transport, tag: PrmTag) -> int
```

A prm tag's default value.

Compare a tag with its default.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `tag`: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

Returns: `DV =`: the tag's default value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> prm_getval_def(link, '3505')
0
```

Camera: `prm getval_def <num>`: Reads a tag default. Evidence: verified in the emulator lab.

#### `prm_getstr_def`

```python
camprim.prm_getstr_def(link: Transport, tag: PrmTag) -> str
```

A prm tag's default string.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `tag`: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

Returns: `DS = [...]`: the tag's default as a string.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> prm_getstr_def(link, '3505')
''
```

Camera: `prm getstr_def <num>`: Reads a string default. Evidence: verified in the emulator lab.

#### `prm_getdevice`

```python
camprim.prm_getdevice(link: Transport, tag: PrmTag) -> int
```

The number of the store that holds a prm tag.

Find out whether a tag is kept over power-off before relying on it.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `tag`: One of '3505', '0x0db1': 3505 or 0x0db1, the two tags that ran in the lab.

Returns: `device =`: the store that holds the tag (ROM, CPRAM, BKRAM, FLASH, EEROM, MODE; which number is which is unknown).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> prm_getdevice(link, '3505')
5
```

Camera: `prm getdevice <num>`: Reads the storage class of a tag. Evidence: verified in the emulator lab.

#### `prm_chkload`

```python
camprim.prm_chkload(link: Transport) -> tuple[str, ...]
```

Return the load code for each prm store (meaning unknown).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `one line per store`: One code per store (FlD, ElR, BlD, MlR on the camera); the meanings are unknown.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> prm_chkload(link)
('FlD', 'ElR', 'BlD', 'MlR')
```

Camera: `prm chkload`: Prints the load state of each store. Evidence: verified in the emulator lab.

#### `debug_dump`

```python
camprim.debug_dump(link: Transport, what: DumpCommand) -> Dump
```

Return a factory debug dump of a task's state (`take dbginfo`, `cam mem` ...).

Use this to inspect the capture sequence's state and history after an action.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `what`: Which command to send: 'take dbginfo' sends `take dbginfo` (prints the take sequence state: state, history, takerdy, takepic, recview, and live bulb); 'cam dbginfo' sends `cam dbginfo` (prints the cam module state: status, power count, still phases, and frame sync); 'cam mem' sends `cam mem` (prints the camera task memory pools for small and large block use); 'rec dbginfo' sends `rec dbginfo` (prints the record threads with id, address, and state, along with the main, prepro, image, view, ext, file, and sound states); 'play info' sends `play info` (prints the play frame table: id, picture number, and names); 'lens data lens' sends `lens data lens` (with no value, prints the list of values; a value of 0-255 prints that block of lens or adapter data from the driver's RAM copy, with 255 printing all blocks); 'exp info' sends `exp info` (prints the take_expose state: state, live view, mode, clip, and multi); 'ui key okey' sends `ui key okey` (prints the key matrix state); 'file dbginfo' sends `file dbginfo` (prints the file system queues, including fileclbk jobs showing whether card writes are busy, memory blocks, and the SD controller); 'mec info' sends `mec info` (prints the shutter client, counters, and event semaphores).

Returns: For 'take dbginfo': `--takeseq--, --takerdy--, --takepic--, record view, live bulb`: The capture sequence's internal state; most field meanings are unknown. For 'cam dbginfo': `-[file.c]- blocks`: The camera module's internal state per source file, such as `Status [00](IDLE)`; most field meanings are unknown. For 'cam mem': `Used Block, Used Block Max Num`: Current and peak blocks in use per pool (Small, Large). `Used Block Size, Used Block Max Size`: Current and peak block size in use. `Area Size / Used Size`: Pool size (Small) or bytes in use (Large). For 'rec dbginfo': `TH rows`: The record module's 30 threads; field meanings are unknown. `state blocks`: Main, prepro, image, view, ext, file, and sound states; meanings are unknown. For 'play info': `id, x, y, rx, ry, px, py`: A playback frame's id and positions. `flag`: Frame flags (meaning unknown). `picno`: Picture number. `pname, oname`: Names (meaning unknown). For 'lens data lens': `usage text`: Block numbers 0 to 33 and their names (LENS_INFO_STATE ...); the command is never sent with a block number. For 'exp info': `--take_expose--, --g_take_expose--`: Capture exposure state (state, live_view, timer_flag ...); most field meanings are unknown. For 'ui key okey': `ui_key NAME event`: The state of a switch (LpSw, Powr, MdDi, MdaC ...). `key_matrix_*`: Raw key matrix registers. For 'file dbginfo': `==== name ==== blocks`: The file system's callback job, memory pools, sector semaphore, and SD interface state; most field meanings are unknown. For 'mec info': `--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--`: The mechanical shutter driver's state; most field meanings are unknown.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> debug_dump(link, 'take dbginfo')
Dump(lines=('--takeseq--', 'state\t\t 00000000', 'ev_mask\t\t 00000007', 'history\t\t<14 >14 <19 ...
```

Camera: `take dbginfo`: Prints the take sequence state: state, history, takerdy, takepic, recview, and live bulb. Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 1,066 B of console text, 0 card writes. `cam dbginfo`: Prints the cam module state: status, power count, still phases, and frame sync. Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 7,161 B of console text, 0 card writes. `cam mem`: Prints the camera task memory pools (small and large block use). Evidence: verified in the emulator lab 2026-12-07 s10: 361 B, 0 card writes. `rec dbginfo`: Prints the record threads (id, address, state) and the main, prepro, image, view, ext, file, and sound states. Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 1,937 B of console text, 0 card writes. `play info`: Prints the play frame table (id, picture number, names). Evidence: verified in the emulator lab. `lens data lens`: With no value, prints the list of values; a value of 0-255 prints that block of lens or adapter data from the driver's RAM copy (255 prints all blocks). Evidence: verified in the emulator lab 2026-12-07 s10: with no value it prints the usage text and the block list, 0 card writes. `exp info`: Prints the take_expose state (state, live view, mode, clip, multi). Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 359 B of console text, 0 card writes. `ui key okey`: Prints the key matrix state. Evidence: verified in the emulator lab. `file dbginfo`: Prints the file system queues (fileclbk jobs: card write busy), memory blocks, and the SD controller. Evidence: verified in the emulator lab, including 2026-12-07 s10 (fresh boot): 1,773 B of console text, 0 card writes. `mec info`: Prints the shutter client, counters, and event semaphores. Evidence: verified in the emulator lab.

#### `play_dbglv`

```python
camprim.play_dbglv(link: Transport) -> DebugLevels
```

Return the playback debug level and dump level.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `DbgLv:`: Playback debug level. `DumpLv:`: Playback dump level.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> play_dbglv(link)
DebugLevels(debug=0, dump=0)
```

Camera: `play dbglv`: Prints the levels when called without arguments; sets them when arguments are given. Evidence: verified in the emulator lab.

#### `timed_shell`

```python
camprim.timed_shell(link: Transport, line: str, timeout: float) -> str
```

Run `link.shell(line)` in a thread, waiting at most `timeout` s.

Use this for commands that can hang the camera's USB handler, such as `mov exec`: the call returns or raises after `timeout` s instead of blocking forever. For any other command, call its primitive directly.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `line`: A single allow-listed line, sent as is.
- `timeout`: Maximum time to wait for a response, in seconds.

Returns: The camera's response text.

Errors:

- `UnavailableError`: No response arrived in time (the camera will stop responding to all USB operations until it is powered off), or the link raised an error.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.

Example:

```python
>>> timed_shell(link, "mov exec 1", LINE_WAIT)
'mov_dbg_exec \n 00000001\n...'
```

Camera: ADJ op 0x902B sub-op 15 (the shell line), run from a helper thread. Example of a line that never responded: camera 2026-12-12, movx2 (`mov exec 1` sent 0.3 s after an end).

#### `mov_exec`

```python
camprim.mov_exec(link: Transport, n: Literal[1, 2], timeout: float | None = None) -> MovReply
```

Post MOV_CMD_RECORD_START (1) or MOV_CMD_RECORD_END (2) to the movie task, waiting at most `timeout` s (default `LINE_WAIT`).

This function does not check the movie task's state: a command sent in a state that does not accept it never responds. Use `camrecipes.start_recording` and `camrecipes.stop_recording` instead.

This invokes the movie task's own start and end below the GUI. Use the recipes: sending a start outside state 2, or an end outside state 6 or 10, never responds, and the camera will then stop responding to all other USB operations.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `n`: 1 sends `mov exec 1` (MOV_CMD_RECORD_START); 2 sends `mov exec 2` (MOV_CMD_RECORD_END).
- `timeout`: Maximum time to wait for a response, in seconds; None uses `LINE_WAIT` (15 s).

Returns: `MovReply`: The command the movie task accepted (MOV_CMD_RECORD_START or MOV_CMD_RECORD_END, or None if the response names neither) and the raw response text.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> mov_exec(link, 1).command
'MOV_CMD_RECORD_START'
```

Camera: `mov exec` at 0x7E6D1A9B posts the command to MOV_TASK (0x7E6DDA43 at 0x7E6D1B2E) and waits indefinitely for its reply (0x7E506A9A). Verified on the camera 2026-12-12: movx1 (start), movx3 (the two ends), and movx2 (a start sent 0.3 s after an end never responded).

#### `mov_through`

```python
camprim.mov_through(link: Transport) -> ThroughFlags
```

Return the movie live view's start flag and running flag.

Read these before and during a recording to see which movie task state a recording requires.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `ucStateThroughStart`: The movie live-view start flag; 0 in the lab (no live view). `ucStateThroughNormal`: The movie live-view running flag; 0 in the lab.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> mov_through(link)
ThroughFlags(start=0, running=0)
```

Camera: `mov through`: Prints MOV_TASK's movie live-view flags ucStateThroughStart and ucStateThroughNormal (`mov` table 0x7E732784, handler 0x7E6CA89B). Evidence: verified in the emulator lab 2026-12-12 on usb-tools-5: responded twice, `app show hist` responded afterward, 0 card writes.

#### `lens_confdata`

```python
camprim.lens_confdata(link: Transport, part: Literal['lens', 'adapter']) -> LensInfo
```

Return the identity of the mounted lens or adapter.

Read which lens is mounted: its id, serial number, and firmware version. Prefer `camrecipes.read_lens` when reading the lens.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `part`: Which command to send: 'lens' sends `lens confdata lens` (prints lens configuration data); 'adapter' sends `lens confdata adapter` (prints adapter configuration data).

Returns: For 'lens': `id`: The lens identity; all 0 if no lens is mounted. `serial_number`: The lens serial number; empty if no lens is mounted. `firm_version`: The lens firmware version, where 1004 = 1.004 (inferred). For 'adapter': `id`: The adapter identity; all 0 if no adapter is mounted. `serial_number`: Empty if no adapter is mounted. `firm_version`: 0 if no adapter is mounted.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> lens_confdata(link, 'lens')
LensInfo(id=(0, 0, 14, 10, 0, 0), serial='ABJG27304', firmware=1004)
```

Camera: `lens confdata lens`: Prints configuration data. Evidence: verified in the emulator lab, including 2026-12-07 s10 (adapter tested too). `lens confdata adapter`: Prints the adapter configuration data. Evidence: verified in the emulator lab 2026-12-07 s10.

#### `lens_switch`

```python
camprim.lens_switch(link: Transport, name: LensSwitch) -> int
```

Return a lens driver status word: focus limit switch, LLPSW, lens power, or polling (1 while polling).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `name`: Which command to send: 'fcslimitsw' sends `lens fcslimitsw` (focus limit switch); 'llpsw' sends `lens llpsw` (LLPSW state); 'pow' sends `lens pow` (lens power state); 'polling' sends `lens polling` (polling state).

Returns: For 'fcslimitsw': `FOCUS LIMIT SW :`: The lens focus limit switch state; value meanings are unknown. For 'llpsw': `LLPSW :`: A lens switch state; meaning is unknown. For 'pow': `LENS POW :`: Lens power state; 0 was seen with power on (value meanings are unknown). For 'polling': `LENS POLLING :`: 1 while the camera is polling the lens (inferred).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> lens_switch(link, 'fcslimitsw')
0
```

Camera: `lens fcslimitsw`: Focus limit switch. Evidence: verified in the emulator lab. `lens llpsw`: LLPSW state. Evidence: verified in the emulator lab. `lens pow`: Lens power state. Evidence: verified in the emulator lab. `lens polling`: Polling state. Evidence: verified in the emulator lab.

#### `ui_key`

```python
camprim.ui_key(link: Transport, key: Key, bit: Literal[0, 1]) -> KeyEvent
```

Set a key's level in the key task, which posts the event as for a hand press (0 pressed, 1 released).

The camera's answer to a shutter key is empty; its event and state are then 0.

The most hand-like key route. Send 0 then 1 for a press and release. Over USB Storage keys did not reach the screen (camera-1). Prefer `camrecipes.press_keys`, `focus`, `take_photo` or `press_movie_button`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `key`: A key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135).
- `bit`: One of 0, 1: 0 pressed, 1 released.

Returns: `event =`: the key code posted (for example 00001205 INFO). `state =`: the level written: 0 pressed, 1 released.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> ui_key(link, Key.INFO, 0)
KeyEvent(event=4613, state=0, text='event = 00001205\nstate = 00000000')
```

Camera: `ui key skey <skey> <bit>`: Sets a key level in UI_IN (0 = pressed): UI_IN then posts the key event through its own emitter 0x7E50A7AC, as for a hand press (256 = shutter half, 257 = full, 11 = Fn, 137 = MENU, 12 = power). Evidence: verified in the emulator lab 2026-12-07: every key of `keys`, pressed (0) and released (1), reached 0x7E880F0C with its event word and gave the prompt back.

#### `ui_power_factor`

```python
camprim.ui_power_factor(link: Transport) -> int
```

Return the factor that powered the camera on (0x0C seen over USB; meaning of the values is unknown).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `key_poweron_factor =`: the factor that powered the camera on; value meanings are unknown (0x0C seen over USB).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> ui_power_factor(link)
12
```

Camera: `ui key pwr_fact`: Prints the power-on factor. Evidence: verified in the emulator lab.

#### `pwr_vbat`

```python
camprim.pwr_vbat(link: Transport) -> BatteryAdc
```

Read the battery voltage as raw 16-bit and 8-bit ADC values (not in volts).

Record the battery level before a long test. Prefer `camrecipes.read_battery`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `vbat16`: raw 16-bit ADC reading of the battery voltage (not in volts). `vbat8`: the same reading as an 8-bit value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> pwr_vbat(link)
BatteryAdc(adc16=820, adc8=205)
```

Camera: `pwr vbat`: Battery voltage (ADC). Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 55 B of console text, 0 card writes.

#### `pwr`

```python
camprim.pwr(link: Transport, name: PwrWord) -> int
```

Read a power value: raw ADC for `vac` and `tmp`, power source for `get_src` (0x200 for battery), or percentage for `level`.

Prefer `camrecipes.read_battery`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `name`: Command to send: 'vac' sends `pwr vac` (AC voltage); 'tmp' sends `pwr tmp` (temperature ADC); 'get_src' sends `pwr get_src` (power source); 'level' sends `pwr level` (battery level).

Returns: For 'vac': `vac :`: raw ADC reading of the supply (not in volts). For 'tmp': `tmp :`: raw temperature ADC reading (unit unknown). For 'get_src': `src :`: the power source (0x200 for battery on the camera, 0x100 in the lab). For 'level': `Level :`: battery level as a percentage (0x64 = 100).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> pwr(link, 'vac')
820
```

Camera: `pwr vac`: AC voltage. Evidence: verified in the emulator lab. `pwr tmp`: Temperature ADC. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 32 B of console text, 0 card writes. `pwr get_src`: Power source. Evidence: verified in the emulator lab. `pwr level`: Battery level. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 36 B of console text, 0 card writes.

#### `pwr_pbhtmp`

```python
camprim.pwr_pbhtmp(link: Transport) -> int | None
```

Read the battery holder temperature; returns None on this camera body because it has no such sensor.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `no tmp`: this camera body has no grip temperature sensor.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> pwr_pbhtmp(link)
None
```

Camera: `pwr pbhtmp`: Battery holder temperature. Evidence: verified in the emulator lab.

#### `file_pwd`

```python
camprim.file_pwd(link: Transport) -> str
```

Return the shell's current working folder, such as `sd:`.

Check the current folder before running `file memdump`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `device and folder`: for example, `sd:`.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_pwd(link)
'sd:'
```

Camera: `file pwd`: Prints the shell's working folder. Evidence: verified in the emulator lab.

#### `file_cd_root`

```python
camprim.file_cd_root(link: Transport) -> str
```

Change the shell's working folder to the card's root and return the new folder (`sd: /`).

Run this before `file memdump`, which writes into the current folder.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `device and folder`: the new folder, `sd: /`.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_cd_root(link)
'sd: /'
```

Camera: `file cd /`: Changes the shell's working folder to the card's root. Evidence: verified in the emulator lab; verified on the camera 2026-12-07 (camera-2); only `/` was tested, and memdump writes into this folder.

#### `file_ls`

```python
camprim.file_ls(link: Transport) -> tuple[FileEntry, ...]
```

List the entries in the shell's current folder.

Use this to inspect the card's files, find the newest file name, or locate EPM2MEM.BIN's cluster after a memdump.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `attr`: FAT attributes (0x10 for folder, 0x20 for file, 0x02 for hidden). `cluster`: first cluster (for `file rawread -c`). `size`: file size (folders report the cluster size). `YYYY/MM/DD HH:MM:SS`: modification time. `name`: entry name, with a trailing `/` for folders. `status =`: 0x0000 when the listing succeeded.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_ls(link)
(FileEntry(attr=16, cluster=9, size=262144, time='2026/11/12  5:59:48', name='DCIM/'), FileEntry ...
```

Camera: `file ls -l`: Lists the folder contents (name, cluster, size, date), giving the card file count and the last file name. Evidence: verified in the emulator lab.

#### `file_rawread`

```python
camprim.file_rawread(link: Transport, lba: int) -> Sector
```

Read one 512-byte card sector.

Use this to read a card sector without a computer, such as sector 0.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `lba`: A card sector number of up to 10 digits. Past the end of the card, the lab returned a status code and wrote nothing.

Returns: `status =`: 0x0000 when the sector was read. `32 rows`: The first 512 bytes of the sector.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_rawread(link, 0)
Sector(status=0, lba=None, data=b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x ...
```

Camera: `file rawread <lba>`: Prints one 512-byte sector in hex, either by LBA or by cluster and sector (also printing the LBA). Evidence: verified in the emulator lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0.

#### `file_rawread_cluster`

```python
camprim.file_rawread_cluster(link: Transport, cluster: int, sector: int) -> Sector
```

Read sector `sector` (0 to 7) of cluster `cluster`.

Use this to read back the file written by `file memdump` so the transcript contains the bytes. Prefer `camrecipes.dump_memory`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `cluster`: A cluster number of up to 10 digits (from `file ls -l`). Past the end of the card, the lab returned a status code or read a file-system sector, and wrote nothing.
- `sector`: Sector 0 to 7 of a 4096-byte memdump within its cluster (lab: sectors 0 to 7 of EPM2MEM.BIN's cluster match the image).

Returns: `LBA:`: The sector number of that cluster sector. `status =`: 0x0000 when read. `32 rows`: The 512 bytes of the sector.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_rawread_cluster(link, 0xb4c1, 0)
Sector(status=0, lba=23821824, data=b'E-PM2           \xb1^\x06\x00\x15\x15\x1e\x1e\x1e#\x00\x00 ...
```

Camera: `file rawread -c <lba> <sector>`: Prints sector SCT of cluster CLS in hex. Evidence: verified in the emulator lab 2026-12-07 s10.

#### `file_memdump`

```python
camprim.file_memdump(link: Transport, address: Address, length: int) -> int
```

Write `length` bytes of block 0 RAM starting at `address` to EPM2MEM.BIN in the shell's folder, and return the status.

Use this to read memory on the camera: dump it first, then run `file ls -l` and `file rawread -c` to bring the bytes back over USB. Use once per run. Prefer `camrecipes.dump_memory`, which also reads the file back.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: The range must stay within block 0 RAM, 0x7E421020 to 0x7F1A0FE0.
- `length`: 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab).

Returns: `status =`: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may appear first (meaning unknown).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_memdump(link, 0x7e47b368, 256)
```

Camera: `file memdump EPM2MEM.BIN <memaddr> <memlen>`: Writes LEN bytes of memory from (ADR & 0x1FFFFFFF) | 0xA0000000 (the uncached alias) to NAME (8.3) in the shell's folder. Whole sectors are written, the file size is LEN, and any existing NAME is replaced. Evidence: verified in the firmware code at 0x7E5C3415; verified in the emulator lab 2026-12-07 s10: 256 B at 0x7E47B368 matched the image and lab RAM; a failed write (status 0x1418, seen on a second card write in one boot) removed the file of that name.

#### `file_memdump_grab`

```python
camprim.file_memdump_grab(link: Transport, grab: int, part: GrabPart) -> int
```

Write part `part` of screen grab `grab` (1 to 9) to the card, and return the status. Card scripts only: the guard rejects this command over the USB cable.

Use this to capture a screen grab from a camera script while a menu is shown; the project's grab-to-PNG tool combines parts A and B into a PNG.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `grab`: 1 to 9, used as the screen grab number in the file name; the address and length are fixed.
- `part`: Which command to send: 'A' sends `file memdump EPM2S<grab>A.BIN be1f4200 2150400` (writes the display planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes per page) and of the two 4-bit planes (448 x 600 bytes per page), 0xBE1F4200 to 0xBE4011FF); 'B' sends `file memdump EPM2S<grab>B.BIN 605afaf4 1184` (writes the RAM copies of the 8-bit plane's palette (128 words) and the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN); 'C' sends `file memdump EPM2S<grab>C.BIN 605d7d48 408` (writes the play buffer table (17 records of 24 bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN); 'D' sends `file memdump EPM2S<grab>D.BIN be016000 883200` (writes the MENU_BG memory area to EPM2S<grab>D.BIN: the buffer where a menu's background picture is decoded (0xBE016000) and, starting at offset 0xAC840, the buffer where the picture's JPEG file was read); 'E' sends `file memdump EPM2S<grab>E.BIN bd73e000 3145728` (writes the two pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes per page) to EPM2S<grab>E.BIN); 'F' sends `file memdump EPM2S<grab>F.BIN 60505f40 512` (writes 512 bytes of the display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page currently shown on screen); 'G' sends `file memdump EPM2S<grab>G.BIN 6059a8b0 8192` (writes the RAM copy of the picture area's directory to EPM2S<grab>G.BIN: a 32-byte header followed by one 16-byte record per ROM picture containing its flash address and length); 'H' sends `file memdump EPM2S<grab>H.BIN 60515000 4096` (writes the memory manager's table of areas to EPM2S<grab>H.BIN: 52-byte records, each holding an area's name, the address of its first buffer, buffer size, buffer count, and area id); 'I' sends `file memdump EPM2S<grab>I.BIN b7636200 1048576` (writes 1 MiB from the first buffer of the HIGH_ISO memory area (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera, playback's histogram display showed 0xB7636240, a 640 x 480 picture).

Returns: `status =`: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may appear first (meaning unknown).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> file_memdump_grab(link, 1, 'A')
```

Camera: `file memdump EPM2S<grab>A.BIN be1f4200 2150400`: Writes the display planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes per page) and of the two 4-bit planes (448 x 600 bytes per page), 0xBE1F4200 to 0xBE4011FF. Evidence: verified in the firmware code at 0x7E5C3415 (one write request from the uncached alias, with no length limit); verified in the emulator lab 2026-12-08: from a runner 2 script on armed-2 (Disable IBIS) with the mode screen and two menus showing, 9 dumps in each of 3 runs returned status 0, and the PNG built from parts A and B matched the lab's own screenshot of that moment pixel for pixel; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>B.BIN 605afaf4 1184`: Writes the RAM copies of the 8-bit plane's palette (128 words) and the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN. Evidence: verified in the emulator lab 2026-12-08, as with part A: the words matched the display controller's palette registers at each grab; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>C.BIN 605d7d48 408`: Writes the play buffer table (17 records of 24 bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN. Evidence: verified in the emulator lab 2026-12-08: status 0, with the table all zero in the lab (no picture is played there); not run on a camera. `file memdump EPM2S<grab>D.BIN be016000 883200`: Writes the MENU_BG memory area to EPM2S<grab>D.BIN: the buffer where a menu's background picture is decoded (0xBE016000) and, starting at offset 0xAC840, the buffer where the picture's JPEG file was read. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the area's address and size match the memory table (0x60515000), and the JPEG held in the lab's picture area was complete at offset 0xAC840 after the load; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>E.BIN bd73e000 3145728`: Writes the two pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes per page) to EPM2S<grab>E.BIN. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the display controller's register +0x3C names one of the two pages while the mode screen is shown, and the picture is resized into it; the lab moves no pixels; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>F.BIN 60505f40 512`: Writes 512 bytes of the display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page currently shown on screen. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word matched the display controller's register +0x3C after each of three picture loads; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>G.BIN 6059a8b0 8192`: Writes the RAM copy of the picture area's directory to EPM2S<grab>G.BIN: a 32-byte header followed by one 16-byte record per ROM picture (flash address, length). Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; verified in the firmware code at 0x7E674DF5 (the copy from flash 0x41040000) and 0x7E6753CC (the reader); verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>H.BIN 60515000 4096`: Writes the memory manager's table of areas to EPM2S<grab>H.BIN: 52-byte records, each holding an area's name, the address of its first buffer, buffer size, buffer count, and area id. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at the mode screen, status 0 in each of 3 runs; the table's addresses for Osd8, Osd16, and Osd256 match the display planes; verified on the camera 2026-12-09 (script myset-panel-4 on build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, with the card file at the requested length. `file memdump EPM2S<grab>I.BIN b7636200 1048576`: Writes 1 MiB from the first buffer of the HIGH_ISO memory area (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera, playback's histogram display showed 0xB7636240, a 640 x 480 picture. Evidence: verified on the camera 2026-12-11: part F of guide-shots run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's part I contained the picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first buffer at 0xB7636200, size 0x43C80, 71 buffers; verified in the emulator lab 2026-12-11: status 0 in a one-line probe script at live view across 3 runs, and the camera started up again normally.

#### `damage_get`

```python
camprim.damage_get(link: Transport) -> int
```

Return the number of damage records kept by the firmware.

Use this to check whether the camera has recorded a fault.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `damage num:`: The count of recorded damage events (inferred from the name).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> damage_get(link)
0
```

Camera: `damage get`: Prints the number of damage records. Evidence: verified in the emulator lab.

#### `res`

```python
camprim.res(link: Transport) -> dict[str, int]
```

Return each resource mode and its number.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `RES_MODE_* rows`: Each resource mode and its number.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> res(link)
{'RES_MODE_INT_LANG': 0, 'RES_MODE_EXT_LANG': 1, 'RES_MODE_SOUND': 2}
```

Camera: `res`: Prints the resource mode list. Evidence: verified in the emulator lab.

#### `shell_help`

```python
camprim.shell_help(link: Transport) -> tuple[str, ...]
```

Return the shell's command families.

This is a harmless first command to verify that the USB connection works.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `Usr commands:`: The 54 command family names.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> shell_help(link)
('shell', 'echo', 'help', 'lens', 'aud', 'cam', 'bas', 'pwr', 'bc', 'take', 'stbd', 'per', 'res' ...
```

Camera: `help`: Prints the 54 family names. Evidence: verified on the camera.

#### `echo`

```python
camprim.echo(link: Transport, word: str) -> str
```

Print `word` (1 to 32 letters, digits, `_`, `.`, or `-`) and return the response.

Use this to insert a marker into a transcript.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `word`: 1 to 32 letters, digits, `_`, `.`, or `-`.

Returns: `the word`: The argument, unchanged.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> echo(link, 'marker')
'marker'
```

Camera: `echo <word>`: Prints its arguments (useful as a marker in a transcript). Evidence: verified in the emulator lab.

#### `mcon_get_camera_info`

```python
camprim.mcon_get_camera_info(link: Transport, info: InfoId) -> int
```

Read a setting's value through the mode controller.

Returns the same value as `app Get_CameraInfo`.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 IDs from 0 to 1034 listed by `app tool getmodeinfo`.

Returns: `value:`: The setting's value. See the Settings table in the camera API reference for its meaning.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> mcon_get_camera_info(link, 6)
0
```

Camera: `mcon Get_CameraInfo <info>`: Reads a setting. Evidence: verified in the emulator lab.

#### `mcon_camera_get`

```python
camprim.mcon_camera_get(link: Transport, which: Literal['camera_get', 'camera_get2']) -> int
```

Read the mode controller's camera state (`camera_get`) or shooting mode number (`camera_get2`).

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `which`: Which command to send: 'camera_get' sends `mcon if camera_get`, which prints the mcon camera state (0 for P, 1 after a mode change in the lab); 'camera_get2' sends `mcon if camera_get2`, which prints the shooting mode (1 for P, 2 for A, 4 for M in the lab).

Returns: For 'camera_get': `value:` is 0 in P at startup and 1 after a mode change in the lab; its meaning is unknown. For 'camera_get2': `value:` is a mode number; the meaning of each number is unknown.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> mcon_camera_get(link, 'camera_get')
0
```

Camera: `mcon if camera_get`: Prints the mcon camera state (0 for P, 1 after a mode change in the lab). Evidence: verified in the emulator lab. `mcon if camera_get2`: Prints the shooting mode (1 for P, 2 for A, 4 for M in the lab). Evidence: verified in the emulator lab.

#### `sdk_api`

```python
camprim.sdk_api(link: Transport, query: SdkQuery, arguments: str = '') -> SdkReply
```

Call an SDK test wrapper (`query` from `sdk_queries`, `arguments` from `sdk_query_args`).

Reads state through the camera's API; see the table of queries. Prefer `camrecipes.read_shutter_count` for l06.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `query`: One of 'l01', 'l04', 'l05', 'l06', 'l07', 'l08', 'A06', 'A07', 'A08', 'A12', 'A13', 'A20', 'A21', 'A22', 'A27', 'A29', 'A34', 'B02', 'B08', 'B22', 'B27', 'E01', 'F01', 'F02', 'F03', 'F06', 'F13', 'F19', 'F20', 'M03', 'M09', 'M12', 'M16', 'M17', 'M30', 'M35', 'M37', 'M39', 'M57', 'M71', 'M75', 'M77'—one of `sdk_queries` in the table below.
- `arguments`: Only the arguments tested in the lab, listed in `sdk_query_args` (the Sent with column of the table below); a query without an entry takes no arguments.

Returns: `Class::method`: The API method called by the query, for example `Maintenance::getApiVersion`. `result`: The method's result code. `NAME value lines`: The values returned by the method; `sdk api l06` returns API_MAINTENANCE_* counters in hex (RELEASE is the shutter count).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> sdk_api(link, 'A21')
SdkReply(method='CameraCommon::getModeDialState', values={}, words=('API_MODE_DIAL_P',))
```

Camera: `sdk api <query>`: The 636 SDK API wrappers; classes are listed in the SDK API table of the camera shell guide. Evidence: verified in the emulator lab (NOTES 2).

#### `counters`

```python
camprim.counters(reply: SdkReply) -> dict[str, int]
```

Return the maintenance counters from `sdk api l06` by name (RELEASE is the shutter count).

Pass the reply from `sdk_api(link, "l06")`. `camrecipes.read_shutter_count` handles both steps.

Arguments:

- `reply`: An `sdk api` reply (`SdkReply`), typically from query l06.

Returns: A mapping from counter name (without the API_MAINTENANCE_ prefix) to count. RELEASE is the number of pictures taken.

Example:

```python
>>> counters(sdk_api(link, "l06"))["RELEASE"]
13214
```

Camera: Maintenance counters from `sdk api l06` (API_MAINTENANCE_*); camera 2026-12-07 and every release run.

#### `peek`

```python
camprim.peek(link: Transport, address: Address, length: int) -> bytes
```

Read `length` bytes of camera RAM starting at `address` (uncached view, even address, at most 2 MiB).

This is the raw read behind every memory-word function below. Use a named word function when one exists; use peek for stream and page data. The link validates the range before sending.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: Starting address in the uncached view (0xA0000000 and up); must be even.
- `length`: Number of bytes to read, from 2 to `camlink.PEEK_MAX`.

Returns: The `length` bytes read.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> peek(link, MOV_STATE, 4)
b'\x02\x00\x00\x00'
```

Camera: The project's peek PTP operation (`camlink.PEEK`) in the usb-tools builds; camera 2026-12-11 (the live view stream) and 2026-12-12.

#### `delete_object`

```python
camprim.delete_object(link: Transport, handle: ObjectHandle) -> int
```

Delete one object from the card using PTP DeleteObject and return the camera's response code.

This removes the file immediately without any checks; use `camrecipes.delete_empty_movies`, which deletes only the session's empty movie files once the card is idle.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `handle`: The object's handle (`ObjectHandle`) from GetObjectHandles.

Returns: The PTP response code: 0x2001 if deleted; any other code (for example, 0x2009 for no such object or 0x200F for write-protected) leaves the card unchanged.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> delete_object(link, ObjectHandle(0x101))
8193
```

Camera: PTP operation 0x100B DeleteObject, the only operation in `camlink.WRITE_OPS`. Not yet run on the camera.

#### `live`

```python
camprim.live(link: Transport, mode: LiveMode) -> int
```

Send the 0x9487 live command with `mode` and return the camera's response code.

Starts or ends the camera's PC shooting session. `camlive.start_session` sends the appropriate mode; call this directly only to open or close a session manually.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `mode`: The session mode (`LiveMode`): SHOOT, the WRITES_OFF variants, OPEN_ONLY, or END_SESSION.

Returns: The camera's PTP response code (0x2001 means OK).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> live(link, LiveMode.SHOOT_WRITES_OFF)
8193
```

Camera: PTP operation 0x9487 live (`camlink.LIVE_PARAMETERS`); camera 2026-12-11 and 2026-12-12 (MTP runs).

#### `word`

```python
camprim.word(link: Transport, address: Address) -> int
```

Read the 32-bit word at `address`.

Reads a single little-endian 32-bit word using one peek. The state-word functions below build on it.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: Address of the word in the uncached view; must be a multiple of 2.

Returns: The word's value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> word(link, MOV_STATE)
2
```

Camera: A single 4-byte `peek`; camera 2026-12-12.

#### `mov_task_state`

```python
camprim.mov_task_state(link: Transport) -> int
```

Read MOV_TASK's state number.

States: 2 is ready (movie live view), 5 is starting, 6 is recording, 10 is ending, and 11 is returning to ready. Recording can only start in state 2 and first end in state 6; `camrecipes.movie_ready` and `stop_recording` check this for you.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The state number.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> mov_task_state(link)
2
```

Camera: Word (4) of MOV_TASK's context, `MOV_STATE` 0xA05B03D0 (dispatcher 0x7E6C3FD8); camera 2026-12-12, movx2.

#### `mov_task_function`

```python
camprim.mov_task_function(link: Transport) -> int
```

Return MOV_TASK's current state function.

This is the function MOV_TASK runs in its current state. Read it together with the state number: a command is sent only when both agree (`MOV_FN_READY` with 2, `MOV_FN_RECORDING` with 6, `MOV_ENDED` with 10).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The address of the state function, for example 0x7E6C48D0 (ready).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> hex(mov_task_function(link))
'0x7e6c48d0'
```

Camera: Word (0) of MOV_TASK's context, `MOV_CONTEXT` 0xA05B03CC; camera 2026-12-12, movx3 and movx5.

#### `movrec_stop_words`

```python
camprim.movrec_stop_words(link: Transport) -> dict[str, int]
```

Return the words of `STOP_WORDS`, keyed by name.

Read this when a recording stops on its own to tell apart an error, a buffer overflow, and the time limit.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: A mapping of name to word for each entry in `STOP_WORDS`: MOVREC's function and state, its stop cause (3 for error, 4 for buffer overflow, 5 for time limit), and the AVSCA stop word (1 after an error, overflow, or stop).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> movrec_stop_words(link)["MOVREC stop cause (byte 0)"]  # 5: the time limit
```

Camera: 0x605B1F48/4C, 0x602ADFF4 (set at 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006), and 0x60730810 (0x7E6D8900); read and reported on the camera 2026-12-12.

#### `gui_state`

```python
camprim.gui_state(link: Transport) -> int
```

Return the camera's current GUI state.

Indicates which screen the camera is showing: 0x5000 for live view at start-up, 0x5100 for still live view, 0x5101 for focusing, 0x5300 for live view while shooting for the PC, 0x5302 for saving a photo taken during a recording, and 0x6003 for the USB screen. Use `camrecipes.return_to_live_view` to return to live view.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The 16-bit GUI state value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> hex(gui_state(link))
'0x5100'
```

Camera: The card runner's copy at `GUI_STATE` 0xBE4FD096 (log-menu state block 0xBE4FD040 + 86); camera MTP runs 2026-12-12.

#### `media_writing`

```python
camprim.media_writing(link: Transport) -> bool
```

Return True while the camera is writing a photo to the card (`MEDIA_WRITING`).

Send only peeks while this is True: a card scan or a movie line while saving a photo froze the camera. Use `camrecipes.wait_card_idle` to wait until it finishes.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: True while the camera is writing a photo to the card.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> media_writing(link)
False
```

Camera: MediaCtrl::isMediaWriting's word `MEDIA_WRITING` 0xA02B0D08 (set by RecordController 0x7EA78D8F, cleared by 0x7EA78D22); camera mflag1 2026-12-12: 1 from +0.014 s to +1.255 s after a photo.

#### `media_state`

```python
camprim.media_state(link: Transport) -> int
```

Return the media state read by the movie start check: the override if set, otherwise the card's state (0xF000 when ready).

A movie starts only when the state is 0xF000 (card ready). `camh264` reads this before starting to report a missing or full card.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The media state: 0xF000 for ready; 0x1001 for no card.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> hex(media_state(link))
'0xf000'
```

Camera: `MEDIA_OVERRIDE` 0xA02B1FA4 and `MEDIA_STATE` 0xA02B1FA0, read by isTakeEnable 0x7EA928E6; 0x1001 seen in the boot lab, 0xF000 on the camera 2026-12-11.

#### `recorder_limit`

```python
camprim.recorder_limit(link: Transport) -> int
```

Return the recorder's frame limit (in frames; 47850 on the camera, 2026-12-11).

This is the number of frames after which the recorder stops on its own; `camh264` restarts before reaching it.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The frame limit (47850 on the camera).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> recorder_limit(link)
47850
```

Camera: Field (40) of the recorder's context, `LIMIT` 0xA05B1D44; camera 2026-12-11.

#### `card_write_switch`

```python
camprim.card_write_switch(link: Transport) -> int
```

Return the card-write switch word: 0 when off, otherwise 1 + the number of movie writes skipped.

Indicates whether the usb-tools build skips writing the movie to the card (live 0x101 and 0x102 turn it on).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: 0 when the movie is written to the card; otherwise 1 + the number of movie writes skipped.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> card_write_switch(link)
41
```

Camera: `camlink.WRITES_OFF_WORD` of the usb-tools builds; camera 2026-12-11.

#### `stream_address`

```python
camprim.stream_address(link: Transport) -> int
```

Return the pool table word holding the H.264 stream's start address (0 until a recording creates it).

This is where `camh264` finds the H.264 stream. It stays 0 until the first recording of the session starts.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The stream's start address, or 0.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> stream_address(link)  # 0 before the first recording of the session
```

Camera: Pool table entry 89 "AV middle Work", `RING_ENTRY` 0xA05B25A4; camera 2026-12-11.

#### `shown_page`

```python
camprim.shown_page(link: Transport) -> int
```

Return the address of the video page currently shown on the display.

`camlive` reads the page at this address to display live view without recording.

Arguments:

- `link`: An open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The address of the currently displayed video page.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> shown_page(link) in camlive.PAGES  # False with the LCD off
```

Camera: `SHOWN` 0xA0505F40 (uncached 0x60505F40); camera 2026-12-11.

#### `find_samples`

```python
camprim.find_samples(peek: Callable[[int, int], bytes]) -> int
```

Return the address of the video encoder's first sample object in the framework heap.

Locates where the encoder stores its 60 video samples so `video_samples` can read the frame positions in a single peek. Call this after a recording has started.

Arguments:

- `peek`: A camera RAM reader, either `link.peek` or a test fake: (address, length) -> bytes.

Returns: The address of the first video sample object.

Errors:

- `UnavailableError`: The heap contains no row of 60 video samples (the camera is not recording).
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.

Example:

```python
>>> first = find_samples(link.peek)  # after a recording started
```

Camera: Framework heap `HEAP` 0xA02C02A0 (FUN_7eec5f4a) and sample class 0x7F02FDA8; camera 2026-12-11 (87 samples on the heap while recording).

#### `sample_row`

```python
camprim.sample_row(peek: Callable[[int, int], bytes], first: int) -> bool
```

Return True if `first` still points to the start of `VIDEO_SAMPLES` video sample objects (checked via their class words in a single peek).

Verifies that a previously found address still holds the samples before `video_samples` relies on it.

Arguments:

- `peek`: A camera RAM reader, either `link.peek` or a test fake: (address, length) -> bytes.
- `first`: The address returned by `find_samples`.

Returns: True if `VIDEO_SAMPLES` sample objects still start at that address.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> sample_row(link.peek, first)
True
```

Camera: Sample class word 0x7F02FDA8 of each object, read in one peek; camera 2026-12-11.

#### `video_samples`

```python
camprim.video_samples(peek: Callable[[int, int], bytes], first: int) -> dict[int, VideoSample]
```

Return a mapping from frame number to sample, read in one `peek` (`link.peek`) of the 60 samples starting at `first`.

Provides each frame's position in the stream so `camh264` can split the stream into individual frames.

Arguments:

- `peek`: A camera RAM reader, either `link.peek` or a test fake: (address, length) -> bytes.
- `first`: The address returned by `find_samples`.

Returns: A mapping of frame number to `VideoSample` (start address, byte count + 1 while in flight, in-flight flag).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> for frame, sample in video_samples(link.peek, first).items(): ...
```

Camera: Fields +0x50, +0x58, +0x64, and +0x68 of each sample object; camera 2026-12-11.

### Layer 2, `camrecipes`

#### `movie_ready`

```python
camrecipes.movie_ready(cam: Cam, wait_for: float = 10.0) -> bool
```

Return True once MOV_TASK reaches state 2 with the ready function, polling every `POLL` for up to `wait_for`.

Call this before sending a movie start command yourself; `send_start` already calls it.

Arguments:

- `cam`: The recipe context containing the link, output sink, wait function, and clock (`Cam`).
- `wait_for`: Maximum wait time in seconds.

Returns: True when MOV_TASK is ready; False if `wait_for` elapses first (the current state and function are reported).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> movie_ready(cam)
True
```

Camera: `MOV_STATE` and `MOV_CONTEXT`; camera 2026-12-12 (movx1 to movx5).

#### `past_start`

```python
camrecipes.past_start(cam: Cam, wait_for: float = 10.0) -> int
```

Wait until MOV_TASK leaves state 5 (starting) and return its new state, or return 5 if `wait_for` elapses.

MOV_TASK holds an initial stop command sent in state 5 and never replies, so stopping a recording waits for this first.

Arguments:

- `cam`: The recipe context containing the link, output sink, wait function, and clock (`Cam`).
- `wait_for`: Maximum wait time in seconds.

Returns: MOV_TASK's state number once it is no longer 5, or 5 after the wait.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> past_start(cam)
6
```

Camera: `MOV_STATE`; RECORD_END is held in state 5 (0x7E6C58D4); camera 2026-12-12.

#### `send_start`

```python
camrecipes.send_start(cam: Cam) -> MovReply | None
```

Send the movie task's start command once it is ready (`movie_ready`), returning None if the allow-list rejected it.

Use `start_recording` unless you need the camera's reply text. This waits for MOV_TASK, the card, and any pending photo save, then sends `mov exec 1`.

Arguments:

- `cam`: The recipe context containing the link, output sink, wait function, and clock (`Cam`).

Returns: The movie task's reply (`MovReply`), or None if the allow-list rejected the line.

Errors:

- `NotInLiveView`: The camera is not in live view.
- `RecordingNotReady`: MOV_TASK did not become ready (state 2 with `MOV_FN_READY`) within `MOV_READY_WAIT` s.
- `UnavailableError`: The link failed, or the command received no reply within `camprim.LINE_WAIT` s.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie command was not sent.
- `PhotoPending`: A movie start was attempted within `PHOTO_WAIT` s of a photo whose save was not observed; nothing was sent.

Example:

```python
>>> send_start(cam).command
'MOV_CMD_RECORD_START'
```

Camera: `mov exec 1` (MOV_CMD_RECORD_START to MOV_TASK); camera 2026-12-12, movx1.

#### `start_recording`

```python
camrecipes.start_recording(cam: Cam) -> bool
```

Start a movie recording using the movie task's own command, returning True if the movie task accepted it.

Proof: camera 2026-12-12 (movx1, c4314440).

Starts a PC-controlled recording below the GUI layer, so no menu or movie button state is required. Do not take a photo while it is running; stop the recording first.

Arguments:

- `cam`: The recipe context containing the link, output sink, wait function, and clock (`Cam`).

Returns: True if the movie task accepted the start command.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie command was not sent.
- `PhotoPending`: A movie start was attempted within `PHOTO_WAIT` s of a photo whose save was not observed; nothing was sent.
- `NotInLiveView`: The camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state required by the movie command; the command was not sent.

Example:

```python
>>> start_recording(cam)
True
```

Camera: `mov exec 1`; camera 2026-12-12 (movx1, c4314440).

#### `second_end`

```python
camrecipes.second_end(cam: Cam) -> bool
```

Send the second end command of a stock stop once MOV_TASK is waiting for it in state 10 with `MOV_ENDED`. Returns True once MOV_TASK is ready again.

This is part of `stop_recording`; call it on its own only when MOV_TASK is already waiting in state 10 after a first end.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Returns: True when the end command was accepted and MOV_TASK is ready again.

Errors:

- `RecordingNotReady`: MOV_TASK did not start waiting for the second end within `MOV_READY_WAIT` s.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s.
- `UnavailableError`: The link failed or the camera did not respond.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.

Example:

```python
>>> second_end(cam)
True
```

Camera: Second RECORD_END of the stock stop (0x7E6C576B, 0x7E6C5797); camera 2026-12-12, movx3.

#### `stop_recording`

```python
camrecipes.stop_recording(cam: Cam) -> bool
```

Stop a recording the same way the stock stop does: wait out state 5, send the first end in state 6 with the recording function, then call `second_end`. Returns True when both ends are accepted and MOV_TASK is ready again.

Proof: camera 2026-12-12 (movx3, 7fcbf8d3).

Use this to stop a recording started by `start_recording`. It sends both end commands that the stock stop sends; a single end leaves MOV_TASK waiting in state 10.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Returns: True when both ends were accepted and MOV_TASK is ready again; False when the camera responded to an end without accepting it.

Errors:

- `RecordingNotReady`: MOV_TASK is not recording (state 6 with `MOV_FN_RECORDING`), or it did not wait for the second end.
- `UnavailableError`: The link failed or the camera did not respond.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie line was not sent.

Example:

```python
>>> stop_recording(cam)
True
```

Camera: `mov exec 2` twice (TAKE 0x7E597A19 sends RECORD_END twice); camera 2026-12-12 (movx3, 7fcbf8d3).

#### `finish_end`

```python
camrecipes.finish_end(cam: Cam) -> None
```

Finish the remaining steps of a stock stop after the encoder stops on its own, leaving MOV_TASK in state 2 before the next start.

Call this before starting a new recording when the previous one stopped on its own, since MOV_TASK may still be recording or waiting for a second end. `start_after_stop` calls this automatically.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Errors:

- `UnavailableError`: The link failed or the camera did not respond.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie line was not sent.
- `RecordingNotReady`: MOV_TASK is not in the state required by the movie line; the line was not sent.

Example:

```python
>>> finish_end(cam)
```

Camera: `MOV_STATE` and `MOV_CONTEXT`, then `mov exec 2` when needed; camera 2026-12-12, movx4.

#### `start_after_stop`

```python
camrecipes.start_after_stop(cam: Cam) -> bool
```

Start a recording after a previous one has ended (either on its own or via a stop). Finishes any remaining end steps, starts the new recording, and if MOVREC is still running the old recording (after a photo), ends it like a stock stop and starts again. Returns True when started.

Proof: camera 2026-12-12 (movx4).

Use this for every recording start after the first one in a session, including after taking a photo.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Returns: True when the new recording has started.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: A movie start was attempted within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.
- `NotInLiveView`: The camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state required by the movie line; the line was not sent.

Example:

```python
>>> start_after_stop(cam)
True
```

Camera: `mov exec` 2 and 1; MOV_RET_UNDEF_COMMAND from MOVREC 0x7E6ED2E2 after a photo; camera 2026-12-12, movx4.

#### `restart_segment`

```python
camrecipes.restart_segment(cam: Cam) -> None
```

End the current recording and immediately start a new one (creating a new movie file) by calling `stop_recording` followed at once by `start_after_stop`. After both ends, MOV_TASK is in state 2 and the encoder has stopped, so no extra wait is needed. If ending fails, nothing further is sent.

Proof: camera 2026-12-12 (run1000: a restart every 600 s; run1100: immediate start after both ends).

Use this to begin a new movie file before the camera's own recording limit stops the recording.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Errors:

- `StartError`: The end or start command was not accepted.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.
- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: A movie start was attempted within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.
- `NotInLiveView`: The camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state required by the movie line; the line was not sent.

Example:

```python
>>> restart_segment(cam)
```

Camera: `mov exec` 2, 2, 1; camera 2026-12-12 (run1000: a restart every 600 s; run1100).

#### `stop_words`

```python
camrecipes.stop_words(cam: Cam) -> dict[str, int]
```

Read and report MOVREC's stop words along with MOV_TASK's function and state on a single line (for use when a recording stopped on its own).

Call this when a recording stops on its own; the line it outputs explains why it stopped.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).

Returns: A mapping of name to word containing `camprim.STOP_WORDS` along with MOV_TASK's function and state.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> stop_words(cam)["MOV_TASK state"]
2
```

Camera: `camprim.STOP_WORDS`, `MOV_CONTEXT` and `MOV_STATE`; camera 2026-12-12.

#### `key_line`

```python
camrecipes.key_line(press: KeyPress) -> str
```

Return the shell line for a key level (`camprim.ui_key`).

Use this to display or log the line that a key press sends.

Arguments:

- `press`: A key and its level: (`camprim.Key`, 0 for pressed or 1 for released).

Returns: The shell line, for example `ui key skey 257 0`.

Example:

```python
>>> key_line((Key.SHUTTER_FULL, 0))
'ui key skey 257 0'
```

Camera: None: builds the `ui key skey` command text without sending anything.

#### `press_keys`

```python
camrecipes.press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25) -> list[str]
```

Send a sequence of key levels spaced `gap` s apart without being interrupted mid-sequence by Ctrl-C, and return the camera's responses.

Proof: camera 2026-12-12 (a photo during `camera live`).

This is the basis for every key recipe. Use `focus`, `take_photo`, or `press_movie_button` for those specific actions; use this function for other keys, such as menu navigation.

Arguments:

- `cam`: Recipe context: the link, where lines are written, the wait, and the clock (`Cam`).
- `presses`: Key levels to send in order, each as (`camprim.Key`, 0 for pressed or 1 for released).
- `gap`: Delay between consecutive levels, in seconds.

Returns: The camera's response to each key level.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> press_keys(cam, [(Key.MENU, 0), (Key.MENU, 1)])
['event = 00000089\nstate = 00000000\n', ...]
```

Camera: `ui key skey` (UI_IN, emitter 0x7E50A7AC); camera 2026-12-12 (a photo during `camera live`).

#### `focus`

```python
camrecipes.focus(cam: Cam) -> list[str]
```

Half-press the shutter button to focus the camera.

Focuses the camera just like a manual half-press of the shutter button.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).

Returns: The camera's response to each of the two levels.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> focus(cam)
['', '']
```

Camera: `ui key skey 256` 0 and 1; camera 2026-12-12.

#### `take_photo`

```python
camrecipes.take_photo(cam: Cam) -> list[str]
```

Fully press the shutter button to take a photo and save it to the card as usual.

Takes a photo just like pressing the shutter button. It refuses to run during a recording started with `start_recording`; `camh264.Recorder.photo` stops that recording, takes the photo, and restarts it.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).

Returns: The camera's response to each of the four levels (half, full, release full, release half).

Errors:

- `NotInLiveView`: The camera is not in live view.
- `DirectRecordingActive`: A recording started by this `Cam` with `mov exec` is still running (MOV_TASK state 6 or 10). End it first (as `camh264.Recorder.photo` does).
- `UnavailableError`: The link failed or the camera did not respond.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.

Example:

```python
>>> take_photo(cam)
['', '', '', '']
```

Camera: `ui key skey` 256 and 257; camera 2026-12-12 (photos during `camera live`; hangs with `mov exec` recordings: teth6, movx6, mflag2).

#### `press_movie_button`

```python
camrecipes.press_movie_button(cam: Cam, why: str) -> None
```

Press and release the movie button as if by hand (held for 0.5 s), logging each line and its response.

Proof: camera 2026-12-11.

Starts or stops a recording just like the movie button. `camh264.Recorder` uses this by default.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).
- `why`: A label for the logged lines, such as "start" or "stop".

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> press_movie_button(cam, "start")
```

Camera: `ui key skey 4617` 0 and 1; camera 2026-12-11.

#### `return_to_live_view`

```python
camrecipes.return_to_live_view(cam: Cam, wait_for: float) -> int
```

Return the camera to plain live view (a GUI state in `LIVE_VIEWS`) within `wait_for` s, and return the resulting state.

In `FOCUSING`, a half press and release exits focusing; in `AFTER_SHOT`, a single movie button press exits without starting a recording (camera, MTP runs 2026-12-12).

Call this before pressing the movie button, because pressing it on another screen has a different effect.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).
- `wait_for`: Maximum wait time, in seconds.

Returns: The final GUI state: either a state in `LIVE_VIEWS` or whatever state remains after the wait.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> hex(return_to_live_view(cam, 5.0))
'0x5300'
```

Camera: `camprim.GUI_STATE`; 0x5302 -> 0x5300 after a movie press with the cable connected (camera MTP run 2026-12-12).

#### `read_setting`

```python
camrecipes.read_setting(cam: Cam, info: camprim.InfoId, stored: bool = False) -> int
```

Read a setting's current or stored value. Proof: camera-1, 2026-12-07.

Use this function to read a camera setting. For what each value means, see the settings table in the camera API reference.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).
- `info`: The setting's info ID (`camprim.InfoId`), which must be in the allow-list's `info_ids`.
- `stored`: True to read the stored value (the one restored by a mode change), or False for the current value.

Returns: The setting's value.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> read_setting(cam, InfoId(6))
1536
```

Camera: `app Get_CameraInfo` (0x7E67F822) or `app Get_CameraUserInfo`; camera-1, 2026-12-07.

#### `set_setting`

```python
camrecipes.set_setting(cam: Cam, info: camprim.InfoId, value: int) -> int
```

Write a setting the way a menu change does (stored value, then current value) and read the stored value back.

Proof: camera, the arm scripts of every release run.

Use this function to change a setting: it updates both values just like a menu change and verifies the result. Only values listed for this ID in the allow-list, or a value previously read from this camera during the same run, are sent.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).
- `info`: The setting's info ID (`camprim.InfoId`), which must be in the allow-list's `settings`.
- `value`: The value to write.

Returns: The stored value read back (equal to `value`).

Errors:

- `PermissionError`: The value is not listed for `info` in the allow-list and was not read during this run.
- `ReplyError`: The value read back does not match.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> set_setting(cam, InfoId(447), 1)
1
```

Camera: `app Set_CameraUserInfo`, `app Set_CameraInfo`, `app Get_CameraUserInfo`; camera, the arm scripts of every release run.

#### `set_usb_mode`

```python
camrecipes.set_usb_mode(cam: Cam, mode: UsbMode) -> int
```

Set USB Mode. In Storage mode, the camera connects as a disk without showing its USB screen. Proof: camera 2026-12-11.

Chooses how the camera connects the next time it is plugged in: Storage, MTP, or Auto (prompts on screen).

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).
- `mode`: The USB Mode (`UsbMode`).

Returns: The stored value read back.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> set_usb_mode(cam, UsbMode.STORAGE)
0
```

Camera: Setting 82; Storage on camera 2026-12-11; MTP = 4 set and read back on camera 2026-12-12.

#### `enable_debug_log`

```python
camrecipes.enable_debug_log(cam: Cam) -> int
```

Turn Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11.

Enable this before a test when you want to read the Debug Log from the card afterward.

Arguments:

- `cam`: The recipe context: the link, where lines are logged, the wait, and the clock (`Cam`).

Returns: The stored value read back (1).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's response could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> enable_debug_log(cam)
1
```

Camera: Setting 447 (Debug Log); camera, build myset-panel-11.

#### `snapshot_settings`

```python
camrecipes.snapshot_settings(cam: Cam) -> dict[camprim.InfoId, tuple[int, ...]]
```

Return the settings table mapping each id to (current, stored, bank 0, bank 1, unknown). Verified on camera 2026-12-07.

Take a snapshot before a test that changes settings, in an earlier connection than the restore.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Returns: A mapping of info id -> (current, stored, bank 0, bank 1, unknown).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> snapshot_settings(cam)[InfoId(6)][:2]
(1536, 1536)
```

Camera: `app tool getmodeinfo`; camera 2026-12-07.

#### `restore_settings`

```python
camrecipes.restore_settings(cam: Cam, saved: Mapping[camprim.InfoId, Sequence[int]], ids: Iterable[camprim.InfoId], guard: Guard) -> None
```

Write back the stored and current values (columns 2 and 1 of `saved`, a `snapshot_settings` table) for `ids`; each stored value is read back.

`guard` is the link's guard (`PtpTransport.guard`). It is informed that the values were read from this camera so it allows them to be written back, just as `recall` does in `camera run`. Only ids listed under `settings` in the allow-list can be written. Take the snapshot in an earlier connection: restoring immediately after the reads in the same connection stopped with a stale status tag (camera 2026-12-11).

Restores settings changed by a test from a `snapshot_settings` table.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.
- `saved`: A `snapshot_settings` table mapping info id -> (current, stored, ...).
- `ids`: The info ids to write back; each must be in the allow-list's `settings`.
- `guard`: The link's guard (`PtpTransport.guard`), informed that these values came from this camera.

Errors:

- `PermissionError`: A value is not listed for its id in the allow-list and was not read during this run.
- `ReplyError`: The value read back does not match.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> restore_settings(cam, saved, [InfoId(447)], link.guard)
```

Camera: Uses the same Set lines as `set_setting`; run through `camera run` in the release runs; stale status tag observed on camera 2026-12-11.

#### `read_battery`

```python
camrecipes.read_battery(cam: Cam) -> Battery
```

Return the battery level and voltage. Verified on camera 2026-12-07 (snapshot).

Use this to check the battery before a long test.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Returns: `Battery`: the battery level in percent, along with the raw 16-bit and 8-bit ADC readings.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> read_battery(cam).level
100
```

Camera: `pwr level` and `pwr vbat`; camera 2026-12-07 (snapshot).

#### `read_shutter_count`

```python
camrecipes.read_shutter_count(cam: Cam) -> int
```

Return the number of pictures the camera has taken (the RELEASE value of `sdk api l06`). Verified on every release run.

Reports the total number of pictures the camera has taken over its lifetime.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Returns: The RELEASE counter.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> read_shutter_count(cam)
13214
```

Camera: `sdk api l06` (API_MAINTENANCE_RELEASE); every release run.

#### `read_lens`

```python
camrecipes.read_lens(cam: Cam) -> LensInfo
```

Return the identity of the mounted lens. Verified on camera-3, 2026-12-07.

Reports which lens is mounted and its firmware version.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Returns: `LensInfo`: 6 id numbers (all 0 when no lens is mounted), the serial number, and the firmware version (1004 = 1.004).

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> read_lens(cam).firmware
1004
```

Camera: `lens confdata lens`; camera-3, 2026-12-07.

#### `dump_memory`

```python
camrecipes.dump_memory(cam: Cam, address: camprim.Address, length: int) -> bytes
```

Read `length` bytes of block 0's RAM starting at `address` through a card file: run `file cd /` and `file memdump`, get the file's cluster from `file ls -l`, and read each sector with `file rawread -c`. Limited to once per connection (the guard allows one memdump per run).

Verified on camera-2, 2026-12-07 (the camera shell guide, Dump a memory range).

Reads firmware memory over USB through a card file. Use it once per connection; prefer peek for RAM in the uncached view.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.
- `address`: Start address in block 0's RAM (0x7E421020 to 0x7F1A0FE0).
- `length`: Number of bytes to read; must be one of the allow-list's `memdump.lengths`.

Returns: The bytes read.

Errors:

- `PermissionError`: The address range or length is not allowed by the allow-list, or a second dump was attempted.
- `ReplyError`: The command returned a status other than 0, or no file of that size was found.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> dump_memory(cam, Address(0x7E47B368), 256)[:4]
b'...'
```

Camera: `file memdump` (0x7E5C3415), `file ls -l`, `file rawread -c`; camera-2, 2026-12-07.

#### `read_build_label`

```python
camrecipes.read_build_label(cam: Cam) -> str
```

Return the firmware's build label (`EPM2Mod ...`) to check that a flash took effect. Verified on camera 2026-12-07.

Use this to confirm that a flash took effect: the label names the build.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Returns: The build label, for example `EPM2Mod usb-tools-7`.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `ReplyError`: The camera's reply could not be parsed.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> read_build_label(cam)
'EPM2Mod ...'
```

Camera: Reads 82 bytes at `LABEL_AT` 0x7EBB2FFA through `dump_memory`; camera 2026-12-07.

#### `power_off`

```python
camrecipes.power_off(cam: Cam) -> None
```

Refuse to power off: there is no clean power-off over USB (`CONNECTED_OFF`). Kept so callers receive the reason.

Verified in the boot lab on 2026-12-12 and in the camera runs named at `CONNECTED_OFF` (the power-off notes of the USB live view work).

Always raises an error: there is no clean power-off while the cable is connected. Unplug the cable instead.

Arguments:

- `cam`: The recipe context (`Cam`): the link, where lines are output, the wait, and the clock.

Errors:

- `StartError`: Always raised.

Example:

```python
>>> power_off(cam)
Traceback (most recent call last):
...StartError: a camera connected over USB cannot be switched off by command ...
```

Camera: `app evstat 200000c`/`201000c` (the ON/OFF button's events): boot lab 2026-12-12; never sent over USB.

#### `card_snapshot`

```python
camrecipes.card_snapshot(cam: Cam) -> CardSnapshot
```

Read the objects currently on the card once it is idle and the object list is up to date.

Take this snapshot at the start of a session with movie card writes disabled: `delete_empty_movies` deletes only objects that are not in it.

Arguments:

- `cam`: The recipe context: the link, where lines are output, the wait, and the clock (`Cam`).

Returns: The handles and file names of the objects on the card.

Errors:

- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; nothing was sent.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> len(card_snapshot(cam).names)
412
```

Camera: objsync (0x9489), GetObjectHandles (0x1007), and GetObjectInfo (0x1008). Not yet run on the camera.

#### `delete_empty_movies`

```python
camrecipes.delete_empty_movies(cam: Cam, start: CardSnapshot, keep_newest: bool) -> list[str]
```

Delete the empty movie files left on the card by this session, reporting each file deleted or kept.

When movie card writes are off, each recording start leaves a 0-byte .MOV file (36 on the camera, 2026-12-13). A file is deleted only when all of the following hold: its name ends in .MOV, its size is 0 bytes, and neither its handle nor its name is in `start`. Every other new file is kept and reported. Call this after a stop or a restart.

Arguments:

- `cam`: Recipe context: the link, line output, wait, and clock (`Cam`).
- `start`: The `card_snapshot` from the start of the session.
- `keep_newest`: True while a recording is running; keeps the newest empty movie file, which may belong to that recording.

Returns: The names of the deleted files.

Errors:

- `CardBusy`: The camera was still writing to the card after `CARD_WAIT` s; nothing was sent.
- `DeleteFailed`: The camera failed to delete a file; subsequent files are not attempted.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> delete_empty_movies(cam, start, keep_newest=False)
['PC130001.MOV', 'PC130002.MOV']
```

Camera: DeleteObject (0x100B, `camprim.delete_object`) after objsync, GetObjectHandles, and GetObjectInfo. Not yet run on the camera.

#### `sync_objects`

```python
camrecipes.sync_objects(cam: Cam, timeout: float = 15.0) -> int
```

Ask the camera to rebuild its object list (usb-tools-6 objsync) once the card is idle.

Use this when the card's free space has changed so the camera lists the new photo and sends ObjectAdded. Because this scans the card, the request waits until the camera finishes saving the photo (`wait_card_idle`, with the `CLEAR_READS` debounce) and is not sent while the camera is still writing.

Arguments:

- `cam`: The recipe context providing the link, line output, wait, and clock (`Cam`).
- `timeout`: Maximum time to wait for the card to become idle, in seconds.

Returns: The camera's PTP response: 0x2001 if the list was rebuilt; 0x2019 if the scan came back short (try again later); 0x2005 if the firmware does not support objsync.

Errors:

- `CardBusy`: The camera was still writing to the card after `timeout` s; nothing was sent.
- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> sync_objects(cam)
8193
```

Camera: PTP operation 0x9489 (`camlink.OBJSYNC`) from usb-tools-6. Sending it while a photo was being saved froze the camera until the battery was pulled (camera 2026-12-12, teth6); it has not yet been run on the camera after a save.

#### `wait_card_idle`

```python
camrecipes.wait_card_idle(cam: Cam, timeout: float = 15.0) -> bool
```

Return True once the camera is no longer writing a photo to the card (`camprim.media_writing`). The flag is checked with peek every `POLL` for at most `timeout` s; after seeing a 1, it requires `CLEAR_READS` consecutive reads of 0. Nothing is sent to the shell in the meantime. If `timeout` expires, it reports this and returns False; the caller then sends nothing. The GUI state is not checked yet: starting `mov exec` in GUI state 0x5302 worked (camera movx4), and whether the flag covers the entire save still needs to be measured with a peek-only camera probe.

Why: on usb-tools-6, a card scan (objsync) and a `mov exec` sent while the camera was saving a photo each froze the camera until its battery was pulled (camera 2026-12-12, teth6 and movx6).

Call this after taking a photo before doing anything other than a peek. The movie recipes call it for you.

Arguments:

- `cam`: The recipe context: the link, message output, wait, and clock (`Cam`).
- `timeout`: Maximum wait time, in seconds.

Returns: True when the card is idle; False after `timeout`.

Errors:

- `PermissionError`: The allow-list rejected the line, address, or value; nothing was sent.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> wait_card_idle(cam)
True
```

Camera: `camprim.MEDIA_WRITING` 0xA02B0D08; camera mflag1 2026-12-12; freezes: teth6 and movx6.

#### `put_card_file`

```python
camrecipes.put_card_file(cam: Cam, name: str, data: bytes, parent: int = 4294967295) -> int
```

Write a file to the card over the cable once the card is idle, in place of a file of that name.

The link writes only the files of `camlink.WRITABLE`: the look pack and a card script in the card's root, and the LUT check's test RAW in a picture folder.

Arguments:

- `cam`: The recipe context (`Cam`).
- `name`: The file name, one of `camlink.WRITABLE`.
- `data`: The file's bytes.
- `parent`: The folder's handle (`camlink.picture_folder`), or `camlink.ROOT_FOLDER` for the card's root.

Returns: The handle of the new file.

Errors:

- `CardBusy`: The camera was still writing a photo after `CARD_WAIT`; nothing was written.
- `PermissionError`: `camlink.WRITABLE` does not allow the file there; nothing was sent.
- `UnavailableError`: The link failed or the camera did not answer an operation with 0x2001.

Example:

```python
>>> put_card_file(cam, "EPM2LOOK.BIN", Path("EPM2LOOK.BIN").read_bytes())
12
```

Camera: SendObjectInfo, SendObject, DeleteObject (`camlink.put_file`): untested on camera.

#### `start_card_script`

```python
camrecipes.start_card_script(cam: Cam) -> None
```

Start the card's EPM2CMD.BIN now: arm the card runner, then open and close the menu so live view opens again.

Arguments:

- `cam`: The recipe context (`Cam`).

Errors:

- `PermissionError`: The allow-list rejected a line; nothing was sent.
- `ReplyError`: The camera answered a line with text that does not parse.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> start_card_script(cam)
```

Camera: Setting 448 = 0 arms a run that starts at live view (the card runner's guide, the Run Custom Script row); arming it over the cable during a session, and the menu's MENU MENU to reopen live view: untested on camera.

#### `load_looks`

```python
camrecipes.load_looks(cam: Cam) -> bool
```

Load the card's look pack, as Custom Menu J → Load Looks → Load does, and wait until the camera has it.

Arguments:

- `cam`: The recipe context (`Cam`).

Returns: True once Load Looks reads 1 (loaded); False after `LOAD_WAIT`.

Errors:

- `PermissionError`: The allow-list rejected a line; nothing was sent.
- `ReplyError`: The camera answered a setting line with text that does not parse, or another value.
- `UnavailableError`: The link failed or the camera did not respond.

Example:

```python
>>> load_looks(cam)
True
```

Camera: `set 449 0 current` and MENU MENU as in the release tests' regression card script (step LOOK, camera 2026-12-10); over the cable: untested on camera.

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
