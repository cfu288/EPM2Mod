# The card-file runner: a plan (2026-12-07)

A plan, not a build. Labels: **V** verified (firmware bytes, a lab run, a camera run), **I** inferred, **U** unknown.

## Why

Over USB Storage the camera runs shell lines and takes settings, but keys do nothing, the screen is black, the
application has no card and 0 shots are available (NOTES 9, V camera). The firmware has no PTP InitiateCapture in
any USB mode, so no USB mode takes pictures (finding of the same day's firmware read, not repeated here). A test that needs
shots must run the shell while the camera is a camera. The runner does that from a text file on the card.

## What it does

1. A Custom Menu row starts it. It never runs at start-up and never runs by itself.
2. It reads `EPM2CMD.TXT` from the card root: one step per line, the steps of `epm2mod cam run` that need no
   computer: `send LINE` (or a bare shell line), `wait SECONDS`, `#` comments. `expect`, `save` and `until` stay
   in the host tool: the log is read on the computer.
3. For each line it applies the allow-list (below), then runs the line through the same path as ADJ sub-op 15:
   allocate the 16 KiB capture (0x7E506460, pointer at 0x602A9B64), call the U_SHELL parser 0x7E503CB7 with the
   line, copy the captured text, free the capture (0x7E506488) (NOTES 4.2, V code; handler round trip V lab).
4. It appends `> LINE` and the answer to a RAM buffer and writes `EPM2CMD.LOG` to the card root when the script
   ends or stops, in the transcript format of `epm2mod cam run`, so `epm2mod cam` tooling reads both.
5. It stops at the first refused line, as the USB tool does, and logs why.

## The allow-list in the camera

The camera checks every line again, so a wrong file cannot do what the USB tool refuses. A generator in `gen/`
compiles `data/cam/allow.json` and the never-send list of `camshell.py` into a table in the firmware: for each
allowed line a fixed prefix and the shape of each argument (decimal of n digits, hex of 8, one of a word list).
The never-send prefixes are checked first. Setting writes (`app Set_CameraInfo`) are limited to the values of
`allow.json` (ISO, Debug Log); `file memdump` keeps the USB tool's limits (EPM2MEM.BIN, root, once, block 0's RAM).
`file memload` and every raw-address command stay out.

## Where the code goes

- **Code and table:** a contiguous run of handlers from the take-first list of NOTES 5 (for example the p group,
  PENPAL, 34 handlers, 5,380 B). Before use, run the strict reference test of `exp/combined-probe` (free-area
  notes section 3: unaligned windows and the four address aliases) on each handler of the run. Overwriting a
  handler loses only its shell command (NOTES 1.2, V for five, I for the rest).
- **Trigger:** a dormant setting as its own Custom Menu row with a stock two-item panel, as Debug Log (setting
  447, camera-tested `log-menu`) and Load Looks (449). The row's change is caught where the log-menu and
  card-looks rows are caught (their specs show the hook site); the hook only hands the run to a task and
  returns, so the GUI keeps running while the script posts keys to it (I: a run inside the GUI's own call would
  wait on events the GUI must process).
- **Task:** U. The log flush uses the dormant task USRTEST_B; card-looks has its own task. Probe in the lab: list
  the dormant tasks and pick one no build uses, or queue the run on card-looks' task.

## Debug Log events

| Event | arg0 | arg1 |
|---|---|---|
| `cmd_start` | the file's size (0: no file) | the number of steps |
| `cmd_line` | the line number | the answer's length in bytes |
| `cmd_refused` | the line number | the reason (1 never-send, 2 not allowed, 3 value, 4 memdump limit, 5 too long) |
| `cmd_end` | the status (0 passed, 1 stopped at a refusal, 2 file error) | the lines run |
| `cmd_write` | the file system's status of the EPM2CMD.LOG write | the bytes written |

The dictionary entries go into `data/logdict/events.json`; `epm2mod log` decodes them. A hang shows as a
`cmd_line` without its `cmd_end` in the next log flush.

## Driving a real test

A script for the ISO LOW sheet, with the camera in shooting mode and the menu closed by the script's first line:

```text
app key m                      # close the menu the row was started from
wait 1
app Set_CameraInfo 6 1280      # ISO LOW (lab value; with Set_CameraUserInfo it survives a mode change, NOTES 8.2 b)
app Set_CameraUserInfo 6 1280
ui key skey 256 0              # half press
wait 1
ui key skey 257 0              # full press
ui key skey 257 1
ui key skey 256 1
wait 3
sdk api M17                    # shots left, frames waiting
sdk api l06                    # the shutter count went up by one
```

The key route reaches the application's event entry with the hand key's words (NOTES 8.2 a, V lab). That a full
press posted this way takes a picture is **U**: the lab has no capture path. The first runner flash settles it
with one shot and the shutter count before and after. `take exec`, `cam still` and `mec still` drive the
mechanism directly and stay out (HW). `take dbginfo` and `exp info` are the reads after a shot.

## memload, memdump and code from the card

- `file memdump NAME ADR LEN` writes RAM to a card file (V lab: the bytes equal the image). In the runner it is
  a RAM inspector without a computer.
- `file memload NAME ADR [LEN]` reads a card file into RAM at any address, whole 512-byte sectors, no address
  check (V code 0x7E5C3701). It calls nothing. Code loaded so runs only if something jumps to that address.
- So the card-loaded-code idea needs two parts: memload into a fixed RAM slot, and a hook that calls that slot,
  started from a menu row. That changes code at run time, so a mistake can crash the camera at the moment of the
  call (never at start-up if the hook is a menu row). It is not part of this plan: memload stays out of the USB
  tool and out of the runner. It needs its own plan with a checksum check of the slot before the call.

## Risks, by what a mistake costs

| # | Risk | Cost | Guard |
|---|---|---|---|
| 1 | The build crashes at start-up | No known way back (feasibility, "The emulator") | No start-up hook; only handler bytes and one menu-row hook change. `hookcheck.py`, `boot-test`, `update-path-test` before the offer |
| 2 | A handler of the run is used by the camera after all | A crash when that code runs | The strict reference test on every handler; boot and menu walk in the lab |
| 3 | A script line hangs the camera | Battery out, then delete EPM2CMD.TXT on a computer | The in-camera allow-list; only lines the lab ran |
| 4 | A setting line leaves a changed setting | A menu visit to set it back | Values limited as in the USB tool; the script sets them back |
| 5 | The log write meets a busy card | A missing or short EPM2CMD.LOG | Write after the run, with the card checks of the log flush; the Debug Log events stay |

## Emulator proof

- `emulator/hookcheck.py`, `emulator/boot-test`, `emulator/update-path-test` on the build (exit 0), and the
  screenshot comparison of the Custom Menu page with the new row.
- A lab run with `EPM2CMD.TXT` on the test card, the row started by key steps of `play.mjs`: `EPM2CMD.LOG` holds,
  for each line, the same text as `sdkrun.mjs` gives for that line in a fresh boot.
- A refused line: not run, the log and `cmd_refused` name it, the lines after it are not run.
- No file: `cmd_start` with size 0, nothing else, the menu still answers.
- `app key m` as the first line closes the menu (screenshot).
- `epm2mod log` decodes the five events.

## Size and effort

About 600 to 900 bytes of code and 1 to 2 KB of table (70 allowed lines), one menu row and one hook: within the
p group's 5,380 B. About two days with the emulator tests, then one flash.

## Acceptance criteria

1. With `EPM2CMD.TXT` on the card, choosing the row runs its lines and `EPM2CMD.LOG` holds each line and its
   answer as `epm2mod cam run` shows them.
2. A line outside the allow-list does not run; the log says which line and why; nothing after it runs.
3. Without the file, the row does nothing visible and the camera works on.
4. Switching the camera on never runs a script.
5. A script with the half and full press lines takes one picture, and the shutter count goes up by one (the open
   question of this plan).
6. The Debug Log has the run's events, and `epm2mod log` decodes them.
7. After a hang, a battery pull and deleting `EPM2CMD.TXT` give a working camera.
