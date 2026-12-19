# Card file writes over USB mode MTP (2026-12-19)

Goal (owner, 2026-12-19): in this release, the camera accepts card file writes over MTP, so nothing requires USB mode
Storage (no root needed on the Mac). Labels: V = verified (from code read here or a lab run named here),
I = inferred, U = unknown. Addresses are for the v1.6 runtime.

## 1. Verdict: no true limit; stock firmware simply has no write operation in MTP

| Question | Finding | Label |
|---|---|---|
| Which stock operations write objects? | Only SendObjectInfo 0x100C and SendObject 0x100D, registered only in builder C (PictBridge, 0x7F089AB3: handlers 0x7F092F34 / 0x7F0930B5) and builder D (X3C, 0x7F089BFA: 0x7F0962D8 / 0x7F0964A2) (feature map 08 §1.2) | V |
| What do they write? | Not the card: 0x7F092F34 handles only `HDISCVRY.DPS`, `HREQUEST.DPS`, and `HRSPONSE.DPS`, while 0x7F0962D8 handles the `.X3C` names. Both pass the data to their protocol task's queue (0x7E50689F, `OlyQueue_imdfunc` errors) and call no `fileif_*` routine | V |
| Why does MTP return 0x2005? | Builder B (MTP, 0x7F08993C) registers neither operation; the dispatcher 0x7F08ECFD finds no node and replies with OperationNotSupported. The object store is not the cause, as no handler was reached | V |
| Does Storage write through the camera? | No: in Storage mode, the computer writes the FAT itself over the mass-storage class; the camera's file system is not involved | V (USB class) |
| Can our code write card files in an MTP handler? | Yes: `fileif_fopen` 0x7E5C52DC, `fileif_fwrite` 0x7E5C5339, `fileif_fclose` 0x7E5C5308, `fileif_remove` 0x7E5C53D8, and `fileif_mkdir` 0x7E5C5407 are synchronous calls into the file task (0x7E50689F), already used by our code (log flush, card runner, look loader). The PTP receive helper 0x7F08EC2E reads the data phase in chunks (it counts down 0xA06DECCC), so a handler needs no buffer for the whole file | V code, V lab |

## 2. The change: spec `usb-card-write`, build webcam-9 (label 2027.02.26)

- One hook in builder B at 0x7F089987 (the 7 bytes of the 0x1005 GetStorageInfo registration) calls REG_C, which
  registers 0x948B cardwrite (host to camera, requires a session) and closes any file left open by a lost link.
- 0x948B: parameter 1 = mode. 1 open (data = path), 2 write (data = the next bytes, written in 16 KiB chunks from a
  `scheap` block), 3 close. The path must match the allow-list in the firmware: `C:\DCOLYMP\E1019999.BIN` (the folder
  is made when missing), `C:\EPM2LOOK.BIN`, `C:\EPM2CMD.BIN`. No picture folder (section 3). Opening removes the
  file first, because the file system's "w" mode cannot open a file that already exists (V lab). Refusals return
  0x201D, and errors return 0x2002; the data phase is always read to its end.
- 757 B in segment 2, in the `sdk api` handlers n06-n10 of CustomPrint (printing, an approved group) at 0x7E9B8F2F-
  0x7E9B939A; their table words point to the stock `clr d0; retf` at 0x7E611AE7. The run passes the card runner's
  strict reference test, and no spec of webcam-8 covers it (p13-p33 and m01-m08, freed by console-restore, are still
  covered by card-runner-10 and myset-modescreen-3, so the spec check rejects them). Ledger rows have been added.
- Debug Log events 3872-3875: `usb_card_open`, `usb_card_close`, `usb_card_refused`, `usb_card_error`.
- Host: `cli/src/epm2mod/camcard.py` (`write_file`, using the same allow-list and a label guard so an older build is
  never sent 0x948B) and `epm2mod install --camera`.

## 3. Results (emulator)

The lab `lab/cardlab.mjs` writes three files through 0x948B with stand-ins for the USB data helpers, reads each back
from the lab card image, and checks every refusal. Results of the final build are at the end of this section.

**A write into a picture folder is refused by design (V lab).** In the first build the allow-list also held
`C:\DCIM\###?????\LUTC9999.ORF` (the LUT check's test RAW). On every lab card, a write into `DCIM/100OLYMP`
broke the file system for later writes: a second piece failed (`FAT_CHAIN_WRITE` on the console), a file closed with
answer 0x2001 kept size 0 in its folder, and the next open in another folder failed. Without that file, the same
writes passed on the lab's own FAT16 image and on a `mkfs.fat` FAT16 image (runs h and i, 2026-12-19). A longer boot
(30 s) changed nothing, so it is not the card scan at start (I: the camera's picture-folder bookkeeping does not
expect a file that its own recorder did not make). So the LUT check's RAW still needs a card reader or USB mode
Storage; a camera-side fix would go through the recorder's own file creation (U, not traced).

**Open replaces a file only after a remove (V lab).** The first lab run without `fileif_remove` failed the second open
of `C:\EPM2LOOK.BIN` with "w"; with the remove it passes.

Final build (webcam-9, label 2027.02.26), on the desktop runner:

- Builds: webcam-9 Disable IBIS `470e6ac2190e4aa8ec8082d21174ab96c52c64c2b3cf89754c876cd20d1daecd`, standard
  `e19039d912d4450dd660c24cbba9af778ab4ce4a019e63fb74b157fdc955f8a8` (made on the desktop runner from commit
  3026c072).
- hookcheck (both variants, 0 new transfers), `epm2mod build check` (free space, boot-test, update-path-test, both
  variants), `gen/run.sh --check`: PASS.
- `cardlab.mjs`: **FAIL, not settled.** Every single file writes and reads back equal, every refusal passes, and
  open replaces an existing file. A sequence does not: on a fresh lab card, after `C:\EPM2LOOK.BIN` and
  `C:\DCOLYMP\E1019999.BIN` (both answered 0x2001), the second file reads back with size 0, and the create of
  `C:\EPM2CMD.BIN` fails (console `FILE_CREATE_FILE 0x1418 0x03`, answer 0x2002). With all three files on the card
  before, the first two pass and `EPM2CMD.BIN` still fails; a later open of `EPM2LOOK.BIN` passes again. The SD card
  model reports no failed command. Cause unknown (U). Candidates: the file system's reply to the calling task (the
  console names the reply queue IMDFRES1_PRIVT of S_SHELL, the lab's caller; on the camera the USB task calls), or
  the card runner's hold on `EPM2CMD.BIN`. Next probe: the same sequence in the lab with the calls from the USB task
  (TPC), and one with EPM2CMD.BIN left out.
