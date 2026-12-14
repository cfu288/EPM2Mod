# Camera run 2: the first USB firmware write, interrupted (2026-12-14, 06:28-06:32 UTC)

Camera: E-PM2 on webcam-6 Disable IBIS (label 2027.02.09), dummy battery on mains, cable in, USB mode Storage.
Image sent: webcam-5 Disable IBIS (label 2027.02.07, sha256 `23080b8e…6399`), so that the label would show the
write. Mac checkout `usbflash`, Storage steps through the cable helper (root). No card update, no button hold.

| Step | Request | Result |
|---|---|---|
| 1 | `flashwrite.py w5 …` at 65a17cb4 | Refused before any op: `pwr get_src` reads 0x200 on the dummy battery too (`out/w5-refused.log`, `out/w5.jsonl`). 0074f1f5 accepts a level of 80 % or more |
| 2 | `w5b.probe` | Refused by the cable helper: the program was not the checked-out one (`out/w5b.log`) |
| 3 | `flashwrite.py w5d build/webcam-5-no-stabilizer.BIN --i-flash-a-known-build` at 0074f1f5 | Guard passed: label 2027.02.09, level 100 %. 683 × 0x9119 in 5.5 s; 0x9121 passed at 30.5 s (0x9122 = 2, 0xA06E02EE = 1). 0x9123 answered 0x2001; one poll at 0.0 s (state 0); at 1.0 s the camera left USB (Errno 19) (`out/w5d.log`, `out/w5d.jsonl`) |
| 4 | Owner, at the camera | The camera showed its update screen ("do not pull the cable / do not turn off"). The owner pulled the cable during the update. The camera powered on again afterward |
| 5 | Owner | Restoring webcam-6 by a normal card update (the card holds it as DCOLYMP/E1019999.BIN) |

Verdict: on the camera, 0x9123 starts the stock USB update by itself, with no card and no button hold (the lab never
started it: NOTES.md section 4). The write was interrupted, so whether it completes and what the label reads
afterward are not known. The camera started again after the interruption (I: the update does not write the boot
block, NOTES.md section 1 and SELF-FLASH.md).
