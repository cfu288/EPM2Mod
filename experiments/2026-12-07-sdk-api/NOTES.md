# The 636 `sdk api` commands: what they do, and whether to keep them (2026-12-07)

Labels: **V** verified (firmware bytes read here, or a run in the emulator named here), **I** inferred, **U** unknown.
Addresses are stock v1.6, block 0 and overlay B. "Emulator" is the om-emu boot lab (stock image, P-mode state from
`emulator/mkstate`, a card that holds the test RAW `PB130001.ORF`, clock set). It has no lens, no sensor picture, no
USB device and no mechanism. Nothing here ran on a camera.

## Summary

- **A handler is a thin wrapper.** Each parses decimal arguments (sscanf), gets an API object, makes one vtable
  call, prints the result. The function it calls is the camera's own (the GUI calls the same objects; 76 of the 544
  functions found were called by the camera itself in a short emulator session). Overwriting a handler loses only
  the shell command. The table is a labelled map: name → method → handler → function (`sdk-api.tsv`).
- **All 636 in the emulator:** 631 ran, 379 answered, 164 answered with an API error, 27 UNRESPONSIVE, 50 faulted
  the lab, 11 never gave the prompt back, 5 only read. Classes: QUERY 173, ACTION-SAFE 247, ACTION-DESTRUCTIVE 84,
  NEEDS-HARDWARE 125, DEAD 7 (most by method name, read by hand where marked).
- **The best testing tools are next to `sdk api`:** `app key m/u/d/l/r/o/i/…` pressed keys and walked the menus;
  `app Get_CameraInfo`/`Set_CameraInfo` use the project's info ids (447 = Debug Log, read and set); `prm getval`
  reads prm tags. No shutter or Fn key injection was found.
