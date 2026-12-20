# Firmware update over USB mode MTP (2026-12-18)

Goal (owner, 2026-12-18): "flash should not be limited to storage mode unless a true limitation prevents it." The
stock update operations answer only in USB mode Storage, whose PTP-over-SCSI transport needs root on macOS. This
note settles whether anything stops the same operations over MTP, then adds them to the MTP operation list.
Labels: V = verified (code read here, or a lab run named here), I = inferred, U = unknown. Addresses are v1.6 runtime.
Background: `experiments/2026-12-11-usb-live-view/SELF-FLASH.md` (branch feat/usb-live-view) and
`experiments/2026-12-14-usb-flash-check/NOTES.md` (branch exp/usb-flash-check), where the same ops wrote a build over
Storage twice (camera runs 3 and 4).

## 1. Verdict: no true limit found

| Question | Finding | Label |
|---|---|---|
| Why the ops are missing in MTP | Builder A 0x7F089754 (connection types 0, 5, 6; Storage is 0) registers them at 0x7F089885-0x7F089933; builder B 0x7F08993C (type 4, MTP) does not. The choice is the op list only | V |
| Do the handlers read the connection type? | No. 0x7F09205A-0x7F0925F4 read and write only the TPC update words 0xA06E02B4-0xA06E0303, the upload buffer 0xA08F3200 (set by 0x9125 at 0x7F0925B1), `scheap` blocks (0x7E507325/0x7E507333), setting 40977 (0x7E457CED), the FIRMUP_SRV queue (0x7E4492B9) and the app-event poster 0x7E880EFF. No read of gConnectMode 0xA06DE63A or the connection byte | V |
| Do they use the mass-storage transport or a card mount? | No. Data moves through the PTP layer's helpers 0x7F08EAA5 (buffer), 0x7F08EAF5 (send), 0x7F08EBB8 and 0x7F08EC2E (receive). Builder B's own handlers use the same receive helpers: 0x1016 SetDevicePropValue 0x7F0943E2 and the MTP-only 0x7F08B56E. No file or mount call | V |
| Session data laid out differently in MTP? | The dispatcher 0x7F08ECFD is shared: it reads the op from the request's first u16 (0x7F08ED11), finds it in the node list, checks the session and calls the handler with `calls (a2)` (0x7F08ED72); every request goes through 0x7F08CE8A → 0x7F08D214 → 0x7F091DC6, which tracks OpenSession and CloseSession in 0xA06E02D4 for all builders | V |
| Does the check's answer come back in MTP? | FIRMUP_SRV answers to the TPC task's queue (0x7E43EDCA); 0x7F088F64 hands it to 0x7F091F5F, with no connection test | V code; camera U |
| Does UpdateInitiate's restart path differ? | 0x9123 (0x7F092453) sets setting 40977 = 1 and posts app event 0x06000001. The write itself: CmpCCom start_usb_firmup 0x7EAB310B → api_firmup_Execute_FirmwareUpdate 0x7E67EBDF → TPC command 3 (0x7F089208 → 0x7F0894A9) → 0x7F091DF0, which posts type 4 to FIRMUP_SRV from the same TPC words. None of these tests the connection type | V |
| Does the camera's application take event 0x06000001 in the MTP screen? | Between the event and start_usb_firmup are two guards: 0x7EAB3605 asks the state machine about 8381, and 0x7EAB310B needs word +24 of 0x602B3870 to be 0. Whether either depends on the Storage screen was not traced | U |
| Is the upload buffer free in MTP? | It spans 0xA08F3200-0xA3243240 for a 43 MB image, over the GPU and image areas CompPrim, Pixmap, AdjPrim and GpuTexture1024 (exp/usb-flash-check `areas.mjs`). The Storage screen leaves them alone (two camera writes passed); the MTP screen with live view may not | U |

The two unknowns are not limits: if the application ignores the event, 0x9123 answers 0x2001 and nothing is written;
if the MTP screen writes into the buffer, the camera's own check (0x9121, a checksum of every section) fails and the
gate below refuses the write. The camera test settles both. The smallest probe that does is part 1 of the camera
task: the check over MTP.

## 2. The change: spec `usb-flash-mtp` on the pinned build

