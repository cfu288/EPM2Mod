# Snap Focus probe (2026-11-28)

Labels: **V** = verified (firmware bytes, emulator run), **I** = inferred, **U** = unknown. The design and the
acceptance criteria are in [design.md](design.md); this file is the record of the probe.

## 1. What the probe does

Build `data/builds/snap-probe.json` = the 25 specs of `artbkt` (the owner's working build) + `data/specs/snap-probe.json`
(generator `gen/snap-probe/mkspec.py`), label 2026.12.03.

1. **Fn = MF also drives the lens to 1000 mm.** The handler word of MF in the Fn dispatcher's hash table now points at
   T_SNAP. T_SNAP runs the stock MF toggle first, as the stock stub does. Then, when `lens_info_get(0)` answers, it
   takes a 104-byte request from the lens message pool and sends `LENS_FOCUS_MODE_DST_ABS` 1000 mm with the async
   call 0x7E531C9F, as the lens shell's `lens focus 3 1000` does. The request's callback CB logs the reply and frees
   the request. The probe sends the request at every press of Fn, also on the press that returns to AF.
2. **A label at the top left of the live-view screen:** `D<obj_dst> F<focal> A<av_effect>`, the raw values, set at
   each refresh of the live-view panel. This is the label method of `experiments/2026-11-17-osd-info` (osd-battery).
   A label, not only the Debug Log, because the owner reads the value against a ruler and watches it while turning the
   ring, and because the label's own refresh is one of the three unknowns (the panel refreshes on events, V in the
   emulator). The log records the same values, so a value that changed without a panel refresh is still seen.
3. **Debug Log events** (`data/logdict/events.json`, build id 71c99bafdad9a5c4):
   - `snap_fn`: at each press: obj_dst before the move, the focus mode in use (prm 0xC021), AF Mode (prm 0x5021),
     whether a lens answered and whether the request was sent;
   - `snap_done`: the lens layer's answer: the reached distance (request + 52) and the status;
   - `snap_obj`: obj_dst, av_effect and the focal length: after each `snap_done`, and at a panel refresh when obj_dst
     changed.

The dictionary of the flashed probe `pana-ring-probe` (build id 8bf70fea0397b1f2) is kept as
`data/logdict/events-8bf70fea0397b1f2.json`.

## 2. Bytes and segments

| Address | Bytes | Segment | What |
|---|---|---|---|
| 0x7EBB2D18–0x7EBB2F00 | 488 | segment 2 | code and data: T_SNAP 0x7EBB2D18, SNAP 0x7EBB2D29, CB 0x7EBB2DAC, OBJARGS 0x7EBB2DDC, T_INIT 0x7EBB2DF8, T_UPD 0x7EBB2DFA, the label's record RES 0x7EBB2E74, RECT, FMT. Free run after raw-edit-art-bkt-3 (`tools/freespace.py area`: USABLE-CODE); 236 B stay free |
| 0x7EED5288 | 4 | segment 3 | Fn dispatcher table 0x7EED5254, slot 6 (MF, code 88): 0x7ECD7B18 → T_SNAP |
| 0x7ED60F1D, 0x7ED61377 | 7 + 7 | segment 3 | the live-view panel's two refresh functions: their last call → T_INIT / T_UPD |
| 0x7ED60A45, 0x7ED60A4F | 2 + 2 | segment 3 | the panel builder starts at index 0 |
| 0x7E8E8ED4 | 4 | data image (RAM 0x602B8A14) | index 0 of the panel's widget table → RES. Read only when the GUI builds the panel, after segment 2 is loaded (I; as osd-battery) |
| 0x7EBF2D0A, 0x7EBF2D13 | 4 + 4 | segment 2 | log-menu-3's flush task: build id afe27672d672fc95 → 71c99bafdad9a5c4 |

RAM: the gate of `snap_obj` at 0x7E4FD0A8 (PST+104 of the log's state block, cleared at every start; pana-ring-probe
used the same bytes, which this build does not have). Calls: the kernel range (log_put, log_chg) and segment 1 (lens
calls, pool, prm getter), both loaded before segment 2 and 3 run.