- **USB:** ADJ op 0x902B sub-op 15 runs a shell line; flag bit 0 captures its console text; op 0x902A sub-op 47
  reads it back (V in the code; the handler round trip V in the emulator). Gates: Storage mode, OpenSession; no
  factory flag. The transport (PTP in SCSI commands 0xC0–0xC4, as libgphoto2's Olympus wrapper) is inferred and the
  probe of 4.5 settles it. No stock card route runs shell lines; a mod can add one.
- **Space:** take first 247 handlers, 37,851 B (print, PENPAL, FlashAir, DPOF, touch, sound import, picture-edit
  and test-pattern drivers); keep 71 (22,788 B). M06 stays taken.

## 1. How a command runs

### 1.1 The path (V)

| Step | Where | What |
|---|---|---|
| Serial console | S_SHELL, getc 0x7E44E8CF, RX status 0x7E44B0DA, RX data 0x7E44B0BA (port 0x98700000) | Reads a line of up to 255 characters. A bare `:` line toggles pass-through: then every line goes to U_SHELL (prompt `USR> `) |
| USB | ADJ op 0x902B sub-op 15, 0x7F08433A | Copies the PTP data phase (up to 127 characters) and calls 0x7E503CB7, the same U_SHELL parser (section 4) |
| U_SHELL | dispatcher 0x7E503C7E, 54 families (`help` lists them) | `sdk` is one family; others matter too (section 3: `app`, `prm`, `ui`) |
| `sdk` | 30 sub-commands, table 0x7EBF0FA0 | `api` is sub-command 18, handler 0x7E9A074B |
| `sdk api` | 0x7E9A074B, table 0x7EBF8180 (636 × {short name, method name, handler}) | Compares argv[2] with the **short name only** (strcmp 0x7E500DCA), then `calls (a1)` the handler with a0 = argv, d0 = argc of the whole line (0x7E9A0822–0x7E9A0841) |

Syntax, seen in the emulator (V):

- `sdk api` prints the 45 groups (`A**: CameraCommon` … `t**: FlashAir`). `sdk api M` (one letter) lists that
  group's names. `sdk api M17` runs one. The method name (`getAvailableShootCount`) is not accepted.
- Arguments are decimal numbers. The handlers parse them with sscanf: `%d` 219 times, `%hd` 30, `%s` 18, `%x` once
  (static count over the handler range; 526 sscanf calls, the other formats are loaded by register).
- No argument is a raw pointer. Where an API takes a pointer, the handler builds the structure itself, and a
  "pattern" argument picks a test case: 0 usually passes NULL (it tests the API's own argument check), 1 a normal
  structure. Many handlers print their usage, with every enum value and its number, when the count is wrong.
- Output: `printf` text on the console (the print routines 0x7E4263E5 and 0x7E426442; the putchar 0x7E44B051
  keeps a 767-byte ring at 0xA0731828 and writes the UART). Over USB with flag bit 0 the same text also goes into a 16 KiB capture buffer
  (section 4.2). The handler's d0 goes back to the dispatcher; over USB it is the response's first parameter. The
  handlers seen return 0 and print the API's result code by name (`API_SUCCESS`, `API_ERROR_FAIL` = −268435455,
  `API_ERROR_UNRESPONSIVE` = −268435368, `API_ERROR_INVALID_ARG` = −268435434).

### 1.2 A handler is a thin wrapper (V for five, I for the rest)

Every handler read has the same shape: argument count check and usage text, sscanf of the arguments, the API
class's `getInstance`, one call through the object's vtable, the API name lookup 0x7E96E5F0 (a 3-level table at
RAM 0x602B1F10 indexed by the API id, for example 0x010203 for `SettingController::getSetting`), then prints.
The API function is the camera's own. The handler only shows it.

| Command | Handler (size) | Parses | API object (getInstance, calls from outside the sdk code) | Vtable call → function | The camera's own use of that function (emulator, `scripts/apiuse.mjs`: boot, live view, menus, playback) |
|---|---|---|---|---|---|
| A21 `getModeDialState` | 0x7E9A2229 (202 B) | nothing | CameraCommon 0x7E99D2DD (209 of 263 callers outside) | slot +68 (word 0x7EBF5300) → 0x7E99D540 | 7 calls |
| B02 `getSetting` | 0x7E9A2D95 (140 B) | settingID, `%d` | SettingController 0x7E9C9E9A (706 of 736) | slot +4 → 0x7E9CA19C | 1,783 calls |
| M17 `getAvailableShootCount` | 0x7E9A9AFA (122 B) | nothing | Shooting 0x7E9CADB5 (98 of 194) | slot +36 (word 0x7EC0F4B8) → 0x7E9CAEFC | 34 calls; its answer (13) is the number live view shows |
| l07 `getSerialNumber` | 0x7E9B8120 (147 B) | nothing | Maintenance 0x7E99E423 (15 of 40) | slot +20 (word 0x7EBF5380) → 0x7E99E6DD | not reached in the session (the Firmware screen was not opened) |
| r08 `drawRect` | 0x7E9BE6D0 (182 B) | "pattern" 1 or 2: a fixed test rectangle | none: a direct call | 0x7E98BF23 `OSDControl::drawRect` | static: also called by GUI code at 0x7ECE940D and 0x7EDCE733 |

Over all runs the handlers reached 454 distinct functions through their vtable calls; 76 of them were also called
by the camera's own code in the short emulator session (`results/apiuse.json`). Not reaching a function in one
session does not make it unused.

So overwriting a handler loses the shell command, not the function. The table is a labelled map of the camera's
API: short name → method name → handler → the vtable call it makes → the implementing function (column
`api_function` in `sdk-api.tsv`, from the emulator runs) and the argument layout (the usage text).

## 2. All 636 in the emulator

### 2.1 How they were run (V)

`scripts/sdkrun.mjs` feeds the lab's console: hooks on the RX-status and RX-data reads (0x7E44B0DA, 0x7E44B0BA)
serve characters from a queue, and a third skips getc's 50 ms sleep while characters wait. No firmware byte and no
fork file is changed. For each line it records the console text, whether `USR> ` came back, a fault, a screenshot
when the screen changed, and the target of every `calls (aN)` / `jmp (aN)` in the handler range (602 sites,
`scripts/isites.txt`): that is the API function each handler reached. After the line it sends `sdk api l01` as a sign
of life and presses MENU to see that the GUI still answers.

| Pass | What | Boots |
|---|---|---|
| 1 | All 636 without arguments: 466 in a fresh boot each, the last 169 of the a–h, m–p, r–t groups 15 to a boot (a hang or fault restarts the boot) | about 500 |
| 2 | Every command that printed its usage, again with each argument 1 (the argument count from the handler's own argc check); M group after `M01 9` (startShootingService, P), N–h groups after `N01` (startPlayService); query commands of those groups again after the start | about 120 |
| 3 | The use runs of section 3 (`scripts/uses.txt`), a fresh boot each | 12 |

Chunked boots carry state from one command to the next (for example F07 formatted the card in its boot). The
commands that write the camera's state (groups i, j, k, l, q) always ran in a fresh boot.

### 2.2 Coverage

| Outcome | Commands |
|---|---|
| Ran in the emulator | 631 of 636 |
| — answered (a value, a state, or API_SUCCESS) | 379 |
| — answered with an API error (mostly API_ERROR_FAIL: no picture selected, no device, a test pattern refused) | 164 |
| — API_ERROR_UNRESPONSIVE (the asynchronous half; section 3a) | 27 |
| — the lab faulted (an unmodelled device read, or a call through a NULL pointer at 0x801E with all-1 arguments) | 50 |
| — the shell task never got its prompt back (A01, A02, A03, J05, O17, W05, i06, l10, l11, q31, r15) | 11 |
| Read only (usage text and handler; not run: B26, M05 needs 20+ values, R05, q20/q21 take raw addresses) | 5 |
| Screen changed | 6: B01, M80, M81, X13, h02, p32 |
| API function found (vtable target seen in a run) | 544 |
| That function also called by the camera's own code in a short session | 76 |

Not understood: the meaning of most API error answers (they depend on a state the lab cannot set up, such as a
selected picture, a printer, a radio), the SDK setting-id enum, and why the asynchronous calls do not answer.

Classes (column `class`; `basis` says "by name" for a class taken from the method name, or gives the hand note
from `scripts/overrides.tsv`): QUERY 173, ACTION-SAFE 247, ACTION-DESTRUCTIVE 84 (never from a host tool: data
loss, a flash or adjustment write, or a state that may need a battery pull), NEEDS-HARDWARE 125 (printer, radio,
FlashAir, touch panel, lens, flash, EVF, HDMI, 3D), DEAD 7 (API_ERROR_DISABLE_FUNCTION: q49–q55 timing and
process logs). "By name" is a reading, not a test: check a command's row before relying on its class.

### 2.3 Per group

Q / S / X / H / D = QUERY / ACTION-SAFE / ACTION-DESTRUCTIVE / NEEDS-HARDWARE / DEAD. Answered = ran and gave a
value or success. Bytes = the handlers' sizes (to the next handler). Sole-reference bytes = handlers whose only
reference is their table word (aligned words, switch tables and function-level calls; section 5).

| Group | Class | n | Answered | Fault / waits / UNRESPONSIVE | Q / S / X / H / D | Bytes | Sole-reference bytes |
|---|---|---|---|---|---|---|---|
| A | CameraCommon | 40 | 36 | 0 / 3 / 0 | 17 / 12 / 3 / 8 / 0 | 5,528 | 4,325 |
| B | SettingController | 28 | 21 | 1 / 0 / 3 | 12 / 10 / 6 / 0 / 0 | 5,066 | 4,809 |
| C | BackGroundCtrl | 5 | 4 | 0 / 0 / 0 | 1 / 4 / 0 / 0 / 0 | 2,001 | 2,001 |
| D | SoundCtrl | 11 | 7 | 0 / 0 / 4 | 3 / 3 / 5 / 0 / 0 | 1,221 | 1,221 |
| E | DateCtrl | 7 | 7 | 0 / 0 / 0 | 6 / 1 / 0 / 0 / 0 | 1,507 | 1,507 |
| F | MediaCtrl | 20 | 16 | 2 / 0 / 0 | 13 / 3 / 4 / 0 / 0 | 3,225 | 3,225 |
| G | PixelMapping | 2 | 2 | 0 / 0 / 0 | 1 / 0 / 1 / 0 / 0 | 223 | 223 |
| H | ModeCheck | 1 | 1 | 0 / 0 / 0 | 1 / 0 / 0 / 0 / 0 | 125 | 125 |
| I | PowerSupplyControl | 2 | 1 | 0 / 0 / 0 | 1 / 1 / 0 / 0 / 0 | 291 | 291 |
| J | LevelCtrl | 5 | 2 | 0 / 1 / 0 | 0 / 0 / 2 / 3 / 0 | 476 | 331 |
| K | KeyCtrl | 9 | 3 | 0 / 0 / 0 | 1 / 7 / 1 / 0 / 0 | 4,199 | 4,199 |
| L | TouchPanel | 5 | 4 | 0 / 0 / 0 | 0 / 0 / 0 / 5 / 0 | 642 | 642 |
| M | Shooting | 94 | 64 | 1 / 0 / 20 | 32 / 38 / 4 / 20 / 0 | 20,701 | 15,457 |
| N | PlayCommon | 18 | 16 | 0 / 0 / 0 | 11 / 3 / 4 / 0 / 0 | 8,039 | 2,609 |
| O | PlaySingleFrame | 28 | 9 | 8 / 1 / 0 | 7 / 17 / 3 / 1 / 0 | 5,622 | 5,300 |
| P | PlayIndex | 14 | 7 | 3 / 0 / 0 | 6 / 7 / 1 / 0 / 0 | 2,461 | 2,461 |
| Q | PlaySelect | 9 | 4 | 3 / 0 / 0 | 4 / 5 / 0 / 0 / 0 | 1,733 | 1,656 |
| R | PlayMovie | 10 | 3 | 3 / 0 / 0 | 0 / 10 / 0 / 0 / 0 | 1,020 | 1,020 |
| S | PlayRecord | 5 | 4 | 0 / 0 / 0 | 1 / 3 / 1 / 0 / 0 | 249 | 249 |
| T | ReservePrint | 15 | 12 | 3 / 0 / 0 | 4 / 9 / 2 / 0 / 0 | 1,742 | 1,742 |
| U | PlaySlideShow | 8 | 7 | 1 / 0 / 0 | 1 / 7 / 0 / 0 / 0 | 676 | 676 |
| V | PlaySound | 4 | 4 | 0 / 0 / 0 | 0 / 4 / 0 / 0 / 0 | 463 | 463 |
| W | PlayCalendar | 8 | 4 | 3 / 1 / 0 | 4 / 4 / 0 / 0 / 0 | 1,442 | 1,442 |
| X | PlayLightBox | 15 | 5 | 5 / 0 / 0 | 4 / 7 / 4 / 0 / 0 | 2,916 | 2,916 |
| Y | EditResize | 4 | 3 | 0 / 0 / 0 | 1 / 2 / 1 / 0 / 0 | 759 | 759 |
| Z | EditTrimming | 8 | 6 | 2 / 0 / 0 | 2 / 5 / 1 / 0 / 0 | 1,473 | 1,473 |
| a | EditAspect | 7 | 2 | 0 / 0 / 0 | 2 / 4 / 1 / 0 / 0 | 1,386 | 1,386 |
| b | EditColor | 5 | 3 | 2 / 0 / 0 | 1 / 3 / 1 / 0 / 0 | 908 | 908 |
| c | EditRedEyeAdjust | 4 | 3 | 1 / 0 / 0 | 1 / 2 / 1 / 0 / 0 | 465 | 465 |
| d | EditShadowAdjust | 4 | 3 | 1 / 0 / 0 | 1 / 2 / 1 / 0 / 0 | 465 | 465 |
| e | EditBeautyAdjust | 6 | 6 | 0 / 0 / 0 | 1 / 3 / 2 / 0 / 0 | 436 | 436 |
| f | EditRaw | 10 | 5 | 2 / 0 / 0 | 1 / 6 / 3 / 0 / 0 | 1,254 | 1,254 |
| g | EditImageOverlay | 14 | 11 | 1 / 0 / 0 | 5 / 8 / 1 / 0 / 0 | 2,403 | 2,403 |
| h | SelectOverlay | 8 | 4 | 2 / 0 / 0 | 4 / 4 / 0 / 0 / 0 | 1,245 | 1,168 |
| i | SelfAdjust | 14 | 11 | 0 / 1 / 0 | 10 / 2 / 2 / 0 / 0 | 9,289 | 503 |
| j | LifeTest | 4 | 2 | 0 / 0 / 0 | 2 / 1 / 1 / 0 / 0 | 517 | 517 |
| k | Relocate | 2 | 0 | 2 / 0 / 0 | 0 / 0 / 2 / 0 / 0 | 105 | 105 |
| l | Maintenance | 12 | 10 | 0 / 2 / 0 | 9 / 0 / 3 / 0 / 0 | 1,638 | 1,638 |
| m | EasyPrint | 10 | 2 | 0 / 0 / 0 | 0 / 0 / 0 / 10 / 0 | 2,110 | 1,277 |
| n | CustomPrint | 34 | 12 | 0 / 0 / 0 | 0 / 0 / 0 / 34 / 0 | 4,654 | 4,654 |
| o | DeviceLink | 4 | 1 | 0 / 0 / 0 | 2 / 2 / 0 / 0 / 0 | 985 | 684 |
| p | Bluetooth | 34 | 1 | 0 / 0 / 0 | 0 / 0 / 0 / 34 / 0 | 5,380 | 5,380 |
| q | SystemCommon | 55 | 28 | 1 / 1 / 0 | 0 / 30 / 18 / 0 / 7 | 11,118 | 10,832 |
| r | OSDControl | 21 | 13 | 0 / 1 / 0 | 1 / 15 / 5 / 0 / 0 | 3,743 | 3,743 |
| s | Effect | 3 | 0 | 3 / 0 / 0 | 0 / 3 / 0 / 0 / 0 | 1,427 | 1,427 |
| t | FlashAir | 10 | 10 | 0 / 0 / 0 | 0 / 0 / 0 / 10 / 0 | 828 | 769 |

Notes by group (V in the emulator unless marked):

- **A** CameraCommon: mode dial (P = 9), wake-up reason (power button), temperature (safe), IS status (idle), key
  state (A20: 1 = not pressed), display device (720×480 TFT). A01 initializeApi never returns: never send it.
- **B** SettingController: get and set by the SDK's own ids; B19/B22 save and report a Myset bank; B21/B23 are
  UNRESPONSIVE; B03 faulted the lab.
- **E** DateCtrl: E01 gives the clock (2026/12/07 12:00:03 as set). **F** MediaCtrl: card present, mounted, counts;
  F07 format and F10 erase-all answered (destructive).
- **K** KeyCtrl: long-press and repeat registration, exclusion, cancel. None injects a key.
- **M** Shooting: after M01 9 most state reads answer; the OlyApiShootingController methods (one shot, interval,
  self-timer, time-lapse movie) are UNRESPONSIVE; M80/M81 start Live Guide on screen.
- **N–X** playback: need N01 first; then numbers and types answer; showing a frame faults the lab.
- **f** EditRaw: canRaw and startCurrentModeEdit answer; preview faults the lab.
- **i/j/k** self adjust, life test, BASIC store: lists of the factory steps answer; k01/k02 fault the lab.
- **l** Maintenance: version, shipping info, maintenance counters, serial number, damage record (section 3b).
- **q** SystemCommon: thin tests of the runtime (timers, strings, memory, tasks, events, queues, semaphores).
- **r** OSDControl: fixed test patterns over the real drawing functions. **s** live view tests: all three fault the
  lab. **m/n/o/p/t**: print, device link, PENPAL radio, FlashAir: all answer "fail" or "disconnected" with no
  device.

## 3. What they give us

Results of the use runs: `results/uses/` (each item a fresh boot; `scripts/uses.txt` lists them).

### 3a. Testing without hands

The best tools here are not in `sdk api` but in two other U_SHELL families on the same route, `app` and `prm`:

| Need | Command | Emulator (V) | Unproven on a camera |
|---|---|---|---|
| Press a key | `app key o/u/d/l/r/m/i/e/q/zu/zd/mv/p` (OK, arrows, MENU, INFO, erase, quick view, zoom, movie, power) | MENU, ▼, ▶, OK, MENU, MENU walked the menus as a hand does (`results/app-key-walk.png`) | Everything: the route. No shutter and no Fn (custom) key in the list |
| Read or set a setting by the project's ids | `app Get_CameraInfo <info>`, `app Set_CameraInfo <info> <value>` | 394 (Accessory Port menu) read 1 and 447 (Debug Log) read 0, as `mkstate` left them; Set 447 1 then read 1 | That a value set so is kept and acted on as a menu change is |
| Read a prm tag | `prm getval <tag>` (decimal or 0x) | 3505 (0x0DB1, ship flag) = 0 in the lab | The ship flag of a retail body (a useful answer in itself) |
| The SDK's own settings | B02 getSetting, B01 setSetting, B08 count, B09/B10 value/index | B02 reads; B01 with all-1 arguments changed the metering icon in live view. Ids are the SDK's own enum (B08: id 1 has 5 values, 4 has 59), **not** info ids or prm tags | The id → setting map (U; probe: set one setting by keys in the emulator and diff B02 over the ids) |
| Mode | B23 changeMode, A30 setModeDialState, `app modedial` | B23 12 answered API_ERROR_UNRESPONSIVE; A30 answered success, A21 still P; `app modedial 12` left A21 at UNKNOWN | All three |
| Shutter | M87 oneShotTakingPicture after M01 9; `app evtset 2c/30/31/2d` (EV_PRESS/RELEASE_1ST/2ND_RELEASE from K08's list) | M01 and M06 (ctrlRelease) answer success; M87 answers UNRESPONSIVE; the events gave no capture. The lab has no capture path, so this proves nothing either way | Everything |
| Read state after an action | M17 shots left, M16 progress, M75 shooting state, M09 condition (AE/AF lock), A20 keys, A21 mode, A27 temperature, A29 IS status, F01/F03/F12 card, N06/N03 after N01 | All answered; M17 = 13 = the live view counter; N06 after N01: picture 1, file 1, folder 100 = the test RAW | — |
| Playback, RAW edit | N01 startPlayService, then O, P, f groups | N01, N03, N06, f01, f03 answered; O01 (show frame) and f04 (preview) stopped the lab at an unmodelled device (faults 0x7E55E670, 0x7E8F4215) | Everything after f03 |
| Myset | B22 getCustomState, B19 saveCustom, B21 loadCustom (bank, cmd 0 Myset / 1 shortcut / 2 restore) | B22 bank 0: false → B19 → true. B21: UNRESPONSIVE | B21 |

The commands that answer API_ERROR_UNRESPONSIVE (B21, B23, M87, the OlyApiShootingController methods) wait for an
answer from the camera application's state machine. The lab may not run that answer path, or the SDK client may
first need A01 `initializeApi`, which never returns in the lab (U for both).

The two test sheets as scripts (sketch; each line a host call over the route of section 4):

```text
# ISO LOW sheet, steps 2-3 (mode A then M, ISO LOW/200/250/400)
app Set_CameraInfo 447 1                 # Debug Log on
sdk api B23 10                           # mode A        (unproven: UNRESPONSIVE in the lab)
<ISO>  200 ; shutter ; <ISO> LOW ; shutter
sdk api B23 12                           # mode M
<ISO> LOW ; shutter ; <ISO> 200 ; shutter ; <ISO> 250 ; shutter ; <ISO> 400 ; shutter
sdk api M17 ; sdk api N01 ; sdk api N06  # count and the last file number
```

`<ISO>` is a Set_CameraInfo or prm tag not identified here (U), and `shutter` has no proven command. Aperture and
shutter speed need the lens; the lamp in the frame, the resting camera and the light level stay with a hand.

```text
# Myset button sheet (myset-button-4 section 10): steps 1-3 and 7 are menu paths
app key m ; app key r ; app key o ; app key d ...   # every menu step is an app key line
app Get_CameraInfo 447                              # instead of reading the row
# steps 5-6 press Fn: no app key for Fn (U); 8 needs ON/OFF: `app key p` is power on only
```

So a script covers the menu steps and the reads; the steps that this sheet exists for (Fn presses, power cycle)
still need a hand, or a key-injection route for Fn that this run did not find.

### 3b. Understanding the camera

| Command | What it shows (emulator) | Why it matters |
|---|---|---|
| l06 getMaintenanceData | RELEASE (shutter count), STROBE, CLEANING, USF (2 in the lab), LIVEVIEW, LIFE_TEST, BLUR counters | The shutter count of a body, from the firmware's own counter |
| l04 getShippingInfo | DEST_AREA, FLAG, DPS, TIME_ADJUST, MENU_BUTTON; all 0 but TIME_ADJUST in the lab | MENU_BUTTON is the gate of the hidden debug menu (earlier map §4.3): one read on a retail body settles that open question |
| l05 getSystemVersion | boot, user, ROM, lens driver (0x1400), sub-CPU, lens, strobe versions | Versions of the parts without opening a menu |
| l08 getDamageInfo | id, date, param of recorded damage events (none in the lab) | The camera's own fault record; `l09` clears it (never send) |
| A27, A29, A07/A08 | temperature state, IS status, wake-up reason | Live state the project had to find in RAM |
| i03–i12 | the self-adjust step list with names (ADJ_SLF_AFLED_CHK 0x10000E00 …) | A map of the factory adjustment steps |
| B08/B09/B10/B11 | number and values of each SDK setting | A structured settings list, by the SDK's ids |
| `sdk dbglvl N` | the SDK trace level (3 at start); at 0 every API call is traced on the console (`[HLS]: Maintenance::getApiVersion`) | A stock debug log of every API call, on the console and so over USB |
| q22 scSendDbgLog | device 0 prints the line; device 1 ("media") answered success and wrote nothing to the card in the lab. Its function 0x7E99E325 has 48 callers and only prints | No stock log-to-card path was found; our Debug Log stays the card log |
| q54/q55 scProcLogStart/Stop | API_ERROR_DISABLE_FUNCTION | A process log compiled out |

### 3c. Building features on the real API

The handlers show where each API function is (`api_function` column). Three existing features compared:

| Feature | What it does now | The API underneath | Simpler or safer? |
|---|---|---|---|
| Debug Log row (`log-menu`) | Its own menu row, setting 447 through the info getter/setter 0x7E67F822 / 0x7E67F882 | `app Get/Set_CameraInfo` call the same pair | Same: the mod already uses the API layer for the value. The row needs the menu tables either way |
| Myset button (`myset-button-4`) | Own code applies the Myset and restores it | SettingController::loadCustom with LOAD_CMD_MYSET_SHORTCUT (1) and LOAD_CMD_RESTORE (2): the stock shortcut and restore | Possibly simpler: one vtable call per press. It answered UNRESPONSIVE in the lab, so it is unproven (U) |
| Help text / on-screen text | Language table re-pointing (camera-tested) | OSDControl drawFont / drawRect (0x7E98BF23 has GUI callers) | Not simpler: drawn text is not part of the GUI's redraw; the table route redraws for free |

Also useful for new work: KeyCtrl::setLongPressKey (K01, used by the GUI's hidden HIDE_MODE with keys 8 and 9 for
2 s) for a long-press feature; scSetTimer (q01–q04) for a periodic job; MediaCtrl getImageCount and
getAvailableShootCount for card state.

### 3d. Emulator-only use, today

With `scripts/sdkrun.mjs` a lab test can now: type any shell line and read the answer; press keys by name through
`app key` (same as the lab's own key model, but from the firmware's side); read and set info ids and prm tags in a
running camera; start the play service and read file numbers from a card; start RAW Data Edit's current-mode edit
(f03) and Live Guide (M80 changed the screen); read the SDK trace. The lab stopped at an unmodelled device for frame
display (O01), RAW preview (f04), B03 setSettingDetail, and a few others: those faults mark where the lab, not the
camera, ends.

## 4. The routes in: USB, card, serial

### 4.1 Which USB connection (V unless marked)

From the earlier map (`../2026-11-08-feature-map/sections/10f-debug-service.md` §1.4, `10e-connectivity.md`)
and checked again here where marked:

| Gate | Where | Value needed |
|---|---|---|
| USB mode | menu string 266 "Storage" → `api_comm_Start_Communication_Storage` 0x7E6763A2 → connection type 0; PID 0x012E (types 0 and 5) | Storage. Not MTP (type 4), not Print (type 1). Control (types 2/3) is refused |
| PTP task | 0x7F08CDAC: the op must arrive in the PTPCOM task, and gConnectMode (0xA06DE63A) ≠ 2 | type 0, 5 or 6 |
| Accept table | 0x7F0D25A2, 22 × {op, data phase}: 0 none, 1 camera → host, 2 host → camera (read here) | 0x902B is phase 2 (host sends the line), 0x902A is phase 1 (camera sends the text) |
| ADJ session | flag 0xA06DD358, set by ADJ's own OpenSession 0x7F0803EE, which checks no parameter | OpenSession (0x1002) first |
| Sub-op 15 flag bit 1 | 0x7F08433A | must be 0: bit 1 selects S_SHELL ("not support nikomon", response parameter −1) |

No model check, setting, factory flag or password guards the shell route (earlier map, V). The "system" flag of
the brief is the request's parameter 2: bit 0 captures the output, bit 1 is the refused S_SHELL target (V).

How the PTP operation travels in Storage mode (I, strong): overlay B has a handler of SCSI CDBs 0xC0–0xC4
(0x7F0981E0 takes 0xC0 and 0xC3 when idle; 0x7F0984A6 takes 0xC1–0xC4 after a request; V for the code). These are
the five commands of libgphoto2's Olympus wrapper (`camlibs/ptp2/olympus-wrap.c`: 0xC0 send request, 0xC1 send
data, 0xC2 read data, 0xC3 read response, 0xC4 read data length, each inside a mass-storage CBW/CSW). libgphoto2
uses it for Olympus's "Control" PID 0x0110. That the E-PM2 accepts it on the Storage PID 0x012E is **U**: the
probe in 4.4 settles it.

### 4.2 The exchange, and how the text comes back (V in the code; handler round trip V in the emulator)

1. OpenSession: op 0x1002, parameter 1 = a session id. Response 0x2001.
2. Op 0x902B, parameter 1 = 15, parameter 2 = 1 (capture), data phase = the line in ASCII (≤ 127 bytes, no NUL
   needed). 0x7F08433A allocates a 16 KiB block (0x7E506460 → 0x7E507325, pointer at 0x602A9B64), prints the
   prompt and the line, calls 0x7E503CB7, and puts its d0 in the response's parameter 1. Response 0x2001.
3. Op 0x902A, parameter 1 = 47, data phase camera → host. 0x7F083CBC copies the captured text (up to 16 KiB,
   0-terminated) into the data phase, frees the block (0x7E506488). Response 0x2001.
4. CloseSession 0x1003.

Emulator (V, `scripts/adjrun.mjs` + `scripts/adj.s`, `results/adj-roundtrip.txt`): the lab cannot run USB, so a
trampoline calls the two ADJ handlers with the request block their dispatchers pass (p1 at +4, p2 at +8, data
length at +36, data pointer at +44, response at +48), from the S_SHELL task:

| Line, flags | Sub-op 15 response, parameter 1 | Sub-op 47: response, bytes |
|---|---|---|
| `sdk api l07`, 1 | 0x2001, 0 | 0x2001, 232: the getSerialNumber text, byte-equal to the console |
| `help`, 1 | 0x2001, 0 | 0x2001, 370: the 54 family names |
| `sdk api l01`, 0 | 0x2001, 0 | 0x2001, 1 (empty: nothing captured) |
| `help`, 2 | 0x2001, −1 | 0x2001, 1 (`not support nikomon` on the console) |

Not run: the USB stack, the SCSI wrapper, the PTP task, OpenSession, and the data-phase direction checks.

Other ADJ ops that only read (from the accept table and the earlier map; not run): 0x9005 builds a status packet
(0x7F08056A reads 0x1706–0x170C); 0x1014/0x1015 get a device property. 0x900D writes settings directly, 0x902B sub-op 14 is
flash access, and the other sub-ops of 0x9029, 0x902A and 0x902B were not read: a host tool must not send them.

### 4.3 The card route (V for the code read, I for the meaning)

- **ADJSLF** (the in-camera self-adjust client) runs only through `api_adj_Check_Execute_Self_Adjust`
  0x7E675F05: wake reason 9 (API_WUI_SELF_ADJUST) and the ship flag prm 0x0DB1 = 0. A retail camera has the flag
  set (I). Its card files (`%03dPRM%02d/`, `wb_lv001.csv`, `%sCalib.prm`) drive adjustment sequences, not shell
  lines. Not a route.
- **BASIC scripts** (`RCUOLYMP/R0240001.RCU`) are read only by `Relocate::registerCode` (`sdk api k01`, or the
  gated debug menu). Once stored in flash with the `ucr.` header they run at every start (earlier map §2). Their
  `api(code,a,b)` calls the application API, not the shell. A route only after a shell or a mod has stored one.
- **No stock path runs shell lines from a card.** A mod can: read a text file from the card and pass each line to
  0x7E503CB7, as ADJ does (section 6).

### 4.4 Serial

Port 0 (0x98700000) is the console; on attach of accessory id 0x023E the firmware moves it to port 1
(0x98300000). Which pads or connector pins carry either port is **U** (not in the firmware; the E-PM2's multi
connector has USB and AV pins, a UART on it is not known). A board probe with a scope would settle it; it needs the
camera opened.

### 4.5 The probe for the owner's Mac

Goal: learn whether the owner's Mac can reach the shell over USB. Nothing is written on the camera.

What to send, and why it is harmless: OpenSession, then `help` through 0x902B sub-op 15, then the read-back
0x902A sub-op 47, then CloseSession. `help` prints U_SHELL's family names and calls no camera API (V in the
emulator, section 4.2). The read-back only copies and frees the capture block. `scripts/usbprobe.py` sends nothing
that is not in its allow-list (eight lines, each a read in the emulator: `help`, `sdk api l01`, `A21`, `A27`, `E01`,
`F01`, `l04`, `l06`).

On the Mac (the camera on, a card in it, the USB cable in):

```sh
brew install libusb
# on the camera's USB screen choose Storage; then eject the card's disk in Finder
cd /path/to/epm2-tools/experiments/2026-12-07-sdk-api/scripts
sudo uv run --with pyusb python usbprobe.py
```

| Output | Meaning |
|---|---|
| `step 1: no camera 07b4:012e`, other Olympus ids listed | The camera is not in Storage mode (0x012F = MTP or Print). Choose Storage |
| An error at the interface step | macOS kept the mass-storage driver: libusb needs root (`sudo`) and macOS 12 or later to detach it. Linux (`sg_raw` or the same script) is the fallback |
| `SCSI 0xC0: status …` | The camera refuses the Olympus wrapper on the Storage PID. The USB route is closed on this body as far as this probe goes |
| `OpenSession -> 0x2001`, then `0x902B/15 … 0x2001 params [0]` and the family names | The route works: every allow-listed query can run from the Mac |
| OpenSession OK, 0x902B answers 0x2005 or another code | ADJ refuses the op in this connection type: note the code |

What can go wrong: the card's file system if the disk was not ejected first (eject it); a USB stall that needs the
cable out and the camera off and on. The probe cannot reach flash: it has no path to sub-op 14 or to 0x900D.

Commands that must never go to a real camera, and the rule for a host tool: the tool sends only lines on an
allow-list of commands classed QUERY in `sdk-api.tsv` and run in the emulator; it refuses everything else, and it
never sends 0x902B with a sub-op other than 15, 0x902A with a sub-op other than 47, 0x900D, 0x9029 or any write op.
Never: `F07` formatMedia, `F10` eraseALL, `N10`/`O14` erase, `B12`/`B13` resets, `B19`/`B20` Myset overwrite,
`G01` pixel mapping, `J05` level calibration, `i01`/`i02` self adjust, `j01` life test, `k01`/`k02` flash script,
`l09` clearDamageInfo, `l10`/`l11` firmware update, `A01` (it blocks the shell), `A02` power off, the q-group task
and memory commands, `prm setval`/`clear`/`erase`/`psave`, `flash`, and S_SHELL lines.

## 5. Space: which handlers to keep, which to take

Overwriting a handler loses only its shell command (section 1.2): the API function stays. So the question is which
shell commands are worth keeping as tools.

**References (V, static).** Column `sole_ref` = yes when the handler's only reference is its table word: its
address as an aligned word once in block 0, no switch-table word (0x7EC0CC7C–0x7EC0E8C8) into its body, and no
call or jump from another function (`build/map/calls.tsv`). 604 handlers, 101,136 B pass that test. The stricter
test of 2026-12-03 (`exp/combined-probe`, free-area notes §3) also counted unaligned windows and the other three
address aliases and kept 460 (63,300 B); 144 handlers differ only by untriaged windows. Run that stricter test on
each handler of a take list before a build uses it.

**Take first** (no value found for testing or understanding: hardware this body lacks, print and radio stacks,
picture-edit test drivers, test patterns):

| Handlers | n | Sole reference | Bytes |
|---|---|---|---|
| p PENPAL (Bluetooth) | 34 | 34 | 5,380 |
| n CustomPrint | 34 | 34 | 4,654 |
| m EasyPrint | 10 | 9 | 1,277 |
| T ReservePrint (DPOF) | 15 | 15 | 1,742 |
| t FlashAir | 10 | 9 | 769 |
| o DeviceLink | 4 | 3 | 684 |
| L TouchPanel (no touch panel on this body) | 5 | 5 | 642 |
| D sound import (D04-D11) | 8 | 8 | 841 |
| q string and wide-string tests (q05-q17) | 13 | 13 | 3,668 |
| Y-e, g, h picture edits (resize, trim, aspect, color, red-eye, shadow, beauty, overlay) | 60 | 59 | 9,463 |
| U slideshow, W calendar | 16 | 16 | 2,118 |
| 3D (A18, M52-M54, M69, M70) | 6 | 6 | 318 |
| i self adjust, j life test, k BASIC store | 20 | 12 | 1,125 |
| r OSD test patterns | 21 | 21 | 3,743 |
| s live view tests | 3 | 3 | 1,427 |
| **Total** | 259 | 247 | **37,851** |

**Keep** (71 handlers, 22,788 B): the tools of section 3 and the labelled map they give.

| Use | Handlers |
|---|---|
| State after an action | A07 A08 A20 A21 A27 A29, M09 M12–M17 M75, F01–F03 F12 F13, E01 |
| Settings and Myset | B01–B11 B19 B21–B23 B27 |
| Shooting | M01 M06 M07 M08 M11 M87 |
| Playback and RAW edit | N01–N06 O01 O07, f01–f06 |
| Understanding | l01–l08 |
| Keys, timers, debug | K01, q01–q04 q22 q23 |

Everything else (306 handlers) is a middle tier: take it after the first list, one group at a time.

**M06 `ctrlRelease`** (696 B, taken by `space-proof`): in the lab it answered API_SUCCESS after M01 9 with
releaseGo 0, takePicture 1, key ids 2/3/11 (the SDK client's release control). No remote shutter worked in the lab,
so nothing yet depends on it. Keep it taken. Its API function 0x7E9CC884 stays (the camera's own code called it
during boot, live view and the menus in the emulator), so a mod can call it; restore the 696 B only if a host shutter
needs the shell command.

## 6. Recommendation

| # | Use | Effort | What a mistake costs | Next step |
|---|---|---|---|---|
| 1 | **The USB probe**: settles whether a host can drive the camera at all | 15 minutes for the owner; no build, no flash | Nothing written; the worst case is a USB stall (cable out, camera off and on) or a card mounted while the probe takes the interface (eject first) | The owner runs `scripts/usbprobe.py` (section 4.5) in Storage mode and sends the output. Then `sdk api l04` and `l06` (debug-menu gate, shutter count) |
| 2 | **Shell in the emulator for tests** (`scripts/sdkrun.mjs`): `app key` presses, `app Get/Set_CameraInfo` and `prm getval` reads, SDK state reads, play service, inside every lab test | Small: move `sdkrun.mjs`'s three hooks into `emulator/` as a step (`sh:LINE`) of `play.mjs` | None on a camera | Add the step, then rewrite one existing check (for example the Debug Log row: set by keys, read with `app Get_CameraInfo 447`) with it |
| 3 | **A card-file shell runner as a mod feature** (no USB, no cable): at start, read `EPM2CMD.TXT`, pass each line to 0x7E503CB7 with the ADJ capture on (0x7E506460), write the captured text to `EPM2CMD.LOG` | Medium: about 200 B of code in a taken handler, one hook at a late start point; emulator-testable end to end | A bad line can hang the camera like any shell line (power off; remove the file): the runner must read only allow-listed lines, as the USB tool does | Write the spec after the probe's answer; if USB works, this is the fallback for the owner's tests without a computer |

What would make the idea not worth it:

- The probe fails at OpenSession or 0x902B on the Storage PID, and the mass-storage driver cannot be detached on
  macOS: then the shell stays an emulator tool, and use 3 (card runner) is the only camera route.
- The asynchronous API half (UNRESPONSIVE: loadCustom, changeMode, one shot) does not answer on the camera either:
  then the shell drives keys and reads state, but not the shutter, and the test sheets keep their hands.
- Every probe or test costs a camera run (`camera-run-cost`): if the route does not save at least one run per
  feature, it is not worth more work.

## Files

| File | What |
|---|---|
| `sdk-api.tsv` | All 636: name, method, handler, size, references, arguments, result, class, basis |
| `results/runs.jsonl` | Every run behind the TSV: the line, the service started first, prompt, fault, vtable targets, console text |
| `results/uses/`, `results/app-key-walk.png` | The use runs of section 3 and the `app key` menu walk |
| `results/adj-roundtrip.txt`, `results/apiuse.json` | The ADJ round trip; the API functions the camera's own code called |
| `results/items/` | The item lists of passes 1 and 2 |
| `scripts/collect.py`, `scripts/overrides.tsv` | Builds `sdk-api.tsv` from the runs; the hand classes |
| `scripts/uses.txt` | The use runs |
| `scripts/sdkrun.mjs` | Boot lab driver: feeds shell lines to the console, reports each (text, prompt, lab time, vtable targets, screen) |
| `scripts/sdkapi.py` | `table` (the 636 from the firmware), `run` (one fresh boot per item), `chunk` (many items per boot) |
| `scripts/adjrun.mjs`, `scripts/adj.s` | The ADJ sub-op 15 / sub-op 47 round trip in the lab |
| `scripts/apiuse.mjs` | Counts which API functions the camera's own code calls during boot, menus and playback |
| `scripts/usbprobe.py` | The camera probe of 4.5 (not run) |
| `scripts/isites.txt` | The 602 `calls (aN)` / `jmp (aN)` sites in the handler range, watched by `sdkrun.mjs` |

Reproduce (stock firmware in `firmware/stock/E-PM2/`, `uv run epm2mod init` done; STATE from
`emulator/mkstate IMAGE STATE p`; CARD a folder with `DCIM/100OLYMP/PB130001.ORF` from `emulator/testraw/`):

```sh
export E101_STATE=/path/to/state-p.json E101_CARD=/path/to/card E101_RTC=2026-12-07T12:00:00
P=experiments/2026-12-07-sdk-api/scripts
uv run python $P/sdkapi.py table > /tmp/scratch/table.tsv
uv run python $P/sdkapi.py run /tmp/scratch/p1 --all -j 6
uv run python $P/sdkapi.py chunk /tmp/scratch/p2play --file experiments/2026-12-07-sdk-api/results/items/p2-play.txt --prefix N01
CARDLS=1 uv run python $P/sdkapi.py run /tmp/scratch/uses --file $P/uses.txt
emulator/emu-run stock $PWD/$P/apiuse.mjs experiments/2026-12-07-sdk-api/results/targets.txt /tmp/scratch/apiuse.json
emulator/emu-run stock $PWD/$P/adjrun.mjs "sdk api l07" 1
uv run python $P/collect.py /tmp/scratch/table.tsv experiments/2026-12-07-sdk-api/results/refs.tsv \
  experiments/2026-12-07-sdk-api/results/argc.tsv /tmp/scratch/apiuse.json /tmp/scratch/sdk-api.tsv /tmp/scratch/p1 ...
```

`results/refs.tsv` (name, aligned entry words, switch-table words, calls into the body) came from a scan of block 0
and `build/map/calls.tsv`; `results/argc.tsv` is the argc each handler checks first (static read).

## 7. Camera result of the USB probe (2026-12-07)

The owner ran `scripts/usbprobe.py` (with the libusb-package backend of commit a48a531) on a Mac with Apple silicon
(macOS 15.7), the camera body BGC5… in USB mode Storage, through a Thunderbolt dock, with `sudo`. The camera ran a
test build of EPM2Mod; the probe uses only stock code. Output (kept locally, not in the repository):

| Step | Result |
|---|---|
| 1 | camera found 07b4:012e |
| 2 | interface 0, class 8 (mass storage), taken from macOS |
| 3 | OpenSession → 0x2001 |
| 4 | 0x902B sub-op 15 `help` → 0x2001, parameters [0, 0, 0, 0] |
| 5 | 0x902A sub-op 47 → 0x2001, 370 bytes: U_SHELL's 54 family names |
| 6 | CloseSession → 0x2001 |

Verified on the camera: the Olympus SCSI wrapper (0xC0–0xC4) works on the Storage product id 0x012E; ADJ answers
there with no factory flag; a shell line runs and its output comes back; macOS lets a root process take the
mass-storage interface. The camera kept working. So a host can run any shell line on this body over a normal USB
cable. The allow-list stays the guard: only lines classed QUERY and run in the emulator are sent.

### 7.1 The seven read lines on the camera (2026-12-07)

The same set-up, one session per line. Every line answered 0x2001 with parameters [0, 0, 0, 0].

| Line | Camera's answer |
|---|---|
| `sdk api l01` getApiVersion | 0, major 0, minor 0, revision 0 |
| `sdk api A21` getModeDialState | 9, API_MODE_DIAL_P |
| `sdk api A27` getTemperatureState | 1, CAMERA_TEMP_SAFE |
| `sdk api E01` getCurrentDateTime | 2026/12/06 22:23:43 (the camera's clock), API_SUCCESS |
| `sdk api F01` getExistMedia | 2, API_MEDIA_SD_CARD |
| `sdk api l04` getShippingInfo | DEST_AREA 2, FLAG 1, DPS 1, TIME_ADJUST 1, MENU_BUTTON 0 |
| `sdk api l06` getMaintenanceData | RELEASE 0x339E (13,214), STROBE 0x221 (545), CLEANING 0, USF 0x704 (1,796), LIVEVIEW 0, LIFE_TEST 0, BLUR 0x2EAB (11,947) |

So the `sdk api` wrappers answer on the camera as in the emulator. RELEASE is the shutter count. MENU_BUTTON 0 keeps the
hidden debug menu closed on this body.

## 8. Driving a camera test from the Mac (2026-12-07)

Goal: run the parts of a camera test sheet that need no hands from the Mac, over the USB route of section 7. Labels
as above; "lab" is the emulator boot lab, stock v1.6 image unless named, P-mode state, the test card.

### 8.1 The 54 families (`family.tsv`)

Each family was run in a fresh boot with no argument and with `help` (all 54 gave the prompt back but `shell`), and
the sub-commands of the priority families were run one by one (`results/` keeps the transcripts named below; the
rest is in the scratch folder). `family.tsv` has one row per sub-command or help line: arguments, effect, whether it
survives power-off, class, evidence, and `tool_line`, the pattern `epm2usb.py` accepts.

| Class | Rows | Meaning |
|---|---|---|
| READ | 101 | prints state, changes nothing |
| SHELL | 32 | changes only a debug level, a trace switch or the shell's folder |
| SETTING | 6 | writes a camera setting in RAM (8.2 b says when it lasts) |
| KEY | 17 | posts a key event, as a hand press does |
| RAM | 35 | other RAM state: services, buffers, debug modes |
| ERRLOG | 3 | prints state and also writes a record into the firmware's error log (`fcs info`, `dbg show`, `art frame`, V lab) |
| CARD / FLASH | 14 / 12 | writes the card / writes flash or the stored settings |
| HW | 59 | drives hardware: shutter mechanism, lens, sensor, IS unit, flash, audio, display, power |
| STOP | 11 | powers off, sleeps, or keeps the shell (`shell`, `pwr off`, `sdk shutdown`, `app key p`) |
| U | 41 | not read (no help text, or a help line that does not say) |

63 rows have a `tool_line`: READ, SHELL, SETTING and KEY rows that ran in the lab with no setting change, no card
write and the GUI still answering (one boot of 95 lines, `app tool getmodeinfo` before and after: no info id
changed; card writes 0; V lab). Most other rows are classed from the help text only (I).

Findings beyond NOTES 3a (V lab unless marked):

- **`app tool getmodeinfo`** prints all 736 info ids as `@D<id>,<value>,...` (about 12 KiB, under the 16 KiB
  capture, whose bound 16,383 is in the append routine 0x7E42639A, V code). A diff of two dumps names the info id
  a menu action changed. That is how the ids below were found.
- **`ui key skey <key> <0|1>`** sets a key's level inside UI_IN (0 = pressed). UI_IN then posts the event through
  its own emitter 0x7E50A7AC, as for a hand press. It is the most hand-like key route.
- **`mcon if camera_set <mode>`** changes the shooting mode (1 P, 2 A, 3 S, 4 M): live view showed M, then A
  (`results/mode-set-lab.png`), but `sdk api A21` still read P. The key route changes both.
- **`file ls -l`, `file cd`** list the card through the camera's own file system: names, sizes, clusters.
- **`dbgall`** runs a fixed list of three reads. **`sdk`** has 30 sub-commands; `shutdown`, `sleep` and kin stop.

### 8.2 Answers

**a. Keys (V lab for the event path; the camera's reaction U).** Every key reaches the app's event entry
0x7E880F0C with the same word as the hand key (watched in the lab for MENU, OK, INFO, erase, Fn, movie):

| Key | Event word (press / release) | Command | Lab check |
|---|---|---|---|
| ▲ ▼ ◀ ▶ OK | 0x0200000(5,6,7,8,4) | `app key u/d/l/r/o`, `ui key skey 5..8 / 4` | live control walk, `results/live-control-walk.png` |
| MENU | 0x02000089 | `app key m`, `ui key skey 137` | menu opened and closed |
| INFO | 0x02001205 | `app key i`, `ui key skey 4613` | same call as the hand key |
| Playback | 0x02000087 | `app key q` (help: QUICKVIEW) | same screen as the hand key |
| Magnify | 0x0200000A | `app key zu` (help: ZOOMUP) | same screen as the hand key |
| **Fn** | 0x0200000B | **`app key zd`** (help: ZOOMDOWN), `ui key skey 11` | same call as the hand key; the SDK key table 0x7EBD05B8 maps 0x0200000B to EV_PRESS_CUSTOM_KEY (V firmware) |
| Movie record | 0x02001209 | `app evstat 2001209` then `2011209`, `ui key skey 4617` | same call as the hand key; the table maps it to EV_PRESS_MOVIE_KEY |
| Erase | 0x02000084 | `app key e` | same call (left out of the tool) |
| **Shutter half / full** | 0x02000100 / 0x02000101 | **`ui key skey 256 0` / `ui key skey 257 0`**, release with `1`; or `app evstat 2000100` / `2000101` | UI_IN posted 0x02000100 and 0x02000101 at 0x7E880F0C as for a hand press; the app's handler compares exactly these four words (0x7E67D6B4, V code) |
| Power | 0x0200000C | `app key p`, `ui key skey 12` | left out of the tool |
| Control dial | 0x0202xxxx / 0x0203xxxx (table rows 0x02021901, 0x02031902) | not tried | whether this body sends them is U |

The `app key` letters of the help text are another body's names: on this body `zd` is Fn, `q` playback, `zu` magnify,
and `mv` (0x160A) is in no table (no effect in the lab).

Shutter: no command was found that fires the shutter through a path other than the key events, apart from the
factory paths `mec still`, `cam still` and `take exec`, which drive the mechanism and the sensor directly (HW,
never sent). A key event enters the same function as a hand press, so the capture should be the camera's normal one
with its normal file and EXIF (I, strong). The lab cannot show it: it has no capture path, and its S1/S2 pins give
nothing. M87 oneShotTakingPicture stays UNRESPONSIVE (NOTES 3a). Camera probe: one `ui key skey 257 0` / `1` with the
camera able to shoot (see f), then compare the file with a hand shot.

**b. Settings (V lab, unless marked).** Ids found by `getmodeinfo` diffs around a live control change:

| Setting | Info id | Values seen |
|---|---|---|
| ISO | 6 | AUTO 0, 200 = 1536, then +85 or +86 per third stop (250 = 1621, 320 = 1706, 400 = 1792 ... 25600 = 3328); LOW = 1280 on `iso-low-3` |
| Image quality | 10 | LN 1 → MN 5 after one ▶ |
| Drive | 555 | Single 0 → Sequential H 2; 549 and 625 changed with it (I: 555 is drive, its tag's functions log `continue`) |
| Debug Log | 447 | 0 / 1 |
| WB | 9 | AUTO 0 → Sunny 1 |
| Shooting mode | `sdk api A21` (P 9, A 10, M 12); `mcon if camera_get2` (1, 2, 4) | |
| Myset banks | 1000–1003 (bank state, prm 0x8981; NOTES feature map) | not set here |

`app Set_CameraInfo 6 1536` read back at once. Live view did not redraw; live control then opened on ISO 200. The
strip moves the value at each ◀ ▶, before OK. `app Set_CameraInfo 447 1` on `iso-low-3` switched the log on: the
next MENU wrote `EPM2LOG.BIN` (1,024 B). Set_CameraInfo is the function the GUI calls (0x7E67F882; the `iso_set`
probe of iso-low sits in its branch for setting 6), so the next capture should use the value (I). It has no range
check (V code), so the tool only sends values the lab showed or the camera itself reported.

Persistence (V lab): a setting has a current value and a stored (user) value (the first two numbers of a
`getmodeinfo` row). A live control ISO change writes both (and id 295, the panel's cursor); `app Set_CameraInfo 6`
writes only the current one, and a mode change P → A → P brought the old ISO back. With `app Set_CameraUserInfo 6`
as well, the ISO survived the mode change. So a test sets both to act like the menu; a shell value set with
Set_CameraInfo alone is undone by the next mode change (and, I, by a power cycle). That the stored value is what
power-off saves to flash is inferred (MODE store; the lab's power-off save was not run). Each shooting mode has its
own ISO (M showed 200 while P had AUTO).

**c. Mode.** The E-PM2 has no mode dial: the shooting mode is the first screen of MENU (the sheets' "MENU, ▲ or ▼
until the text reads Set the Aperture Manually, OK"). `app key m`, `app key d`, `app key o` set A, two ▼ more set M,
and `sdk api A21` followed (V lab). Shutter speed and aperture in M need the lens (lab: none).

**d. Reads after an action.** Shots left and frames still to be saved: `sdk api M17` (`available`, `waitSave`).
Card busy: `sdk api F20 2` (isMediaWriting) and `file dbginfo` (`fileclbk` jobs). Exposure and focus the camera
chose: `sdk api M09 1` (Iso, Fnumber, shutterSpeed, aeLock, afLock, isFocus, focus areas). Take sequence: `take
dbginfo`, `exp info`. Files: `file ls -l` in the folder (names, sizes; the last name is the newest number), or
`sdk api N06` after N01 (switches to playback; not in the tool). All V lab as reads; their values after a real
capture are U. A hang like the one of 2026-12-07 shows as a line that does not answer: the tool's USB read times
out after 5 s.

**e. Debug Log and files over the same connection.** The log is flushed when the GUI enters a menu (logging
reference), so `app key m` flushes it (V lab on `iso-low-3`). In Storage mode that depends on the GUI taking keys (U,
camera-1 settles it). Reading files: ADJ's accept table (0x7F0D25A0, read from lab RAM with `scripts/memdump.mjs`)
has 22 ops and no GetObjectHandles or GetObject (V), so there is no PTP file read on this route. The camera is a USB
disk in Storage mode: after CloseSession the tool hands the interface back to macOS (attach_kernel_driver), and the
card's disk can mount again for a normal copy (I; if macOS does not re-mount, unplug and plug). `file cat` and
`file rawread` print a file or a sector through the shell; too slow for photos (U on the camera in Storage mode).

**f. Shooting while connected.** Not settled. The shell ran in Storage mode on the camera (section 7). In Storage
mode the computer owns the card (mass storage), so the camera cannot write a photo (I, strong; Olympus bodies show a
USB screen and take no pictures). camera-1 reads `sdk api F19 2` (the camera's mount state) and `A12` (USB state)
to settle it, and shows whether MENU acts on the USB screen. If the camera cannot shoot while connected:

| Option | What it gives | Cost | What a mistake costs |
|---|---|---|---|
| Alternate: script the settings over USB, unplug, shoot by hand, plug in, copy files over the same cable | Settings, reads, file copy without moving the card; shots stay by hand | Small: a `pull` step | None beyond today's route |
| A card-file runner in the mod (NOTES 6, use 3), started from a Custom Menu row, not at start-up: runs allow-listed lines from `EPM2CMD.TXT`, writes the captured text to `EPM2CMD.LOG` | Whole sheets with shots, no cable | Medium: about 200 B, the menu-row infrastructure of `log-menu`, emulator-testable end to end | A bad line hangs the camera like a hand mistake (battery out, remove the file). A start-up hook is avoided: a crash at start-up is the failure with no known way back |
| PTP mode 0x012F (MTP) | none: ADJ answers only connection types 0, 5 and 6 (NOTES 4.1); MTP is 4 | — | — |
| A mod hook that starts ADJ in shooting mode | the shell over USB while shooting | Large: the USB stack and connection state | High: USB and start-up code |

### 8.3 `scripts/epm2usb.py`

One USB session for a whole script. Steps: `send LINE`, `expect REGEX`, `save NAME REGEX` (later lines use
`{NAME}`), `wait SECONDS`, `until SECONDS /REGEX/ LINE` (repeat until the answer matches: "until the card is not
busy" is `until 30 /OLY_FALSE/ sdk api F20 2`). It writes a transcript as it goes (`SCRIPT.log`).

Guards: every line must match a `tool_line` of `family.tsv` (classes READ, SHELL, SETTING, KEY); the never-send
list of 4.5 is checked first; `app Set_CameraInfo` and `Set_CameraUserInfo` only for 6 and 447, with a value the lab showed or the
camera reported earlier in the run (so "set back to the old value" works); PTP ops other than OpenSession,
CloseSession, 0x902B sub-op 15 flag 1 and 0x902A sub-op 47 raise an error before anything is written. The whole
script is checked before the session opens; a refused line sends nothing (exit 2). `--dry-run` prints each line it
would send. `usbprobe.py` is unchanged; the tool imports its `Wrap`. Tests (no camera): `scripts/test_epm2usb.py`,
9 tests (allow-list, refusals, restore values, op guard, the CBW and PTP framing, the runner, the dry run of camera-1).

### 8.4 The first camera script: `scripts/camera-1.txt`

18 lines in one session: USB and card state, the shutter count, the ISO setting read, set to 200, read, set back,
read; MENU twice; mode, shots left, exposure, the card's root folder; the shutter count again (it must not change).
No shot, no card write, no flash write; the ISO is set with Set_CameraInfo only, so even if the set-back failed,
the next mode change or power cycle would restore it (8.2 b). Run in the lab through the
runner: exit 0 (`results/camera-1-lab.txt`, screens `results/camera-1-lab.png`: menu opened and closed).

On the Mac, camera on, USB mode Storage, the card's disk ejected in Finder:

```sh
cd /path/to/epm2-tools/experiments/2026-12-07-sdk-api/scripts
sudo "$(command -v uv)" run --with pyusb --with libusb-package python epm2usb.py camera-1.txt
```

| Result | Meaning |
|---|---|
| `# exit 0`; `expect /value:1536\b/: ok`; both RELEASE values equal | Settings can be set and read back over USB in Storage mode |
| `expect /value:1536\b/: FAILED` | Set_CameraInfo is refused while connected (its lock byte 0x605A5B50, I). Nothing changed |
| The second ISO expect FAILED | The ISO stayed at 200: set it back by hand after unplugging |
| The monitor showed the menu after the first MENU, live view or the USB screen after the second | Keys work while connected |
| The monitor did not change at MENU | The GUI ignores keys on the USB screen: key steps need the runner of 8.2 f |
| `MOUNT_STATE_UNMOUNTED` after `F19 2`; `file ls -l` gives an error status | The camera has given the card to the computer: it cannot shoot while connected |
| `MOUNT_STATE_MOUNTED` and a listing | The camera still has its card: try one shot in camera-2 |
| `REFUSED` | The tool refused a line; nothing after it was sent |
| `USB: ...` timeout | A line hung: cable out, camera off and on |

### 8.5 Plan

The two sheets as script steps (counted from the sheets' rows):

| Sheet | Steps a script does | Needs hands |
|---|---|---|
| ISO LOW (`exp/iso-low` 10.7, 9 steps) | Step 1 (quality, drive, Debug Log by id or keys), the mode and ISO changes of 2, 3, 4, 8 (ids 6 and the MENU path), 5 and 6 (RAW Data Edit and menu paths as keys), 9 (files over the cable): about two thirds of the key presses | The scene with and without the lamp, aiming (4, 7), shutter speed and aperture (lens), the power cycle of 8, looking at the screen in 6; the shots unless f allows them |
| Myset button (`exp/myset-button-4` 10, 9 steps) | Menu paths 1–3 and 7, the Fn presses of 5 and 6 (`app key zd`), the log copy of 9: 7 of 9 steps' actions | Watching the icons (4–6; the log records the state), the power cycle of 8 |

Next two increments:

1. **camera-1, then a `pull` step** (half a day): settles f and whether keys and settings act in Storage mode;
   `pull` hands the disk back and copies `EPM2LOG.BIN` and the new photos into the run's folder. A mistake costs
   nothing beyond today's route (reads, one RAM setting set back).
2. **If the camera cannot shoot while connected: the on-demand card runner** (about two days with emulator tests).
   A Custom Menu row runs the allow-listed lines of `EPM2CMD.TXT` with the ADJ capture on and writes
   `EPM2CMD.LOG`; the same allow-list file as the host tool. No start-up hook. A mistake costs a battery pull and a
   card edit; a bad build is caught by `hookcheck.py`, `boot-test` and `update-path-test`.

Doubts: a menu change may update related ids (the drive change moved 549 and 625 too); for ISO the only other id
was the panel cursor, other settings need a `getmodeinfo` diff before a script sets them. A21 and
`mcon if camera_set` disagree (8.1). The power-off save of a shell-set value is inferred. Whether macOS re-mounts the
disk after the tool releases it is unknown.

## 9. Camera result of `camera-1` (2026-12-07)

`scripts/epm2usb.py camera-1.txt` from the owner's Mac, the camera (shutter count 0x339E, the body of section 7) in USB
mode Storage. The transcript is kept locally, not in the repository. It ended `# exit 0`.

| Question | Camera's answer |
|---|---|
| USB state | `getUsbState` API_CONNECTED |
| Card, for the application | `getMountState` MOUNT_STATE_UNMOUNTED; `isMediaWriting` false; `getAvailableShootCount` available 0 |
| Card, for the shell | `file ls -l` lists the card's root (DCIM, DCOLYMP, EPM2LOG.BIN, EPM2LOOK.BIN, …) |
| A setting | ISO (id 6) read 0 (Auto), set 1536, read 1536, set back 0, read 0 |
| Keys | `app key m` twice: the owner saw no change on the monitor; the mode read P before and after |
| Shutter count | 0x339E before and after; USF (dust reduction) 0x705, one more than in section 7 |

So, while connected in Storage mode: settings are set and read; keys do not reach the screen; the application has
no card, so the camera cannot shoot (I, strong: available 0, unmounted). A test therefore cannot shoot over a
Storage connection. The routes left are the card-file runner of section 6 (a Custom Menu row, never a start-up
hook) and, untested, the other USB modes.

## 10. Runtime reads, memdump, camera-2, `epm2mod cam` and the card runner (2026-12-07)

Lab = the boot lab as in section 8 (stock v1.6, P-mode state, the test card plus a 29-byte `TEST.TXT`), each read in
a fresh boot. Byte counts are console text with CR, so a little more than the camera's capture holds.

### 10.1 The runtime reads in the lab

| Line | Lab answer | Bytes | Tool |
|---|---|---|---|
| `app tool getmodeinfo` | `@S`, 736 rows `@D<id>,<current>,<stored>,…` (ids 0–1034), `@E` | 13,115 | allowed (V lab) |
| `app show modeinfo` | ids 0–700, columns def, cur, user and 7 more | 36,518 | allowed; over USB the capture keeps ids 0–320 |
| `lens data lens` / `adapter` | without a value: the list of data blocks (0–33, 255 all); with a value: NO CONNECTED DEVICE | 1,414 / 493 | allowed with a value (I code: the printers read the RAM copy that 0x7E51FD09 returns; no lens call seen) |
| `lens confdata lens` / `adapter` | id 0 0 0 0 0 0, serial empty, firm_version 0 | 113 | allowed |
| `pwr vbat` / `pwr level` / `pwr tmp` | vbat16 0x200, vbat8 0x80 / Level 0x64 / tmp 0x200 (lab constants) | 55 / 36 / 32 | allowed |
| `take dbginfo` | take sequence state 0, mask 7, history, take-ready, take-pic, rec-view blocks, all idle | 1,066 | allowed |
| `rec dbginfo` | 27 record threads, all zero | 1,937 | allowed |
| `cam dbginfo` | cam.c IDLE, still and live-bulb phases empty, cam_set lists NULL | 7,161 | allowed |
| `cam mem` | small pool 136 blocks of 128 B (29,440 B area), large pool 4 of 512 B (6,144 B used) | 361 | **added** (V lab; was I) |
| `exp info` | take_expose state 1, live_view 0, clip 0 | 359 | allowed |
| `file dbginfo` | fileclbk no job, file memory pools, logsec tickets, SD controller registers | 1,773 | allowed |
| `app show evque` | event queue at 0x605A01F8, 300 slots, count 0, the last 9 event words | 5,276 | allowed |
| `file cat TEST.TXT` | cls 2, len 29, the text | 126 | **not** allowed: it prints the file raw (a NUL ends the capture) for as long as the file is |
| `file rawread 0` | status 0, sector 0 in hex (the lab card's MBR, 0x55AA at the end) | 2,440 | **added** with `-c CLS SCT` (V lab) |

Every read: prompt back, card writes 0, no lab fault. `cam mem` and both `rawread` forms are new in the allow-list;
`lens data lens|adapter <n>` and `lens confdata adapter` too.

### 10.2 `file memdump`, `file memload` and calling an address

`file memdump NAME ADR LEN` (handler 0x7E5C3415, V code): argc ≥ 4; NAME becomes an 8.3 name in the shell's
folder (0x7E5C3BDB upper-cases it; there is no path); ADR is parsed `%x`, LEN `%d`; the source is
`(ADR & 0x1FFFFFFF) | 0xA0000000`, the uncached alias of the same RAM; it posts one write request to the file
system (0x7E5BCD9D, request type 0) with LEN and LEN/512 rounded up sectors. It writes one file and nothing else.

Lab (V): `file cd /`, `file memdump EPM2MEM.BIN 7e47b368 256` → status 0, a 256-byte file at cluster 3334;
`file rawread -c 3334 0` printed the sector: its 512 bytes equal block 0 at 0x7E47B368 in the image, lab RAM at
0x7E47B368 and lab RAM at 0xBE47B368 (the alias). Bytes 256–511 of the sector are the next RAM bytes: the write is
whole sectors, the file size is LEN. Block 0's first bytes (0x7E421020) and its last 256 bytes (0x7F1A0EE0) dumped
too. A memdump onto an existing name replaced that file (TEST.TXT, 29 → 16 bytes). A second or third card write in
one boot sometimes failed with status 0x1418 (`DOSMEM_WRITE`), and the file of that name was then gone; once a
later `file ls -l` failed too. Whether this is the lab's SD model or the camera's file system is U; the tool
therefore allows one memdump per run.

`file memload NAME ADR [LEN]` (0x7E5C3701, V code): opens NAME (it must exist), LEN defaults to and is capped at
the file size, then reads whole 512-byte sectors into `(ADR & 0x1FFFFFFF) | 0xA0000000`. No address check: it can
overwrite any RAM, up to 511 bytes past LEN. It calls nothing. Never sent.

No shell command that calls a given address was found (I: a search of the help and usage texts for call, exec,
jump with an address or function argument). The candidates read: `exp call` prints its usage on both branches
(0x7E69EEBF → 0x7E69EEAF, V code); `app evexec` posts an event word; `sdk dbgfunc ID 0|1` sets a function-enable
flag (0x7E99ABD6 → 0x7E987D3C, V code). Raw memory writes are `file memload`, `sdk api q20` scMemcpy and `q21`
scMemset, `rec write`, `play load` / `play yc`; all are on the never-send list.

Tool rule (`epm2usb.py` and `epm2mod cam`): `file memdump` only as `file memdump EPM2MEM.BIN <8 hex digits>
<1–4096>`, only after `file cd /` with no other `cd` since, once per run, with ADR..ADR+LEN inside block 0's RAM
0x7E421020–0x7F1A0FE0 (read in the lab at its start, middle and end). Any other memdump form is on the never-send
list. Classes in `family.tsv`: memdump CARD (the one row with a tool_line), memload RAM, `exp call` READ (usage
only), `sdk dbgfunc` RAM, `file cat` READ without a tool_line.

### 10.3 camera-2

`scripts/camera-2.txt`, 38 lines in one session, nothing changed but one card file:

1. `sdk api l06` (shutter count saved), `l05` versions, A12 USB state, F19/F20 card, M17 shots left.
2. Battery and temperature: `pwr vbat`, `level`, `tmp`, `pbhtmp`, `get_src`, `vac`, `sdk api A27`.
3. Lens and adapter: `lens confdata lens|adapter`, `lens data lens|adapter 255`, `lens pow`, `lens polling`.
4. Settings: `app tool getmodeinfo` (expect `@E`: the whole table came back), `getmodeconf`, `app show modeinfo`
   (cut at 16 KiB).
5. Task state: `take`, `rec`, `cam dbginfo`, `cam mem`, `exp info`, `file dbginfo`, `app show evque|exec|hist`.
6. `file cd /`, `file ls -l`; the shutter count again (expect equal).
7. `file memdump EPM2MEM.BIN 7e47b368 256` (expect status 0), `file ls -l` (save the cluster), `file rawread -c
   {cls} 0` (expect the first row `45 2d 50 4d 32 20…`, "E-PM2" and spaces), the shutter count a third time.

Every answer fits the 16,383-byte capture except `app show modeinfo`, which has no range argument. The memdump
section is last, so a failure there loses no other answer.

Lab (`scripts/labreplay.py`, `results/camera-2-lab.txt`): exit 0, every expect ok, the card afterwards holds
`EPM2MEM.BIN` (256 B). The lab cannot answer: lens and adapter data (no lens: NO CONNECTED DEVICE), battery, power
source and temperature (constants), USB state (DISCONNECTED) and mount state (MOUNTED), shots left (13), the
counters (0), the versions of parts it does not model (API_ERROR_FAIL), and the task states after real use. It
does answer the memdump path, the card listing and the settings table's shape.

Expected on the camera, and what each other result means:

| Result | Meaning |
|---|---|
| `# exit 0`; RELEASE equal three times; `rawread` row 0 starts `45 2d 50 4d 32` | Every read works in Storage mode, and a memory read comes back over the shell (the transcript holds the 512 bytes) |
| `expect /@E/: FAILED` | getmodeinfo was cut: the camera's table is longer than the lab's. Nothing changed on the camera; split it in the CLI |
| `expect /status = 0x0000/: FAILED` after memdump | The shell's file system cannot write while the computer holds the disk (status code in the line before). No file, or a removed EPM2MEM.BIN |
| `save cls ... FAILED` | The file is not in the listing (as above) |
| The rawread row differs | The camera's RAM at 0x7E47B368 differs from the image (an EPM2Mod build with code there, or the alias reads differently): compare with the image |
| A `USB:` timeout | A line hung: cable out, camera off and on; the line before it in the transcript is the cause |

### 10.4 `epm2mod cam` (production CLI)

`cli/src/epm2mod/camshell.py` with `epm2mod cam run SCRIPT`, `cam snapshot OUT`, `cam diff A B` (group "For
developers", needs a checkout). The engine is the one of `epm2usb.py`: never-send list first, the allow-list from
`data/cam/allow.json` (manifest key `cam_allow`; the 70 tool lines of `family.tsv`, the setting values and names,
the memdump limits), the four PTP operations, the transcript. `snapshot` sends 8 lines (battery, `l06`, lens and
adapter, getmodeinfo) and writes `settings`, `counters`, `battery`, `lens`, `adapter` and the raw `answers`;
`diff` prints each changed setting with the project's name where it has one (ISO, WB, Image quality, Fn
Function, Debug Log, Load Looks, Peaking, Drive) and each changed value, exit 1 when they differ. `--dry-run` on run
and snapshot. pyusb and libusb-package are the optional group `usb` (`uv run --extra usb`); without them, or
without root on macOS, it exits 6 with the reason. 21 unit tests without a camera (`cli/tests/test_camshell.py`).
`epm2usb.py` stays a stand-alone proof of concept: it is what the owner's Mac runs from a copied folder, so it
cannot import the package; the two guards hold the same rules.

### 10.5 The card runner

Plan only: `CARD-RUNNER.md`. A Custom Menu row runs the allow-listed lines of `EPM2CMD.TXT` through the ADJ
capture path and writes `EPM2CMD.LOG`; the allow-list is compiled into the firmware; the code goes into a run of
take-first handlers (p group) after the strict reference test; five Debug Log events. No start-up hook, so the
worst case of a mistake is a battery pull. About two days with the emulator proof, then one flash; its first
camera question is whether a posted full press takes a picture (U).

### 10.6 Files

| File | What |
|---|---|
| `scripts/camera-2.txt`, `results/camera-2-lab.txt` | The camera script and its lab run |
| `scripts/labreplay.py` | Runs an `epm2usb.py` script in one lab boot and writes the transcript the camera would give (no echo, no CR, 16,383 bytes per answer) |
| `CARD-RUNNER.md` | The card-file runner plan |

## 11. Camera result of `camera-2` (2026-12-07)

First try: the session timed out at `app show modeinfo` (about 36 KB of output) after 21 lines that all answered;
the line was removed (commit 01c5d14). Second try, after a power cycle, the camera of sections 7 and 9 in USB mode
Storage: 37 lines, `# exit 0`. Transcripts kept locally, not in the repository.

| What | Camera's answer |
|---|---|
| Versions (`sdk api l05`) | BOOT 0x1001, USER 0x1600 (firmware 1.6), LENS_DRIVER 0x1400, SUB_CPU2_1 0x1393; lens CPU, accessory and strobe: API_ERROR_FAIL (none read in this state) |
| USB and card | API_CONNECTED; MOUNT_STATE_UNMOUNTED; not writing; 0 shots available (as section 9) |
| Power | `pwr level` 0x64 (100), `vbat16` 0x334, `tmp` 0x1E0 (raw ADC values), source 0x200; CAMERA_TEMP_SAFE |
| Lens and adapter | ids 0, NO CONNECTED DEVICE, lens power 1, polling 0: in USB Storage the lens data is not read (whether a lens was mounted: unknown) |
| Settings | `app tool getmodeinfo`: all 736 ids, ending `@E` |
| Memory pools (`cam mem`) | small pool 136 blocks of 128 B in use of an area of 29,440 B; large pool 4 blocks of 512 B, 6,144 B used |
| Card root | as section 9, `status = 0x0000` |
| Memory read | `file memdump EPM2MEM.BIN 7E47B368 256`: status 0x0000; the file's sector read back with `file rawread` starts `45 2d 50 4d 32` ("E-PM2"), the bytes of the firmware image at that address |
| Shutter count | 0x339E at the start, before and after the memory read |

Verified on the camera: a memory range can be copied to a card file and read back over USB in one session while the
camera is in USB Storage mode. The card now holds EPM2MEM.BIN (256 B, harmless). Not shown: the state of a shooting
camera (USB Storage stops the application), and the lens data (not read in this state).

## 12. Camera result of `camera-3`, a lens mounted (2026-12-07)

The owner mounted a lens and ran `camera-3` (the version read and the lens lines of camera-2). The first try got
OpenSession → 0xA000: the card's disk was mounted on the Mac again (the run had no eject), so the tool could not
use the session; after an eject the second try ran.

| What | Camera's answer |
|---|---|
| Versions | as section 11, plus LENS_CPU 0x1004 and LENS_CPU_COMM 0x101A |
| `lens confdata lens` | id `0 0 14 10 0 0`, serial ABJG27304, firmware 1004 |
| `lens data lens 255` | the USB session timed out (no answer within 5 s) |

So the lens identity, serial and firmware are read over USB Storage. `lens data lens|adapter <n>` is taken off the
allow-lists (`family.tsv` class HANG, `data/cam/allow.json`, the snapshot lines, camera-2 and camera-3) and added to the
refused lines of both test suites. Why it hangs (a long print, or a call to the lens) is unknown.

Third try, with the lens data lines removed: `# exit 0`. The lens identity as above; adapter id `0 0 0 0 0 0` (no
adapter); `lens pow` 0, `lens polling` 1 (both read 1 and 0 the other way round without a lens, section 11).

## 13. Reference examples in the lab, and the developer guide (2026-12-07)

The developer guide `docs/dev/camera-shell.md` gives every allowed line an example answer. Lines without a camera
answer were run in the lab with `scripts/labreplay.py` (stock v1.6, P-mode state, the test card; V lab):
`scripts/reference.txt` → `results/reference-lab.txt` (40 lines), `scripts/reference-keys.txt` →
`results/reference-keys-lab.txt` (the `app key` letters), `scripts/reference-lens.txt` →
`results/reference-lens-lab.txt` (`lens data lens` without a value: the block list). Every run: exit 0, card
writes 0.

One lab finding: `app key zu` sent after `app key q` (playback, then magnify) did not give the prompt back in one
boot. In a fresh boot `app key zu` first answered at once. Likely the lab's unmodelled display in playback, as for
O01 (section 3d, I).

`family.tsv` and `sdk-api.tsv` moved to `data/cam/`, because `epm2mod generate` reads them for the guide's tables
and production code reads nothing under `experiments/`. `scripts/epm2usb.py` reads `data/cam/family.tsv`.

## 14. Two refusals added to `epm2mod cam` (2026-12-07)

- `app key q` then `app key zu` stopped the lab's shell again in a fresh boot (`q`, `zu`, `sdk api l01`: no prompt
  after `zu`; V lab, reproduced). The guard of `epm2mod cam` now refuses magnify (`app key zu`, `ui key skey 10 0`,
  `app evstat 200000a`/`201000a`) after a line that opens playback in the same run. `epm2usb.py` is unchanged.
- `app show modeinfo` is class HANG in `data/cam/family.tsv` (it timed out the camera's USB session, section 11)
  and left `data/cam/allow.json`, as `lens data` did in section 12.
- `epm2mod cam` exits 7 on a bad script step (it exited 2) and 6 with one line on a USB timeout (it ended with a
  traceback and exit 70), as its help says.

## 15. Review fixes to `epm2mod cam` and `epm2usb.py` (2026-12-07)

An independent code review of `epm2mod cam` found these faults; each now has a test in `cli/tests/test_camshell.py`
(or `scripts/test_epm2usb.py`).

- **A step could crash after lines were sent.** `expect 0x[0-9A-F]{8}` read `{8}` as a variable, `send echo
  {nope}` and `save x API` (no group) raised, and all three passed `--dry-run`. Now a `save` needs a group, a
  `{NAME}` must be set by an earlier `save`, and a name starts with a letter; the script is refused (exit 7) before
  the session opens. `until` is read by one function for the dry run and the run.
- **USB errors after the camera is found.** A failed detach or claim exited 70; it now exits 6 with what to do. Any
  failure after the claim, an OpenSession timeout included, releases the interface and re-attaches the disk driver.
- **`prm getval` reads the tag as hex digits** (V lab, `results/uses/prm_getval_3505_prm_getval_0x0db1.json`:
  `3505` gave a tag of 11 elements at 0x7E479F04, `0x0db1` one element at 0x603B4740). The ship flag is
  `prm getval 0x0db1`, not `3505` (section 3a's table says "decimal or 0x"; that was wrong). `dbgall` sends
  `prm getval c082` (hex without 0x) too. The other `prm get*` lines use the same placeholder; that they parse alike
  is I.
- **Leading zeros.** The shell parses a setting value with `%d` (0x7E7C2B4F, V code; read by the firmware-side
  reviewer). Lab (V, stock state, `results/uses/app_Set_CameraInfo_6_010.json`): `app Set_CameraInfo 6 010` then
  `app Get_CameraInfo 6` answered `value:10`; `01536` gave `value:1536`. So the guard's integer compare matched the
  camera, but each written value now has one spelling: `<setting>` values are `0|[1-9]\d{0,4}` and `<memlen>` is
  `[1-9]\d{0,3}` in both tools.
- **A line with a non-zero result** now reads back with 0x902A/47 before the tool stops, so the 16 KiB capture block
  is freed (I, from 4.2) and the shell's text is in the error and the transcript.
- **A snapshot whose settings table lacks `@E`** is refused (exit 6) instead of written partly.
- **The transcript** is written and flushed line by line; `> LINE` goes in before the line is sent, for `until` too.
- **The CSW tag** is checked against the CBW's tag (USB mass-storage rule; not yet seen on the camera).
- **`epm2usb.py`** now refuses magnify after playback as `epm2mod cam` does (section 14), and finds `family.tsv`
  next to itself (a copied folder: `epm2usb.py`, `usbprobe.py`, `family.tsv`) or in the checkout. The macOS command
  uses `uv run --no-project`, and `epm2mod cam` is run with `uv sync --extra usb` as the user and then
  `sudo uv run --no-sync`, so root writes no file into the checkout.

## 16. Second review of `epm2mod cam` (2026-12-07)

A second independent review found these; each has a test that failed first.

- **Set-up.** `uv sync --extra usb` failed at the checkout's root (the extra was only in `cli/`). The root
  `pyproject.toml` now has `usb = ["epm2mod[usb]"]`. Run in a scratch copy of the checkout (V, Linux, no root):
  `uv sync --extra usb` installed pyusb and libusb-package next to the dev group, `uv run --no-sync epm2mod cam run
  --help` ran, and a later plain `uv run` kept pyusb. `sudo uv run --no-sync` itself was not run here (U).
- **The allow-list follows the lab more closely.** Each `sdk api` query takes only the arguments it ran with in the
  lab (`results/runs.jsonl`, the prompt back) or in a lab replay (F19 2, F20 2): `sdk_query_args` in
  `data/cam/allow.json`. `B02 10` is left out (one of its two runs lost the prompt). Info ids are 0 to 1034, the
  range of `app tool getmodeinfo` (placeholder `<info>`).
- **Fewer refusals during a run.** The pre-check refuses an `until` that repeats a memdump, checks a `{NAME}` line
  against the never-send list before filling it, and counts such a line as one that may open playback, change the
  folder or write the memdump. A refusal that still happens during the run now says the lines before it were sent.
- **The two guards are tied by a test** (`scripts/test_epm2usb.py`, `SameRulesAsTheCli`): the allow-list lines equal
  the allowed `tool_line`s, and the placeholders, keys, values, memdump limits, never-send list and magnify rule of
  `epm2usb.py` equal those of `epm2mod cam`. `epm2usb.py` now has the script fixes of section 15 too.
- **The CSW tag check** (section 15) is not yet seen on the camera (U). Its error now says what to do: cable out,
  camera off and on, eject the card's disk if it is mounted. A short PTP answer gives the same advice (it exited 70).
- **Small fixes.** `ui key skey 10 1` counts as magnify; `snapshot --dry-run` runs the guard, and a refused snapshot
  line exits 7; a transcript path equal to the script is refused; a `{NAME}` in a `save` regex is checked and filled.

## 17. Third review: the allow-list holds only what the lab ran (2026-12-07)

Premise of `data/cam/allow.json` after this change: each pattern ran in the lab with each argument value it allows,
except the values a run reads from the camera (Set back to a value a Get answered), the cluster of `file rawread
-c` and the sector of `file rawread <lba>` (any number; the lab ran a few). Each fix has a test that failed first.

- **Info ids.** `info_ids` holds the 736 ids that `app tool getmodeinfo` lists: the camera's list (camera-2,
  transcript kept locally) equals the lab's (`results/camera-2-lab.txt`). `<info>` is built from them.
- **Query arguments.** `sdk api M12 1` ran only after `M01 9`, which the tool cannot send: dropped.
- **prm tags.** `<num>` is `3505` or `0x0db1`. Lab (V, `results/uses/prm_get_0x0db1.json`): `prm getstr`,
  `getval_def`, `getstr_def` and `getdevice` with `0x0db1` all gave the prompt back (device = 4); `3505` ran before.
- **Memdump lengths and rawread sectors.** Lab, stock state P, a card with the test RAW, a fresh boot per length
  (V, `results/uses/memdump_*.json`): 16, 82, 256, 512, 1024, 1536, 2048, 2560, 3072, 3584 and 4096 each wrote
  EPM2MEM.BIN with status 0 and gave the prompt back. After the 82, 512 and 4096 dumps, `file rawread -c 3333 0`
  to `7` (the file's cluster) gave the prompt back; for 4096, all 8 sectors equal the image's bytes from
  0x7E47B368. Sector 6 printed status 0x1418 though its bytes were right (the lab's SD model, as in 10.2; U on the
  camera). `memdump.lengths` lists the 11 lengths; the sector of `rawread -c` is 0 to 7 (`<sector>`). That a
  camera card's cluster holds 8 sectors is I (FAT32 cards use 32 KiB clusters).
- **Magnify** is now on the never-send list: playback may still be open from an earlier run in the same boot. The
  guard's state (folder, memdump, values read) is per run, so two runs in one boot can each write a memdump.
- **The two guards** are now compared by a differential test (`scripts/test_epm2usb.py`, `SameVerdictsAsTheCli`):
  the example lines, the allowed and refused lines of `test_camshell.py`, an attack list (case, white space, NUL,
  leading zeros, 0x, info ids across 0 to 1039, memdump forms, magnify after playback) and script pre-checks get the
  same verdict from both. `epm2usb.py` reads `info_ids` and `memdump.lengths` from `allow.json`.
- **Small fixes.** A value read by Get goes back only to its own store; the timeout advice of a snapshot names no
  script; a refused CSW status gives the recovery step; a data length over 16,396 bytes is refused before it is read.

## 18. `file rawread` at the card's edges (2026-12-07)

To close the last gap of section 17's premise, `file rawread` ran at the edges of the lab card (64 MiB FAT16,
8 sectors per cluster), each in a fresh boot, followed by `sdk api l01` (V lab, `results/uses/rawread_*.json`). Every
line gave the prompt back and the lab counted 0 card writes:

| Line | Status |
|---|---|
| `file rawread 129791` (the last sector that reads; found by a sweep) | 0x0000 |
| `file rawread 129792` (one past it) | 0x1417 |
| `file rawread 4294967295` | 0x1404 |
| `file rawread 9999999999` | 0x1417 |
| `file rawread -c 99999 0` (past the card's end) | 0x1417 (LBA 800200) |
| `file rawread -c 4294967295 0` | 0x0000: the cluster wraps to LBA 200, a sector of the file system |
| `file rawread -c 9999999999 7` | 0x0000 (LBA 207, wrapped) |

So both forms keep any number up to 10 digits, as a read-only exception to the premise; the guide says so.
`scripts/reference-keys.txt` no longer sends `app key zu` (on the never-send list since section 17); its lab
answer stays in `results/reference-keys-lab.txt`. A test now checks that every script passes the pre-check.

## 19. Fourth review: reads and writes, playback, the macOS set-up (2026-12-07)

Decision (coordinator, 2026-12-07), applied in `data/cam/allow.json` and the guide's Safety section: READ and SHELL
lines may take any argument their pattern accepts, as a read-only exception, when a sample ran in the lab.
SETTING, KEY and CARD lines take only values that ran in the lab; each line's evidence names the record.

Lab runs for it (stock state P, the test card, V lab, `results/uses/`):

- `app_Set_CameraInfo_all_values.json`: every ISO value of `settings` (0 and 1536 to 3328) and Debug Log 0 and 1,
  set with `Set_CameraInfo` and `Set_CameraUserInfo` and read back with the Get of the same store: all 100 lines
  gave the prompt back and read back the value; card writes 0.
- `ui_key_skey_press_release.json`, `app_evstat_press_release.json` (WATCH 0x7E880F0C): each key of `keys`
  pressed and released reached 0x7E880F0C with its event word. `ui key skey 256 0` also posted 0x02021901.
- `playback_*.json`: after a playback press by any route (`app key q`, `ui key skey 135 0`, `app evstat
  2000087`) the lab faulted (pc 0x7E557770) and the next line got no prompt. Playback (135) leaves `keys`, `app key
  q` and `app key zu` go to class HANG in `family.tsv`, and the never-send list covers both keys by every route.
  Whether the camera faults the same way is U; the lab's playback of the test RAW is a known weak spot (section 3d).

`file cd` takes only `/` (only that ran, and memdump writes into the shell's folder). Magnify (10) also leaves
`keys`. The macOS commands now run `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync ...`: the first `import
usb` under sudo wrote root-owned `__pycache__` into `.venv`, and a later `uv sync` failed (reviewer's finding on
the owner's set-up; not run here). `epm2mod cam` itself has not run on a camera; the guide says so until the
owner's run.

## 20. `epm2mod cam` on the camera (2026-12-07)

The owner ran the CLI from a checkout of this branch (50b7f8f) on his Mac, the camera in USB mode Storage, with
`sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod cam ...`. The Mac's uv 0.9.7 could not install the
pinned Python; `uv self update` (to 0.13.13) fixed it, and the guide now asks for uv 0.13 or later. Files kept
locally, not in the repository.

- `cam snapshot snap.json`: 736 settings, 7 counters (RELEASE 0x339F = 13,215), battery, lens id `0 0 14 10 0 0`,
  serial ABJG27304, firmware 1004, adapter none.
- `cam run` of four lines (`help`, `sdk api l06`, `app Get_CameraInfo 6`, `sdk api A21`): all answered (ISO 0 = Auto,
  mode P).
- The CSW tag check passed on every command: the camera echoes the CBW tag (V camera). The snapshot and the
  transcript belong to root, as the guide says.