- **Where.** One hook in builder B at 0x7F089975 (the 7 bytes `mov 0x1004,d0; mov 1,d1; mov 0,a1` of the
  GetStorageIDs registration) calls REG_F. REG_F registers 0x911C, 0x9121, 0x9122, 0x9123, 0x9117, 0x9120, 0x9119,
  0x9124 and 0x9125 with builder A's phases and session flags, writes `usb_fw_reg`, and sets the 7 bytes' registers.
  The code and its two words are in segment 3 (0x7EE3CCA0, a hole of the reclaimed run 0x7EE3CBF2-0x7EE3CFE2).
  Builder A, the stock handlers and every byte of the pinned build stay as they are. Nothing new in segment 1.
- **The wrapper `fwop`.** Each op runs its stock handler, then writes one Debug Log record. The write ops 0x9123
  and 0x9117 run only when the camera's check passed (0xA06E02EE = 1) and no 0x9125 or 0x9119 came after the last
  0x9121; otherwise `fwop` answers 0x2002, as the stock handler does when the upload is incomplete, and writes
  `usb_fw_refused`. In Storage the stock rule stays: there 0x9123 needs only a complete upload.
- **Log events** (3856-3859, feature usb-flash):
  - `usb_fw_reg`: builder B registered the update ops (count 9).
  - `usb_fw_op`: an update op answered: op, answer, bytes received (0xA06E02E8). For 0x9119 only the first chunk,
    a refused chunk and the chunk that completes the upload.
  - `usb_fw_check`: 0x9122's answer changed: its parameter (1 busy, 2 passed or idle, 3 and 4 failed), the passed
    word 0xA06E02EE, and the state 0xA06E0300.
  - `usb_fw_refused`: 0x9123 or 0x9117 not run: reason 1 = no 0x9121 in this connection, or 0x9125 or 0x9119 after
    the last one, 2 = the check has not passed.

## 3. Test plan (written before the build)

### Emulator (no camera)

