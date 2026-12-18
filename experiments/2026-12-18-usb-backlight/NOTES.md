# Backlit LCD while plugged in over USB (2026-12-18)

Question (owner, 2026-12-18): when the camera is plugged in over USB (MTP, idle, no webcam session), the monitor never
dims. Can it dim after the Backlit LCD time and wake on a key press or a screen tap? This is research only: no build and no flash.
Labels: V = verified (code read in `build/map/linear.txt`, or a lab run named here), I = inferred, U = unknown.
Lab image: webcam-7-pin-hole-wb, Disable IBIS (the pinned build), state `p`.

## 1. How the stock timer works

| Finding | Label |
|---|---|
| Backlit LCD is setting 161 (row label 72; values 8, 30 and 60 s, and 255 = Hold). Sleep is setting 32 | V (feature map 13d, lab `app Get_CameraUserInfo 161`) |
| `api_tft_Set_Save_Brightness_Mode(mode)` 0x7E68D7E2 (segment 1) stores the mode at 0x605A5C70 and stops timer 31. Mode 1 then starts timer 31 at setting 161 × 1000 ms (0 ms for 255, so Hold never dims). Mode 0 sets the level to bright and leaves the timer off | V code, V lab |
| When timer 31 expires and the mode is 1, 0x7E68E898 sets the level to 1 (saved) through 0x7E68D92D. The current level is stored at 0x605A5C74 (0 = bright, 1 = saved). The manual says the screen dims (p. 85). Whether level 1 means dim or off on this body is U | V code, V lab; U on the camera |
| Wake: every event passes through 0x7E67D5FC. Event classes 0x01 (keys), 0x02 and 0x06 (USB/PC), plus a list at 0x7E7C8604, reach 0x7E68E5E8. If the mode is 1, that function sets the level back to 0 and restarts timer 31 from 0x605A65E8 | V code; V lab for UP and OK |
| Only the shooting sub-app arms the timer. `moveStateToShootingReady` 0x7ECD55E3 calls 0x7ECD5A59, and 0x7ECD58E7/0x7ECDAB6A call 0x7ECD5AB3. Both read 161 and call `CameraCommon::startSaveLcd(161)` (vtable 0x7EBF52BC + 32, method 0x7E99D819), which ends in mode 1. These are the only two GUI call sites of `startSaveLcd` (0x7ECD5A9A, 0x7ECD5AEB) | V code |
| Disarm: any key or plug event in the shooting states (GUI 0x52xx-0x55xx) runs 0x7ECE285F, which calls `endSaveLcd` (mode 0). About 8 s later (lab time), the shooting sub-app calls `startSaveLcd` again, and timer 31 then runs for the full Backlit LCD time | V lab (`results/control.json`: key at 36.6 s, start at 45.0 s, level 1 at 53.0 s) |
| `startSaveLcd(s)` (0x7E96F9FB) writes `s` into setting 161 (0x7E67FC78, 0x7E67F882) before it arms the timer. This is why the SDK table marks `sdk api A09` as destructive | V code |

## 2. Why it never dims while connected

| Finding | Label |
|---|---|
| The plug event (0x0600000C) can run the disarm path: `endSaveLcd` at the plug, mode 0, timer off | V lab for a plug 6 s after start (`results/pc-a09.json`, 6,024 ms); in `mtp.json` and `storage.json` the mode was already 0 at the plug |
| The PC sub-app (GUI 0x6003-0x6005) never calls `startSaveLcd`, so nothing re-arms the timer for the whole connection. In the lab: 34 s idle in 0x6003, then a key, then 30 s more, with mode 0 the whole time | V code (section 1: only two call sites), V lab for 0x6003 (`results/pc-noarm.json`, `results/mtp.json`). 0x6004/0x6005: I (the lab stops at 0x6003 because it has no USB host) |
| Storage: no re-arm in 30 s after the plug either | V lab (`results/storage.json`, PC state 1) |
| PC live view (0x5300, `live 1`): the shooting sub-app runs there, and the event filter 0x7ECE285F lists 0x5300. Whether `moveStateToShootingReady` arms the timer there is U, because the lab cannot reach 0x5300 | U |
| Sleep (setting 32) while connected was not traced | U |

## 3. Does a tap wake it (stock)?

U. Touch input goes through TSK_TOUCH and reaches the camera app as `CBC_TOUCH_EVENT` / "api->ca touch event". We did not
find the event id that reaches 0x7E67D5FC, so we do not know whether it falls in class 0x01, 0x02 or 0x06. The lab has no touch
controller. The camera test (section 6) settles it with one tap.

## 4. Arming in a USB state works (lab)

After the plug (GUI 0x6003, PC state 2), `sdk api A09 8` returned `CameraCommon::startSaveLcd, 0` / `API_SUCCESS`. The
lab then showed:

| Step | Mode (0x605A5C70) | Level (0x605A5C74) |
|---|---|---|
| A09 8 | 1 | 0 |
| 8.0 s later | 1 | 1 (saved) |
| UP | 1 | 0, timer restarted |
| 8.0 s later | 1 | 1 |
| OK | 1 | 0, timer restarted |
| 8.0 s later | 1 | 1 |

V lab (`results/pc-a09.json`). In 0x6003 a key press does not disarm the timer, so the cycle (dim after the time, wake on a
key) repeats with no further call. Setting 161 still read 8 at the end.

## 5. The smallest change

Ranked by recoverability ([[rank-by-recoverability]]: segments 2 and 3 first).

| # | Change | Where | Cost | Mistake costs |
|---|---|---|---|---|
| A | No firmware change. When connected in MTP with no webcam session, the Mac app sends `sdk api A09 <current 161>` once after it opens its session. If 161 is 255, it sends nothing | Host; one allow-list line (`sdk api A09 <s>`, lab-run above) | 0 B | Nothing on the camera. It works only while the app holds a session |
| B | `L_GUI`, a new routine called from the end of log-menu's `T_GUI` (segment 2, task CA_MAIN; it runs at every GUI state change and is already used by log-pc-off and the card runner). If the GUI state is 0x6003-0x6005, the PC state (0x605EFE80) is 2 (MTP, not Storage 1), usb-tools' `live_on` is 0 (no session of ours), and the mode is not 1, it calls 0x7E68D7E2 with 1. The stock code then reads 161 and handles Hold. If `live_on` is 1, it calls 0x7E68D7E2 with 0, so the timer never acts during a webcam session, where the app sets the backlight itself | Segment 2, in the reclaimed `sdk` handler area (R_GUI is at 0x7E9BA924 there); one 8-byte jump at the end of T_GUI | About 60-80 B of code plus the jump (I, estimated from the steps), plus a Debug Log id | A card update recovers it. It never runs on the update path. At start-up it only compares the GUI state |

B is the camera-side fix. A proves the effect on the camera without a flash. Both use the stock timer, the stock key
wake and the user's Backlit LCD value. Risk of B: in the shooting states, the stock `endSaveLcd` and `startSaveLcd` callers
still control the mode (V). Whether level 1 changes a backlight that `sdk api A11 0` has switched off is U. This
is why B sets mode 0 during our session.

Before offering B: `emulator/hookcheck.py`, `emulator/boot-test`, `emulator/update-path-test` (exit 0 each).

## 6. Checks

**Emulator (B):** run `scripts/backlight.mjs` with a B build: plug in with 82 = 4 and no shell line. Expect mode 1 after the plug,
level 1 after 8 s, level 0 after UP, then level 1 again 8 s later. With 82 = 1 (Storage), expect mode 0 throughout. The lab
cannot show 0x6004/0x6005, 0x5300, a live session (no USB host) or a touch.

**Shortest camera test (A, no flash, current build):** this test needs the allow-list line first. On the camera, set Backlit LCD to 8 s.
Plug in with MTP and open the session (`live 3`). Read the GUI state (this shows which PC state is the idle one),
setting 161, and the words 0x605A5C70/74 (`peek`). Send `sdk api A09 8`, then poll 0x605A5C74 every second for 12 s:
expect 1 at about 8 s. Then send `ui key skey 5 0`/`1` (UP): expect 0, then 1 again about 8 s later. Read 161 again: it should still be 8.
One step for a person: when the level reads 1, the owner taps the screen once. A reading of 0 means a tap wakes it; 1 means it does not.
At the same time, the owner notes whether the screen is dim or dark. Wear: 1 plug, no shutter, no flash. Time: about 1 min.

## 7. Debug Log (B)

One record, `usb_lcd`, at each GUI state change in 0x6003-0x6005 or while `live_on` is 1. Fields: GUI state, PC state,
`live_on`, setting 161, mode before, level (0x605A5C74), and the action (armed, already_armed, storage, session_off).
The dim and the wake happen in segment-1 TFT code. Logging them would need a segment-1 hook, so the test reads
0x605A5C74 instead.

## Files

- `scripts/backlight.mjs`: the lab runs. To run it from the main checkout:
  `OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node experiments/2026-12-18-usb-backlight/scripts/backlight.mjs build/fw-test/webcam-7-pin-hole-wb/webcam-7-pin-hole-wb-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json build/emu/out/usb-backlight WHICH`
- `results/*.json`: control (no plug), base30 (161 = 30), mtp, storage (plug; these two predate the CameraCommon
  hooks), pc-noarm (plug, no arm), pc-a09 (section 4).
