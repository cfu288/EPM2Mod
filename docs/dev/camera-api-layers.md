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

Register the decorated function as the one that sends the allow-list entries `lines`.

Used only inside this module: each shell primitive carries it, and the tests check that every allow-list line has exactly one function. You do not call it from feature code.

Arguments:

- `lines`: The allow-list lines (with their `<placeholders>`) that the decorated function sends.

Returns: The decorator, which returns the function unchanged after it is put in `COMMANDS`.

Errors:

- `ValueError`: an allow-list line that already has a function.

Example:

```python
>>> @command("pwr level")
... def level(link): ...
```

Camera: None: a registry in Python; it sends nothing.

#### `app_evstat`

```python
camprim.app_evstat(link: Transport, word: int) -> None
```

Post an event word to the application (0x0200xxxx press, 0x0201xxxx release of a key in `Key`).

Press or release one key by its event word, for keys `app key` has no letter for (the movie key, the shutter halves). Prefer `camrecipes.press_keys` for keys; never post the ON/OFF words (`camrecipes.power_off`).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `word`: 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys`.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> app_evstat(link, 0x2001205)
```

Camera: `app evstat <keyword>`: Posts any event word through 0x7E880EFF(d1=0) to the app event entry 0x7E880F0C, as `app key` does; key words are 0x0200xxxx press, 0x0201xxxx release. Evidence: verified in the firmware code; verified in the emulator lab 2026-12-07: the press and release word of every key of `keys` reached 0x7E880F0C and gave the prompt back.

#### `app_show_dbglvl`

```python
camprim.app_show_dbglvl(link: Transport) -> int
```

The application's serial debug level.

Check the debug level before reading a trace.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `debuglevel=`: the application's serial debug level; 0 on the camera and in the lab.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The application's execution slots, immediate requests, debug history or event queue.

See whether the application is busy with a request after an action.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `what`: Which line to send: 'exec' sends `app show exec` (prints app state); 'imdfunc' sends `app show imdfunc` (prints app state); 'hist' sends `app show hist` (prints app state); 'evque' sends `app show evque` (prints app state).

Returns: For 'exec': `[n]`: the slot number. `flag`: 1 while the slot runs a request (inferred). `funcno`: the function number of the slot's last request; meaning of each number unknown. `packet_addr`: RAM address of the request's packet, 00000000 when none. `semaphore lines`: the state of each semaphore; meaning unknown. For 'imdfunc': `imdfunc last point->`: index of the last request (inferred). `[n]`: the slot number. `flag`: 1 while the slot is busy (inferred). `req_qname`: the request queue's name; meaning unknown. `com`: command code; meaning unknown. `packet_addr`: RAM address of the request's packet. For 'hist': `-- app debug history --`: header; no entries were seen on the camera or in the lab. For 'evque': `state event list`: address of the queue. `start, end`: the read and write positions. `data`: the slot array. `max`: slot count, 0x12c = 300. `count`: events waiting. `n 0x...`: one slot each: an event word the application received (0x0200xxxx key press, 0x0201xxxx key release).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> app_show(link, 'exec')
Dump(lines=('[0]flag=0, funcno=25[0x00000071], packet_addr=00000000', '[1]flag=0, funcno=35[0x00 ...
```

Camera: `app show exec`: Prints app state. Evidence: verified in the emulator lab. `app show imdfunc`: Prints app state. Evidence: verified in the emulator lab. `app show hist`: Prints app state. Evidence: verified in the emulator lab. `app show evque`: Prints app state. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 5,276 B of console text, card writes 0.

#### `get_camera_info`

```python
camprim.get_camera_info(link: Transport, info: InfoId) -> int
```

A setting's current value (column 1 of the settings table).

Read one setting by its info id before and after an action. Prefer `camrecipes.read_setting`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

Returns: `value:`: the setting's value; its meaning is in the Settings table of the camera API reference.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> get_camera_info(link, 6)
0
```

Camera: `app Get_CameraInfo <info>`: Reads a setting by the project info id (0x7E67F822). Evidence: verified in the emulator lab; verified on the camera 2026-12-07 (camera-1: info 6).

#### `get_camera_user_info`

```python
camprim.get_camera_user_info(link: Transport, info: InfoId) -> int
```

A setting's stored value (column 2), the one a mode change brings back.

Check that a setting will survive a mode change. Prefer `camrecipes.read_setting` with `stored=True`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

Returns: `value:`: the stored value (column 2 of `app tool getmodeinfo`).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Write a setting's current value; return the value the camera answered.

Set ISO or Debug Log for a test, then set it back. Alone the value is lost at the next mode change. Prefer `camrecipes.set_setting`, which writes both values and checks them.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: An id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode).
- `value`: A value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros.

Returns: `value:`: the value written, read back from the current value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> set_camera_info(link, 6, 1536)
1536
```

Camera: `app Set_CameraInfo <setting>`: Writes the current value of a setting by info id through 0x7E67F882; no range check (verified in the firmware code). Lab: 6 (ISO) and 447 (Debug Log) read back at once; the GUI shows the value when it next draws the item; 447=1 then MENU wrote EPM2LOG.BIN on iso-low-3. Alone it is lost at the next mode change (lab: P→A→P gave the old ISO back). Evidence: verified in the emulator lab 2026-12-07: every value of `settings` for 6 and 447, set and read back in both stores; verified on the camera 2026-12-07 for Set_CameraInfo 6 1536 (camera-1); verified in the emulator lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores, and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values; verified in the emulator lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys; verified in the emulator lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen. On a camera: not run.

#### `set_camera_user_info`

```python
camprim.set_camera_user_info(link: Transport, info: InfoId, value: int) -> int
```

Write a setting's stored value; return the value the camera answered.

Together with `app Set_CameraInfo`, to make a change act like a menu change. Prefer `camrecipes.set_setting`, which writes both values and checks them.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: An id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode).
- `value`: A value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros.

Returns: `value:`: the value written, read back from the stored value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> set_camera_user_info(link, 447, 1)
1
```

Camera: `app Set_CameraUserInfo <setting>`: Writes the stored (user) value of the setting; the GUI writes both values (lab diff of a live control ISO change), and with both set the ISO survived a mode change. Evidence: verified in the emulator lab 2026-12-07: every value of `settings` for 6 and 447, set and read back; verified in the emulator lab 2026-12-08 (iso-low-4, the P state): ids 111 (2, 100), 363, 406, 414-424, 469, 448 and 449 (0, 1), each value set and read back in both stores, and the GUI writing 111 100 and 363 1 (Picture Mode ART1), 111 101 and 363 0 (ART2), 406 1 (ART BKT On) and 414 0 (ART BKT, Pop Art Off) in a menu diff of the 701 user values; verified in the emulator lab 2026-12-08 (runner-2, by the card runner's set operation, which calls the same setter): ids 2 (0, 170), 9 (0, 1), 85 (17, 31), 384 (0, 2), 385 (0, 1), 442 (0, 1) and 111 (101), each set in both stores and read back, kept by a Myset, and the camera started again with them stored; 2 170, 85 31, 384 2 and 385 1 are values the GUI wrote by keys; verified in the emulator lab 2026-12-08 (armed-1, Disable IBIS, typed on the lab's console in the PC sub-app after a plug): 448 2 set and read back in both stores, kept by the power-off of a pull, and the camera started again with it stored, started one run at its first live view and read 1 in both stores after it; with 448 = 2 the row shows no value and its picker opens on Off; 82 0 and 82 255 set and read back in both stores, the camera started again with 82 = 0 stored, and a plug then went to Storage with no selection screen. On a camera: not run.

#### `app_key`

```python
camprim.app_key(link: Transport, letter: AppKey) -> None
```

Post one of the application's factory key letters.

Walk a menu path in a lab script. Over USB Storage the camera ignored it (camera-1, 2026-12-07: MENU twice, no change on the monitor).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `letter`: Which line to send: 'o' sends `app key o` (posts the OK key press and release (key 0x04) through 0x7E880EFF); 'u' sends `app key u` (posts the up key press and release (key 0x05) through 0x7E880EFF); 'd' sends `app key d` (posts the down key press and release (key 0x06) through 0x7E880EFF); 'l' sends `app key l` (posts the left key press and release (key 0x07) through 0x7E880EFF); 'r' sends `app key r` (posts the right key press and release (key 0x08) through 0x7E880EFF); 'm' sends `app key m` (posts the MENU key press and release (key 0x89) through 0x7E880EFF); 'i' sends `app key i` (posts the INFO key press and release (key 0x1205) through 0x7E880EFF); 'zd' sends `app key zd` (posts the Fn (help: ZOOMDOWN; the SDK table names key 0x0B CUSTOM_KEY) key press and release (key 0x0B) through 0x7E880EFF).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> app_key(link, 'o')
```

Camera: `app key o`: Posts the OK key press and release (key 0x04) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key and the same screen. `app key u`: Posts the up key press and release (key 0x05) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. `app key d`: Posts the down key press and release (key 0x06) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. `app key l`: Posts the left key press and release (key 0x07) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. `app key r`: Posts the right key press and release (key 0x08) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key. `app key m`: Posts the MENU key press and release (key 0x89) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key and the same screen. `app key i`: Posts the INFO key press and release (key 0x1205) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key and the same screen. `app key zd`: Posts the Fn (help: ZOOMDOWN; the SDK table names key 0x0B CUSTOM_KEY) key press and release (key 0x0B) through 0x7E880EFF. Evidence: verified in the emulator lab: same call at 0x7E880F0C as the hand key.

#### `getmodeinfo`

```python
camprim.getmodeinfo(link: Transport) -> dict[InfoId, tuple[int, ...]]
```

The settings table: info id -> (current, stored, bank 0, bank 1, unknown).

The settings snapshot: `epm2mod camera snapshot` sends it. A diff of two dumps names the id a menu action changed. Prefer `camrecipes.snapshot_settings`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `@S`: start of the table. `@D<id>`: the info id, 0 to 1034 (736 rows). `column 1`: current value: what the camera uses now; `app Set_CameraInfo` and the menus write it. `column 2`: stored value: what a mode change brings back; `app Set_CameraUserInfo` and the menus write it. `column 3`: bank 0 copy in flash: a bank save (mode change, power-off, Myset save) copies the stored value here for ids that the current mode's bank list puts in bank 0. `column 4`: bank 1 copy in flash: the same for ids in bank 1 (scene, ART and some P/A/S/M groups). `column 5`: always 0 so far; meaning unknown. `@E`: end of the table; a snapshot without it is cut.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> getmodeinfo(link)
```

Camera: `app tool getmodeinfo`: Prints @D<id>,<cur>,... for all 736 info ids (about 12 KiB): a settings snapshot. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 13,115 B, 736 ids of console text, card writes 0.

#### `getmodeconf`

```python
camprim.getmodeconf(link: Transport) -> dict[InfoId, tuple[int, ...]]
```

The mode configuration: info id -> two numbers of unknown meaning.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `@S, @E`: start and end. `@D<id>,<a>,<b>`: an info id and two numbers; meaning unknown (camera: 40,0,2 and 692,25,4).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The load code of each prm store (meaning unknown).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `one line per store`: a code per store (FlD, ElR, BlD, MlR on the camera); meaning unknown.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

A factory debug dump of a task's state (`take dbginfo`, `cam mem` ...).

Read the capture sequence's state and history after an action.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `what`: Which line to send: 'take dbginfo' sends `take dbginfo` (prints the take sequence state: state, history, takerdy, takepic, recview, live bulb); 'cam dbginfo' sends `cam dbginfo` (prints cam module state: status, power count, still phases, frame sync); 'cam mem' sends `cam mem` (prints the camera task memory pools (small and large block use)); 'rec dbginfo' sends `rec dbginfo` (prints the record threads (id, address, state) and the main, prepro, image, view, ext, file, sound states); 'play info' sends `play info` (prints the play frame table (id, picture number, names)); 'lens data lens' sends `lens data lens` (no value: prints the list of values; value 0-255 prints that block of the lens or adapter data from the driver's RAM copy (255 all)); 'exp info' sends `exp info` (prints take_expose state (state, live view, mode, clip, multi)); 'ui key okey' sends `ui key okey` (prints key matrix state); 'file dbginfo' sends `file dbginfo` (prints file system queues (fileclbk jobs: card write busy), memory blocks, the SD controller); 'mec info' sends `mec info` (prints shutter client, counters, event semaphores).

