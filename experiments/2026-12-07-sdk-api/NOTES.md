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
