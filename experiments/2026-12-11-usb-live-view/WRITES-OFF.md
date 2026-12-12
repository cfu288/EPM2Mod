# The card-write switch in flash: usb-tools-3 (2026-12-11)

This implements option 5 from [ENCODER-NO-CARD.md](ENCODER-NO-CARD.md): the RAM patch `movie-writes-off-1` (camera-tested on usb-tools-2, where a 60 s recording wrote nothing, left free space unchanged, and produced a 0-byte MOV) is moved into flash and activates only while a USB computer session holds live view. None of these changes have run on a camera yet. Labels follow the other notes: **V** for firmware bytes or a named lab run, **I** for inferred, and **U** for unknown.

## Design

| Part | Where | What | Label |
|---|---|---|---|
| The switch | Word `writes_off` at a fixed place in the tail of overlay B (0x7F0EB7FC, read and written through its uncached view 0xBF0EB7FC) | 0: off. n >= 1: on, with n - 1 movie writes skipped; the command reads it with peek at the end of a recording. Overlay B is copied from flash on every start from reset, so the word is 0 after a power-off or a battery pull | V (copy: NOTES.md section 2; V lab: set to 5 at 10 ms of a start, it reads 0 after the overlay loader) |
| On | 0x9487 live, parameter 0x101 or 0x102 | After the PC callback, `writes_off` is set to bit 8 of the parameter (1: on, no write skipped yet). Parameters 1 and 2 set it to 0; refused parameters leave it unchanged | V lab |
| Off | CloseSession 0x7F0937BE, the handler that both builders A (Storage) and B (MTP) register for 0x1003 | Its `clr d0; movhu d0,(0xA06E034C)` at 0x7F0937D1 (7 bytes) is replaced with `call close,[],16`, which performs the same two steps, sets `writes_off` to 0, and logs the Debug Log event usb_session_close with the old value | V (both builders: 0x7F089964 and 0x7F089ADB name 0x7F0937BE); V lab |
| Off | REG_A and REG_B, when a USB connection builds its op list | Set `writes_off` to 0. They also keep a1 for the stock code after the hook site (saved in the word 0x7F0EB7F8 and loaded again); the stock code there sets a1 itself before it reads it (0x7F0898DD `mov 0,a1`, 0x7F089946 `mov 1,a1`), so this only keeps the stock register state | V code; V lab |
| Off, without CloseSession | TPC_OFF 0x7F089442, the handler of command 2 of the USB task's dispatcher 0x7F089208 (its print is "[TPC]TPC_OFF"); and the writer's test of the session word 0xA06E034C | Its first 7 bytes (`mov a0,a2; mov 0x7F0D3822,a0`) become `call tpcoff,[],8`: `writes_off` = 0, then the same two moves. The session word is 1 while a session is open; CloseSession, TPC_ON's set-up 0x7F0933C9 and the teardowns 0x7F093413 (stores 0 whatever it held, at 0x7F093429) and 0x7F0933B0 (stores 0 when it held 1, at 0x7F0933BB) clear it. 0x7F0933B0 runs for the dispatcher's command 6 (0x7F0894D8). The ten references to 0xA06E034C in block 0 are all in overlay B's session code (0x7F093371-0x7F0937D4), and no alias of it or of the tail's words appears elsewhere except the constructor-table word 0x7F0EB484 | V code (stores, references); V lab (TPC_OFF's hook clears the word); I that a pulled cable sends command 2 or 6 |
| The writer | QT_FILE's writer 0x7E6D70A0, with bytes 0x7E6D70C2-0x7E6D7104 (segment 1) rewritten in place | While `writes_off` is not 0 and the session word is 1, `writes_off` goes up by 1 and the write of d2 bytes is treated as done without calling fileif_fwrite; otherwise, the stock call runs. A short write posts RECMOVIE_ERROR 0x04070028 with code 0xFF02 as in stock firmware. The two debug prints in that error path are omitted to make room; they print to the serial console only (0x7E6D13BD and 0x7E6D144F, called with a format string), and nothing reads what they print. The stock `clr d0; ret` at 0x7E6D7105 stays in place because the File Open Error path (0x7E6D70C0) jumps to it | V bytes; V lab |

The patch lives in segment 1 because that is where the writer resides, and under the load-order rule a hook in segment 1 may only jump to code in the kernel or segment 1. This rewrite introduces no new jumps: it reads the switch in overlay B as data, which happens only while a movie records—long after overlay B is loaded—and never on the update path, where no movie records. Because segment 1 has no free room for a separate routine (0x7E69ECA8-0x7E69ED8B and the tail at 0x7E880F5C now hold code and texts of the base build), removing the writer's own error prints provides the needed space. The only other site, the muxer's sink in segment 3, writes asynchronously and would also have to fake the packet return (option 6).

The second writer, MOV_FILE at 0x7E6F274C, is left unchanged: it serves AVCHD, which the E-PM2 cannot record, and the usb-tools-2 camera run wrote nothing with only QT_FILE patched (V camera).

## Checks (all exit status 0)

| Check | Result |
|---|---|
| `epm2mod build make usb-tools-3` and `--disable-ibis` | Free-space check, boot-test, and update-path-test pass |
| `emulator/hookcheck.py data/builds/usb-tools-3.json` | 0 transfers from early-loaded to late-loaded code beyond those in the pinned build |
| `scripts/writeslab.mjs` ([results/writeslab-3.txt](results/writeslab-3.txt)) | 19 checks: the word reads 0 after a start in which it was set before the overlay copy; live sets and clears the switch, refusals leave it; the writer calls fileif_fwrite unless the switch and the session are both on, and then counts the skip; a short write posts the error event; CloseSession and TPC_OFF clear the switch |
| `GATHER=1 scripts/toolslab.mjs` ([results/toolslab-3.txt](results/toolslab-3.txt)) | peek, live, and gather respond the same as on usb-tools-2 |

Because the lab cannot record (ENCODER-NO-CARD.md section 5), normal movie writing is verified by calling the writer with the switch off rather than by recording a movie. The camera test plan checks both behaviors on the camera.
