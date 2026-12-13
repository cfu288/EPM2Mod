# USB live view: firmware addresses, when overlay B runs, and the RAM test (2026-12-11)

This note follows [PLAN.md](PLAN.md) after the owner's decisions on 2026-12-11: write our own code while crediting Mark One for the ideas (no port), complete step 1 (read the remaining addresses), and run a RAM-only test before flashing anything, opening up the RAM-loading function for later use. Nothing here has been sent to a camera. Labels: **V** read in the v1.6 bytes, **V lab** seen in the boot lab, **I** inferred, **U** unknown.

## 1. Addresses (step 1)

| What | Address | Finding | Label |
|---|---|---|---|
| Op registration | 0x7F08E975 | Takes d0 = op, d1 = phase, a1 = no-session flag, and a0 = handler. It looks up the op (0x7F08F467), unlinks any old node (0x7F08F43F), takes a 20-byte slot from the pool at 0xA06DECD4 (200 slots, 0x7F08F386), fills `{u16 op, u16 phase, u16 no_session, -, handler @8, next @12}`, and appends it (0x7F08F41F). | V |
| Op list root | word 0xA06DFC74 | The list head is at root + 12. The lab's Storage list had 26 nodes, with root 0xA06DECD8. | V, V lab |
| Dispatcher's handler call | 0x7F08ED72 | `calls (a2)`: a0 = request (parameters start at +16), a1 = response (u16 code at +0, count at +12). | V |
| Send (camera to host) | 0x7F08EAF5 | a0 = data, d0 = this piece, d1 = total, entered with `call ...,[d2,d3,a2,a3],24`. A state machine (0xA06DECC4) keeps the total across pieces. The largest total it takes is U. | V (shape), U (limit) |
| Receive (host to camera) | 0x7F08EBB8 (start), 0x7F08EC2E (data) | Used by 0x9119 and 0x9125. | V (usb-update NOTES §3) |
| Firmware-update handlers | 0x9124 0x7F092180 (244 B), 0x9119 0x7F092274 (174 B), 0x9121 0x7F092322 (305 B) | The only references to any address in 0x7F092180-0x7F092380 are the six registration immediates in builders A (0x7F0898A4, 0x7F089906, 0x7F08991B) and D (0x7F089D6E, 0x7F089DD0, 0x7F089DE5), with no calls from outside (`build/map/calls.tsv`). | V |
| PC sub-state table | 0x7EEDAD70, `{state, list, count}` | 0x6003 → 0x7EEDA710 (3 entries), 0x6004 (connected) → 0x7EEDA740 (8), 0x6005 → 0x7EEDA7C0 (3) | V |
| Status 50 in sub-state 0x6004 | list 0x7EEDA740, `{event, 1, 1, handler}` | The link callback 0x7ECE0A5A maps status 50, parameter 0 to 3, to 0x0300004E through 0x51 (otherwise 0x52). In 0x6004: 0x4E → 0x7ECE10CB; 0x4F to 0x52 → `startCameraControl` 0x7ECE1139, which requests 28 (0x4F, 0x50: parameter 1 or 2), 29 (0x51), or 27 (0x52) through 0x7ECD6574. | V |
| What requests 27 to 29 are | names near 0x7EED4777 | By the order of the names after `PC_START_PC_USB_SELECT` (request 24): 27 `PC_RETURN`, 28 `PC_CAM_SHOOTING`, 29 `PC_CAM_PLAY`. | I (the name list is not read as a table) |
| The shown video page | word 0x60505F40 | Holds the displayed page's address (screen-grab NOTES §6); its writer during live view was not read. | V lab, V camera (mode screen); U (live view) |
| A free builder-B call for the flash build | builder B 0x7F08993C, first call at 0x7F08994E | Any registration call can be redirected, because REG makes the stock call first. | V bytes |

## 2. When overlay B loads, and when the op lists are built

