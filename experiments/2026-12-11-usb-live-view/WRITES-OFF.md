# The card-write switch in flash: usb-tools-3 (2026-12-11)

This implements option 5 from [ENCODER-NO-CARD.md](ENCODER-NO-CARD.md): the RAM patch `movie-writes-off-1` (camera-tested on usb-tools-2, where a 60 s recording wrote nothing, left free space unchanged, and produced a 0-byte MOV) is moved into flash and activates only while a USB computer session holds live view. None of these changes have run on a camera yet. Labels follow the other notes: **V** for firmware bytes or a named lab run, **I** for inferred, and **U** for unknown.

## Design

| Part | Where | What | Label |
|---|---|---|---|
| The switch | Word `writes_off` in the tail of overlay B (0x7F0EB754, read and written through its uncached view at 0xBF0EB754) | Overlay B is copied from flash on every normal start, so the word is 0 after power-on | V (copy: NOTES.md section 2) |
| On | 0x9487 live, parameter 0x101 or 0x102 | After the PC callback, `writes_off` is set to bit 8 of the parameter. Parameters 1 and 2 behave as on usb-tools-2 and set it to 0; refused parameters leave it unchanged | V lab |
| Off | CloseSession 0x7F0937BE, the handler that both builders A (Storage) and B (MTP) register for 0x1003 | Its `clr d0; movhu d0,(0xA06E034C)` at 0x7F0937D1 (7 bytes) is replaced with `call close,[],16`, which performs the same two steps, sets `writes_off` to 0, and logs the Debug Log event usb_session_close with the old value | V (both builders: 0x7F089964 and 0x7F089ADB name 0x7F0937BE); V lab |
| Off | REG_A and REG_B, when a USB connection builds its op list | Sets `writes_off` to 0 | V lab (0 after the build) |
| Off, without CloseSession | The movie writer also checks the PTP session word 0xA06E034C | The word is 1 while a session is open. It is cleared by CloseSession, by TPC_ON's setup 0x7F0933C9, and by the teardowns 0x7F093413 (called from 0x7F0892C5) and 0x7F0933B0 (called from 0x7F0894D8). It is inferred that unplugging the cable runs one of those teardowns | V writers; I unplug |
| The writer | QT_FILE's writer 0x7E6D70A0, with bytes 0x7E6D70C2-0x7E6D7104 (segment 1) rewritten in place | While both `writes_off` and the session word are 1, the write of d2 bytes is treated as done without calling fileif_fwrite; otherwise, the stock call runs. A short write posts RECMOVIE_ERROR 0x04070028 with code 0xFF02 as in stock firmware. The two debug prints in that error path are omitted to make room. The stock `clr d0; ret` at 0x7E6D7105 stays in place because the File Open Error path (0x7E6D70C0) jumps to it | V bytes; V lab |

The patch lives in segment 1 because that is where the writer resides, and under the load-order rule a hook in segment 1 may only jump to code in the kernel or segment 1. This rewrite introduces no new jumps: it reads the switch in overlay B as data, which happens only while a movie records—long after overlay B is loaded—and never on the update path, where no movie records. Because segment 1 has no free room for a separate routine (0x7E69ECA8-0x7E69ED8B and the tail at 0x7E880F5C now hold code and texts of the base build), removing the writer's own error prints provides the needed space. The only other site, the muxer's sink in segment 3, writes asynchronously and would also have to fake the packet return (option 6).

The second writer, MOV_FILE at 0x7E6F274C, is left unchanged: it serves AVCHD, which the E-PM2 cannot record, and the usb-tools-2 camera run wrote nothing with only QT_FILE patched (V camera).

## Checks (all exit status 0)

| Check | Result |
|---|---|
| `epm2mod build make usb-tools-3` and `--disable-ibis` | Free-space check, boot-test, and update-path-test pass |
| `emulator/hookcheck.py data/builds/usb-tools-3.json` | 0 transfers from early-loaded to late-loaded code beyond those in the pinned build |
| `scripts/writeslab.mjs` ([results/writeslab-3.txt](results/writeslab-3.txt)) | 17 checks: live sets and clears the switch while refused parameters leave it unchanged; the writer calls fileif_fwrite in three of the four switch and session states and skips it in the fourth, returns 0 in each, and posts the error event on a short write; CloseSession clears both the session word and the switch |
| `GATHER=1 scripts/toolslab.mjs` ([results/toolslab-3.txt](results/toolslab-3.txt)) | peek, live, and gather respond the same as on usb-tools-2 |

Because the lab cannot record (ENCODER-NO-CARD.md section 5), normal movie writing is verified by calling the writer with the switch off rather than by recording a movie. The camera test plan checks both behaviors on the camera.
