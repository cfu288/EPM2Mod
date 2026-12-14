# Read-only USB firmware check: lab proof and camera probe (2026-12-14)

Goal: run the first probe of flashing over USB without holding any buttons. It uploads the image the camera is already running (webcam-5 Disable IBIS, sha256 `23080b8e…6399`, label 2027.02.07) using the stock ops 0x911C, 0x9125, and 0x9119, lets the camera check it with 0x9121, and polls 0x9122. It never sends 0x9123 or 0x9117 (UpdateInitiate, the write op).
Background: SELF-FLASH.md (branch feat/usb-live-view) and ../2026-12-11-usb-update/NOTES.md.
Labels: V = verified (code read here or a lab run named here), I = inferred, U = unknown.

## 1. What the code does (V code, v1.6 runtime addresses)

| Op | Handler | Host sends | Camera does |
|---|---|---|---|
| 0x911C | 0x7F09205A | nothing | Replies with 0x2001 and parameter 1 |
| 0x9125 | 0x7F0924FB | param 0x80000001; data u32 0x80000001, u16 type, u16 0, u32 size | For type 0xB001, 0xB011, or 0xB021 and size 1 to 0x1CA60E00: stores the size and type, sets the buffer to 0xA08F3200, and sets the 0x9119 enable flag at 0xA06E02D6 |
| 0x9119 | 0x7F092274 | params offset, length; the chunk | Copies the chunk to 0xA08F3200 + offset; returns 0x201D if past the end; sets 0xA06E02EC = 1 when the chunk lengths add up to the size |
| 0x9121 | 0x7F092322 | nothing | Requires 0xA06E02EC; allocates two 16 KiB `scheap` blocks; posts {buffer, size, flag 0, reply queue, type 3} to FIRMUP_SRV (queue 134); sets state 0xA06E0300 = 1 |
| FIRMUP_SRV type 3 | 0x7E543CEF | | Runs the package worker 0x7E543DDE in mode 2: descrambles in place and checks every section. The write phase starts at 0x7E5442EE only for mode 0 or 1; mode 2 jumps to the end (0x7E5448F1) |
| TPC reply | 0x7F091F5F | | Frees the two blocks. If result is 0 and both the battery-check message (BCHK cmd 5) and type check 0x7F092CD0 pass, sets state = 0, 0xA06E02EE = 1 (check passed; required by 0x9123), and 0xA06E02F0 = the version word. Otherwise sets state to 2 or 3 |
| 0x9122 | 0x7F09207E | nothing | Maps state to response: 0 → 2, 1 → 1 (busy), 2 → 3, 3 → 4. In state 2 or 3 (a failed check), posts app event 0x06000001 (what it shows: U) |

Type 0xB001 accepts only sections of kind E, M, L, and F (0x7F092CD0). Our image has four E blocks and the M tail (BURE), so 0xB001 fits it (V lab, section 2).

## 2. Lab run (V lab, `fwcheck.mjs`)

Running `emulator/emu-run build/webcam-5-no-stabilizer.BIN $PWD/experiments/2026-12-14-usb-flash-check/fwcheck.mjs build/webcam-5-no-stabilizer.BIN` boots the image and calls the handlers from S_SHELL using stand-ins for the USB data helpers 0x7F08EAA5, 0x7F08EBB8, and 0x7F08EC2E. Setting `CONTROL=1` runs for the same lab duration without issuing any op. Output is written to `results/lab-check.txt` and `results/lab-control.txt`.