Listing: `results/snap-probe.lst`.

## 3. Checks

| Check | Result |
|---|---|
| `uv run epm2mod make snap-probe` | sha256 `c85aef5cccdffbb399118f48d4b96133f23a6366e002c54e639974d06c92f3a3`; free-space check PASS (FIRST CODE: the bytes after 0x7EBB2D18 have not run on a camera); boot-test PASS; update-path-test PASS |
| `uv run python emulator/hookcheck.py data/builds/snap-probe.json` | exit 0: 62 transfers from early-loaded to late-loaded code, 0 not in the pinned build |
| `uv run epm2mod lint snap-probe` | 1 warning: first code (as above) |
| `uv run python -m unittest cli.tests.test_eventlog` | 36 tests OK (the kept dictionaries and the build ids) |

**Emulator, the Fn press path** (`scripts/fnprobe.mjs`, results `results/emu-fn-nolens.txt`,
`results/emu-fn-fakelens.txt`). The menu path of the test sheet sets Fn Function to MF (`results/fn-function-mf.png`);
then Fn (the lab's key CUSTOM2) twice:

| Run | Result |
|---|---|
| No lens (the emulator has none) | Fn dispatcher code 88 → T_SNAP → the stock toggle: the screen shows MF (`results/lv-mf.png`), and S-AF after the second press. `lens_info_get(0)` = 0, so no request; `snap_fn` with mode 1 (MF) and AF Mode 1, then mode 0 |
| `FAKELENS=1` (lens_info_get made to return the lens state) | The request is built (callback CB, command 3, value 1000) and posted as a type-3 lens message with command 3 and value 200 (1000 / 5, V). The lab's lens task completes it: CB runs (status 0, reached 0: the lab's stand-in), logs `snap_done` and `snap_obj`, and frees the request (0x7E533B84 with the request). `snap_fn` state 0x30101 (lens, sent, MF) |
| Both | The label reads `D0 F0 A512` at the top left (the lab's lens state), clear of the stock items; the same two stock firmware errors (0x2a001001) as every run of the lab |

The emulator cannot show what a real lens does with the request, its real reply, or the real values.

## 4. Test sheet (owner's camera, artbkt now)

**Before the flash**

1. Copy the card's `EPM2LOG.BIN` away and delete it from the card.
2. Flash: `epm2flash snap-probe c85aef5cccdffbb399118f48d4b96133f23a6366e002c54e639974d06c92f3a3`
3. The way back: `epm2flash artbkt 467b126ff0a857589a384d5931f7ad48f6d0dff010e715412c00e446d09502c0`

**Set-up** (menu paths from the manual, p. 57, 70, 78, and the emulator)

4. Debug Log On: press MENU, ▶ to SETUP, OK. ▼▼▼ to the Custom Menu tab (the gear), ▶. ▼ nine times to
   J. Utility, ▶. ▼ past Load Looks to Debug Log, ▶, select On, OK (`docs/user/debug-log.md`). Press MENU until the
   live view.
5. Fn Function = MF: press MENU, ▶ to SETUP, OK. ▼▼▼ to the Custom Menu tab, ▶ (A. AF/MF is selected). ▼ to
   B. Button/Dial, ▶ (Button Function is selected), ▶ (Fn Function is selected), ▶. Press ▲ nine times to **MF**
   (the list shows Exposure, the underwater icons, Backlit LCD, Myset4 … Myset1, RAW, MF), OK. Press MENU three
   times. Emulator: `results/fn-function-mf.png`.
6. Mode P. AF Mode S-AF. An M.Zuiko lens; a zoom if you have one.
7. Check: Setup Menu → Firmware shows 1.6 EPM2Mod 2026.12.03. At the top left of the live view: `D… F… A…`.

**Steps** (wait about 2 s after each)

8. Readout against a ruler: lay a tape from the camera's front. Half-press on an object at 0.5 m, then 1 m, then 2 m,
   then something far away. Note D after each. If D did not change, press INFO twice and note it again.
9. Ring: set AF Mode to MF (or press Fn once). Turn the focus ring slowly from the closest distance to the farthest.
   Watch D while turning. Stop, note D, press INFO twice, note D again.
10. Aperture and focal length: in A mode, turn the dial from the widest aperture to f/8; note A. With a zoom, zoom from
    wide to tele; note F.
11. Snap: back in S-AF, half-press on something far away (D large). Then press Fn. Expected: MF appears, the lens moves,
    an object at 1 m on the tape is sharp. Take a photo of the tape. Note D.
12. Press Fn again (back to S-AF; the probe sends 1000 mm again). Note D.
13. With a Panasonic lens, if you have one: steps 8, 9 and 11.
14. Turn the camera off (this writes the log). Copy the log and the photos:
    `scp /Volumes/Untitled/EPM2LOG.BIN /Volumes/Untitled/DCIM/100OLYMP/* USER@HOST:/path/to/epm2-tools/build/fw-test/snap-probe/ && diskutil eject /Volumes/Untitled`

Read it with `uv run epm2mod log EPM2LOG.BIN`.

| Result | Meaning |
|---|---|
| Step 11: the lens moves, 1 m is sharp, `snap_done` reached ≈ 1000 | DST_ABS works in live view: Snap can use it |
| The lens moves but the sharp point is not 1 m | the lens obeys; the distance scale needs a correction per lens (compare D and the tape) |
| The lens does not move; `snap_done` with a status other than 0, or no `snap_done` | the lens refuses DST_ABS in live view: the next probe uses the live-view actuator command (act mode 5, DST) |
| `snap_fn` with lens 0 | `lens_info_get(0)` gave no lens: a lens without contacts, or the lens was not ready |
| The camera stops responding after Fn | the request blocked the lens task: take the battery out, flash the way back (step 3), send the log |
| Step 8: D close to the tape's mm values | obj_dst is mm on this body; its step size is in the values |
| D changes in the log but not on the screen until INFO | the panel does not refresh by itself: Snap's readout needs its own refresh |
| D does not change in steps 8–9, also after INFO | obj_dst is not updated in live view on this lens |
| A changes with the aperture, F with the zoom | the inputs of the zone of sharpness are there; their units come from the values |

## 5. Probe 1 on the camera (2026-11-28)

The owner's result and the Debug Log are in [the camera log](../../docs/camera-log/2026-11-28-snap-probe.md).

| Finding | Label |
|---|---|
| The lens obeys LENS_FOCUS_MODE_DST_ABS in live view: each Fn press to MF moved the lens to obj_dst 1005, also from far away; every `snap_done` has status 0 | V (M.Zuiko 17 mm f/2.8) |
| obj_dst is about mm from the sensor: 600, 1005, 2310 at 0.5, 1 and 2 m on a tape from the camera front; 125 at the closest; -1 or 17920 at the far end | V (values), I (the reference point) |
| `av_effect` (0x604F658C) is not the set aperture: it follows the focus position, 783 far to 817 close, and stayed 785 at f/8. 783 / 256 = 3.06 EV = f/2.89: it is the lens's effective open aperture, which closes a little as the lens focuses closer | V (values), I (meaning) |
| focal_length_official.current (0x60503968) reads 0 on this prime | V |
| fw_error 0x1400F001 from 0x7E534E9C, twice in session 46 (187 s and 249 s), arg 0xC1800006. 0x7E534E9C is the generic completion of a lens message: when 0x605027E2 is 0 and the completion status is not 0, it reports 0x1400F001 with the message's command word (bytes 14-17 of the message: 0xC1800006), the status and the lens state word, then calls the message's callback. Both came between "power off starts" and "Boot" of the same session: the camera was switched on again within about 2 s of a power-off, and a lens command of the power-off did not complete. The probe sends a lens message only at an Fn press, and the first press came at 486 s | V (code, timing), I (the cause: a power-off cut short) |

## 6. Probe 2

Build `data/builds/snap-probe-2.json` = the 26 specs of `light-box-dial` (the pinned build) + `data/specs/snap-probe-2.json`
(the same generator `gen/snap-probe/mkspec.py`), label 2026.12.04. `snap-probe-2` supersedes `snap-probe` in the
space ledger: the same code at the same address.

The Fn jump is unchanged. The label is `D<obj_dst> F<..> L<..> Z<..> W<..>`, four candidates for the inputs of the
zone of sharpness:

| Label | Source | Why a candidate | Label |
|---|---|---|---|
| F | u16 0x602B6098: Fnumber of the GUI's copy of the shooting condition | `[GUI App]:getShootingCondition->Fnumber` 0x7ED100EA copies the shooting condition to 0x602B6074 and prints this field as Fnumber; the GUI reads it again at 0x7ED1389A | V (copy, print), U (unit, and whether it follows the dial in live view) |
| L | u16 0x602B61BC: focalLength of the same copy | the same function prints it as focalLength | V (print), U (unit) |
| Z | the getter 0x7E53840B of `api_rec_Get_FocalLength` 0x7E688B96 | the API that the recording side asks for the focal length: u32 0x60503974, scaled for a lens with flag bit 0 at lens_info_get(1)+10 | V (code), U (unit) |
| W | u16 0x604F67DC: focal_length_w of LENS_INFO_CHARACTER (lens state + 560 + 48) | the lens shell's dump 0x7E526A4E prints it as focal_length_w; a prime has w = t | V (dump), U (unit) |

Event `snap_lens` (2313) records F | L << 16 and Z | W << 16 when F or L changes (gate PST+112). The dictionary of
probe 1 is kept as `data/logdict/events-71c99bafdad9a5c4.json`. Code and data: 552 B at 0x7EBB2D18, 172 B free after.
The label's rectangle is 420 px wide; a long text can reach the face-detection icon (cosmetic).

| Check | Result |
|---|---|
| `uv run epm2mod make snap-probe-2` | sha256 `7235e453fa99f3cce5f93606467a9ad80b7cd15916b6f973049180a7ef501b18`; free-space check PASS (first code, as snap-probe); boot-test PASS; update-path-test PASS |
| `uv run python emulator/hookcheck.py data/builds/snap-probe-2.json` | exit 0: 62 transfers from early-loaded to late-loaded code, 0 not in the pinned build |
| `uv run epm2mod lint snap-probe-2` | 1 warning: first code |
| `uv run python -m unittest cli.tests.test_eventlog` | OK |
| `scripts/fnprobe.mjs` with `SPEC=data/specs/snap-probe-2.json FAKELENS=1`, Fn Function set to MF through the menus, Fn twice | as probe 1: code 88 → T_SNAP → request posted (command 3, 1000) → CB status 0 → `snap_done`, `snap_obj`, `snap_fn`; `snap_lens` at the panel refreshes; label `D0 F0 L0 Z0 W40` (`results/probe2-emu-fn-fakelens.txt`, `results/probe2-lv-mf.png`) |

## 7. Probe 3

Probe 2 on the camera (camera log `docs/camera-log/2026-11-28-snap-probe-2.md`): the jump works (obj_dst 535 → 1005,
status 0); F, the GUI's Fnumber, takes the aperture at a half-press and does not follow the dial (0 before the
first half-press, 28 after it, 28 at f/8); L and W read 17 on the 17 mm. `snap_lens` was gated on F or L, which stay 0
until a half-press, so the first session logged none.

