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
