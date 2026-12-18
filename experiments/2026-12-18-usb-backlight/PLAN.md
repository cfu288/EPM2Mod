# usb-lcd: the screen dims while the camera is connected over USB (2026-12-18)

Owner decision (2026-12-18): build fix B, the camera-side fix in section 5 of [NOTES.md](NOTES.md). Build `usb-lcd` is
webcam-7-pin-hole-wb plus one spec, `data/specs/usb-lcd.json`, which `gen/usb-lcd/mkspec.py` writes.
Labels: V = verified (by a named run), I = inferred, U = unknown.

## 1. User stories

1. My camera is plugged into my computer in MTP and I leave it alone. The screen dims after my Backlit LCD time, just
   as it does when the camera is unplugged. This saves battery, because the camera does not charge over USB.
2. When the screen has dimmed, a button press lights it up again. It then dims again after my Backlit LCD time.
3. When I set Backlit LCD to Hold, the screen never dims, whether the camera is plugged in or not.
4. When I use the camera as a webcam, the screen follows what the webcam app sets. When the webcam session ends, the
   screen behaves as in story 1 again.
5. When I copy pictures in Storage mode, nothing changes from today.
6. When I update the firmware, nothing changes from today.

## 2. Acceptance criteria

A program decides each criterion. It reads the level word 0x605A5C74 (0 bright, 1 dimmed), the mode word 0x605A5C70
(1 = timer on), setting 161 and the Debug Log event `usb_lcd` (id 3848). The values of `what.action` are: 1 started,
2 already running, 3 not MTP, 4 stopped for our session, 5 our session and no timer.

| Id | Story | Criterion | Emulator | Camera |
|---|---|---|---|---|
| A1 | 1 | In MTP with no session, `usb_lcd` action 1 at the connection, then the level reads 1 at the Backlit LCD time after it (+-1 s) | lab L1, L2 | F2 |
| A2 | 2 | After a button press the level reads 0, and 1 again at the Backlit LCD time after the press | lab L3, L4 | P3 (stock path), F6 (one press) |
| A3 | 1 | Setting 161 reads the same value before and after | lab L5 | F2 |
| A4 | 3 | With Hold (255), action 1 with `backlit_lcd` 255 and the level stays 0 | lab H1 | not run (lab only) |
| A5 | 4 | While our session holds live view: action 4 or 5, never 1, and the level is never set to 1 by the timer | cells | F4 |
| A6 | 4 | After the webcam session ends: the backlight is on (the server's `confirmed`), the server's line `screen: dims after N s (Backlit LCD)`, then the level reads 1 at the Backlit LCD time | `test_cammovie` (`sdk api A09 <161>` is the last shell line before `live 0x200`; none for Hold) | F5 |
| A7 | 5 | In Storage: action 3 only, no mode call, mode 0 and level 0 after the Backlit LCD time | lab S1, S2; cells | F7 |
| A8 | 6 | boot-test and update-path-test pass; L_GUI is entered only from T_GUI (segment 2) | checks | the flash itself |
| A9 | all | Every register and the flags are kept by L_GUI | cells | — |
| A10 | all | The Debug Log holds a `usb_lcd` record for each start, refusal and stop | lab, cells | F8 |

No program checks whether level 1 means a dim screen or a dark one (U; the manual says on p. 85 that it dims). The
camera task asks for one look at the screen in P2.

## 3. State x event table

States: N not connected; U the USB mode screen (0x6001); M MTP connected, no session (0x6003-0x6005, PC state 2,
live_on 0); S Storage connected (PC state 1); L our session open, not shooting (`live 3`, 0x6005, live_on 1);
W our session in live view (webcam, 0x5xxx, live_on 1); F the firmware update path.
"T_GUI" means that log-menu's T_GUI runs and calls L_GUI. T_GUI runs at each GUI state change and at key events (V lab:
two calls per key press in 0x6003).