| Point | Evidence | Label |
|---|---|---|
| Overlay B is copied on every normal start, not at USB connect | The overlay loader 0x7E505005 is called once at 22.8 ms with mask 0xFFFFFF from 0x7E68CD13; it copies overlay A (bit 0) and B (bit 1) and sets 0x602A9B48 to 3. Segment 2 is copied at 16.8 ms and segment 3 at 17.8 ms, before it. | V lab (`results/ovlwhen.txt`) |
| Never on the update path | When OK is held, the loader is never reached. | V lab |
| The op lists are built only when a USB connection starts | `TPC_ON` 0x7F089339 picks the builder by connection type (0, 5, 6 → A; 4 → B; 1 → C; 2, 3 → D). During 6 s of a normal start without a cable, neither TPC_ON nor any builder ran. | V code, V lab |
| A power-off undoes a RAM change in overlay B | The next normal start copies overlay B from flash again. | V lab (the copy), I (that nothing else writes it) |
| A disconnect does not | The copy runs once per start (flag 0x602A9B48); a reconnect only rebuilds the op list, whose node for 0x9124 still points to the same address. | V code, I |

PLAN.md §2a stated that overlay B loads at USB connect, based on the load map's "on demand" note. That is wrong for overlay B on a normal start. The conclusion still holds: overlay B never runs on the update path, and it loads after segments 2 and 3.

## 3. The RAM test's design

**No change to the op list.** Because `file memload` writes whole 512-byte sectors (section 4), it cannot overwrite a single 4-byte pointer in the op pool without rewriting 508 live bytes around it. Instead, the blob replaces the *code* behind three existing nodes: overlay B's handlers for the firmware-update operations 0x9124, 0x9119, and 0x9121, which are only sent during a firmware update over USB. Their nodes keep their op numbers and data phases:

| Op | Phase (stock) | In the blob |
|---|---|---|
| 0x9124 | camera to host | `peek` (parameter 1 address, parameter 2 length) |
| 0x9119 | host to camera | returns 0x2005 (not supported) |
| 0x9121 | none | returns 0x2005 |

The blob, `scripts/ramtools.s` (our code; its header credits Mark One for the idea), is 512 bytes long and assembled at 0x7F092180 by `scripts/mkblob.sh`, with sha256 `aec99ca2bdbb739ac4223fcea34d5eefc218475cd32dd67ecaf9f55e0f34d3a3`. `peek` returns 0x201D and sends nothing if the address is odd, lies outside 0x80000000-0xBFFFFFFF, has a length of 0 or more than 2 MiB, or covers a range past 0xC0000000. Over USB it is called as op 0x9124; the plan's op number 0x9484 is for the flash build.

The same mechanism opens RAM loading for later work: a second blob can put `poke` on 0x9119 (host to camera, the matching phase) and `run` on 0x9121 (no data, five parameters), which route M needs (PLAN.md step 5).

## 4. The lab check

`scripts/ramlab.mjs` on myset-panel-14 (the pinned build), using a card with EPM2RAM.BIN, `results/ramlab.txt`:

| Check | Result |
|---|---|
| `file cd /`, then `file memload EPM2RAM.BIN 7f092180 300` and `... 512` | both `status = 0x0000`. **memload writes whole 512-byte sectors**: the length 300 changed the same bytes as 512 (480 differ from stock between 0x7F092182 and 0x7F09237F; the others happen to be equal) |
| RAM after the load | 0x7F092180-0x7F092380 equals the blob; no byte of 0x7F092000-0x7F092600 outside it changed |
| Builder A's op list (26 nodes, root 0xA06DECD8) | 0x9124 → 0x7F092180 phase 1, 0x9119 → 0x7F092274 phase 2, 0x9121 → 0x7F092322 phase 0; no 0x9484 |
| `peek` 0xBE421020, 64 B | 0x2001, sends 64 B from 0xBE421020, which hold the bytes of 0x7E421020 |
| `peek` a video page, 0xBD73E000, 0x180000 B | 0x2001, one send of 1,572,864 B |
| `peek` refusals: odd, cached (0x7E421020), below 0x80000000, length 0, length 0x200001, past 0xC0000000 | 0x201D each, nothing sent |
| 0x9119 and 0x9121 entries | 0x2005, nothing sent |

All checks passed (exit status 0). The harness's first call after the builder never reached its entry in three runs
(a lab artifact of the pad; the run makes one unchecked call first, `scripts/ramlab.mjs`).