Build `data/builds/snap-probe-3.json` = light-box-dial + `data/specs/snap-probe-3.json` (the same generator), label
2026.12.05. The Fn jump is unchanged. The label is `D<obj_dst> L<focal> A<..> B<..> F<..>`:

| Label | Source | Why a candidate | Label |
|---|---|---|---|
| A | setting 3001 of the setting getter 0x7E67F822 (1763 callers; ids 6000 and up read a RAM table, the rest go through 0x7E67F971) | `OlyHfwLowApiWrap::getFnumberLimit` 0x7E975296 reads it as `now_value` and compares it with the range of `api_rec_Get_ApertureRange` 0x7E688B79 | V (code), U (unit, whether it follows the dial in live view) |
| B | setting 3000 of the same getter | its neighbour, read by 7 callers like 3001 | V (code), U (meaning) |
| F | the GUI's Fnumber 0x602B6098 | kept for comparison: f-number x 10 at a half-press (probe 2) | V |

Rejected: `EXP Av` 0x6054B84C (printed by 0x7E5EA414 with Tv and Sv) has one static writer, the initial value 1024
at 0x7E5E9D13 (V); the lens shell's AV_TARGET is a field of a reply message, not of the lens state (V).

Events: `snap_av` (2314) records A | L << 16 and B | F << 16 when A or L changes, so also at the first refresh after a
start (A is not 0 there; the emulator reads 512); `snap_id` (2315) records lens ID bytes 0-3 (0x604F67B0) and bytes 4-5
| the capability word 0x604F67AC << 16 when bytes 0-3 change: once per start and at each lens change. Gates PST+112
and PST+120. The dictionary of probe 2 is kept as `data/logdict/events-ec531f512c9b98cd.json`. Code and data: 612 B at
0x7EBB2D18, 112 B free after. No separate check event after the jump: `snap_obj` already records each new obj_dst at
the panel refreshes (probe 2: 1005 about 70 ms after `snap_done`).