Returns: For 'take dbginfo': `--takeseq--, --takerdy--, --takepic--, record view, live bulb`: the capture sequence's internal state; the meaning of most fields is unknown. For 'cam dbginfo': `-[file.c]- blocks`: the camera module's internal state per source file, for example `Status [00](IDLE)`; most fields unknown. For 'cam mem': `Used Block, Used Block Max Num`: blocks in use now and at most, per pool (Small, Large). `Used Block Size, Used Block Max Size`: block size in use now and at most. `Area Size / Used Size`: pool size (Small) or bytes in use (Large). For 'rec dbginfo': `TH rows`: the record module's 30 threads; field meanings unknown. `state blocks`: main, prepro, image, view, ext, file and sound states; unknown. For 'play info': `id, x, y, rx, ry, px, py`: a playback frame's id and positions. `flag`: frame flags (unknown). `picno`: picture number. `pname, oname`: names (unknown). For 'lens data lens': `usage text`: the block numbers 0 to 33 and their names (LENS_INFO_STATE ...); the line with a number is not sent. For 'exp info': `--take_expose--, --g_take_expose--`: exposure state of the capture (state, live_view, timer_flag ...); most fields unknown. For 'ui key okey': `ui_key NAME event`: the state of a switch (LpSw, Powr, MdDi, MdaC ...). `key_matrix_*`: raw key matrix registers. For 'file dbginfo': `==== name ==== blocks`: the file system's callback job, memory pools, sector semaphore and SD interface state; field meanings mostly unknown. For 'mec info': `--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--`: the mechanical shutter driver's state; most fields unknown.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> debug_dump(link, 'take dbginfo')
Dump(lines=('--takeseq--', 'state\t\t 00000000', 'ev_mask\t\t 00000007', 'history\t\t<14 >14 <19 ...
```

Camera: `take dbginfo`: Prints the take sequence state: state, history, takerdy, takepic, recview, live bulb. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 1,066 B of console text, card writes 0. `cam dbginfo`: Prints cam module state: status, power count, still phases, frame sync. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 7,161 B of console text, card writes 0. `cam mem`: Prints the camera task memory pools (small and large block use). Evidence: verified in the emulator lab 2026-12-07 s10: 361 B, card writes 0. `rec dbginfo`: Prints the record threads (id, address, state) and the main, prepro, image, view, ext, file, sound states. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 1,937 B of console text, card writes 0. `play info`: Prints the play frame table (id, picture number, names). Evidence: verified in the emulator lab. `lens data lens`: No value: prints the list of values; value 0-255 prints that block of the lens or adapter data from the driver's RAM copy (255 all). Evidence: verified in the emulator lab 2026-12-07 s10: without a value it prints the usage text and the block list; card writes 0. `exp info`: Prints take_expose state (state, live view, mode, clip, multi). Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 359 B of console text, card writes 0. `ui key okey`: Prints key matrix state. Evidence: verified in the emulator lab. `file dbginfo`: Prints file system queues (fileclbk jobs: card write busy), memory blocks, the SD controller. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 1,773 B of console text, card writes 0. `mec info`: Prints shutter client, counters, event semaphores. Evidence: verified in the emulator lab.

#### `play_dbglv`

```python
camprim.play_dbglv(link: Transport) -> DebugLevels
```

The playback debug level and dump level.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `DbgLv:`: playback debug level. `DumpLv:`: playback dump level.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> play_dbglv(link)
DebugLevels(debug=0, dump=0)
```

Camera: `play dbglv`: Without arguments prints the levels; with them sets them. Evidence: verified in the emulator lab.

#### `timed_shell`

```python
camprim.timed_shell(link: Transport, line: str, timeout: float) -> str
```

`link.shell(line)` from a thread, at most `timeout` s.

Use it for a line that can hang the camera's USB handler, such as `mov exec`: the call returns or raises after `timeout` s instead of blocking for ever. For any other line call the primitive.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `line`: One allow-list line, sent as is.
- `timeout`: The longest wait for the answer, in seconds.

Returns: The camera's answer text.

Errors:

- `UnavailableError`: no answer in time (the camera answers no USB operation until it is switched off), or as the link.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.

Example:

```python
>>> timed_shell(link, "mov exec 1", LINE_WAIT)
'mov_dbg_exec \n 00000001\n...'
```

Camera: ADJ op 0x902B sub-op 15 (the shell line), from a helper thread. A line that never answered: camera 2026-12-12, movx2 (`mov exec 1` 0.3 s after an end).

#### `mov_exec`

```python
camprim.mov_exec(link: Transport, n: Literal[1, 2], timeout: float | None = None) -> MovReply
```

Post MOV_CMD_RECORD_START (1) or MOV_CMD_RECORD_END (2) to the movie task, waiting at most `timeout` s (default `LINE_WAIT`).

It does not check the movie task's state: a command sent in a state that does not take it never answers. Use `camrecipes.start_recording` and `camrecipes.stop_recording`.

The movie task's own start and end, below the GUI. Use the recipes: a start sent outside state 2, or an end outside state 6 or 10, never answers, and the camera then answers no other USB operation.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `n`: 1 sends `mov exec 1` (MOV_CMD_RECORD_START); 2 sends `mov exec 2` (MOV_CMD_RECORD_END).
- `timeout`: The longest wait for the answer, in seconds; None for `LINE_WAIT` (15 s).

Returns: `MovReply`: the command the movie task took (MOV_CMD_RECORD_START or MOV_CMD_RECORD_END, None when the answer names none) and the answer's text.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> mov_exec(link, 1).command
'MOV_CMD_RECORD_START'
```

Camera: `mov exec` 0x7E6D1A9B posts the command to MOV_TASK (0x7E6DDA43 at 0x7E6D1B2E) and waits for its answer with no time limit (0x7E506A9A). Verified on the camera 2026-12-12: movx1 (start), movx3 (the two ends), movx2 (a start 0.3 s after an end never answered).

#### `mov_through`

```python
camprim.mov_through(link: Transport) -> ThroughFlags
```

The movie live view's start flag and running flag.

Read before and during a recording to see which movie task state a recording needs.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `ucStateThroughStart`: the movie live-view start flag; 0 in the lab (no live view). `ucStateThroughNormal`: the movie live-view running flag; 0 in the lab.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> mov_through(link)
ThroughFlags(start=0, running=0)
```

Camera: `mov through`: Prints MOV_TASK's movie live-view flags ucStateThroughStart and ucStateThroughNormal (`mov` table 0x7E732784, handler 0x7E6CA89B). Evidence: verified in the emulator lab 2026-12-12 on usb-tools-5: answered twice, `app show hist` answered after it, card writes 0.

#### `lens_confdata`

```python
camprim.lens_confdata(link: Transport, part: Literal['lens', 'adapter']) -> LensInfo
```

The mounted lens's or adapter's identity.

Read which lens is mounted: id, serial number and lens firmware. Prefer `camrecipes.read_lens` for the lens.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `part`: Which line to send: 'lens' sends `lens confdata lens` (prints configuration data); 'adapter' sends `lens confdata adapter` (prints the adapter configuration data).

Returns: For 'lens': `id`: the lens identity; all 0 with no lens. `serial_number`: the lens serial number; empty with no lens. `firm_version`: the lens firmware, 1004 = 1.004 (inferred). For 'adapter': `id`: the adapter identity; all 0 with none. `serial_number`: empty with none. `firm_version`: 0 with none.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> lens_confdata(link, 'lens')
LensInfo(id=(0, 0, 14, 10, 0, 0), serial='ABJG27304', firmware=1004)
```

Camera: `lens confdata lens`: Prints configuration data. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 adapter too. `lens confdata adapter`: Prints the adapter configuration data. Evidence: verified in the emulator lab 2026-12-07 s10.

#### `lens_switch`

```python
camprim.lens_switch(link: Transport, name: LensSwitch) -> int
```

A lens driver word: focus limit switch, LLPSW, lens power or polling (1 while polling).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `name`: Which line to send: 'fcslimitsw' sends `lens fcslimitsw` (focus limit switch); 'llpsw' sends `lens llpsw` (LLPSW state); 'pow' sends `lens pow` (lens power state); 'polling' sends `lens polling` (polling state).

Returns: For 'fcslimitsw': `FOCUS LIMIT SW :`: the lens focus limit switch state; values unknown. For 'llpsw': `LLPSW :`: a lens switch state; meaning unknown. For 'pow': `LENS POW :`: lens power state; 0 seen with power on (meaning of values unknown). For 'polling': `LENS POLLING :`: 1 while the camera polls the lens (inferred).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

What switched the camera on (0x0C seen over USB; meaning of the values unknown).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `key_poweron_factor =`: what switched the camera on; values unknown (0x0C seen over USB).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The battery voltage as raw 16-bit and 8-bit ADC readings (not volts).

Note the battery before a long test. Prefer `camrecipes.read_battery`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `vbat16`: battery voltage, raw 16-bit ADC reading, not volts. `vbat8`: the same as an 8-bit reading.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> pwr_vbat(link)
BatteryAdc(adc16=820, adc8=205)
```

Camera: `pwr vbat`: Battery voltage (ADC). Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 55 B of console text, card writes 0.

#### `pwr`

```python
camprim.pwr(link: Transport, name: PwrWord) -> int
```

A power word: `vac` and `tmp` raw ADC, `get_src` the source (0x200 battery), `level` percent.

Prefer `camrecipes.read_battery`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `name`: Which line to send: 'vac' sends `pwr vac` (AC voltage); 'tmp' sends `pwr tmp` (temperature ADC); 'get_src' sends `pwr get_src` (power source); 'level' sends `pwr level` (battery level).

Returns: For 'vac': `vac :`: raw ADC reading of the supply; not volts. For 'tmp': `tmp :`: raw temperature ADC reading; unit unknown. For 'get_src': `src :`: the power source: 0x200 battery (camera), 0x100 in the lab. For 'level': `Level :`: battery level in percent, 0x64 = 100.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> pwr(link, 'vac')
820
```

Camera: `pwr vac`: AC voltage. Evidence: verified in the emulator lab. `pwr tmp`: Temperature ADC. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 32 B of console text, card writes 0. `pwr get_src`: Power source. Evidence: verified in the emulator lab. `pwr level`: Battery level. Evidence: verified in the emulator lab; verified in the emulator lab 2026-12-07 s10 (fresh boot): 36 B of console text, card writes 0.

#### `pwr_pbhtmp`

```python
camprim.pwr_pbhtmp(link: Transport) -> int | None
```

The battery holder temperature; None on this body, which has no such sensor.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `no tmp`: this body has no grip temperature sensor.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The shell's working folder, for example `sd:`.

Check the folder before `file memdump`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `device and folder`: for example `sd:`.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_pwd(link)
'sd:'
```

Camera: `file pwd`: Prints the shell working folder. Evidence: verified in the emulator lab.

#### `file_cd_root`

```python
camprim.file_cd_root(link: Transport) -> str
```

Change the shell's folder to the card's root; return the new folder (`sd: /`).

Before `file memdump`, which writes into this folder.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `device and folder`: the new folder, `sd: /`.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_cd_root(link)
'sd: /'
```

Camera: `file cd /`: Changes the shell working folder to the card's root. Evidence: verified in the emulator lab; verified on the camera 2026-12-07 (camera-2); only `/` ran, and memdump writes into this folder.

#### `file_ls`

```python
camprim.file_ls(link: Transport) -> tuple[FileEntry, ...]
```

The entries of the shell's folder.

Read the card's files and the newest file name; find EPM2MEM.BIN's cluster after a memdump.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `attr`: FAT attributes: 0x10 folder, 0x20 file, 0x02 hidden. `cluster`: first cluster (for `file rawread -c`). `size`: file size (folders show the cluster size). `YYYY/MM/DD HH:MM:SS`: the modification time. `name`: the entry name, `/` after a folder. `status =`: 0x0000 when the listing worked.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_ls(link)
(FileEntry(attr=16, cluster=9, size=262144, time='2026/11/12  5:59:48', name='DCIM/'), FileEntry ...
```

Camera: `file ls -l`: Lists the folder (name, cluster, size, date): the card file count and the last file name. Evidence: verified in the emulator lab.

#### `file_rawread`

```python
camprim.file_rawread(link: Transport, lba: int) -> Sector
```

One 512-byte card sector.

Read a card sector without the computer, for example sector 0.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `lba`: A sector number of the card, up to 10 digits; past the card's end the lab answered a status code and wrote nothing.

Returns: `status =`: 0x0000 when the sector was read. `32 rows`: the first 512 bytes of the sector.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_rawread(link, 0)
Sector(status=0, lba=None, data=b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x ...
```

Camera: `file rawread <lba>`: Prints one 512-byte sector in hex, by LBA or by cluster and sector (prints the LBA). Evidence: verified in the emulator lab 2026-12-07 s10: LBA 0 (the MBR) and -c 2 0, -c 3334 0; card writes 0.

#### `file_rawread_cluster`

```python
camprim.file_rawread_cluster(link: Transport, cluster: int, sector: int) -> Sector
```

Sector `sector` (0 to 7) of cluster `cluster`.

Read back the file `file memdump` wrote, so the transcript holds the bytes. Prefer `camrecipes.dump_memory`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `cluster`: A cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab answered a status code or read a sector of the file system, and wrote nothing.
- `sector`: 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's cluster equal the image).

Returns: `LBA:`: the sector number of the cluster's sector. `status =`: 0x0000 when read. `32 rows`: the 512 bytes of the sector.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Write `length` bytes of block 0's RAM from `address` to EPM2MEM.BIN in the shell's folder; the status.

Read memory on the camera: dump, then `file ls -l` and `file rawread -c` to bring the bytes back over USB. Once per run. Prefer `camrecipes.dump_memory`, which also reads the file back.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: The range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0.
- `length`: 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab).

Returns: `status =`: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_memdump(link, 0x7e47b368, 256)
```

Camera: `file memdump EPM2MEM.BIN <memaddr> <memlen>`: Writes LEN bytes of memory from (ADR & 0x1FFFFFFF) | 0xA0000000 (the uncached alias) to NAME (8.3) in the shell's folder; whole sectors are written, the file size is LEN; an existing NAME is replaced. Evidence: verified in the firmware code 0x7E5C3415; verified in the emulator lab 2026-12-07 s10: 256 B of 0x7E47B368 equal the image and lab RAM; a failed write (status 0x1418, seen on a second card write in one boot) removed the file of that name.

#### `file_memdump_grab`

```python
camprim.file_memdump_grab(link: Transport, grab: int, part: GrabPart) -> int
```

Write part `part` of screen grab `grab` (1 to 9) to the card; the status. Card scripts only: over the USB cable the guard refuses it.

A screen grab from a camera script while a menu shows: the project's grab-to-PNG tool turns parts A and B into a PNG.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `grab`: 1 to 9: the number of the screen grab in the file name; the address and the length are fixed.
- `part`: Which line to send: 'A' sends `file memdump EPM2S<grab>A.BIN be1f4200 2150400` (writes the display planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes a page) and of the two 4-bit planes (448 x 600 bytes a page), 0xBE1F4200 to 0xBE4011FF); 'B' sends `file memdump EPM2S<grab>B.BIN 605afaf4 1184` (writes the RAM copies of the 8-bit plane's palette (128 words) and of the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN); 'C' sends `file memdump EPM2S<grab>C.BIN 605d7d48 408` (writes the play buffer table (17 records of 24 bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN); 'D' sends `file memdump EPM2S<grab>D.BIN be016000 883200` (writes the memory area MENU_BG to EPM2S<grab>D.BIN: the buffer a menu's background picture is decoded to (0xBE016000) and, from offset 0xAC840, the buffer the picture's JPEG file was read to); 'E' sends `file memdump EPM2S<grab>E.BIN bd73e000 3145728` (writes the two pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes a page) to EPM2S<grab>E.BIN); 'F' sends `file memdump EPM2S<grab>F.BIN 60505f40 512` (writes 512 bytes of the display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page the screen shows); 'G' sends `file memdump EPM2S<grab>G.BIN 6059a8b0 8192` (writes the RAM copy of the picture area's directory to EPM2S<grab>G.BIN: a 32-byte head, then one record of 16 bytes per ROM picture (flash address, length)); 'H' sends `file memdump EPM2S<grab>H.BIN 60515000 4096` (writes the memory manager's table of areas to EPM2S<grab>H.BIN: records of 52 bytes, each with an area's name, the address of its first buffer, a buffer's size, the number of buffers and the area's id); 'I' sends `file memdump EPM2S<grab>I.BIN b7636200 1048576` (writes 1 MiB from the first buffer of the memory area HIGH_ISO (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera playback's histogram display showed 0xB7636240, a 640 x 480 picture).

Returns: `status =`: 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> file_memdump_grab(link, 1, 'A')
```

Camera: `file memdump EPM2S<grab>A.BIN be1f4200 2150400`: Writes the display planes to EPM2S<grab>A.BIN in the card's root: two pages each of the 8-bit menu and icon plane (896 x 600 bytes a page) and of the two 4-bit planes (448 x 600 bytes a page), 0xBE1F4200 to 0xBE4011FF. Evidence: verified in the firmware code 0x7E5C3415 (one write request from the uncached alias, no length limit); verified in the emulator lab 2026-12-08: from a script of runner 2 on armed-2 (Disable IBIS) with the mode screen and two menus showing, 9 dumps in each of 3 runs gave status 0, and the PNG made from parts A and B equals the lab's own screenshot of that moment in every pixel; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>B.BIN 605afaf4 1184`: Writes the RAM copies of the 8-bit plane's palette (128 words) and of the shade plane's palette (16 words), each twice, to EPM2S<grab>B.BIN. Evidence: verified in the emulator lab 2026-12-08, as part A: the words equal the display controller's palette registers at each grab; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>C.BIN 605d7d48 408`: Writes the play buffer table (17 records of 24 bytes: size words and the address of each YC buffer) to EPM2S<grab>C.BIN. Evidence: verified in the emulator lab 2026-12-08: status 0, the table is all zero in the lab (no picture is played there); not run on a camera. `file memdump EPM2S<grab>D.BIN be016000 883200`: Writes the memory area MENU_BG to EPM2S<grab>D.BIN: the buffer a menu's background picture is decoded to (0xBE016000) and, from offset 0xAC840, the buffer the picture's JPEG file was read to. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the area's address and size are the memory table's (0x60515000), and the JPEG the lab's picture area held was complete at offset 0xAC840 after the load; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>E.BIN bd73e000 3145728`: Writes the two pages of the display's video plane (memory area Video, 1024 x 768 pixels of 2 bytes a page) to EPM2S<grab>E.BIN. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the display controller's register +0x3C names one of the two pages while the mode screen shows, and the picture is resized into it; the lab moves no pixel; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>F.BIN 60505f40 512`: Writes 512 bytes of the display driver's state to EPM2S<grab>F.BIN: the word at offset 0 is the address of the video page the screen shows. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; the word equals the display controller's register +0x3C after each of three picture loads; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at five stops of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>G.BIN 6059a8b0 8192`: Writes the RAM copy of the picture area's directory to EPM2S<grab>G.BIN: a 32-byte head, then one record of 16 bytes per ROM picture (flash address, length). Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at three stops of the mode screen, status 0 in each of 3 runs; verified in the firmware code 0x7E674DF5 (the copy from flash 0x41040000) and 0x7E6753CC (the reader); verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>H.BIN 60515000 4096`: Writes the memory manager's table of areas to EPM2S<grab>H.BIN: records of 52 bytes, each with an area's name, the address of its first buffer, a buffer's size, the number of buffers and the area's id. Evidence: verified in the emulator lab 2026-12-09: from the script modescreen-shot-1 of runner 2 on myset-panel-3 (Disable IBIS) at the mode screen, status 0 in each of 3 runs; the table's addresses of the areas Osd8, Osd16 and Osd256 are the display planes'; verified on the camera 2026-12-09 (the script myset-panel-4 on the build myset-panel-4, Disable IBIS): status 0 at one stop of the mode screen, and the card file has the length asked for. `file memdump EPM2S<grab>I.BIN b7636200 1048576`: Writes 1 MiB from the first buffer of the memory area HIGH_ISO (0xB7636200, buffers of 0x43C80 bytes) to EPM2S<grab>I.BIN: on the camera playback's histogram display showed 0xB7636240, a 640 x 480 picture. Evidence: verified on the camera 2026-12-11: part F of guide-shots run 1, stop 8, and run 2, stop 3 (playback's histogram display) names 0xB7636240; run 2's part I held the picture there, and the memory table (part H, release14 run 1) lists HIGH_ISO's first buffer at 0xB7636200, size 0x43C80, 71 buffers; verified in the emulator lab 2026-12-11: status 0 in a one-line probe script at live view, 3 runs, and the camera started again.

#### `damage_get`

```python
camprim.damage_get(link: Transport) -> int
```

The count of damage records the firmware keeps.

Check whether the camera recorded a fault.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `damage num:`: the count of recorded damage events (inferred from the name).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Each resource mode and its number.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `RES_MODE_* rows`: each resource mode and its number.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The command families of the shell.

The harmless first line: it proves the USB route works.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: `Usr commands:`: the 54 command family names.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

Print `word` (1 to 32 letters, digits, `_`, `.` or `-`); return the answer.

Put a marker into a transcript.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `word`: 1 to 32 letters, digits, `_`, `.` or `-`.

Returns: `the word`: the argument, unchanged.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> echo(link, 'marker')
'marker'
```

Camera: `echo <word>`: Prints its arguments (a marker in a transcript). Evidence: verified in the emulator lab.

#### `mcon_get_camera_info`

```python
camprim.mcon_get_camera_info(link: Transport, info: InfoId) -> int
```

A setting's value read through the mode controller.

The same reading as `app Get_CameraInfo`.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `info`: One of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists.

Returns: `value:`: the setting's value; its meaning is in the Settings table of the camera API reference.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The mode controller's camera state (`camera_get`) or its number of the shooting mode (`camera_get2`).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `which`: Which line to send: 'camera_get' sends `mcon if camera_get` (prints the mcon camera state (0 P, 1 after a mode change in the lab)); 'camera_get2' sends `mcon if camera_get2` (prints the shooting mode: 1 P, 2 A, 4 M (lab)).

Returns: For 'camera_get': `value:`: 0 in P at start, 1 after a mode change in the lab; meaning unknown. For 'camera_get2': `value:`: a mode number; meaning of each number unknown.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> mcon_camera_get(link, 'camera_get')
0
```

Camera: `mcon if camera_get`: Prints the mcon camera state (0 P, 1 after a mode change in the lab). Evidence: verified in the emulator lab. `mcon if camera_get2`: Prints the shooting mode: 1 P, 2 A, 4 M (lab). Evidence: verified in the emulator lab.

#### `sdk_api`

```python
camprim.sdk_api(link: Transport, query: SdkQuery, arguments: str = '') -> SdkReply
```

Call one SDK test wrapper (`query` from `sdk_queries`, `arguments` from `sdk_query_args`).

Read state through the camera's API; see the table of queries. Prefer `camrecipes.read_shutter_count` for l06.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `query`: One of 'l01', 'l04', 'l05', 'l06', 'l07', 'l08', 'A06', 'A07', 'A08', 'A12', 'A13', 'A20', 'A21', 'A22', 'A27', 'A29', 'A34', 'B02', 'B08', 'B22', 'B27', 'E01', 'F01', 'F02', 'F03', 'F06', 'F13', 'F19', 'F20', 'M03', 'M09', 'M12', 'M16', 'M17', 'M30', 'M35', 'M37', 'M39', 'M57', 'M71', 'M75', 'M77': one of `sdk_queries` (the table below).
- `arguments`: Only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none.

Returns: `Class::method`: the API method the query called, for example `Maintenance::getApiVersion`. `result`: the method's result code. `NAME value lines`: the values the method returns; `sdk api l06` gives API_MAINTENANCE_* counters in hex (RELEASE is the shutter count).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> sdk_api(link, 'A21')
SdkReply(method='CameraCommon::getModeDialState', values={}, words=('API_MODE_DIAL_P',))
```

Camera: `sdk api <query>`: The 636 SDK API wrappers; classes in the SDK API table of the camera shell guide. Evidence: verified in the emulator lab (NOTES 2).

#### `counters`

```python
camprim.counters(reply: SdkReply) -> dict[str, int]
```

The maintenance counters of `sdk api l06` by name (RELEASE is the shutter count).

Pass the reply of `sdk_api(link, "l06")`. `camrecipes.read_shutter_count` does both steps.

Arguments:

- `reply`: An `sdk api` reply (`SdkReply`), normally of query l06.

Returns: Counter name (without API_MAINTENANCE_) -> count. RELEASE is the number of pictures taken.

Example:

```python
>>> counters(sdk_api(link, "l06"))["RELEASE"]
13214
```

Camera: Maintenance counters of `sdk api l06` (API_MAINTENANCE_*); camera 2026-12-07 and every release run.

#### `peek`

```python
camprim.peek(link: Transport, address: Address, length: int) -> bytes
```

`length` bytes of camera RAM from `address` (uncached view, even address, at most 2 MiB).

The raw read under every memory word below. Use a named word function when one exists; use peek for stream and page data. The link checks the range before it sends.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: Where to start, in the uncached view (0xA0000000 and up); even.
- `length`: How many bytes, 2 to `camlink.PEEK_MAX`.

Returns: The bytes read, `length` of them.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> peek(link, MOV_STATE, 4)
b'\x02\x00\x00\x00'
```

Camera: The project's PTP operation peek (`camlink.PEEK`) in the usb-tools builds; camera 2026-12-11 (the live view stream) and 2026-12-12.

#### `live`

```python
camprim.live(link: Transport, mode: LiveMode) -> int
```

Send 0x9487 live with `mode`; return the camera's answer code.

Starts or ends the camera's PC shooting session. `camlive.start_session` sends the right mode; call it yourself only to open or close a session by hand.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `mode`: The session mode (`LiveMode`): SHOOT, the WRITES_OFF variants, OPEN_ONLY or END_SESSION.

Returns: The camera's PTP answer code; 0x2001 is OK.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The 32-bit word at `address`.

Reads one little-endian 32-bit word with one peek. The state words below use it.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).
- `address`: The word's address, in the uncached view, a multiple of 2.

Returns: The word's value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> word(link, MOV_STATE)
2
```

Camera: One `peek` of 4 bytes; camera 2026-12-12.

#### `mov_task_state`

```python
camprim.mov_task_state(link: Transport) -> int
```

MOV_TASK's state number.

2 ready (movie live view), 5 starting, 6 recording, 10 ending, 11 back to ready. A movie start goes only in 2 and a first end only in 6; `camrecipes.movie_ready` and `stop_recording` check it for you.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The state number.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

MOV_TASK's state function.

The function MOV_TASK runs in its state. Read it with the state number: a command is sent only when both agree (`MOV_FN_READY` with 2, `MOV_FN_RECORDING` with 6, `MOV_ENDED` with 10).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The function's address, for example 0x7E6C48D0 (ready).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The words of `STOP_WORDS`, by name.

Read when a recording stopped by itself, to tell an error, a buffer overflow and the time limit apart.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: Name -> word for each of `STOP_WORDS`: MOVREC's function and state, its stop cause (3 error, 4 buffer overflow, 5 time limit) and the AVSCA stop word (1 after an error, overflow or stop).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> movrec_stop_words(link)["MOVREC stop cause (byte 0)"]  # 5: the time limit
```

Camera: 0x605B1F48/4C, 0x602ADFF4 (set at 0x7E6EED69, 0x7E6EED7D, 0x7E6EE006) and 0x60730810 (0x7E6D8900); read and said on the camera 2026-12-12.

#### `gui_state`

```python
camprim.gui_state(link: Transport) -> int
```

The camera's GUI state.

Tells which screen the camera shows: 0x5000 live view at start-up, 0x5100 still live view, 0x5101 focusing, 0x5300 live view while it shoots for the PC, 0x5302 saving a photo taken during a recording, 0x6003 the USB screen. `camrecipes.return_to_live_view` brings it back to live view.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The 16-bit GUI state.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

True while the camera writes a photo to the card (`MEDIA_WRITING`).

Send nothing but peeks while it is True: a card scan or a movie line during a photo's save froze the camera. `camrecipes.wait_card_idle` waits it out for you.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: True while the camera writes a photo to the card.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The media state the movie start check reads: the override when it is set, else the card's (0xF000 ready).

A movie starts only at 0xF000 (card ready). `camh264` reads it before a start to report a missing or full card.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The media state: 0xF000 ready; 0x1001 no card.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The recorder's frame limit (frames; 47850 on the camera, 2026-12-11).

The number of frames after which the recorder stops by itself; `camh264` restarts before it.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The frame limit (47850 on the camera).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The card-write switch word: 0 off, else 1 + the movie writes skipped.

Shows whether the usb-tools build skips the movie's card writes (live 0x101 and 0x102 switch it on).

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: 0 when the movie is written to the card, else 1 + the number of movie writes skipped.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The pool table's word that holds the H.264 stream's start (0 until a recording made it).

Where `camh264` finds the H.264 stream. It is 0 until the first recording of the session starts.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The stream's start address, or 0.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> stream_address(link)  # 0 before the first recording of the session
```

Camera: Pool table entry 89 "AV middle Work", `RING_ENTRY` 0xA05B25A4; camera 2026-12-11.

#### `shown_page`

```python
camprim.shown_page(link: Transport) -> int
```

The address of the video page the display shows.

`camlive` reads the page at this address to show the live view without a recording.

Arguments:

- `link`: The open camera link (`camlink.open_shell` or `camlink.open_link`).

Returns: The address of the video page shown.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> shown_page(link) in camlive.PAGES  # False with the LCD off
```

Camera: `SHOWN` 0xA0505F40 (uncached 0x60505F40); camera 2026-12-11.

#### `find_samples`

```python
camprim.find_samples(peek: Callable[[int, int], bytes]) -> int
```

Return the address of the video encoder's first sample object, found in the framework heap.

Finds where the encoder keeps its 60 video samples, so that `video_samples` can read the frames' places in one peek. Call it after a recording started.

Arguments:

- `peek`: A reader of camera RAM, `link.peek` or a test fake: (address, length) -> bytes.

Returns: The address of the first video sample object.

Errors:

- `UnavailableError`: when the heap holds no row of 60 video samples (the camera does not record).
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.

Example:

```python
>>> first = find_samples(link.peek)  # after a recording started
```

Camera: The framework heap `HEAP` 0xA02C02A0 (FUN_7eec5f4a) and the sample class 0x7F02FDA8; camera 2026-12-11 (87 samples on the heap while recording).

#### `sample_row`

```python
camprim.sample_row(peek: Callable[[int, int], bytes], first: int) -> bool
```

True when `first` still starts `VIDEO_SAMPLES` video sample objects (their class words), in one peek.

Checks that an address found earlier still holds the samples, before `video_samples` trusts it.

Arguments:

- `peek`: A reader of camera RAM, `link.peek` or a test fake: (address, length) -> bytes.
- `first`: The address from `find_samples`.

Returns: True when `VIDEO_SAMPLES` sample objects still start there.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> sample_row(link.peek, first)
True
```

Camera: The sample class word 0x7F02FDA8 of each object, one peek; camera 2026-12-11.

#### `video_samples`

```python
camprim.video_samples(peek: Callable[[int, int], bytes], first: int) -> dict[int, VideoSample]
```

Frame number -> its sample, from one `peek` (`link.peek`) of the 60 samples from `first`.

Gives each frame's place in the stream, so that `camh264` can cut the stream into frames.

Arguments:

- `peek`: A reader of camera RAM, `link.peek` or a test fake: (address, length) -> bytes.
- `first`: The address from `find_samples`.

Returns: Frame number -> `VideoSample` (start address, byte count + 1 while in flight, in-flight flag).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> for frame, sample in video_samples(link.peek, first).items(): ...
```

Camera: Fields +0x50, +0x58, +0x64 and +0x68 of each sample object; camera 2026-12-11.

### Layer 2, `camrecipes`

#### `movie_ready`

```python
camrecipes.movie_ready(cam: Cam, wait_for: float = 10.0) -> bool
```

True once MOV_TASK is in state 2 with the ready function, looked at every `POLL` for `wait_for`.

Use it before you send a movie start yourself; `send_start` already calls it.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `wait_for`: The longest wait, in seconds.

Returns: True when MOV_TASK is ready; False after `wait_for` (the state and function are said).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

MOV_TASK's state once it is not 5 (starting), or 5 after `wait_for`.

A first end in state 5 is held by MOV_TASK and never answers, so a stop waits for this first.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `wait_for`: The longest wait, in seconds.

Returns: MOV_TASK's state number once it is not 5, or 5 after the wait.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

Send the movie task's start once it is ready (`movie_ready`); None when the allow-list refused it.

Use `start_recording` unless you need the camera's answer text. It waits for MOV_TASK, for the card and for a photo's save, then sends `mov exec 1`.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The movie task's answer (`MovReply`), or None when the allow-list refused the line.

Errors:

- `NotInLiveView`: the camera is not in live view.
- `RecordingNotReady`: MOV_TASK was not ready (state 2 with `MOV_FN_READY`) within `MOV_READY_WAIT` s.
- `UnavailableError`: as the link, or when the line gets no answer in `camprim.LINE_WAIT` s.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.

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

Start a movie recording with the movie task's own command; True when the movie task took it.

Proof: camera 2026-12-12 (movx1, c4314440).

The start for a recording you control from the PC; it is below the GUI, so no menu or movie button state is needed. Do not take a photo while it runs: end it first.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: True when the movie task took the start.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.
- `NotInLiveView`: the camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent.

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

The stock stop's second end: sent once MOV_TASK waits for it in state 10 with `MOV_ENDED`; True once MOV_TASK is ready again.

Part of `stop_recording`; call it alone only when MOV_TASK waits in state 10 after a first end.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: True when the end was taken and MOV_TASK is ready again.

Errors:

- `RecordingNotReady`: MOV_TASK did not wait for the second end within `MOV_READY_WAIT` s.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s.
- `UnavailableError`: the link failed or the camera did not answer.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.

Example:

```python
>>> second_end(cam)
True
```

Camera: The stock stop's second RECORD_END (0x7E6C576B, 0x7E6C5797); camera 2026-12-12, movx3.

#### `stop_recording`

```python
camrecipes.stop_recording(cam: Cam) -> bool
```

End a recording as the stock stop does: the first end in state 6 with the recording function (after waiting out state 5), then `second_end`. True when both ends were taken and MOV_TASK is ready again.

Proof: camera 2026-12-12 (movx3, 7fcbf8d3).

The stop for a recording that `start_recording` started. It sends both ends that the stock stop sends; one end alone leaves MOV_TASK waiting in state 10.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: True when both ends were taken and MOV_TASK is ready again; False when the camera answered an end without taking it.

Errors:

- `RecordingNotReady`: MOV_TASK is not recording (state 6 with `MOV_FN_RECORDING`), or it did not wait for the second end.
- `UnavailableError`: the link failed or the camera did not answer.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.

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

Before a start after the encoder stopped by itself: run what is left of the stock end, so that MOV_TASK is in state 2.

Call it before a start when a recording stopped by itself: MOV_TASK may still record or wait for a second end. `start_after_stop` calls it.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Errors:

- `UnavailableError`: the link failed or the camera did not answer.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.
- `RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent.

Example:

```python
>>> finish_end(cam)
```

Camera: `MOV_STATE` and `MOV_CONTEXT`, then `mov exec 2` when needed; camera 2026-12-12, movx4.

#### `start_after_stop`

```python
camrecipes.start_after_stop(cam: Cam) -> bool
```

Start a recording after one ended (by itself or by a stop): finish its end, start, and when MOVREC still ran the old recording (after a photo), end it as the stock stop does and start again. True when started.

Proof: camera 2026-12-12 (movx4).

Use it for every start after the first one of a session, including after a photo.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: True when the new recording started.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.
- `NotInLiveView`: the camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent.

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

End the recording and start a new one (a new movie file): `stop_recording`, then `start_after_stop` at once. After both ends MOV_TASK is in state 2 and the encoder has stopped, so there is nothing to wait out. After a failed end nothing more is sent.

Proof: camera 2026-12-12 (run1000: a restart every 600 s; run1100: the start at once after both ends).

Use it to start a new movie file before the camera's own limit ends the recording.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Errors:

- `StartError`: the end or the start was not taken.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.
- `CardBusy`: the camera still wrote to the card after `CARD_WAIT` s; the movie line was not sent.
- `PhotoPending`: a movie start within `PHOTO_WAIT` s of a photo whose save was not seen; nothing was sent.
- `NotInLiveView`: the camera is not in live view; nothing was sent.
- `RecordingNotReady`: MOV_TASK is not in the state the movie line needs; the line was not sent.

Example:

```python
>>> restart_segment(cam)
```

Camera: `mov exec` 2, 2, 1; camera 2026-12-12 (run1000: a restart every 600 s; run1100).

#### `stop_words`

```python
camrecipes.stop_words(cam: Cam) -> dict[str, int]
```

MOVREC's stop words and MOV_TASK's function and state, said in one line (when a recording stopped by itself).

Call it when a recording stopped by itself; the line it says tells why it stopped.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: Name -> word: the `camprim.STOP_WORDS` and MOV_TASK's function and state.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

The shell line of a key level (`camprim.ui_key`).

Use it to show or log the line that a key press sends.

Arguments:

- `press`: A key and its level: (`camprim.Key`, 0 pressed or 1 released).

Returns: The shell line, for example `ui key skey 257 0`.

Example:

```python
>>> key_line((Key.SHUTTER_FULL, 0))
'ui key skey 257 0'
```

Camera: None: it builds the text of `ui key skey`; it sends nothing.

#### `press_keys`

```python
camrecipes.press_keys(cam: Cam, presses: Iterable[KeyPress], gap: float = 0.25) -> list[str]
```

Send key levels `gap` s apart, never cut in half by Ctrl-C; return the answers.

Proof: camera 2026-12-12 (a photo during `camera live`).

The base of every key recipe. Use `focus`, `take_photo` or `press_movie_button` for those presses; use this for other keys (menu navigation).

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `presses`: The key levels to send in order, each (`camprim.Key`, 0 pressed or 1 released).
- `gap`: The time between two levels, in seconds.

Returns: The camera's answer to each level.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

A half press of the shutter button: the camera focuses.

The camera focuses as for a half press of the shutter button by hand.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The camera's answer to each of the two levels.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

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

A full press of the shutter button: the camera takes a photo, written to the card as usual.

Takes a photo as the shutter button does. During a recording started with `start_recording` it refuses: `camh264.Recorder.photo` ends that recording, takes the photo and starts it again.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The camera's answer to each of the four levels (half, full, release full, release half).

Errors:

- `NotInLiveView`: the camera is not in live view.
- `DirectRecordingActive`: a recording that this `Cam` started with `mov exec` still runs (MOV_TASK state 6 or 10): end it first (`camh264.Recorder.photo` does).
- `UnavailableError`: the link failed or the camera did not answer.
- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.

Example:

```python
>>> take_photo(cam)
['', '', '', '']
```

Camera: `ui key skey` 256 and 257; camera 2026-12-12 (photos during `camera live`; the hangs with `mov exec` recordings: teth6, movx6, mflag2).

#### `press_movie_button`

```python
camrecipes.press_movie_button(cam: Cam, why: str) -> None
```

Press and release the movie button as a hand does (0.5 s held); say each line and its answer.

Proof: camera 2026-12-11.

Starts or stops a recording as the movie button does. `camh264.Recorder` uses it by default.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `why`: A word for the said lines, such as "start" or "stop".

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> press_movie_button(cam, "start")
```

Camera: `ui key skey 4617` 0 and 1; camera 2026-12-11.

#### `return_to_live_view`

```python
camrecipes.return_to_live_view(cam: Cam, wait_for: float) -> int
```

Bring the camera to plain live view (a GUI state of `LIVE_VIEWS`) within `wait_for` s; return the state.

In `FOCUSING` a half press and its release end it; in `AFTER_SHOT` one movie press leaves it without recording (camera, MTP runs 2026-12-12).

Call it before a movie button press: a press in another screen does something else.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `wait_for`: The longest wait, in seconds.

Returns: The GUI state at the end: one of `LIVE_VIEWS`, or another state after the wait.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> hex(return_to_live_view(cam, 5.0))
'0x5300'
```

Camera: `camprim.GUI_STATE`; 0x5302 -> 0x5300 after a movie press with the cable in (camera MTP run 2026-12-12).

#### `read_setting`

```python
camrecipes.read_setting(cam: Cam, info: camprim.InfoId, stored: bool = False) -> int
```

A setting's current value, or its stored value. Proof: camera-1, 2026-12-07.

The way to read a setting. The value's meaning is in the settings table of the camera API reference.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `info`: The setting's info id (`camprim.InfoId`), one of the allow-list's `info_ids`.
- `stored`: True for the stored value (the one a mode change brings back), False for the current one.

Returns: The setting's value.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Write a setting as a menu change does (stored, then current) and read the stored value back.

Proof: camera, the arm scripts of every release run.

The way to change a setting: it writes both values as a menu change does and checks the result. Only the values the allow-list lists for the id, or a value read from this camera in this run, are sent.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `info`: The setting's info id (`camprim.InfoId`); it must be in the allow-list's `settings`.
- `value`: The value to write.

Returns: The stored value read back (equal to `value`).

Errors:

- `PermissionError`: a value that the allow-list does not list for `info` and that was not read in this run.
- `ReplyError`: the value read back differs.
- `UnavailableError`: the link failed or the camera did not answer.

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

Set USB Mode. Storage: the camera connects as a disk without its USB screen. Proof: camera 2026-12-11.

Choose how the camera connects at the next plug: Storage, MTP or Auto (it asks).

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `mode`: The USB Mode (`UsbMode`).

Returns: The stored value read back.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> set_usb_mode(cam, UsbMode.STORAGE)
0
```

Camera: Setting 82; Storage camera 2026-12-11; MTP = 4 set and read back on the camera 2026-12-12.

#### `enable_debug_log`

```python
camrecipes.enable_debug_log(cam: Cam) -> int
```

Switch the Debug Log On (setting 447); the log is written after the next power cycle. Proof: myset-panel-11.

Switch it on before a test whose Debug Log you want to read from the card.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The stored value read back (1).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The settings table: id -> (current, stored, bank 0, bank 1, unknown). Proof: camera 2026-12-07.

Take it before a test that changes settings, in an earlier connection than the restore.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: Info id -> (current, stored, bank 0, bank 1, unknown).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Write back the stored and current values (columns 2 and 1 of `saved`, a `snapshot_settings` table) of `ids`; each stored value is read back.

`guard` is the link's guard (`PtpTransport.guard`): it is told that the values were read from this camera, so it lets them be written back, as `recall` does in `camera run`. Only ids of `settings` in the allow-list can be written. Take the snapshot in an earlier connection: a restore straight after the reads in the same connection stopped with a stale status tag (camera 2026-12-11).

Puts back the settings a test changed, from a `snapshot_settings` table.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `saved`: A `snapshot_settings` table: info id -> (current, stored, ...).
- `ids`: The info ids to write back; each must be in the allow-list's `settings`.
- `guard`: The link's guard (`PtpTransport.guard`), told that these values came from this camera.

Errors:

- `PermissionError`: a value that the allow-list does not list for its id and that was not read in this run.
- `ReplyError`: the value read back differs.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> restore_settings(cam, saved, [InfoId(447)], link.guard)
```

Camera: The same Set lines as `set_setting`; run through `camera run` in the release runs; the stale status tag: camera 2026-12-11.

#### `read_battery`

```python
camrecipes.read_battery(cam: Cam) -> Battery
```

The battery level and voltage. Proof: camera 2026-12-07 (snapshot).

Check the battery before a long test.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: `Battery`: the level in percent and the raw 16-bit and 8-bit ADC readings.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The number of pictures the camera has taken (RELEASE of `sdk api l06`). Proof: every release run.

The number of pictures the camera has taken in its life.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The RELEASE counter.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

The mounted lens's identity. Proof: camera-3, 2026-12-07.

Tells which lens is mounted and its firmware.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: `LensInfo`: 6 id numbers (all 0 with no lens), the serial number and the firmware (1004 = 1.004).

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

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

Read `length` bytes of block 0's RAM from `address` through a card file: `file cd /`, `file memdump`, the file's cluster from `file ls -l`, then `file rawread -c` for each sector. Once per connection (the guard allows one memdump per run).

Proof: camera-2, 2026-12-07 (the camera shell guide, Dump a memory range).

Reads firmware memory over USB through a card file. Use it once per connection; prefer peek for RAM in the uncached view.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `address`: The start, in block 0's RAM (0x7E421020 to 0x7F1A0FE0).
- `length`: The byte count, one of the allow-list's `memdump.lengths`.

Returns: The bytes read.

Errors:

- `PermissionError`: a range or a length that the allow-list does not allow, or a second dump.
- `ReplyError`: a status other than 0 or no file of that size.
- `UnavailableError`: the link failed or the camera did not answer.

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

The firmware's build label (`EPM2Mod ...`), to check that a flash took. Proof: camera 2026-12-07.

Check that a flash took: the label names the build.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Returns: The build label, for example `EPM2Mod usb-tools-7`.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `ReplyError`: the answer did not parse.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> read_build_label(cam)
'EPM2Mod ...'
```

Camera: 82 bytes at `LABEL_AT` 0x7EBB2FFA through `dump_memory`; camera 2026-12-07.

#### `power_off`

```python
camrecipes.power_off(cam: Cam) -> None
```

Refuse: there is no clean power-off over USB (`CONNECTED_OFF`). Kept so callers get the reason.

Proof: boot lab 2026-12-12 and the camera runs named at `CONNECTED_OFF` (the power-off notes of the USB live view work).

Always raises: there is no clean power-off while the cable is in. Unplug the cable instead.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).

Errors:

- `StartError`: always.

Example:

```python
>>> power_off(cam)
Traceback (most recent call last):
...StartError: a camera connected over USB cannot be switched off by command ...
```

Camera: `app evstat 200000c`/`201000c` (the ON/OFF button's events): boot lab 2026-12-12; never sent over USB.

#### `wait_card_idle`

```python
camrecipes.wait_card_idle(cam: Cam, timeout: float = 15.0) -> bool
```

True once the camera does not write a photo to the card (`camprim.media_writing`), looked at with peek every `POLL` for at most `timeout` s; after a 1 it takes `CLEAR_READS` reads of 0 in a row. Nothing is sent to the shell meanwhile. False after `timeout` (said): the caller then sends nothing. The GUI state is not a condition yet: a `mov exec` start in GUI state 0x5302 worked (camera movx4), and whether the flag covers the whole save is still to be measured with a peek-only camera probe.

Why: on usb-tools-6 a card scan (objsync) and a `mov exec` sent while the camera saved a photo each left the camera frozen until its battery was pulled (camera 2026-12-12, teth6 and movx6).

Call it before anything other than a peek after a photo. The movie recipes call it for you.

Arguments:

- `cam`: The recipe context: the link, where lines are said, the wait and the clock (`Cam`).
- `timeout`: The longest wait, in seconds.

Returns: True when the card is idle; False after `timeout`.

Errors:

- `PermissionError`: the allow-list refused the line, the address or the value; nothing was sent.
- `UnavailableError`: the link failed or the camera did not answer.

Example:

```python
>>> wait_card_idle(cam)
True
```

Camera: `camprim.MEDIA_WRITING` 0xA02B0D08; camera mflag1 2026-12-12; the freezes: teth6 and movx6.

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