| # | Command | Pass line |
|---|---|---|
| E1 | `emulator/emu-run build/usb-flash-mtp.BIN $PWD/experiments/2026-12-18-usb-flash-mtp/lab/fwmtplab.mjs` | `PASS builder B registered all 9 update ops to fwop` (builder B run through a pad as TPC_ON calls it; each op's node has phase and session flag of builder A and handler `fwop`) |
| E2 | same run | `PASS 0x911C over the MTP list: answer 0x2001` and a `usb_fw_op` record `0x911c 0x2001` |
| E3 | same run | `PASS 0x9123 before a check: answer 0x2002, stock handler not called, usb_fw_refused reason 1`; later, with 0xA06E02EE set to 0 by hand after a check, reason 2 |
| E4 | same run | `PASS upload and check over the MTP list: 0x9125 0x2001, every 0x9119 0x2001, buffer equals the image, 0x9121 0x2001, check passed (0xA06E02EE 1)`; `usb_fw_op` records: 3 for 0x9119 at most |
| E5 | same run | `PASS 0x9123 while 0xA06E02EE is 0: answer 0x2002, usb_fw_refused reason 2` (the word cleared by hand after the passed check, then put back) |
| E6 | same run | `PASS 0x9123 after a passed check: answer 0x2001, the stock handler ran`; then `PASS 0x9119 after the check, then 0x9123: answer 0x2002, stock handler not called again, usb_fw_refused reason 1`; no flash write or erase in the lab (`S-FLASHWRITE` 0) |
| E7 | same run | `all checks passed`, exit status 0 |
| E8 | `uv run python emulator/hookcheck.py` on both variants, `emulator/boot-test`, `emulator/update-path-test` on both variants | exit status 0 each |
| E9 | `gen/run.sh --check` | `every generated spec and build description is as committed` |
| E10 | `python3 tools/freespace.py check --build data/builds/usb-flash-mtp.json` and `--no-stabilizer` | exit status 0 |

A second check of the same upload fails (lab, first version of this lab): the check descrambles the buffer in place
(exp/usb-flash-check NOTES section 1, I), so a check passes once per upload. With one upload per power-on (below),
0x9123 must follow the first passed check of that power-on.

The lab cannot run the USB transport or the camera application: E1-E7 call the handlers as the dispatcher does, with
stand-ins for the data helpers, as `fwcheck.mjs` (exp/usb-flash-check) did for Storage.

### Camera (one task, three flashes, Disable IBIS variants)

Builds: `usb-flash-mtp` (label 2027.02.23) and `usb-flash-mtp-b` (label 2027.02.24, the same specs: only the label
differs, so a write shows on the label). Pinned: `webcam-7-pin-hole-wb` (2027.02.15).

| Step | What | Pass line |
|---|---|---|
| C1 | Flash 1, card update (the proven path): pinned → `usb-flash-mtp` | `epm2mod camera label` over MTP prints 2027.02.23 |
| C2 | Over MTP, `mtpflash.py probe`: 0x911C | `0x911C 0x2001` |
| C3 | Flash 2 over MTP, no Storage switch: `mtpflash.py write NAME build/usb-flash-mtp-b.BIN --i-flash-a-known-build`, right after a power-on. In one connection it uploads, runs the check (0x9121), polls 0x9122 and peeks 0xA06E02EE, and sends 0x9123 only after the check passed | a `poll` line with `passed 1` within 180 s, then `0x9123 0x2001`; the camera shows its update screen, then "OK"; after power off and on, the label over MTP is 2027.02.24 |
| C4 | Flash 3 over MTP: `usb-flash-mtp-b` → pinned `webcam-7-pin-hole-wb` | as C3; the label is 2027.02.15 |
| C5 | Debug Log: Custom Menu J, Debug Log On before C2; after C3's restart (the camera still runs a build of this spec, whose dictionary decodes the records), copy EPM2LOG.BIN and `epm2mod log decode` it | `usb_fw_reg` and `usb_fw_op` records for 0x911C, 0x9125, 0x9119, 0x9121 and 0x9123; `usb_fw_check` with passed 1 |

The camera keeps one upload per power-on: 0x9119 adds each chunk to 0xA06E02E8, and nothing in the firmware
resets that word (its only writer is 0x9119, 0x7F0922BF), so a second upload in the same power-on gets 0x2002 (I,
code). Overlay B and its words are loaded once per power-on (0x7E5050A4 tests bit 2 of 0x602A9B48). So the check and
the write run in one connection, as in exp/usb-flash-check's camera runs 3 and 4.

What a failure means:
- C2 answers 0x2005 (not supported): the op list did not take the ops; stop, read the log for `usb_fw_reg`.
- C3's first 0x9119 answers 0x2002: an upload already ran in this power-on. Switch the camera off and on, run again.
- C3 fails the check (0x9122 3 or 4) with the same image that passes over Storage: the MTP screen uses the upload
  buffer. Nothing is written; the next design moves the buffer or stops the screen first.
- C3 answers 0x2001 to 0x9123 but the camera stays on the MTP screen for 60 s: the application does not take event 0x06000001
  in MTP. Nothing is written; the next step traces the guards at 0x7EAB3605 and 0x7EAB310B.
- A write that ends on an error screen or a camera that does not start: recover with a card update of the pinned
  build (every bad flash so far was recovered that way; the update path is not changed here).

## 4. Emulator results (2026-12-18)

| Check | Result |
|---|---|
| E1-E7, lab `fwmtplab.mjs`: usb-flash-mtp Disable IBIS booted, usb-flash-mtp-b Disable IBIS uploaded (683 chunks of 0xF800) | `all checks passed`, exit 0. Records: `usb_fw_reg` 9; `usb_fw_op` for 0x911C, the first and last chunk only, and 0x9123 (received 43,319,360); `usb_fw_check` answer 1, passed 1, state 1; `usb_fw_refused` reason 1 before any check and after a late chunk, reason 2 with the passed word at 0 |
| E8: hookcheck, both builds, both variants | 109 transfers, 0 not in the pinned build; exit 0 |
| E8: `epm2mod build check` (free-space, boot-test, update-path-test), both builds, both variants | PASS each, exit 0 |
| E9: `gen/run.sh --check` | `every generated spec and build description is as committed` |
| E10: `tools/freespace.py check --build`, both variants | PASS (0 FAIL) |

In the lab 0x9122 answers 1 (busy) after a passed check, as in exp/usb-flash-check's lab (FIRMUP_SRV answers inside
0x9121's queue write there). So `mtpflash.py` decides on the passed word 0xA06E02EE, read with peek.

Builds (sha256 of the firmware file):

| Build | Label | Disable IBIS | Standard |
|---|---|---|---|
| usb-flash-mtp | 2027.02.23 | `0a19b1a58b70bf0216722cfc65e703a346db1814ea7219f4c9ac7f27c35a3baa` | `5cf8185cfa2dfe3f15615266529cf502d07621a11cd6cc4d821f1f83f8b8f62b` |
| usb-flash-mtp-b | 2027.02.24 | `df40e1faa01228ec946ccd3e2a41f305cf4bcb5dd7af59fd4e59d8e16b5700a3` | `3158706b8315bcda579c2f4329a4ffcefa685cd951abcbbc990f08c06046faaa` |

Camera: not run yet (camera queue task 049).