| Check | Result |
|---|---|
| `uv run epm2mod make snap-probe-3` | sha256 `9f6a3362c8523f579666a72f71b93a56ee8975c9332f127f262d6ca42ff5c74f`; free-space check PASS (first code); boot-test PASS; update-path-test PASS |
| `uv run python emulator/hookcheck.py data/builds/snap-probe-3.json` | exit 0: 62 transfers from early-loaded to late-loaded code, 0 not in the pinned build |
| `uv run epm2mod lint snap-probe-3` | 1 warning: first code |
| `uv run python -m unittest cli.tests.test_eventlog` | OK |
| `scripts/fnprobe.mjs` with `SPEC=data/specs/snap-probe-3.json FAKELENS=1` | label `D0 L0 A512 B1536 F0`, clear of the face-detection icon; `snap_av` 512 / 0x600 and `snap_id` 0 at the refreshes (the lab has no lens ID) (`results/probe3-emu-label.txt`, `results/probe3-lv.png`) |

## Addendum 2026-12-29: Preset MF was lost at a mode change (webcam-18)

In `webcam-17`, Preset MF sometimes stayed off after a Myset or a mode change. Causes 1 and 3 were in `webcam-17`. The first fix added cause 2.

- **Cause 1 (V, code):** A mode change wrote the mode dial first and loaded the focus mode last. In between, the firmware locked the settings for about 7 ms. Preset MF checked these values at each live view refresh. A refresh in between saw half a change. When a Myset loaded, the firmware refused the write of mark `0x40`. When a Myset was left, P returned without its MF. Preset MF took that for the user's choice of autofocus. Fix `ab7e9465f` did nothing while settings were locked, and returned only after two refreshes saw the same mode.
- **Cause 2 (V, emulator):** The wait for a second refresh also held at a start. In a still scene, the last distance check stayed pending in 3 of 46 start settings. This fault came from fix 1. Fix `9f8ba6a15` removed the wait at a start.
- **Cause 3 (V, emulator; the new test failed on the build before):** At a start, Preset MF waited for the lens. A Myset load or a change to SCN during that wait switched it off for good. The camera stayed in MF without the distance. Fix `ca57de5ef` treated this as a change with Preset MF on.
- **Camera result, `webcam-18`, 2026-12-28 (V):** Preset MF returned at 4 of 4 starts by ON/OFF and 6 of 6 starts over USB. It returned after a Myset, and in P after SCN. The lens was at 2045 mm for a preset of 2000 mm.
- **Lesson:** A value read at a refresh can belong to half a mode change. Check the settings lock first.
