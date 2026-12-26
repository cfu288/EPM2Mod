# Camera API reference

Olympus left a text command line, called a shell, inside the E-PM2's firmware. A program on your computer can send the shell a line such as `app Get_CameraInfo 6` and receive a line of text back, such as `value:0` for ISO Auto. Camera API is this project's name for that shell, the two script formats built on top of it, and the numbered settings that both read and write. You use it with `epm2mod`, the project's command-line tool, from a clone of the repository.

Olympus offers no way to control or read the camera from a computer, so without this shell every check means pressing buttons and reading the screen by hand. With this API, you can read the shutter count, battery, lens, and every setting, compare camera state before and after a firmware update, change settings, and run repeatable tests. The project's own tools, `epm2mod camera snapshot`, `epm2mod camera diff`, the camera scripts, and the release tests, all run on it.

Three ideas shape how you use it:

- **Three layers.** A shell command sends one line and gets one answer. A USB script (`epm2mod camera run`) sends shell lines over USB and checks the answers. A camera script (`.src`) can press keys and take pictures, played either on the camera from an SD card via the card runner or over USB in MTP mode via the cable runner.
- **Safety allowlist.** Some shell commands can format the card or erase flash memory, so the tools refuse any line not on a tested allowlist. The `Class` column in the command tables shows what each command changes.
- **Numbered settings.** Every setting has a number called its info id, such as `6` for ISO. The Settings table translates those numbers and values into menu names.

## First example

To try the API, put these two lines in a text file. Each `send` passes the rest of its line to the camera's shell:

```text
send app Get_CameraInfo 6
send sdk api l06
```

