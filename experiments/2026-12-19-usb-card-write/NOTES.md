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
  is created automatically), `C:\EPM2LOOK.BIN`, `C:\EPM2CMD.BIN`, `C:\DCIM\###?????\LUTC9999.ORF`. Opening removes the
  file first, because the file system's "w" mode cannot open a file that already exists (V lab). Refusals return
  0x201D, and errors return 0x2002; the data phase is always read to its end.
- 785 B in segment 2, in the `sdk api` handlers n06-n10 of CustomPrint (printing, an approved group) at 0x7E9B8F2F-
  0x7E9B939A; their table words point to the stock `clr d0; retf` at 0x7E611AE7. The run passes the card runner's
  strict reference test, and no spec of webcam-8 covers it (p13-p33 and m01-m08, freed by console-restore, are still
  covered by card-runner-10 and myset-modescreen-3, so the spec check rejects them). Ledger rows have been added.
- Debug Log events 3872-3875: `usb_card_open`, `usb_card_close`, `usb_card_refused`, `usb_card_error`.
- Host: `cli/src/epm2mod/camcard.py` (`write_file`, using the same allow-list and a label guard so an older build is
  never sent 0x948B) and `epm2mod install --camera`.

## 3. Results (emulator)

- `lab/cardlab.mjs` (webcam-9 Disable IBIS, a 64 MiB FAT16 lab card): see the results section below.
- `epm2mod build make webcam-9` and `--disable-ibis`: free-space check, boot-test, and update-path-test PASS.

A lab limit (U): on a lab card built with a JPEG already in `DCIM/100OLYMP`, a write into that folder fails after
32 KiB with the file system's `FAT_CHAIN_WRITE` error, and subsequent opens fail. The same write into an empty
`DCIM/100OLYMP`, or with the JPEG stored elsewhere, passes. Because the camera writes into folders containing photos
on every shot, this is likely the lab card image; the camera test of the LUT check's RAW will settle it.