The lab has no USB device, so the send is stubbed out. The actual transfer, its largest supported size, and its rate must be tested on the camera.

## 5. The RAM test on the camera, step by step

The owner performs steps 1 to 3 and 6; the computer performs steps 4 and 5. Run this on a camera with myset-panel-14 (or any build that leaves overlay B's bytes at 0x7F092180-0x7F092380 stock; no spec touches 0x7F080000-0x7F0EB800).

1. On the computer, run `experiments/2026-12-11-usb-live-view/scripts/mkblob.sh EPM2RAM.BIN` (it prints the sha256 above).
2. Copy `EPM2RAM.BIN` to the root of the camera's card. Put the card back in the camera, turn the camera on, connect the USB cable, and choose **Storage** on the camera's USB screen. When the card appears as a disk on the computer, eject it (OpenSession returns 0xA000 while the disk is mounted, and `epm2mod camera` stops there).
3. Load the blob: `uv run epm2mod camera run experiments/2026-12-11-usb-live-view/host/load.txt --allow-ram-write EPM2RAM.BIN` (on macOS, use `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync ...`). Expected output: `sd: /` and `status = 0x0000`.
4. Verify it: `uv run python experiments/2026-12-11-usb-live-view/scripts/peekcam.py verify EPM2RAM.BIN`. Expected output: `loaded bytes EQUAL`. If you get anything else, switch the camera off and on again, and stop.
5. Read memory: `peekcam.py page page.png --times 10` reads the displayed-page word and that video page ten times, prints the transfer rate in MB/s, and writes the final read as a PNG (in the PC sub-app it holds the last live view image, assuming the E-PM2 keeps it like the E-M5 does: U). `peekcam.py read BD73E000 1572864 p0.bin` reads one raw page.
6. Switch the camera off. On the next start, overlay B is copied from flash again and the RAM change is gone.

| Result | Meaning |
|---|---|
| Step 3 `status` is not 0x0000 | The file is not in the card root, or memload failed; nothing was changed. |
| Step 4 `DIFFER` | The file on the card is not the blob; power-cycle the camera and do not send 0x9124. |
| Step 5 0x2005 or no reply to 0x9124 | The node does not point to 0x7F092180 on this camera; power-cycle it. |
| Step 5 hangs | The send path does not accept this source or size; pull the battery. Trying a smaller `read` first narrows it down. |
| Step 5 produces a gray or black PNG | The page holds no image in the PC sub-app; the transfer and its rate still count. |

**What could go wrong.** A bad blob will crash the USB task on the first 0x9124; pulling the battery recovers the camera, and no flash is written. Firmware updates over USB are unavailable until power-off (0x9119 and 0x9121 return 0x2005), while card updates are unaffected. If the I-cache held stale lines for 0x7F092180, the old handler would run, but it has never been executed beforehand (only a firmware update sends 0x9124), so no lines are cached (I). Whether the `peek` send path works from arbitrary memory and what maximum size it supports are U, so the first `read` should be small.

## 6. The memload guard (prototype on this branch)

`file memload` remains on the never-send list except for one specific form, and even that form is allowed only with a new flag:

| Rule | Where |
|---|---|
| Only `file memload EPM2RAM.BIN XXXXXXXX N` passes `NEVER`; any other memload line is refused. | `camshell.NEVER` |
| Allowed only with `epm2mod camera run --allow-ram-write BLOB`, where BLOB's sha256 and length match a target pinned in `data/cam/allow.json` (`memload.targets`: name, address, length, sha256, why); otherwise nothing is sent. | `camshell.ram_target`, `cli.py` |
| Allowed only at that target's address with that target's length (a multiple of 512, since memload writes whole sectors). | `Guard._check_load` |
| Must follow `file cd /`; allowed once per run; never allowed from a card runner script; never repeated by `until`. | `Guard`, `refusals` |
| The card's disk must not be mounted on the computer. | The camera: OpenSession returns 0xA000 while mounted, and `epm2mod camera` stops. |
| The file on the card must be the pinned one. | The computer cannot read it before loading, so `peekcam.py verify` reads the loaded bytes back first. |

Each target specifies a memory range that is unused for its normal purpose and restored by a power-off. The single target is `usb-peek-1` (0x7F092180, 512 bytes). Tests: `cli/tests/test_camshell.py` `MemloadTests` (10). Running `uv run epm2mod camera run experiments/2026-12-11-usb-live-view/host/load.txt --dry-run` refuses the memload without the flag and accepts it with `--allow-ram-write EPM2RAM.BIN`.

No firmware spec was created, so hookcheck, boot-test, and update-path-test have nothing new to check; those will run on the flash build in PLAN.md step 5.

## 7. Files

| File | What |
|---|---|
| `scripts/ramtools.s`, `scripts/mkblob.sh` | The blob source and build script |
| `scripts/ramlab.mjs`, `results/ramlab.txt` | The lab check from section 4 |
| `scripts/ovlwhen.mjs`, `results/ovlwhen.txt` | Checks when overlay B loads and when the builders run |
| `scripts/peekcam.py` | The computer's side of steps 4 and 5 (research code; `--self-test`) |
| `host/load.txt` | The load script for step 3 |

## 8. The flash build usb-tools-1 (PLAN.md steps 5, 7, 8 prepared; not on a camera)

Built before the RAM test's result, so it is ready if that test passes. Generator `gen/usb-tools/` (`usb.s`, `mkspec.py`); spec `data/specs/usb-tools.json`; build `data/builds/usb-tools-1.json` = myset-panel-14 + usb-tools, developer build, not pinned.

| Point | Finding | Label |
|---|---|---|
| Where the code goes | Overlay B's 0xFF tail 0x7F0EB484-0x7F0EB800 (267 B used from 0x7F0EB500). The kernel's word 0x7F0EB484 (at 0x7E44B720) is overlay B's constructor table, which the walker 0x7E44B6B0 reads with a count of 0 (`mov 0,d2` at 0x7E44B714), so nothing reads the tail; waiver added in `tools/space-ledger/pointer-waivers.tsv`. `tools/freespace.py` now accepts code in an on-demand overlay when every jump into it comes from the same overlay | V code |
| Hooks | 7 bytes in each builder become `call REG_A` / `call REG_B`: builder A 0x7F0898D6 (`mov 0x9117,d0; clr d1`), builder B 0x7F089941 (`mov 0x1001,d0; mov 1,d1; mov 1,a1`). REG registers 0x9484 and 0x9487, then sets the registers those bytes set and returns to the stock registration. The 16-bit `call` at 0x7F0898E0 cannot reach the tail, so the plan's "change the 4-byte target" does not apply | V code |
| The PC object for live | `nfPcCbk` (0x7ECE52B3) passes the word 0x605EFEB0 as the callback's object (call 0x7ECE0A5F at 0x7ECE0D75); the constructor 0x7ECD11F2 stores class word 0x7EED03BC and calls the setter 0x7ECE657B. In the boot lab the word holds 0x60002D44, of class 0x7EED03BC, after a normal start with no cable | V code, V lab |
| live in shooting mode | The object exists from start, so live sends the event outside the PC screen too; whether a state there ignores 0x0300004F is U | U |
| Debug Log | usb_tools_reg (3840), usb_peek_refused (3841), usb_live_start (3842); dictionary `data/logdict/events-0d924eed590e671c.json` | design |

Checks (all exit 0): `tools/freespace.py check` (FIRST CODE in the overlay B tail), `emulator/hookcheck.py`, `emulator/boot-test` and `emulator/update-path-test` on both variants, `epm2mod build check usb-tools-1` with and without `--disable-ibis`, and the lab call `scripts/toolslab.mjs` (`results/toolslab.txt`): both builders register 0x9484 (phase 1) and 0x9487 (phase 0) and keep 0x9117 and 0x1001; peek answers and refuses as the RAM blob does; live answers 0x201D for parameters 0 and 3, 0x2019 with no object or an object of another class, and 0x2001 with the callback called as `d0 2, d1 50, a1 parameter, a0 object`. No menu changes, so no screenshot comparison was run.

Host side: `epm2mod camera live` (`cli/src/epm2mod/camlive.py`, tests `cli/tests/test_camlive.py`), guide `docs/dev/usb-live-view.md`.

## 9. Lab runs for the `mov exec` probe and USB Mode MTP (2026-12-12)

Background: ENCODER-DIRECT.md on exp/usb-live-view. Labels as above.

| Question | Result | Label |
|---|---|---|
| What `mov exec 1` reaches (`scripts/movlab.mjs`, `results/movlab.txt`, usb-tools-5; P mode and movie mode, a card or none) | MOV_TASK RECORD_START 0x7E6C3F85 within 0.1 ms, command mask 0x605B03D4 = 0x04000000. 0x7E6C4C41 and MOVREC `record_start` 0x7E6ED5FC are not reached (no live view), nothing is refused, card writes 0. The shell then gives no prompt again: the post 0x7E506A9A waits for MOV_TASK's answer with no time limit | V lab, V code |
| Can peek watch the encoder while the shell line waits? | No: the 0x902B sub-op 15 handler 0x7F08433A calls the shell parser 0x7E503CB7 at 0x7F0843DC before it answers, so the camera's PTP handler is busy until the line returns. `scripts/movexec.py` therefore sends nothing while the line is pending and exits after 15 s without an answer | V code; I that no other task serves PTP; untested on the camera |
| `mov through` | Prints ucStateThroughStart and ucStateThroughNormal (0 and 0 in the lab); `app show hist` answered after it | V lab |
| USB Mode 82 = 4 (`scripts/usbmode.mjs`, `results/usbmode.json`, usb-tools-5 Disable IBIS) | Set and read back as 4 in both stores. A plug in live view gives GUI state 0x6003 and PC state 2 (the MTP value of 0x7ECE098E), also with info 4018 forced to 1; only 82 = 255 with info 4018 forced goes to the selection 0x6002. After a power-off with 4 stored, the camera starts to live view 0x5100 with 82 = 4, and a plug gives 0x6003 and PC state 2 again | V lab |
| Does the camera then connect as MTP (builder B 0x7F08993C, the MTP op list)? | Not shown: the lab has no USB link, so TPC_ON 0x7F089339 never runs | U (camera) |

Decision 2026-12-12 (coordinator, AGENTS.md rule 5): `data/cam/allow.json` allows `mov through`, `mov exec 1`,
`mov exec 2` and value 4 of setting 82; the camera results are pending.

## 10. Camera runs of the camera API builds (2026-12-13)

Every run used usb-tools-6 over USB mode MTP on the owner's Mac, with recording started by the movie button. The numbers are in `results/camera-2026-12-13.txt`. Labels are as above.

| Question | Result | Label |
|---|---|---|
| Does taking a photo during a stream hang the camera (host b142b767, two `camera control photo`)? | No. Pauses were 3.61 s and 3.23 s; 27.21 fps over 77 s with 0.43 % dropped; 159 movie writes were skipped; the two photos used about 30.9 MB. | V camera |
| Does tether transfer the photos to the Mac (6d8b75e9)? | Yes, both photos arrived as JPEG and ORF. It also transferred 4 older photos because the object list was stale at the start (fixed in 671b73a6). Pauses were 6.22 s and 4.31 s; 26.21 fps over 83 s. | V camera |
| Tether after the fix (ef9e07b2) | Transferred 2 of 2 new photos and no older ones. Pauses were 4.51 s and 4.36 s; 26.32 fps over 78 s with 0.58 % dropped. `camera usb-mode` reported MTP. | V camera |
| Are empty movie files from a writes-off session deleted (eba7b1a1)? | There was nothing to delete: no new MOV appeared in the MTP list during or after the session (50 MOV files, 48 of them 0 bytes, both before and after). The session's photo was kept. | V camera |
| Do a session's new MOV files appear in the list only after a reconnect? | Unknown. | U |
| Does USB Mode 4 connect as MTP? | When set over the cable, the menu showed MTP. One plug-in produced a black screen and no USB device on the Mac (cause unknown); the next connected as MTP without a selection screen. | V camera; cause of the black screen U |
| Can the host write a file over MTP (PR #113)? | No: SendObjectInfo returned 0x2005, and nothing was written. | V camera |