| Question | Lab answer |
|---|---|
| Does each op answer? | 0x911C 0x2001 [1]; 0x9125 0x2001 [0x80000001, 0, 0xFFFFFFF9]; 683 × 0x9119 0x2001, then 0xA06E02EC = 1; the buffer equals the image byte for byte; 0x9121 0x2001 |
| Does 0x9121 reach FIRMUP_SRV in mode 2? | Yes: one post to queue 134; the console prints `TYPE_FIRMUP_CHECK`, then `DeSecramble` and `Gets` for USR, OSD, ARTFIL, FRAME and BURE |
| Does the image pass? | The worker returned 0 and the TPC reply handler got 0 and took its success branch: 0xA06E02EE = 1, 0xA06E02F0 = 0x1600 |
| Does it write the flash? | No: 0 calls to S-FLASHWRITE, S-FLASHERASE and 0x7E44F197 from the first op to 180 s of lab time later (the 2 calls of 0x7E44F197 are at 15 ms of boot, in both runs). No `TYPE_FIRMUP_WRITE_*` line |
| What memory does it use? | The upload buffer 0xA08F3200-0xA3243240 (the image's 43,319,360 bytes); two 16 KiB `scheap` blocks while the check runs (freed by the reply); the TPC variables 0xA06E02B4-0xA06E0303 |
| Does it change other RAM? | Of the 64 KiB pages outside the buffer, 49 changed in the check run and 47 in the control run. Only 0x60020000, 0x606E0000 (the TPC variables) and 0x60760000 changed in the check run alone (0x60050000 in the control alone). The other two are I: the `scheap` blocks and task stacks |
| Does the camera keep running? | The lab ran 180 s after the first op with no fault. 0x9120 GetVersions answered 0x2001 after the check |
| What lives in the buffer? | It was all zero after the lab boot. In the memory manager's table of areas (`areas.mjs`, `results/lab-areas.txt`), it overlaps the image and GPU work areas CompPrim, Pixmap, AdjPrim and GpuTexture1024 (all from 0xA08F3200), two GPU textures at 0xA1573200 and 0xA2373200, and WideSlide at 0xA2C84A00. Several areas start at one address, so they are shared (I). Whether the Storage screen uses one of them: U. The probe restarts the camera afterward |

**A lab limit on 0x9122.** In the lab, FIRMUP_SRV runs the whole check inside 0x9121's queue write, because it has a
higher priority than S_SHELL (priority 12), which calls the handler. The reply sets state 0, then 0x9121 resumes
and sets state 1. 0x9122 then answers 1 (busy) forever, although the check passed (0xA06E02EE = 1). On the camera,
0x9121 runs in the PTP task, whose priority relative to FIRMUP_SRV was not read (U). So the probe reads 0xA06E02EE
with peek and does not rely on 0x9122 alone.

## 3. Camera probe

The probe is in `scripts/flashcheck.py`. Its `CheckLink` sends only 0x911C, 0x9125, 0x9119, 0x9121, 0x9122, and peek 0x9484, enforcing their parameter counts and data phases. It blocks 0x9123, 0x9117, and every other op before anything reaches the cable, and a self-test verifies this on every start. `check` refuses to send if the file's sha256 or the camera's build label does not match the expected values. It polls for up to 180 s and stops when 0xA06E02EE becomes 1, when 0x9122 stops returning 1, or when the state leaves 1. It reads the TPC variables with peek because the state stays 1 in the lab run (section 2).

Pass criteria: 0xA06E02EE = 1 after the check; the label and the list of block-0 pages that differ from the image match before the check, after it, and after a restart (restarting reloads block 0 from flash); the settings snapshot is unchanged; and one photo succeeds with `epm2mod camera tether --shoot 1` after switching back to MTP.

## 4. The write (scripts/flashwrite.py), 2026-12-14

Asked by the owner through the coordinator: write webcam-5 (label 2027.02.07) over USB on a camera that runs webcam-6
(2027.02.09), so that the label shows the write.

- **0x9123 or 0x9117.** Builder A registers both with one handler, 0x7F092453 (a2 = 0x7F092453 for `mov 0x9123,d0` at
  0x7F0898C7 and `mov 0x9117,d0` at 0x7F0898D6) (V code). The script sends 0x9123, the op of the PEN-F host
  (oly_fw_analysis USB_UPDATE.md).
- **What 0x9123 does (V code).** It needs only 0xA06E02EC (upload complete), not 0xA06E02EE (check passed). It sets
  setting 40977 = 1, reads it back, and posts app event 0x06000001. The type 4 post to FIRMUP_SRV (0x7F091DF0) comes
  after that event (I: through the application). The script sends 0x9123 only after 0xA06E02EE = 1 in the same
  session.
- **Guards.** The image's sha256 is webcam-5 or webcam-6 Disable IBIS (both passed hookcheck, boot-test and
  update-path-test, camera log 2026-12-14). The camera's label is one of theirs. `pwr get_src` is not 0x200 (the
  value on battery, camera 2026-12-07; the value on mains: U). `WriteLink` lets 0x9123 through once, after the check;
  0x9117 and a second 0x9123 are refused.
- **Log.** Every step is appended to results/NAME.jsonl as it happens: label, power, the check, 0x9123's answer, and
  each change of 0x9122 and of the update variables until the camera stops answering.

**Lab (V lab, `LABWRITE=1 fwcheck.mjs`, webcam-6 booted, webcam-5 sent).** The check passes; 0x9123 answers 0x2001,
then no type 4 post and no flash write in 100 s: the lab application does not start the update.

**Camera run 2 (results/camera-run-2.md).** 0x9123 answered 0x2001 and the camera left USB 1.0 s later, on its update
screen: the write starts on the camera with no card and no button hold (V camera). The owner pulled the cable during
the write; the camera started again and is restored by a card update.

**Next step.** One complete USB write, left to finish: then the power switch, then the label read (it must change).