| Event | N | U | M | S | L | W | F |
|---|---|---|---|---|---|---|---|
| Plug in, USB Mode MTP | to M: L_GUI starts the timer (action 1) | — | impossible | impossible | impossible | impossible | not reached (no USB) |
| Plug in, USB Mode Storage | to S: action 3, nothing done | — | impossible | impossible | impossible | impossible | not reached |
| Plug in, Auto | to U: L_GUI does nothing (not 0x6003-0x6005) | — | — | — | — | — | — |
| Choose MTP / Storage on the USB screen | — | to M (action 1) / to S (action 3) | — | — | — | — | — |
| Unplug | — | to N: the stock shooting sub-app takes over (stock) | to N: stock re-arms in live view (NOTES section 1) | to N, stock | to N; TPC_OFF clears live_on | to N; live_on cleared | — |
| Session start (`live 3`) | impossible | impossible | to L; no T_GUI at once, the timer runs on until the next T_GUI (I) | shell `live` answers in Storage too: L_GUI stops at the next T_GUI if mode 1 (none: mode 0) | — | — | — |
| Session start shooting (`live 257/258`) | impossible | impossible | to W: GUI 0x5xxx, L_GUI stops the timer (action 4) | to W, action 5 (mode 0) | to W, action 4 or 5 | — | — |
| Session end (`live 512`, CloseSession) | — | — | — | — | to M at the next T_GUI: action 1 | GUI stays 0x5100 and no T_GUI follows (V camera 047 F5), so L_GUI never runs: the webcam server starts the timer itself, `sdk api A09 <161>` as its last shell line before `live 512` (none for Hold; V camera 047 P1/P2: A09 at 0x5100 gave level 1 after 10 s). A CloseSession without `live 512` (the server died) leaves the backlight off as the session set it: nothing to dim | — |
| Key press | stock | stock (no T_GUI change) | stock wake (level 0, timer restarted, V lab); T_GUI: action 2 | stock; action 3 | stock wake; T_GUI: action 4 (timer stopped) | stock; action 4 or 5 | — |
| Touch | stock | U | U: whether a tap wakes (NOTES section 3) | U | U | U | — |
| Backlit LCD time passes | stock | stock | level 1 (dimmed), V lab | nothing (timer off) | level 1 if no T_GUI since `live 3` (I) | nothing (stopped) unless the stock shooting sub-app re-arms it (stock, U) | — |
| Backlit LCD 8 / 30 / 60 s | stock | — | the time of the dim (stock code reads 161) | none | as M until stopped | none | — |
| Backlit LCD Hold | stock | — | action 1, never dims (V lab) | none | — | — | — |
| Menu open, playback | stock | impossible: the PC sub-app holds the screen (I) | impossible (I) | impossible (I) | impossible (I) | shooting states only (the server's keys) | — |
| Power-on with the cable in | — | U at start | M at start: action 1 at the first 0x600x (I) | S | — | — | F: L_GUI never runs (segment 2 not loaded, V update-path-test) |

`gen/usb-lcd/cells.py` runs L_GUI for every combination of 9 GUI states (live view, movie/PC live view, menu,
playback, USB mode screen, 0x6003, 0x6004, 0x6005, another 0x6xxx), PC state 0/1/2, live_on 0/1, mode 0/1 and
Backlit LCD 8/Hold. That makes 216 cells. Each cell is checked against the table's action, mode call and record, and
every register and the flags must be kept.

Known limits (by design, stated for the owner):

- In state L, a session is open with `live 3` for shell commands, as `camera battery` or `usb-mode` open it. The first
  key or GUI change stops the timer, and nothing starts it again until a T_GUI event after the session ends (the next
  key press). Until that press, the screen stays lit. I.
- In W, the stock shooting sub-app can start the timer itself about 8 s after a key (NOTES section 1). This is the
  stock behaviour of today's webcam build. L_GUI stops the timer again only at the next T_GUI event. U on the camera.
- It is U whether PTP traffic from the computer (event classes 0x02/0x06) wakes the screen and restarts the timer. If
  it does, a computer that polls the camera keeps the screen lit. Probe P4 settles this.

## 4. Emulator results (2026-12-18, build usb-lcd)

| Check | Command | Result |
|---|---|---|
| Free space and live handlers | `uv run epm2mod build make usb-lcd` (step 2) | PASS (202 B at 0x7EE3CC98, segment 3) |
| Load order | `uv run python emulator/hookcheck.py data/builds/usb-lcd.json` | exit 0: 109 transfers, 0 new |
| Start-up | `emulator/boot-test build/usb-lcd.BIN`; Disable IBIS through `build make --disable-ibis` | exit 0 both |
| Update path | `emulator/update-path-test` on both images | exit 0 both |
| State table | `uv run python gen/usb-lcd/cells.py` | exit 0: 216 of 216 cells |
| Lab | `OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/usb-lcd/lab.mjs build/usb-lcd-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json OUT` | exit 0, 9 of 9 (writes OUT/lab.json): dim 8,046 ms after the start, UP wakes, dims again 8,101 ms after the key, 161 still 8; Storage never starts; Hold never dims |
| Menus | none: the build changes no menu (menu_differs as the base) | — |

The code is no longer at the address that NOTES.md section 5 names (0x7E9BB480). The free-space check refused that
address because the `sdk api` handlers p32 and p33 are live there again since console-restore. The code now sits in a
free run of reclaimed code in segment 3 (0x7EE3CC98-0x7EE3CEA4, reclaim-space row 6), which is not loaded on the update
path. Only T_GUI (segment 2) enters it, and T_GUI is called from the GUI state setter 0x7ECDF5E9 in segment 3, so
segment 3 is loaded whenever the code runs (V static). Nothing goes into segment 1. The only other change is the 4-byte
displacement of T_GUI's last jump (segment 2).
It is 202 B rather than 60-80 B, because the `usb_lcd` record takes about half of it.

## 5. Camera plan

Queue task: `.local/camera-queue/047-usb-lcd.md`. Phase P runs on the webcam-7-pin-hole-wb build already on the camera
(no flash). Phase F runs on usb-lcd (Disable IBIS, sha256 `6034e93dbb7c997060982e96c82720a1f0b3ef6157cc767293668f4d84897e45`). Each row's program is a step of [scripts/camera_lcd.py](scripts/camera_lcd.py), which prints `PASS ID` or `FAIL ID`.

| Id | Phase | Step | Pass |
|---|---|---|---|
| P1 | probe | MTP, `live 3`; read GUI, 161, mode, level; `sdk api A09 <161>` | answer `API_SUCCESS`; mode 1 |
| P2 | probe | wait 161 + 2 s, peek the level; one look at the screen (dim or dark) | level 1; the look recorded |
| P3 | probe | `ui key skey` UP (5) press and release; peek; wait 161 + 2 s; peek | 0, then 1 |
| P4 | probe | after P3's dim, two peeks 1 s apart, then 161 - 2 s later a third | all 1: PTP traffic does not wake the screen; 0 = it does (record, the design's open point) |
| P5 | probe | read 161; `live 512` | 161 unchanged |
| F1 | flash | flash usb-lcd (Disable IBIS) | label 2027.02.16 |
| F2 | flash | MTP, no session; wait 161 + 3 s; peek mode and level | mode 1, level 1 |
| F4 | flash | `epm2mod camera webcam` for 60 s with a client, peek mode and level during it | mode 0 at each peek after live view starts; the server's screen lines |
| F5 | flash | after the session ends: wait 161 + 3 s; peek | backlight `confirmed`; level 1 |
| F6 | flash | one press of UP by the owner when the operator asks (optional, the only hand step) | level 0 at once, 1 after 161 + 2 s |
| F7 | flash | `usb-switch storage`; wait 161 + 3 s; peek | mode 0, level 0 |
| F8 | flash | the Debug Log ring over the cable (camrun's ring read, dictionary events-8b1f6c17a583ffce) | `usb_lcd` records: action 1 at F2 and F5, 4 at F4, 3 at F7; no firmware error |

## 6. Release test plan rows

These rows are for the test plan of the build that ships this spec (`docs/release-tests/NAME.md`, written when the
build is pinned). CI requires a camera record for each plan file, so the plan is not added before the camera run.

| Spec | For the photographer | Criterion | Success | Deterministic | Other evidence |
|---|---|---|---|---|---|
| `usb-lcd` | While the camera is plugged in over USB in MTP with no webcam session, the screen dims after the Backlit LCD time and a button press wakes it; nothing changes in Storage or during a webcam session | LCD1, LCD2, LCD3, LCD4 | LCD1: in MTP with no session, the level word 0x605A5C74 reads 1 at the Backlit LCD time + 3 s after the connection, and the Debug Log has `usb_lcd` action 1. LCD2: during a webcam session the mode word 0x605A5C70 reads 0 and the log has action 4 or 5, never 1. LCD3: after the session, the level reads 1 at the Backlit LCD time + 3 s. LCD4: in Storage, mode 0 and level 0 at the Backlit LCD time + 3 s, and only action 3 | yes | Emulator: `gen/usb-lcd/cells.py` and `gen/usb-lcd/lab.mjs` (section 4) |