Run the script from your clone after completing the one-time setup in [camera-shell.md#set-up](../dev/camera-shell.md#set-up):

```bash
uv run epm2mod camera run /path/to/script.txt
```

The first answer is `value:0`, because ISO is info id `6` and `0` means Auto. In the second answer, `RELEASE` is the shutter count in hexadecimal.

## Which page to use

Use this page as a lookup table for exact command spellings, arguments, answers, script steps, and setting ids.

- [camera-shell.md](../dev/camera-shell.md) explains how to connect the camera, run `epm2mod camera`, and work within the safety rules, with sample answers.
- [camera-scripts.md](../dev/camera-scripts.md) teaches how to write, compile, and run your own card script on the camera.
- [testing.md#the-test-suite](../dev/testing.md#the-test-suite) covers the test cases, which check every feature on the camera over the cable.
- [recipes.md](../dev/recipes.md) gives ready-made command lines for common tasks.

## How to read the entries

Olympus never published any documentation for this interface. The project worked it out by reading the firmware, running commands in the emulator (called the lab), and testing on a real camera, so each entry carries an evidence label showing how the project verified it:

- **camera.** Observed on a real E-PM2.
- **lab.** Observed in the emulator (`om-emu`), started in shooting mode P.
- **code.** Read from the firmware bytes, not executed.
- **inferred.** Concluded from names or nearby evidence, not verified.
- **unknown.** Not settled, and the entry states what is known.

## Types

Command arguments, responses, and setting values use these six data formats across the tables below.

| Type | Form | Example |
|---|---|---|
| decimal | Base-10 integer, with a leading minus sign when negative | `-85` |
| hex word | 8 hex digits, without a `0x` prefix | `0000339E` |
| info id | Decimal; one of the 736 ids from 0 to 1034 listed by `app tool getmodeinfo` | `6` |
| setting value | Decimal. Settings are stored as `u8`, `s8`, `u16`, `s16`, or `u32` in the prm store ([the feature map's settings section](../../experiments/2026-11-08-feature-map/sections/)) | `1536` |
| text | Printable characters, as printed by the camera | `sd: /` |
| prm tag | Hex digits, with or without a `0x` prefix (`3505` is tag 0x3505) | `0x0db1` |

## Shell commands

These are the commands that `epm2mod camera` and a card script's `shell` step can send. The `Class` column shows what a command changes when it runs:

| Class | Changes |
|---|---|
| READ | Nothing |
| SHELL | A debug state or the shell's folder, in RAM only |
| SETTING | A setting |
| KEY | What the hand key changes. In USB mode Storage the camera ignores keys: use a [camera script](../dev/camera-scripts.md) |
| CARD | One file on the card |
| FLASH | The settings bank in flash, as the power-off save writes it |
| POWER | Restarts the camera, and settings changed since the last save may be lost |

The command tables below come from the `args`, `returns`, and `why` fields of [data/cam/allow.json](../../data/cam/allow.json). For example responses, see [camera-shell.md](../dev/camera-shell.md#command-reference).

<!-- BEGIN GENERATED: cam-api -->
### app

Controls the camera application, the part the user sees: read and write settings by info id, press menu keys, or inspect the key and event queue. Most scripts use these commands.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `app evstat <keyword>` | KEY | `keyword`: hex, no 0x, 0x0200xxxx (press) or 0x0201xxxx (release) of a key in `keys` | nothing (an empty answer) | Posts any event word to the application's event entry; the GUI's key path uses the same entry |
| `app show dbglvl` | READ | none | `debuglevel=` (8 hex digits): the application's serial debug level; 0 on the camera and in the lab | Shows the application's serial debug level (`app dbglvl` sets it) |
| `app show exec` | READ | none | `[n]` (decimal, 0 to 126): the slot number; `flag` (0 or 1): 1 while the slot runs a request (inferred); `funcno` (decimal, then hex in brackets): the function number of the slot's last request; meaning of each number unknown; `packet_addr` (8 hex digits): RAM address of the request's packet, 00000000 when none; `semaphore lines` (text): the state of each semaphore; meaning unknown | Shows the application's function-execution slots and their semaphores |
| `app show imdfunc` | READ | none | `imdfunc last point->` (8 hex digits): index of the last request (inferred); `[n]` (decimal, 0 to 126): the slot number; `flag` (0 or 1): 1 while the slot is busy (inferred); `req_qname` (hex word): the request queue's name; meaning unknown; `com` (decimal): command code; meaning unknown; `packet_addr` (8 hex digits): RAM address of the request's packet | unknown |
| `app show hist` | READ | none | `-- app debug history --` (text): header; no entries were seen on the camera or in the lab | Shows the application's debug history |
| `app show evque` | READ | none | `state event list` (hex address): address of the queue; `start, end` (hex address and decimal index): the read and write positions; `data` (hex address): the slot array; `max` (hex): slot count, 0x12c = 300; `count` (hex): events waiting; `n 0x...` (decimal index, 8-hex-digit event word): one slot each: an event word the application received (0x0200xxxx key press, 0x0201xxxx key release) | Shows the application's event queue: 300 slots and the last event words |
| `app Get_CameraInfo <info>` | READ | `info`: decimal, one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | `value:` (decimal integer, signed): the setting's value; its meaning is in the Settings table of docs/reference/camera-api.md | Reads a setting's current value through the getter the GUI uses (0x7E67F822) |
| `app Get_CameraUserInfo <info>` | READ | `info`: decimal, one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | `value:` (decimal integer, signed): the stored value (column 2 of `app tool getmodeinfo`) | Reads a setting's stored (user) value, the one a mode change brings back |
| `app Set_CameraInfo <setting>` | SETTING | `info`: decimal, an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value`: decimal, a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros | `value:` (decimal integer): the value written, read back from the current value | Writes a setting's current value through the setter the GUI calls (0x7E67F882) |
| `app Set_CameraUserInfo <setting>` | SETTING | `info`: decimal, an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value`: decimal, a value of `settings` for that id, or one this camera answered to a Get earlier in the run (signed: the camera answered -85 for setting 2); no leading zeros | `value:` (decimal integer): the value written, read back from the stored value | Writes a setting's stored (user) value; the GUI writes both values on a change |
| `app key o` | KEY | none | nothing (an empty answer) | Presses and releases the OK key, to test the menus without hands |
| `app key u` | KEY | none | nothing (an empty answer) | Presses and releases the up key, to test the menus without hands |
| `app key d` | KEY | none | nothing (an empty answer) | Presses and releases the down key, to test the menus without hands |
| `app key l` | KEY | none | nothing (an empty answer) | Presses and releases the left key, to test the menus without hands |
| `app key r` | KEY | none | nothing (an empty answer) | Presses and releases the right key, to test the menus without hands |
| `app key m` | KEY | none | nothing (an empty answer) | Presses and releases the MENU key, to test the menus without hands |
| `app key i` | KEY | none | nothing (an empty answer) | Presses and releases the INFO key, to test the menus without hands |
| `app key zd` | KEY | none | nothing (an empty answer) | Presses and releases the Fn key, to test the menus without hands |
| `app tool getmodeinfo` | READ | none | `@S` (text): start of the table; `@D<id>` (decimal): the info id, 0 to 1034 (736 rows); `column 1` (decimal integer, signed): current value: what the camera uses now; `app Set_CameraInfo` and the menus write it; `column 2` (decimal integer, signed): stored value: what a mode change brings back; `app Set_CameraUserInfo` and the menus write it; `column 3` (decimal integer, signed): bank 0 copy in flash: a bank save (mode change, power-off, Myset save) copies the stored value here for ids that the current mode's bank list puts in bank 0; `column 4` (decimal integer, signed): bank 1 copy in flash: the same for ids in bank 1 (scene, ART and some P/A/S/M groups); `column 5` (decimal): always 0 so far; meaning unknown; `@E` (text): end of the table; a snapshot without it is cut | Dumps every info id as one `@D` row: the id, then five values. 1: the current value (Set_CameraInfo writes it). 2: the stored value (Set_CameraUserInfo). 3 and 4: the copies in flash of the two banks, one column per id's bank: a mode change, power-off and a Myset save copy the stored value there (code: 0x7E706B75), and over the cable only `epm2mod camera restore` writes them. 5: always 0 so far |
| `app tool getmodeconf` | READ | none | `@S, @E` (text): start and end; `@D<id>,<a>,<b>` (decimal): an info id and two numbers; meaning unknown (camera: 40,0,2 and 692,25,4) | Prints the mode configuration in the same `@D` form |

### prm

Reads the parameter store, where the firmware keeps every stored setting and factory value under a hexadecimal tag. Use it for values without an info id or to check defaults.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `prm getval <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `Cnt:` (decimal): number of elements of the tag; `Addr:` (8 hex digits): RAM address of the tag's value; `-- [n] =` (8 hex digits): element n of the value | Reads a prm tag, the firmware's store of parameters |
| `prm getval 9954` | READ | none | `-- [0] =` (8 hex digits): the dial state: 1 P, 2 A, 3 S, 4 M, 0A movie, 2A SCN, 31 iAUTO, 33 ART, 35 to 38 Myset1 to Myset4 | Reads the shooting mode the camera starts in |
| `prm getstr <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `str = [...]` (text): the tag read as a string; empty for the tags that ran | Reads a prm tag as a string |
| `prm getval_def <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `DV =` (8 hex digits): the tag's default value | Reads a prm tag's default value |
| `prm getstr_def <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `DS = [...]` (text): the tag's default as a string | Reads a prm tag's default string |
| `prm getdevice <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `device =` (decimal): the store that holds the tag (ROM, CPRAM, BKRAM, FLASH, EEROM, MODE; which number is which is unknown) | Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) |
| `prm chkload` | READ | none | `one line per store` (text): a code per store (FlD, ElR, BlD, MlR on the camera); meaning unknown | Prints the load state of each prm store |
| `prm psave 8` | FLASH | none | `status` (hex): 0000 when the bank was saved | Keeps a setting written over the cable through a restart that skips the power-off save (`file reboot`) |

### take

Reports the state of the picture-taking sequence. Use it to find out where a shot stopped.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `take dbginfo` | READ | none | `--takeseq--, --takerdy--, --takepic--, record view, live bulb` (text blocks of `name 8-hex-digit value` lines): the capture sequence's internal state; the meaning of most fields is unknown | Prints the take (capture) sequence's state for the factory |

### cam

Inspects the camera module's state and memory pools. Use it to check that the module is idle and how much memory remains.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `cam dbginfo` | READ | none | `-[file.c]- blocks` (text blocks of `name [hex]` lines): the camera module's internal state per source file, for example `Status [00](IDLE)`; most fields unknown | Prints the camera (imaging) module's state: status, power count, still phases, frame sync, events and semaphores |
| `cam mem` | READ | none | `Used Block, Used Block Max Num` (decimal): blocks in use now and at most, per pool (Small, Large); `Used Block Size, Used Block Max Size` (decimal, bytes): block size in use now and at most; `Area Size / Used Size` (decimal, bytes): pool size (Small) or bytes in use (Large) | Prints the camera task's memory pools |

### rec

Shows the threads that record pictures and movies, so you can see whether a recording is still running.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `rec dbginfo` | READ | none | `TH rows` (decimal row number, then hex fields id, addr, spf1, cid, pv, fr, resobj, ps): the record module's 30 threads; field meanings unknown; `state blocks` (text): main, prepro, image, view, ext, file and sound states; unknown | Prints the record threads and the record task's sub-states |

### play

Shows playback's table of pictures and its debug level.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `play info` | READ | none | `id, x, y, rx, ry, px, py` (4 hex digits each): a playback frame's id and positions; `flag` (8 hex digits): frame flags (unknown); `picno` (decimal): picture number; `pname, oname` (text): names (unknown) | Prints the playback frame table |
| `play dbglv` | SHELL | none | `DbgLv:` (8 hex digits): playback debug level; `DumpLv:` (8 hex digits): playback dump level | Shows the playback debug and dump levels (with arguments it sets them; the tool sends it without) |

### lens

Queries the attached lens and adapter for their identity, serial number, firmware version, focus limit switch, and power.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `lens data lens` | READ | none | `usage text` (text): the block numbers 0 to 33 and their names (LENS_INFO_STATE ...); the line with a number is not sent | Without a value, lists the lens data blocks the driver keeps |
| `lens confdata lens` | READ | none | `id` (6 decimal numbers): the lens identity; all 0 with no lens; `serial_number` (text): the lens serial number; empty with no lens; `firm_version` (decimal): the lens firmware, 1004 = 1.004 (inferred) | Prints the mounted lens's identity from the lens driver |
| `lens confdata adapter` | READ | none | `id` (6 decimal numbers): the adapter identity; all 0 with none; `serial_number` (text): empty with none; `firm_version` (decimal): 0 with none | Prints the lens adapter's identity |
| `lens fcslimitsw` | READ | none | `FOCUS LIMIT SW :` (8 hex digits): the lens focus limit switch state; values unknown | Prints the focus limit switch state |
| `lens llpsw` | READ | none | `LLPSW :` (8 hex digits): a lens switch state; meaning unknown | Prints the LLPSW state (meaning not known) |
| `lens pow` | READ | none | `LENS POW :` (8 hex digits): lens power state; 0 seen with power on (meaning of values unknown) | Prints the lens power state |
| `lens polling` | READ | none | `LENS POLLING :` (8 hex digits): 1 while the camera polls the lens (inferred) | Prints the lens polling state |

### exp

Shows the state of the exposure control, covering live view, mode, and multi-exposure.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `exp info` | READ | none | `--take_expose--, --g_take_expose--` (text blocks of `name 8-hex-digit value` lines): exposure state of the capture (state, live_view, timer_flag ...); most fields unknown | Prints the exposure task's state |

### ui

Presses the buttons themselves at the lowest level, as a finger does, including the shutter button halfway and fully.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `ui key skey <skey> <bit>` | KEY | `skey`: decimal, a key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135); `bit`: 0 or 1, 0 pressed, 1 released | `event =` (8 hex digits): the key code posted (for example 00001205 INFO); `state =` (8 hex digits): the level written: 0 pressed, 1 released | Sets a key's level inside the key task UI_IN, which then posts the event as for a hand press |
| `ui key skey 135 <bit>` | KEY | `bit`: 0 or 1, 0 pressed, 1 released | `event =` (8 hex digits): the key code posted; `state =` (8 hex digits): the level written: 0 pressed, 1 released | Opens playback, the way to RAW Data Edit, for the over-the-cable LUT check |
| `ui key skey 256 <bit>` | KEY | `bit`: 0 or 1, 0 pressed, 1 released | nothing (an empty answer) | Leaves playback for live view, the way the camera's manual does it, in the over-the-cable LUT check |
| `ui key okey` | READ | none | `ui_key NAME event` (On, Off or ???): the state of a switch (LpSw, Powr, MdDi, MdaC ...); `key_matrix_*` (8 hex digits): raw key matrix registers | Prints the key matrix state |
| `ui key pwr_fact` | READ | none | `key_poweron_factor =` (8 hex digits): what switched the camera on; values unknown (0x0C seen over USB) | Prints why the camera powered on |

### pwr

Reads the battery and power supply: raw voltage and temperature readings, level, and power source.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `pwr vbat` | READ | none | `vbat16` (8 hex digits): battery voltage, raw 16-bit ADC reading, not volts; `vbat8` (8 hex digits): the same as an 8-bit reading | Prints the battery voltage as raw ADC values |
| `pwr vac` | READ | none | `vac :` (8 hex digits): raw ADC reading of the supply; not volts | Prints the AC (external power) voltage as a raw ADC value |
| `pwr tmp` | READ | none | `tmp :` (8 hex digits): raw temperature ADC reading; unit unknown | Prints the temperature sensor's raw ADC value |
| `pwr pbhtmp` | READ | none | `no tmp` (text): this body has no grip temperature sensor | Prints the battery holder temperature |
| `pwr get_src` | READ | none | `src :` (8 hex digits): the power source: 0x200 battery (camera), 0x100 in the lab | Prints the power source |
| `pwr level` | READ | none | `Level :` (8 hex digits): battery level in percent, 0x64 = 100 | Prints the battery level |

### per

Reads the image sensor's temperature and the limits at which the camera warns or stops. Useful during long live view runs.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `per ccdtemp get-prm` | READ | none | `state   :` (8 hex digits): 0 safe, 1 attention, 2 warning, 3 lock (the firmware's level); `temp    :` (8 hex digits): last raw sensor-temperature reading; lower is hotter; `th lock :` (8 hex digits): raw value at or below which the level is 3; `th warn :` (8 hex digits): raw value at or below which the level is 2; `th attn1:` (8 hex digits): raw value at or below which the level is 1 | Prints the image-sensor temperature state, its last raw reading and this body's three thresholds |
| `per ccdtemp all-st` | READ | none | `state     :` (8 hex digits): 0 safe, 1 attention, 2 warning, 3 lock (the firmware's level); `temp      :` (8 hex digits): last raw sensor-temperature reading; lower is hotter; `exec_flag :` (8 hex digits): unknown; `now_event :` (8 hex digits): unknown; `prev_event:` (8 hex digits): unknown; `return    :` (8 hex digits): unknown | Prints the image-sensor temperature state machine: level, last raw reading, flags and events |

### sc

Shows the system heap's allocation bitmaps, which tell you what memory is in use.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `sc heapshow` | READ | none | `small_bm[NN]  :` (four 0x words): the small-block bitmap from word NN; whether a set bit is a used or a free block is unknown; `large_bm[NN]  :` (0x words): the large-block bitmap; `middle_bm[NN] :` (four 0x words): the middle-block bitmap | Prints the heap's three allocation bitmaps (small, middle and large blocks) |

### file

Works with the SD card and memory: list files, read raw sectors, write a memory range to a card file, or restart the camera. Commands that delete or format are never sent.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `file pwd` | READ | none | `device and folder` (text): for example `sd:` | Prints the shell's working folder |
| `file cd /` | SHELL | none | `device and folder` (text): the new folder, `sd: /` | Changes the shell's working folder |
| `file reboot` | POWER | none | nothing (an empty answer) | Restarts the camera with the cable in: it starts again in the USB Mode that setting 82 holds, a class change with no replug |
| `file ls -l` | READ | none | `attr` (hex byte): FAT attributes: 0x10 folder, 0x20 file, 0x02 hidden; `cluster` (decimal): first cluster (for `file rawread -c`); `size` (decimal, bytes): file size (folders show the cluster size); `YYYY/MM/DD HH:MM:SS` (date and time): the modification time; `name` (text): the entry name, `/` after a folder; `status =` (4 hex digits): 0x0000 when the listing worked | Lists the shell's folder through the camera's file system |
| `file dbginfo` | READ | none | `==== name ==== blocks` (text): the file system's callback job, memory pools, sector semaphore and SD interface state; field meanings mostly unknown | Prints the file system's queues, memory blocks and the SD controller's registers |
| `file rawread <lba>` | READ | `lba`: decimal, a sector number of the card, up to 10 digits; past the card's end the lab answered a status code and wrote nothing | `status =` (4 hex digits): 0x0000 when the sector was read; `32 rows` (offset, 16 hex bytes, characters): the first 512 bytes of the sector | Prints one 512-byte card sector in hex |
| `file rawread -c <lba> <sector>` | READ | `cluster`: decimal, a cluster number, up to 10 digits (from `file ls -l`); past the card's end the lab answered a status code or read a sector of the file system, and wrote nothing; `sector`: decimal, 0 to 7: the sectors of a 4096-byte memdump in its cluster (lab: 0 to 7 of EPM2MEM.BIN's cluster equal the image) | `LBA:` (decimal): the sector number of the cluster's sector; `status =` (4 hex digits): 0x0000 when read; `32 rows` (offset, 16 hex bytes, characters): the 512 bytes of the sector | Prints one sector of a cluster in hex |
| `file memdump EPM2MEM.BIN <memaddr> <memlen>` | CARD | `file`: fixed, EPM2MEM.BIN, in the card's root after `file cd /`; `address`: hex, 8 lower-case digits, no 0x, the range must lie in block 0's RAM, 0x7E421020 to 0x7F1A0FE0; `length`: decimal, 16, 82, 256, or 512 to 4096 in steps of 512 (`memdump.lengths`, the lengths that ran in the lab) | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>A.BIN be1f4200 2150400` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>B.BIN 605afaf4 1184` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>C.BIN 605d7d48 408` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>D.BIN be016000 883200` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>E.BIN bd73e000 3145728` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>F.BIN 60505f40 512` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>G.BIN 6059a8b0 8192` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>H.BIN 60515000 4096` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |
| `file memdump EPM2S<grab>I.BIN b7636200 1048576` | CARD | `grab`: decimal, 1 to 9: the number of the screen grab in the file name; the address and the length are fixed | `status =` (4 hex digits): 0x0000 when the file was written; `NO_FAT_CHAIN ??` lines may come first (meaning unknown) | Writes a range of memory to a card file, for factory debugging |

### mec

Shows the shutter mechanism's state and counters.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `mec info` | READ | none | `--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--` (text blocks): the mechanical shutter driver's state; most fields unknown | Prints the shutter mechanism's client, counters and event semaphores |

### damage

Prints the number of damage records the camera keeps.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `damage get` | READ | none | `damage num:` (8 hex digits): the count of recorded damage events (inferred from the name) | Prints the number of damage records the firmware keeps |

### res

Lists the resource modes.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `res` | READ | none | `RES_MODE_* rows` (name and 8 hex digits): each resource mode and its number | Prints the resource modes |

### help

Prints the names of the 54 command families. It is a harmless way to check that the shell answers.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `help` | READ | none | `Usr commands:` (text): the 54 command family names | Lists the 54 command families of the shell |

### echo

Prints its arguments back. Use it to mark a place in a transcript.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `echo <word>` | READ | `word`: text, 1 to 32 letters, digits, `_`, `.` or `-` | `the word` (text): the argument, unchanged | Prints its argument |

### mcon

Asks the mode controller, which owns the shooting mode, for settings and for the mode as it numbers them.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `mcon Get_CameraInfo <info>` | READ | `info`: decimal, one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | `value:` (decimal integer, signed): the setting's value; its meaning is in the Settings table of docs/reference/camera-api.md | Reads a setting through the mode controller |
| `mcon if camera_get` | READ | none | `value:` (decimal): 0 in P at start, 1 after a mode change in the lab; meaning unknown | Prints the mode controller's camera state |
| `mcon if camera_get2` | READ | none | `value:` (decimal): a mode number; meaning of each number unknown | Prints the shooting mode as the mode controller numbers it |

### sdk

Holds 636 test commands that Olympus wrote. Each calls one function of the camera's software and prints the result, such as the shutter count (`l06`), the firmware versions (`l05`), or whether the card is busy (`F20`). Only the listed queries and two backlight calls are sent.

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `sdk api A09 8` | SETTING | none | `CameraCommon::startSaveLcd, 0` (text): the method called; `result` (API_SUCCESS or API_ERROR_*): the method's result code | The stock SDK call that starts the Backlit LCD timer; the camera does not start it while it is connected over USB |
| `sdk api A11 <bit>` | SETTING | `bit`: 0 or 1, 0 backlight off, 1 backlight on | `CameraCommon::ctrlLcdBacklight, 0` (text): the method called; `result` (API_SUCCESS or API_ERROR_*): the method's result code | The stock SDK switch for the monitor's backlight; the camera keeps the backlight on for a whole USB session |
| `sdk api <query>` | READ | `query`: name, one of `sdk_queries` (the table below); `arguments`: decimal, optional, only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none | `Class::method` (text): the API method the query called, for example `Maintenance::getApiVersion`; `result` (API_SUCCESS, API_ERROR_*, or a decimal or hex code): the method's result code; `NAME value lines` (text and hex or decimal): the values the method returns; `sdk api l06` gives API_MAINTENANCE_* counters in hex (RELEASE is the shutter count) | The SDK test wrappers: each calls one method of the camera's API objects and prints the result |
<!-- END GENERATED: cam-api -->

### The settings table

The `app tool getmodeinfo` command prints the camera's settings table, one row per info id in the form `@D<id>,<1>,<2>,<3>,<4>,<5>`. Each row has five columns representing where the value lives, from active RAM to saved flash banks (where a bank is a saved copy of settings in flash memory, and a Myset is one of four user-saved setting sets).

| Column | Name | What writes it | Evidence |
|---|---|---|---|
| 1 | Current value | Written by `app Set_CameraInfo`, a card script's `set` and `set ... current`, and camera menus or keys. This is the value the camera currently uses | camera, lab |
| 2 | Stored value | Written by `app Set_CameraUserInfo`, a card script's `set` (not `set ... current`), and camera menus. A mode change restores this value into column 1 | camera, lab |
| 3 | Bank 0 copy (flash) | Written by a bank save (a mode change, power-off, or Myset save), which copies the stored value of each id assigned to bank 0 in the current mode's bank list. Over the cable, only `epm2mod camera restore` writes it | lab (mode change: 22 and 43, 2026-12-11), code (0x7E706B75) |
| 4 | Bank 1 copy (flash) | Written by the same bank save for ids assigned to bank 1 (scene, ART, movie, and some groups of P) | lab (Myset save), code |
| 5 | Unknown | Always 0 so far | camera, lab |

Ids that are not in any bank list (the firmware's list of which settings a mode saves in which bank) keep columns 3 and 4 at the value written by a reset. On the camera, id 82 reads `0,0,255,255` and id 447 reads `1,1,0,0` after a power cycle (2026-12-11).

Which bank an id belongs to depends on the shooting mode. In P mode, it also depends on info 109, which selects one of P's three bank lists (code), though which menu sets info 109 is unknown. The Settings table at the end of this page lists the bank column for each id in P.

This behavior creates two consequences for testing:

- After a mode change (switching the shooting mode), column 3 of id 43 holds the mode the camera left. In the lab, id 43 read `3,3,5,3,0` after switching S to P, and restoring columns 1 and 2 does not undo this. `epm2mod camera restore` writes all four columns.
- Power-off writes column 3 or 4 again from the stored value for every id in the current mode's bank list. Read the table after a power cycle to see what the camera keeps.

### camera snapshot and camera diff

You can capture a full JSON snapshot of the camera's state and compare two snapshots to see what changed. Running `epm2mod camera snapshot FILE` executes `pwr vbat`, `pwr level`, `pwr tmp`, `sdk api l06`, `lens confdata lens`, `lens confdata adapter`, `app tool getmodeinfo`, `prm getval 9954`, and `sdk api E01`, then writes the results as JSON:

| Key | Type | Content |
|---|---|---|
| `settings` | object: info id (string) → list of 5 decimals | Rows from `app tool getmodeinfo`, columns 1 to 5 |
| `counters` | object: name → decimal | Counters from `sdk api l06`, converted from hex. `RELEASE` is the shutter count. `STROBE`, `CLEANING`, `USF`, `LIVEVIEW`, `LIFE_TEST`, and `BLUR` are named by the firmware; their meanings are inferred from the names |
| `battery` | object: name → hex word (string) | `vbat16`, `vbat8` (raw ADC, not volts), `Level` (percent in hex, `00000064` = 100), and `tmp` (raw ADC) |
| `lens`, `adapter` | object: name → string | `id` (6 decimals), `serial_number`, and `firm_version`. All are zero or empty when no lens or adapter is attached |
| `serial`, `label` | string or null | The camera body's serial number, and the build label (null in USB mode Storage) |
| `dial` | decimal or null | The shooting mode the camera starts in: 1 P, 2 A, 3 S, 4 M, 10 movie, 42 SCN, 49 iAUTO, 51 ART, 53 to 56 Myset1 to Myset4 |
| `clock` | string or null | The camera's date and time, null when the clock is not set |
| `mysets` | string or null | The settings inside the Mysets: 12,618 32-bit values, compressed (null in USB mode Storage) |
| `answers` | object: line → text | Each raw answer as printed by the camera |

Running `epm2mod camera diff A B` prints one line for each value that differs between two snapshots and exits with status 1 when any differences are found:

```text
setting 43 (Shooting mode (...)): 3,3,3,3,0 -> 5,5,3,3,0
counters.RELEASE: 13214 -> 13216
```

Each setting line shows the id and columns 1 to 5 before and after. The label in parentheses is the `name` from `settings` in `allow.json`, if the id has one, and `-` stands for a missing value.

## USB script steps

A USB script is a text file executed from your computer by `epm2mod camera run` ([camera-shell.md](../dev/camera-shell.md#script-format)). Before sending a line, the guard checks it against the allowlist and refuses any line outside it. The camera only receives the `send` lines, while each step logs to the transcript (`SCRIPT.log`):

| Step | Arguments | Transcript | Passes when | Fails with |
|---|---|---|---|---|
| `send LINE` | `LINE`: a shell command from the table above, with `{NAME}` placeholders filled in | `> LINE`, followed by the answer | Always | Exit 7 if the guard refuses the line (`REFUSED`); exit 6 if the camera does not answer within 5 s |
| `expect REGEX` | Python regular expression; `{NAME}` placeholders are filled in and escaped | `  expect /REGEX/: ok` | The last answer matches | `FAILED`, exit 1 |
| `save NAME REGEX` | `NAME`: a letter or `_` followed by word characters; `REGEX` with one capture group | `  save NAME = VALUE` | The last answer matches; capture group 1 becomes `{NAME}` and is saved to the state store along with the line it came from | `FAILED`, exit 1 |
| `recall NAME` | A name saved by an earlier run | `  recall NAME = VALUE` | The state store holds `NAME`. A value read by `Get_CameraInfo` can then be written back | `FAILED`, exit 1 |
| `wait SECONDS` | Decimal, at most 60 | Nothing | Always | Exit 7 if over 60 |
| `until SECONDS /REGEX/ LINE` | Whole seconds, a regular expression, and a shell line | `> LINE`, the last answer, `  until /REGEX/: ok` | An answer matches; the line is sent every 0.5 s | `FAILED after N s`, exit 1 |
| `# TEXT` | Any text | `TEXT` | Always | Never |

The command exits with status 0 when every step passes, 1 when a step fails, 6 on a USB or camera error, and 7 for a bad step or a refused line.

## Card script steps

A camera script (`.src`) can run in two ways:

- **Card runner.** `epm2mod script stage` compiles the script to `EPM2CMD.BIN` on the SD card, and the camera runs it with the cable unplugged ([camera-scripts.md](../dev/camera-scripts.md#reference)). This is how you run your own script.
- **Cable runner.** The release test suite plays the project's release scripts over USB in MTP mode, with no card file and no restart. It presses keys, releases the shutter, and reads the Debug Log from camera memory while the script runs. It needs an EPM2Mod build with the project's USB operations (the pinned build has them).

Because the on-camera runner has no branches and no variables, `epm2mod script read` evaluates all checks afterward against the Debug Log records.

### Operations

Operations are the actions compiled into `EPM2CMD.BIN` that the camera executes step by step.

| Step | Arguments | Compiled op | Debug Log records | Result |
|---|---|---|---|---|
| `key K ...` | `OK`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `MENU`, `INFO`, `FN` | 0x00 to 0x07, one per key | `cmd_op` before each key | Presses and releases each key, followed by the `pace` delay |
| `down K`, `up K` | `HALF` or `FULL` | 0x80 + n: `ui key skey 256` or `257`, bit 0 (down) or 1 (up) | `cmd_op`, `cmd_val` (length), `cmd_data` (the answer `event = ...`, `state = ...`) | Shutter half or full press |
| `wait SECONDS` | Decimal, 0 to 60, millisecond resolution | 0x30, u16 ms | None | Pauses execution |
| `pace SECONDS` | Decimal; default 0.3 | 0x31, u16 ms | None | Sets the delay after each `key` |
| `set ID VALUE` | Info id and setting value, 0 to 65,535; the value must be in `settings` of `allow.json` | 0x32, u16 id, u16 value | `cmd_op` | Writes columns 1 and 2 of the id |
| `set ID VALUE current` | Same as `set` | 0x33 | `cmd_op` | Writes column 1 only; lost at the next mode change |
| `get ID`, `get ID as NAME` | Info id; `NAME` is an identifier | 0x34, u16 id | `cmd_op`, `cmd_val` with `value` = column 1 | Stores the value in `NAME` for later `expect` lines |
| `shell LINE` | 1 to 127 printable ASCII characters | 0x80 + n | `cmd_op`, `cmd_val` (`op.length` = answer length), `cmd_data` (the first 96 bytes in 8-byte chunks). A missing `cmd_val` means the line did not return | Logs the answer. If any `shell` line starts with a prefix from the on-camera denylist, no operation runs (status 2) |

Each `cmd_op` record includes `op.offset` (the byte offset in `EPM2CMD.BIN` printed by `epm2mod script show`), `op.code`, `at.state` (GUI state: `0x5100` for live view, `0x5701` for menu or top menu), `at.row`, and `at.tab` (the menu cursor). A run begins with `cmd_start` (fields `size` and `stamp`) and ends with `cmd_end` (fields `end.status`, `end.offset`, and `state`). See [camera-scripts.md](../dev/camera-scripts.md#status-numbers) for the status numbers.

### Checks

Checks are assertions in your `.src` file that `epm2mod script read` evaluates after the run completes.

| Check | Arguments | Reads | Passes when |
|---|---|---|---|
| `expect get ID OP VALUE` | Info id, and a number or saved `NAME` | `cmd_val` from its own `get` | The comparison evaluates to true |
| `expect value NAME OP VALUE` | Saved name, and a number or another saved name | The saved values | The comparison evaluates to true |
| `expect state OP VALUE` | GUI state | `at.state` of the next `cmd_op` | The comparison evaluates to true |
| `expect cursor OP VALUE` | `tab * 256 + row` | `at.tab`, `at.row` | The comparison evaluates to true |
| `expect ret OP VALUE` | Decimal | Return code of the last `shell` step | The comparison evaluates to true |
| `expect answer /REGEX/` | Regular expression | First 96 bytes of the last `shell` answer | The text matches |
| `expect event NAME [FIELD OP VALUE ...] [count OP N]` | An event from the Debug Log dictionary and its fields | Events from the step | Enough events match (`count` defaults to at least 1) |
| `require ID == VALUE` | Info id and number | A `get` run before the first step | The values are equal |

Each check ends with the names of the criteria it proves in brackets, such as `[SET]`, where a criterion is one named thing to prove and `OP` is `==`, `!=`, `>=`, or `<=`. `script read` prints `PASS`, `FAIL`, or `NO RECORD` for each check, giving a criterion `FAIL` if any check failed, `NO RECORD` if any check had no record, and `PASS` otherwise. Checks ending with the word `camera` are skipped by `script check` in the emulator.

Header lines produce no operation: `test`, `build`, `criteria`, `changes`, `step`, and `camera-only`. A `walk` line also has no bytes in the card file, because only the cable runner takes it. See [camera-scripts.md](../dev/camera-scripts.md#source-statements).

## Settings

This table lists every setting id named in `settings` in `allow.json` or used by a script in `gen/card-runner/tests/`, `data/cam/`, or `tools/guide-*.src`. Menu paths come from the guides in `docs/guide/` or the firmware's menu table.

- **Values.** Values stored in columns 1 and 2. Some value descriptions refer to RAW Data Edit, which is the camera's own raw developer.
- **Type, default.** Data type and default value from the firmware's parameter store, the prm store (code).
- **Bank column (P).** The column where a bank save in P mode copies the stored value, taken from the bank lists at `0x7E83EF4C` (code), where info 109 selects the group. "None" means no bank list includes the id.

The `myset-coverage` spec (a spec is one firmware patch) adds six settings to the bank lists: 402, 451, 458, 593, 621, and 653. On builds with this spec, they use column 3, and on the camera, column 3 of 402, 458, 593, and 653 holds their value (2026-12-11).

| Id | Setting and menu path | Values | Type, default | Bank column (P) | Evidence |
|---|---|---|---|---|---|
| 2 | Exposure compensation | 1/256 EV: 0 is ±0, 170 is +0.7 | s16, 0 | 3 (4 when info 109 = 2) | camera, lab (runner-2) |
| 4 | Shutter speed (S and M modes) | Tv in 1/256 EV: 256 per stop, 512 = 1/4 s, 2048 = 1/250 s, 3072 = 1/4000 s | s16, 2304 | 3 | lab (release-4 check) |
| 6 | ISO | 0 = Auto; 1536 = ISO 200, increasing by 85 or 86 per 1/3 stop up to 3328 | s16, 0 | 3 (4 when info 109 = 2) | camera (camera-1), lab |
| 9 | White balance | 0 = Auto; 1 = 3000 K (Tungsten): a RAW Data Edit JPEG developed at 1 has EXIF WhiteBalance Manual, LightSource Tungsten and WB_RBLevels 330 808 | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab; camera for 1 (lut-check run 4, 2026-12-14) |
| 10 | Image quality, Still Picture (Shooting Menu 1) | 0 = SN, 1 = LN, 2 = LF, 4 = RAW, 5 = MN; with 22 = 1 each JPEG size adds RAW. A RAW Data Edit JPEG at 2 has CompressionFactor 4, at 1 it has 8 | u8, 1 | 3 | lab; lab (menu diff and develop, webcam-5, 2026-12-14) for 0, 2 and 5 |
| 16 | Flash mode in use: the exposure code reads it as `strobe` (tag 0x8171). It follows the shooting mode, and 540 (tag 0x8181) with it | 0 in P, 1 in S and M; only column 1 changes, and the return to S brings it back | u8, 0 | 3 (4 when info 109 = 2) | code; lab (2026-12-11); camera (2026-12-25) |
| 18 | Unknown | Resetting Myset1 sets its Myset bank value to the default | u8, 1 | 3 | camera (the Reset effect); meaning unknown |
| 19 | Rec View (Setup Menu) | tenths of a second: 0 = Off, 3 = 0.3 s, 5 = 0.5 s, 20 = 2 s, 255 = Auto | u8, unknown | unknown | lab (2026-12-13, a picker change changed only this value; 0 by cable showed Off) |
| 22 | RAW with the JPEG | 0 = Off (LN), 1 = On (LN+RAW) | u8, 0 | 3 | camera (guide-shots run 1), lab |
| 31 | Monitor brightness (Setup Menu, monitor adjustment) | -7 to +7, 0 = the default | s8, 0 | unknown | lab (2026-12-13, one step in the dialog changed only this value) |
| 24 | Shooting mode in use | Same as 43 | u8, 0 | none | lab (2026-12-11) |
| 25 | Focus mode in use | 1 with AF Mode MF; 2 with touch tracking | u8, 0 | 3 | lab (myset-panel tests, spot-metering notes) |
| 26 | Mode code | Same as 43 in P, A, S, M; 115 is the 3D lens mode | u8, 2 | none | lab, code |
| 27 | Playback display | Stock list is 0, 4, 7, 8, 10; 11 is the step before Light Box | u8, 0 | none | code (the list); camera (toggles 0 and 7 in release-3); meaning of each value unknown |
| 28 | Live view display (cycled by INFO) | 0 = Image Only, 1 = shooting information (the start value), 11 = Level Gauge, 14 = histogram | u8, 5 | 3 | lab (screens, 2026-12-25) |
| 35 | Unknown | Firmware list: 0, 1, 16 | u8, 0 | 3 (4 when info 109 = 1 or 2) | unknown |
| 40 | AF target area | 0 = a single target, 2 = all targets | u8, 0 | unknown | lab (the test cases) |
| 43 | Shooting mode | 3 = P, 4 = A, 5 = S, 6 = M | u8, 0 | 3 | camera (3), lab (4, 5, 6: MENU from live view in P, then one, two, or three DOWN and OK) |
| 45 | Movie quality, size (with 405 and 694) | 6 = 1920 × 1080, 3 = 1280 × 720, 4 = 640 × 480 | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera value 6 |
| 46 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 47 | Fn Function: MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function | Function code: 2263 = Myset1, 621 = Preset MF | u16, 94 | none | camera, lab (release-2) |
| 48 | ◉ Function (the movie button): MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → ◉ Function | Function code: 44 = REC, 2263 = Myset1, 2267 = Magnify. The movie key over USB runs this function, so it starts a movie only with 44 | u16, 512 | none | code (menu table), camera (2026-12-25) |
| 57 | Unknown; changes with mode changes in the emulator's replay | unknown | u16, 35 | 3 | unknown |
| 69 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 78 | Unknown; changes with mode changes in the emulator's replay | unknown | u8, 0 | 3 | unknown |
| 80 | Unknown; read by the focus packet builder | Firmware list: 0, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 82 | USB Mode | 0 = Storage (mounts as a disk immediately), 255 = Auto (camera prompts) | u8, 255 | none | camera (arm scripts) |
| 85 | AF target position | 0 to 34, five to a column from the top left; 17 = the middle | u16, 0 | 3 (4 when info 109 = 2) | lab |
| 105 | Gradation's key: MENU → Shooting Menu 1 → Picture Mode → Natural → ▶ → Gradation | 0 = Normal, 1 = High Key, -1 = Low Key; the menu writes 314 with it | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 108 | Unknown; follows the shooting mode | Same as 43 | u8, 0 | none | lab (2026-12-11) |
| 111 | Picture Mode | 2 = Natural, 100 = ART1, 101 = ART2, 105 = ART6 | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera (release-2), lab |
| 143 | Noise Filter: MENU → SETUP → Custom Menu → E. Exp/Metering/ISO → Noise Filter | -2 = Off, -1 = Low, 0 = Standard, 1 = High (the EXIF NoiseFilter value) | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 159 | Gradation Auto: MENU → Shooting Menu 1 → Picture Mode → Natural → ▶ → Gradation | 1 = Auto, 0 = Normal, High Key or Low Key (key in 105); the menu writes 681 with it. A RAW Data Edit JPEG at 1 has EXIF Gradation "Normal; Auto-Override", at 0 "Normal; User-Selected". 0 while an ART Myset is loaded or after Load Looks and ART BKT On | u8, 0 | 3 | lab (menu diff and develop, webcam-5, 2026-12-14); camera (probe-159b; Auto-Override in lut-check run 9) |
| 161 | Backlit LCD: MENU → Custom Menu → D → Backlit LCD | seconds: 8, 30, 60; 255 = Hold | u8, unknown | unknown | camera (2026-12-18: read 255, and 8 after `sdk api A09 8`) |
| 257 | Light Box: MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box | 0 = Off, 1 = On | u8, 0 | 3 | camera, lab |
| 262 | Unknown; changed with 295 by keys in live view | 10 before, 45 after RAW Data Edit's keys landed in live view; columns 1 and 2 only | unknown | unknown | camera (e2e run 2, release-3); meaning unknown |
| 273 | Level Gauge: MENU → SETUP → Custom Menu → D → ▶/Info Settings → LV-Info → Level Gauge | 0 = Off, 1 = On | u8, 0 | 3 | camera, lab |
| 291 | AF Mode, Still Picture (Custom Menu A) | 0 = S-AF, 1 = MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 295 | Live Control's cursor (inferred: a Live Control ISO change writes it) | 10 before, 45 after RAW Data Edit's keys landed in live view; columns 1 and 2 only | unknown | unknown | lab (sdk-api), camera (e2e run 2, release-3) |
| 314 | Gradation's key, second store | Same as 105 | unknown | unknown | lab (menu diff and develop, webcam-5, 2026-12-14) |
| 318 | Unknown | Firmware list: 0, 2, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 337 | Place of live view's Magnify frame | Across in the high half, down in the low half, each signed; 0 = the center, 3932220 = 60, 60. Read 0 after Reset/Myset, and 4, then 42 after touches on the mode screen | u32, 0 | none | code (read at 0x7EA1EE49, written at 0x7EA20033, as in stock); camera (myset-panel-12, 13) for the values |
| 363 | Picture Mode's ART companion | Menu writes 1 with ART1 and 0 with ART2; meaning unknown | u8, 0 | none | lab |
| 384 | Highlight (tone curve) | 0; 2 is +2 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 385 | Shadow (tone curve) | 0; 1 is +1 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 402 | Spot Hilight: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Hilight (from `myset-coverage` onward) | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | lab (myset-coverage), camera value |
| 405 | Movie quality, format (with 45 and 694) | 3 = MOV, 1 = Motion JPEG | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera value 3 |
| 406 | ART BKT: MENU → SETUP → Shooting Menu 2 → Bracketing → ART BKT | 0 = Off, 1 = On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 414 to 424 | ART BKT entries Pop Art (ART1) to Key Line (ART11) | 0 = Off, 1 = On | u8; 1 for 424, else 0 | 3 | camera, lab |
| 433 | Menu help box | 1 = On (stock default), 0 = Off (press INFO on a menu while the help box is open) | u8, 1 | none | camera (release run 1), lab |
| 442 | Mysets for iAUTO: MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO | 0 = Off, 1 = On | u8, 1 | none | camera, lab |
| 447 | Debug Log (Custom Menu J) | 0 = Off, 1 = On | u8, 0 | none | camera, lab |
| 448 | Run Custom Script: MENU → SETUP → Custom Menu → J. Utility → Run Custom Script | 0 arms a run at the next live view; 1 = Off; 2 is the stored arm written over USB (runs once at the next live view, then the camera writes 1) | u8, 0 | none | camera (arm scripts), lab |
| 449 | Load Looks: MENU → SETUP → Custom Menu → J. Utility → Load Looks | 0 loads EPM2LOOK.BIN at the next GUI state; 1 after the load | u8, 0 | none | camera, lab |
| 451 | Preset MF distance: MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance | 0 = 2m, 1 = 2.5m, 6 = 1m | u8, 1 | 3 (myset-coverage) | lab |
| 458 | Peaking: MENU → SETUP → Custom Menu → A. AF/MF → Peaking | 1 = Off, 2 = Red, 3 = White | u8, 1 | 3 (myset-coverage) | camera, lab |
| 469 | ART BKT entry Watercolor (ART12) | 0 = Off, 1 = On | u8, 0 | 3 | lab |
| 482 | Time Lapse Settings: MENU → SETUP → Shooting Menu 2 → Time Lapse Settings | 0 = Off, 1 = On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 483 | Time Lapse Settings, Frame | Number of frames, 1 to 240 | u8, 0 | unknown | lab |
| 484 | Time Lapse Settings, Start Waiting Time | Seconds | u32, 0 | unknown | lab |
| 485 | Time Lapse Settings, Interval Time | Seconds | u32, 0 | unknown | lab |
| 486 | Time Lapse Settings, Time Lapse Movie | 0 = Off, 1 = On | u8, 0 | unknown | lab |
| 488 | A Time Lapse value (prm 0xDE74) | Toggling Time Lapse On then Off changes it from 1 to 0 in the lab; meaning unknown | u32, 0 | none | unknown |
| 509 | RAW Data Edit, Custom1's Picture Mode | Same as 111: 105 = ART6 | u8, 0 | none | lab (release-test playback harness) |
| 511 | RAW Data Edit, Custom1's ART companion | Same as 363 | u8, 0 | none | lab |
| 527 | RAW Data Edit's cursor | 0 = first row, 1 = second row; remembered by the camera | u16, 0 | none | camera |
| 549 | Drive companion | 1 with Sequential H, 0 with Single | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 555 | Drive | 0 = Single, 2 = Sequential H. Write 549 and 625 along with it, as the live control does | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 566 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 593 | Spot: MENU → SETUP → Custom Menu → E → Spot Metering → Spot | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | camera, lab |
| 607 | The kind of spot metering in use | 0 = Spot, 1 = Spot Hilight, 2 = Spot Shadow | u8, 0 | unknown | lab (the test cases) |
| 616 | Unknown | Resetting Myset1 sets its Myset bank value to the default | u8, 0 | 3 (4 when info 109 = 2) | camera (the Reset effect); meaning unknown |
| 621 | Spot Shadow: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Shadow | 0 = Off, 1 = On | u8, 0 | 3 (myset-coverage) | lab (spot-menu) |
| 625 | Drive companion | Same as 549 | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 653 | Lowest S/S Setting: MENU → SETUP → Custom Menu → E → Lowest S/S Setting | List index in steps of 1/3 EV: 0 = Auto, 1 = 60", 39 = 1/100, 55 = 1/4000 | u8, 0 | 3 (myset-coverage) | camera, lab |
| 665 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 672 | AF Mode S-AF+MF | 1 with AF Mode S-AF means S-AF+MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 677 | AF Mode C-AF+TR | 1 with AF Mode C-AF means C-AF+TR | u8, 0 | 3 (4 when info 109 = 2) | lab |
| 681 | Gradation Auto, second store (third element of tag 0x6BF1) | Same as 159; the menu writes it with 159 | u8, 0 | 3 (4 in the ART and scene lists) | camera (probe-159b) |
| 694 | Movie quality, Fine or Normal (with 45 and 405) | 1 = Fine, 2 = Normal | unknown | unknown | code ([movie notes](../../experiments/2026-11-08-feature-map/sections/10c-movie.md)); camera values |
| 1034 | Unknown; changed by playback's INFO key | 0 to 3 across the INFO presses in guide-shots run 1; only column 1 changes | u16, 0 | none | unknown |

To identify an unknown id, change one menu row in the lab and compare `app tool getmodeinfo` before and after. Use `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` with `app key` lines, as the 2026-12-11 probe did for the mode change. Good first candidates are:

- 18 and 616: Reset or Myset.
- 46, 69, 80, and 318: the rows saved by a Myset.
- 57 and 78: switching to iAUTO or ART.
