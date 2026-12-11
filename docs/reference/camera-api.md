# Camera API reference

This page lists what you can send to the camera and what comes back. It covers:

- Each shell command, with its arguments and its answer field by field.
- Each step of a USB script and of a card script.
- Each setting id that the command line, the scripts and the release test use.

The shell's design, safety rules and example answers are in [camera-shell.md](../dev/camera-shell.md). To write and run a card script, see [camera-scripts.md](../dev/camera-scripts.md).

Evidence labels:

- **camera.** Observed on the owner's E-PM2.
- **lab.** Observed in the emulator (`om-emu`, P-mode state).
- **code.** Read from the firmware bytes; not run.
- **inferred.** Concluded from names or nearby evidence; not checked.
- **unknown.** Not settled. The entry says what is known.

## Types

| Type | Form | Example |
|---|---|---|
| decimal | Base-10 integer, a minus sign when negative | `-85` |
| hex word | 8 hex digits, no `0x` | `0000339E` |
| info id | Decimal, one of the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | `6` |
| setting value | Decimal. Settings are stored as `u8`, `s8`, `u16`, `s16` or `u32` (prm store, [the feature map's settings section](../../experiments/2026-11-08-feature-map/sections/)) | `1536` |
| text | Printable characters, as the camera prints them | `sd: /` |
| prm tag | Hex digits, with or without `0x`: `3505` is tag 0x3505 | `0x0db1` |

## Shell commands

These are the commands that `epm2mod camera` and a card script's `shell` step may send. The class says what a command changes:

| Class | Changes |
|---|---|
| READ | Nothing |
| SHELL | A debug state or the shell's folder, in RAM only |
| SETTING | A setting |
| KEY | What the hand key changes |
| CARD | One card file |

The tables come from the `args`, `returns` and `why` fields of [data/cam/allow.json](../../data/cam/allow.json). Example answers are in [camera-shell.md](../dev/camera-shell.md#command-reference).

<!-- BEGIN GENERATED: cam-api -->
### app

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
| `app Set_CameraInfo <setting>` | SETTING | `info`: decimal, an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value`: decimal, a value of `settings` for that id, or one this camera answered to a Get earlier in the run; no leading zeros | `value:` (decimal integer): the value written, read back from the current value | Writes a setting's current value through the setter the GUI calls (0x7E67F882) |
| `app Set_CameraUserInfo <setting>` | SETTING | `info`: decimal, an id of `settings` that has `values` (ISO, exposure compensation, WB, AF target, Picture Mode, highlight and shadow, ART BKT and its entries, Mysets for iAUTO, Debug Log, the card runner's row, Load Looks, USB Mode); `value`: decimal, a value of `settings` for that id, or one this camera answered to a Get earlier in the run; no leading zeros | `value:` (decimal integer): the value written, read back from the stored value | Writes a setting's stored (user) value; the GUI writes both values on a change |
| `app key o` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key u` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key d` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key l` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key r` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key m` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key i` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app key zd` | KEY | none | nothing (an empty answer) | Factory and developer testing of the GUI without hands; the letters are named in the `app` help text |
| `app tool getmodeinfo` | READ | none | `@S` (text): start of the table; `@D<id>` (decimal): the info id, 0 to 1034 (736 rows); `column 1` (decimal integer, signed): current value: what the camera uses now; `app Set_CameraInfo` and the menus write it; `column 2` (decimal integer, signed): stored value: what a mode change brings back; `app Set_CameraUserInfo` and the menus write it; `column 3` (decimal integer, signed): bank 0 copy in flash: a bank save (mode change, power-off, Myset save) copies the stored value here for ids that the current mode's bank list puts in bank 0; `column 4` (decimal integer, signed): bank 1 copy in flash: the same for ids in bank 1 (scene, ART and some P/A/S/M groups); `column 5` (decimal): always 0 so far; meaning unknown; `@E` (text): end of the table; a snapshot without it is cut | Dumps every info id as one `@D` row: the id, then five values. 1: the current value (Set_CameraInfo writes it). 2: the stored value (Set_CameraUserInfo). 3 and 4: the copies in flash of the two banks, one column per id's bank: a mode change, power-off and a Myset save copy the stored value there (code: 0x7E706B75), and no cable command writes them (lab 2026-12-11: 22 went 1,1,0 to 1,1,1 at power-off; a change from P to A wrote 22's stored value into its column 3, and a change from S to P wrote 5, the mode left, into 43's column 3; a Myset save moved 22, 109 and 280 in column 3 and 46, 69, 80, 111 and 318 in column 4; camera: guide-shots run 2 left 22 and 43's column 3 changed after a restore). 5: always 0 so far |
| `app tool getmodeconf` | READ | none | `@S, @E` (text): start and end; `@D<id>,<a>,<b>` (decimal): an info id and two numbers; meaning unknown (camera: 40,0,2 and 692,25,4) | Prints the mode configuration in the same `@D` form |

### prm

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `prm getval <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `Cnt:` (decimal): number of elements of the tag; `Addr:` (8 hex digits): RAM address of the tag's value; `-- [n] =` (8 hex digits): element n of the value | Reads a prm tag, the firmware's store of parameters |
| `prm getstr <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `str = [...]` (text): the tag read as a string; empty for the tags that ran | Reads a prm tag as a string |
| `prm getval_def <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `DV =` (8 hex digits): the tag's default value | Reads a prm tag's default value |
| `prm getstr_def <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `DS = [...]` (text): the tag's default as a string | Reads a prm tag's default string |
| `prm getdevice <num>` | READ | `tag`: hex digits, with or without 0x (3505 is tag 0x3505, not 0x0DB1; V lab for getval), 3505 or 0x0db1, the two tags that ran in the lab | `device =` (decimal): the store that holds the tag (ROM, CPRAM, BKRAM, FLASH, EEROM, MODE; which number is which is unknown) | Reads which store holds a prm tag (CSV, CPRAM, BKRAM, FLASH, EEROM, MODE) |
| `prm chkload` | READ | none | `one line per store` (text): a code per store (FlD, ElR, BlD, MlR on the camera); meaning unknown | Prints the load state of each prm store |

### take

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `take dbginfo` | READ | none | `--takeseq--, --takerdy--, --takepic--, record view, live bulb` (text blocks of `name 8-hex-digit value` lines): the capture sequence's internal state; the meaning of most fields is unknown | Prints the take (capture) sequence's state for the factory |

### cam

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `cam dbginfo` | READ | none | `-[file.c]- blocks` (text blocks of `name [hex]` lines): the camera module's internal state per source file, for example `Status [00](IDLE)`; most fields unknown | Prints the camera (imaging) module's state: status, power count, still phases, frame sync, events and semaphores |
| `cam mem` | READ | none | `Used Block, Used Block Max Num` (decimal): blocks in use now and at most, per pool (Small, Large); `Used Block Size, Used Block Max Size` (decimal, bytes): block size in use now and at most; `Area Size / Used Size` (decimal, bytes): pool size (Small) or bytes in use (Large) | Prints the camera task's memory pools |

### rec

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `rec dbginfo` | READ | none | `TH rows` (decimal row number, then hex fields id, addr, spf1, cid, pv, fr, resobj, ps): the record module's 30 threads; field meanings unknown; `state blocks` (text): main, prepro, image, view, ext, file and sound states; unknown | Prints the record threads and the record task's sub-states |

### play

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `play info` | READ | none | `id, x, y, rx, ry, px, py` (4 hex digits each): a playback frame's id and positions; `flag` (8 hex digits): frame flags (unknown); `picno` (decimal): picture number; `pname, oname` (text): names (unknown) | Prints the playback frame table |
| `play dbglv` | SHELL | none | `DbgLv:` (8 hex digits): playback debug level; `DumpLv:` (8 hex digits): playback dump level | Shows the playback debug and dump levels (with arguments it sets them; the tool sends it without) |

### lens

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

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `exp info` | READ | none | `--take_expose--, --g_take_expose--` (text blocks of `name 8-hex-digit value` lines): exposure state of the capture (state, live_view, timer_flag ...); most fields unknown | Prints the exposure task's state |

### ui

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `ui key skey <skey> <bit>` | KEY | `skey`: decimal, a key code of `keys` (4 OK ... 137 MENU, 256 shutter half, 257 shutter full); not magnify (10) or playback (135); `bit`: 0 or 1, 0 pressed, 1 released | `event =` (8 hex digits): the key code posted (for example 00001205 INFO); `state =` (8 hex digits): the level written: 0 pressed, 1 released | Sets a key's level inside the key task UI_IN, which then posts the event as for a hand press |
| `ui key okey` | READ | none | `ui_key NAME event` (On, Off or ???): the state of a switch (LpSw, Powr, MdDi, MdaC ...); `key_matrix_*` (8 hex digits): raw key matrix registers | Prints the key matrix state |
| `ui key pwr_fact` | READ | none | `key_poweron_factor =` (8 hex digits): what switched the camera on; values unknown (0x0C seen over USB) | Prints why the camera powered on |

### pwr

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `pwr vbat` | READ | none | `vbat16` (8 hex digits): battery voltage, raw 16-bit ADC reading, not volts; `vbat8` (8 hex digits): the same as an 8-bit reading | Prints the battery voltage as raw ADC values |
| `pwr vac` | READ | none | `vac :` (8 hex digits): raw ADC reading of the supply; not volts | Prints the AC (external power) voltage as a raw ADC value |
| `pwr tmp` | READ | none | `tmp :` (8 hex digits): raw temperature ADC reading; unit unknown | Prints the temperature sensor's raw ADC value |
| `pwr pbhtmp` | READ | none | `no tmp` (text): this body has no grip temperature sensor | Prints the battery holder temperature |
| `pwr get_src` | READ | none | `src :` (8 hex digits): the power source: 0x200 battery (camera), 0x100 in the lab | Prints the power source |
| `pwr level` | READ | none | `Level :` (8 hex digits): battery level in percent, 0x64 = 100 | Prints the battery level |

### file

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `file pwd` | READ | none | `device and folder` (text): for example `sd:` | Prints the shell's working folder |
| `file cd /` | SHELL | none | `device and folder` (text): the new folder, `sd: /` | Changes the shell's working folder |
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

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `mec info` | READ | none | `--MEC SHUTTER--, --MEC PCNT--, --MEC SEM--, --MEC MONITOR--` (text blocks): the mechanical shutter driver's state; most fields unknown | Prints the shutter mechanism's client, counters and event semaphores |

### damage

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `damage get` | READ | none | `damage num:` (8 hex digits): the count of recorded damage events (inferred from the name) | Prints the number of damage records the firmware keeps |

### res

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `res` | READ | none | `RES_MODE_* rows` (name and 8 hex digits): each resource mode and its number | Prints the resource modes |

### help

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `help` | READ | none | `Usr commands:` (text): the 54 command family names | Lists the 54 command families of the shell |

### echo

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `echo <word>` | READ | `word`: text, 1 to 32 letters, digits, `_`, `.` or `-` | `the word` (text): the argument, unchanged | Prints its argument |

### mcon

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `mcon Get_CameraInfo <info>` | READ | `info`: decimal, one of `info_ids`: the 736 ids from 0 to 1034 that `app tool getmodeinfo` lists | `value:` (decimal integer, signed): the setting's value; its meaning is in the Settings table of docs/reference/camera-api.md | Reads a setting through the mode controller |
| `mcon if camera_get` | READ | none | `value:` (decimal): 0 in P at start, 1 after a mode change in the lab; meaning unknown | Prints the mode controller's camera state |
| `mcon if camera_get2` | READ | none | `value:` (decimal): a mode number; meaning of each number unknown | Prints the shooting mode as the mode controller numbers it |

### sdk

| Command | Class | Arguments | Returns | What it does |
|---|---|---|---|---|
| `sdk api <query>` | READ | `query`: name, one of `sdk_queries` (the table below); `arguments`: decimal, optional, only the arguments that ran in the lab, in `sdk_query_args` (column Sent with of the table below); a query without an entry takes none | `Class::method` (text): the API method the query called, for example `Maintenance::getApiVersion`; `result` (API_SUCCESS, API_ERROR_*, or a decimal or hex code): the method's result code; `NAME value lines` (text and hex or decimal): the values the method returns; `sdk api l06` gives API_MAINTENANCE_* counters in hex (RELEASE is the shutter count) | The SDK test wrappers: each calls one method of the camera's API objects and prints the result |
<!-- END GENERATED: cam-api -->

### The settings table

`app tool getmodeinfo` prints one row per info id: `@D<id>,<1>,<2>,<3>,<4>,<5>`.

| Column | Name | What writes it | Evidence |
|---|---|---|---|
| 1 | Current value | `app Set_CameraInfo`, a card script's `set` and `set ... current`, the menus and keys. The camera uses this value now | camera, lab |
| 2 | Stored value | `app Set_CameraUserInfo`, a card script's `set` (not `set ... current`), the menus. A mode change brings it back into column 1 | camera, lab |
| 3 | Bank 0 copy (flash) | A bank save: a mode change, power-off or a Myset save copies the stored value of each id that the current mode's bank list puts in bank 0. No cable command writes it | lab (mode change: 22 and 43, 2026-12-11), code (0x7E706B75) |
| 4 | Bank 1 copy (flash) | The same bank save, for ids in bank 1 (scene, ART, movie, and some groups of P) | lab (Myset save), code |
| 5 | Unknown | Always 0 so far | camera, lab |

Ids that no bank list names keep columns 3 and 4 at the value a reset wrote. On the camera, 82 reads `0,0,255,255` and 447 reads `1,1,0,0` after a power cycle (2026-12-11).

The bank of an id depends on the shooting mode. In P it also depends on the value of info 109. Info 109 selects one of P's three bank lists (code); which menu sets it is unknown. The Settings table below gives the column for each id in P.

Two consequences for a test:

- After a mode change, column 3 of 43 holds the mode the camera left. The lab read 43 as `3,3,5,3,0` after S → P. A restore that writes columns 1 and 2 does not undo this.
- Power-off writes column 3 or 4 again from the stored value, for each id in the current mode's bank list. Read the table after a power cycle to see what the camera keeps ([final-read.txt](../../tools/release-test/host/final-read.txt)).

### camera snapshot and camera diff

`epm2mod camera snapshot FILE` sends `pwr vbat`, `pwr level`, `pwr tmp`, `sdk api l06`, `lens confdata lens`, `lens confdata adapter` and `app tool getmodeinfo`, and writes JSON:

| Key | Type | Content |
|---|---|---|
| `settings` | object: info id (string) → list of 5 decimals | The rows of `app tool getmodeinfo`, columns 1 to 5 |
| `counters` | object: name → decimal | `sdk api l06` counters, converted from hex. `RELEASE` is the shutter count. `STROBE`, `CLEANING`, `USF`, `LIVEVIEW`, `LIFE_TEST` and `BLUR` are named by the firmware; their meanings are inferred from the names |
| `battery` | object: name → hex word (string) | `vbat16`, `vbat8` (raw ADC, not volts), `Level` (percent in hex, `00000064` = 100), `tmp` (raw ADC) |
| `lens`, `adapter` | object: name → string | `id` (6 decimals), `serial_number`, `firm_version`. All zero or empty with no lens or adapter |
| `answers` | object: line → text | Each answer as the camera printed it |

`epm2mod camera diff A B` prints one line per value that differs and exits 1 when any differs:

```text
setting 43 (Shooting mode (...)): 3,3,3,3,0 -> 5,5,3,3,0
counters.RELEASE: 13214 -> 13216
```

A setting line gives the id and columns 1 to 5 before and after. The name in brackets is the `name` from `settings` in `allow.json`, when the id has one. `-` stands for a missing value.

## USB script steps

A USB script is the text file that `epm2mod camera run` sends ([camera-shell.md](../dev/camera-shell.md#script-format)). It runs on the computer; the camera sees only the `send` lines. Each step writes to the transcript (`SCRIPT.log`):

| Step | Arguments | Transcript | Passes when | Fails with |
|---|---|---|---|---|
| `send LINE` | `LINE`: a shell command of the table above, `{NAME}` filled in | `> LINE`, then the answer | Always | Exit 7 if the guard refuses the line (`REFUSED`); exit 6 if the camera does not answer in 5 s |
| `expect REGEX` | Python regular expression; `{NAME}` filled in, escaped | `  expect /REGEX/: ok` | The last answer matches | `FAILED`, exit 1 |
| `save NAME REGEX` | `NAME`: letter or `_`, then word characters. `REGEX` with one capture group | `  save NAME = VALUE` | The last answer matches; group 1 becomes `{NAME}` and goes to the state store with the line it came from | `FAILED`, exit 1 |
| `recall NAME` | A name an earlier run saved | `  recall NAME = VALUE` | The state store holds `NAME`. A value read by `Get_CameraInfo` may then be written back | `FAILED`, exit 1 |
| `wait SECONDS` | Decimal, at most 60 | nothing | Always | Exit 7 if over 60 |
| `until SECONDS /REGEX/ LINE` | Whole seconds, a regular expression, a shell line | `> LINE`, the last answer, `  until /REGEX/: ok` | An answer matches; the line is sent every 0.5 s | `FAILED after N s`, exit 1 |
| `# TEXT` | Any text | `TEXT` | Always | Never |

Exit statuses: 0 every step passed, 1 a step failed, 6 USB or camera error, 7 a bad step or a refused line.

## Card script steps

A card script (`.src`) is compiled to `EPM2CMD.BIN` and run by the card runner on the camera ([camera-scripts.md](../dev/camera-scripts.md#reference)). The camera has no branches and no variables. `epm2mod script read` runs every check later on the Debug Log records.

### Operations

| Step | Arguments | Compiled op | Debug Log records | Result |
|---|---|---|---|---|
| `key K ...` | `OK`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `MENU`, `INFO`, `FN` | 0x00 to 0x07, one per key | `cmd_op` before each key | The key press and release, then the `pace` delay |
| `down K`, `up K` | `HALF` or `FULL` | 0x80 + n: `ui key skey 256` or `257`, bit 0 (down) or 1 (up) | `cmd_op`, `cmd_val` (length), `cmd_data` (the answer `event = ...`, `state = ...`) | The shutter half or full press |
| `wait SECONDS` | Decimal, 0 to 60, millisecond resolution | 0x30, u16 ms | none | A pause |
| `pace SECONDS` | Decimal; default 0.3 | 0x31, u16 ms | none | The delay after each `key` |
| `set ID VALUE` | Info id and setting value, 0 to 65,535; the value must be in `settings` of `allow.json` | 0x32, u16 id, u16 value | `cmd_op` | Columns 1 and 2 of the id |
| `set ID VALUE current` | As `set` | 0x33 | `cmd_op` | Column 1 only; lost at the next mode change |
| `get ID`, `get ID as NAME` | Info id; `NAME` an identifier | 0x34, u16 id | `cmd_op`, `cmd_val` with `value` = column 1 | `NAME` holds the value for later `expect` lines |
| `shell LINE` | 1 to 127 printable ASCII characters | 0x80 + n | `cmd_op`, `cmd_val` (`op.length` = answer length), `cmd_data` (the first 96 bytes in 8-byte chunks). No `cmd_val` means the line did not return | The answer is logged. If any `shell` line starts with a prefix of the on-camera denylist, no operation runs (status 2) |

Each `cmd_op` record has `op.offset` (the operation's byte offset in `EPM2CMD.BIN`, as `epm2mod script show` prints it), `op.code`, `at.state` (GUI state: `0x5100` live view, `0x5701` menu or top menu), `at.row` and `at.tab` (menu cursor). A run starts with `cmd_start` (fields `size` and `stamp`). It ends with `cmd_end` (fields `end.status`, `end.offset` and `state`). The status numbers are in [camera-scripts.md](../dev/camera-scripts.md#status-numbers).

### Checks

Each check names the criteria it proves in `[IDS]`. `OP` is `==`, `!=`, `>=` or `<=`. `script read` prints `PASS`, `FAIL` or `NO RECORD` for each check. A criterion gets `FAIL` if any of its checks failed. It gets `NO RECORD` if a check had no record, and `PASS` otherwise. A check with the word `camera` at the end of its line is skipped by `script check` in the emulator.

| Check | Arguments | Reads | Passes when |
|---|---|---|---|
| `expect get ID OP VALUE` | Info id, a number or a saved `NAME` | `cmd_val` of its own `get` | The value compares true |
| `expect value NAME OP VALUE` | Saved name, a number or another name | The saved values | The values compare true |
| `expect state OP VALUE` | GUI state | `at.state` of the next `cmd_op` | The state compares true |
| `expect cursor OP VALUE` | `tab * 256 + row` | `at.tab`, `at.row` | The cursor compares true |
| `expect ret OP VALUE` | Decimal | The last `shell` step's return code | The code compares true |
| `expect answer /REGEX/` | Regular expression | The first 96 bytes of the last `shell` answer | The text matches |
| `expect event NAME [FIELD OP VALUE ...] [count OP N]` | An event of the Debug Log dictionary and its fields | The step's events | Enough events match; `count` defaults to at least 1 |
| `require ID == VALUE` | Info id, number | A `get` before the first step | The value is equal |

The header lines produce no operation: `test`, `build`, `criteria`, `changes`, `step` and `camera-only`. See [camera-scripts.md](../dev/camera-scripts.md#source-statements).

## Settings

This table lists every setting id that `settings` in `allow.json` names or that a script uses. The scripts are in `gen/card-runner/tests/`, `data/cam/` and `tools/release-test/`.

- **Values** are values of columns 1 and 2.
- **Type, default** come from the prm store (code).
- **Bank column (P)** is the column where a bank save in P copies the stored value. It comes from the bank lists at 0x7E83EF4C (code), whose group is the value of info 109. "None" means that no bank list names the id.
- The `myset-coverage` spec adds six settings to the bank lists: 402, 451, 458, 593, 621 and 653. On builds with it, they use column 3. On the camera, column 3 of 402, 458, 593 and 653 holds their value (2026-12-11).

Menu paths come from the guides in `docs/guide/` or the firmware's menu table.

| Id | Setting and menu path | Values | Type, default | Bank column (P) | Evidence |
|---|---|---|---|---|---|
| 2 | Exposure compensation | 1/256 EV: 0 is ±0, 170 is +0.7 | s16, 0 | 3 (4 when info 109 = 2) | camera, lab (runner-2) |
| 4 | Shutter speed (S and M modes) | Tv in 1/256 EV: 256 per stop, 512 = 1/4 s, 2048 = 1/250 s, 3072 = 1/4000 s | s16, 2304 | 3 | lab (release-4 check) |
| 6 | ISO | 0 Auto; 1536 = ISO 200, 85 or 86 per 1/3 stop up to 3328 | s16, 0 | 3 (4 when info 109 = 2) | camera (camera-1), lab |
| 9 | White balance | 0 Auto; 1 is a value the runner-2 script wrote (which entry is unknown) | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 10 | Image quality, Still Picture (Shooting Menu 1) | 1 LN, 4 RAW | u8, 1 | 3 | lab |
| 16 | Unknown; changes with the shooting mode | 0 in P, 1 in S and M; only column 1 changes | u8, 0 | 3 (4 when info 109 = 2) | lab (2026-12-11) |
| 18 | Unknown | A Reset of Myset1 sets its Myset bank value to the default | u8, 1 | 3 | camera (the Reset effect); meaning unknown |
| 22 | RAW with the JPEG | 0 Off (LN), 1 On (LN+RAW) | u8, 0 | 3 | camera (guide-shots run 1), lab |
| 24 | Shooting mode in use | As 43 | u8, 0 | none | lab (2026-12-11) |
| 25 | Focus mode in use | 1 with AF Mode MF; 2 with touch tracking | u8, 0 | 3 | lab (myset-panel tests, spot-metering notes) |
| 26 | Mode code | As 43 in P, A, S, M; 115 is the 3D lens mode | u8, 2 | none | lab, code |
| 27 | Playback display | 0, 4, 7, 8, 10 are the stock list; 11 is the step before Light Box | u8, 0 | none | code (the list); camera (toggles 0 and 7 in release-3); meaning of each value unknown |
| 28 | Live view display, the one INFO steps through | 1 the start value; 14 Level Gauge | u8, 5 | 3 | camera, lab |
| 35 | Unknown | The firmware's list: 0, 1, 16 | u8, 0 | 3 (4 when info 109 = 1 or 2) | unknown |
| 43 | Shooting mode | 3 P, 4 A, 5 S, 6 M | u8, 0 | 3 | camera (3), lab (4, 5, 6: MENU from live view in P, then one, two or three DOWN and OK) |
| 46 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 47 | Fn Function: MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function | A function code: 2263 Myset1, 621 Preset MF | u16, 94 | none | camera, lab (release-2) |
| 48 | The second row of Button Function (the record button's function) | A function code (camera: 44) | u16, 512 | none | code (menu table), camera value |
| 57 | Unknown; changes with mode changes in the emulator's replay | unknown | u16, 35 | 3 | unknown |
| 69 | Unknown | A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 78 | Unknown; changes with mode changes in the emulator's replay | unknown | u8, 0 | 3 | unknown |
| 80 | Unknown; the focus packet builder reads it | The firmware's list: 0, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 82 | USB Mode | 0 Storage (a disk at once), 255 Auto (the camera asks) | u8, 255 | none | camera (arm scripts) |
| 85 | AF target position | A position code; 17 and 31 are values the keys wrote | u16, 0 | 3 (4 when info 109 = 2) | lab |
| 108 | Unknown; follows the shooting mode | As 43 | u8, 0 | none | lab (2026-12-11) |
| 111 | Picture Mode | 2 Natural, 100 ART1, 101 ART2, 105 ART6 | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera (release-2), lab |
| 159 | One of the camera's ART settings | 0 while an ART Myset is loaded or after Load Looks and ART BKT On; 1 otherwise | u8, 0 | 3 | camera (probe-159b) |
| 257 | Light Box: MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box | 0 Off, 1 On | u8, 0 | 3 | camera, lab |
| 273 | Level Gauge: MENU → SETUP → Custom Menu → D → ▶/Info Settings → LV-Info → Level Gauge | 0 Off, 1 On | u8, 0 | 3 | camera, lab |
| 291 | AF Mode, Still Picture (Custom Menu A) | 0 S-AF, 1 MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 318 | Unknown | The firmware's list: 0, 2, 1. A Myset save writes column 4 | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 337 | The last place touched on the mode screen (low half) | 0 after Reset/Myset; 4, then 42 after touches on the place of iAUTO | u32, 0 | none | camera (myset-panel-12, 13) |
| 363 | Picture Mode's ART companion | The menu writes 1 with ART1 and 0 with ART2; meaning unknown | u8, 0 | none | lab |
| 384 | Highlight (tone curve) | 0, 2 is +2 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 385 | Shadow (tone curve) | 0, 1 is +1 | s8, 0 | 3 (4 when info 109 = 2) | lab |
| 402 | Spot Hilight: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Hilight (from `myset-coverage` on) | 0 Off, 1 On | u8, 0 | 3 (myset-coverage) | lab (myset-coverage), camera value |
| 406 | ART BKT: MENU → SETUP → Shooting Menu 2 → Bracketing → ART BKT | 0 Off, 1 On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 414 to 424 | ART BKT entries Pop Art (ART1) to Key Line (ART11) | 0 Off, 1 On | u8; 1 for 424, else 0 | 3 | camera, lab |
| 433 | Menu help box | 1 On (stock default), 0 Off: INFO on a menu with the help box open | u8, 1 | none | camera (release run 1), lab |
| 442 | Mysets for iAUTO: MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO | 0 Off, 1 On | u8, 1 | none | camera, lab |
| 447 | Debug Log (Custom Menu J) | 0 Off, 1 On | u8, 0 | none | camera, lab |
| 448 | Run Custom Script: MENU → SETUP → Custom Menu → J. Utility → Run Custom Script | 0 arms a run at the next live view; 1 Off; 2 the stored arm, written over USB: one run at the next live view, then the camera writes 1 | u8, 0 | none | camera (arm scripts), lab |
| 449 | Load Looks: MENU → SETUP → Custom Menu → J → Load Looks | 0 loads EPM2LOOK.BIN at the next GUI state; 1 after the load | u8, 0 | none | camera, lab |
| 451 | Preset MF distance: MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance | 0 2m, 1 2.5m, 6 1m | u8, 1 | 3 (myset-coverage) | lab |
| 458 | Peaking: MENU → SETUP → Custom Menu → A. AF/MF → Peaking | 1 Off, 2 Red, 3 White | u8, 1 | 3 (myset-coverage) | camera, lab |
| 469 | ART BKT entry Watercolor (ART12) | 0 Off, 1 On | u8, 0 | 3 | lab |
| 482 | Time Lapse Settings: MENU → SETUP → Shooting Menu 2 → Time Lapse Settings | 0 Off, 1 On | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 488 | A Time Lapse value (prm 0xDE74) | Time Lapse On then Off sets it from 1 to 0 in the lab; meaning unknown | u32, 0 | none | unknown |
| 509 | RAW Data Edit, Custom1's Picture Mode | As 111: 105 ART6 | u8, 0 | none | lab (release-test playback harness) |
| 511 | RAW Data Edit, Custom1's ART companion | As 363 | u8, 0 | none | lab |
| 527 | RAW Data Edit's cursor | 0 the first row, 1 the second; the camera remembers it | u16, 0 | none | camera |
| 549 | Drive companion | 1 with Sequential H, 0 with Single | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 555 | Drive | 0 Single, 2 Sequential H. Write 549 and 625 with it, as the live control does | u8, 0 | 3 (4 when info 109 = 1 or 2) | camera, lab |
| 566 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 593 | Spot: MENU → SETUP → Custom Menu → E → Spot Metering → Spot | 0 Off, 1 On | u8, 0 | 3 (myset-coverage) | camera, lab |
| 616 | Unknown | A Reset of Myset1 sets its Myset bank value to the default | u8, 0 | 3 (4 when info 109 = 2) | camera (the Reset effect); meaning unknown |
| 621 | Spot Shadow: MENU → SETUP → Custom Menu → E → Spot Metering → Spot Shadow | 0 Off, 1 On | u8, 0 | 3 (myset-coverage) | lab (spot-menu) |
| 625 | Drive companion | As 549 | u8, 0 | 3 (4 when info 109 = 1 or 2) | lab |
| 653 | Lowest S/S Setting: MENU → SETUP → Custom Menu → E → Lowest S/S Setting | The list index: 0 Auto, 1 60", 39 1/100 | u8, 0 | 3 (myset-coverage) | camera, lab |
| 665 | Unknown | unknown | u8, 0 | 3 (4 when info 109 = 2) | unknown |
| 672 | AF Mode S-AF+MF | 1 with AF Mode S-AF means S-AF+MF | u8, 0 | 3 (4 when info 109 = 2) | camera, lab |
| 677 | AF Mode C-AF+TR | 1 with AF Mode C-AF means C-AF+TR | u8, 0 | 3 (4 when info 109 = 2) | lab |
| 681 | One of the camera's ART settings (third element of tag 0x6BF1) | Goes to 0 with 159 | u8, 0 | 3 (4 in the ART and scene lists) | camera (probe-159b) |
| 1034 | Unknown; playback's INFO key changes it | 0 to 3 over the INFO presses of guide-shots run 1; only column 1 changes | u16, 0 | none | unknown |

To settle an unknown id, change one menu row in the lab and compare `app tool getmodeinfo` before and after. Use `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` with `app key` lines, as the probe of 2026-12-11 did for the mode change. Good first tries:

- 18 and 616: Reset/Myset.
- 46, 69, 80 and 318: the rows that a Myset saves.
- 57 and 78: a change to iAUTO or ART.
