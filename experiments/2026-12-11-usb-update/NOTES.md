# Firmware update over USB: the E-PM2 compared with mark-one (2026-12-11)

Question: can a computer install our firmware on the E-PM2 over the USB cable, as
[superhighfives/mark-one](https://github.com/superhighfives/mark-one) does on the E-M5 Mark I (firmware 2.3,
same TruePic VI generation)? Also: reading memory over USB without card files, and doing it without `sudo` on macOS.
Research only: no camera, no flash, no update op sent.

Labels: **V** verified (firmware bytes read here, or a lab run named here), **I** inferred, **U** unknown.
Addresses are runtime addresses of v1.6. Code was read with `tools/disasm.py`.

Sources: mark-one `NOTES.md` ("USB path", "Shooting with USB connected", "Installing firmware over USB",
"Patch: usb-tools", "Restarting after a USB install"), read 2026-12-11; our
`../2026-11-08-feature-map/sections/08-connectivity-libs-blocks.md` §1.2–1.4, `02-lens-power-firmup-take.md` §1.3–1.6,
`10f-debug-service.md` §1.4; `../2026-12-07-sdk-api/NOTES.md` §4, 7, 11, 20; `cli/src/epm2mod/camshell.py`.

## 1. The ops are there, in Storage mode (V code, U camera)

The PTP op tables are built per connection type by `TPC_ON` 0x7F089339 (08 §1.2, V). USB mode Storage is
connection type 0 (`api_comm_Start_Communication_Storage` 0x7E6763A2, V), and type 0 uses builder A 0x7F089754:
standard PTP plus the firmware-update block. MTP (type 4, builder B 0x7F08993C) has none of them (V).

| Op | Name (from `[TPCFirmup]` strings) | Phase | Handler | What it does (read here) |
|---|---|---|---|---|
| 0x911C | GetFirmwareUpdateMode | none | 0x7F09205A | Writes response 0x2001, one parameter = 1. Nothing else (V) |
| 0x9120 | GetVersions | camera → host | 0x7F09210B | Builds version strings (section 2). Reads only (V code, V lab) |
| 0x9124 | GetLanguageCode | camera → host | 0x7F092180 | Asks the TPC_LANG queue (0x7E43EE0E) for the language list (I) |
| 0x9122 | update state | none | 0x7F09207E | Reads 0xA06E0300 (0/1/2 → 2/3/4). **In state 2 or 3 it posts app event 0x06000001** (0x7E880EFF): not a pure read (V) |
| 0x9125 | SendFirmDataInfo | host → camera | 0x7F0924FB | Checks param 1 and data word 0 = 0x80000001, type word = 0xB001, 0xB011 or 0xB021, size 1–0x1CA60E00; stores size, sets the buffer to 0xA08F3200; answers 0x80000001, 0, −7. Else 0x2008, 0x200B or 0x2002 (V) |
| 0x9119 | SendObjectSplit | host → camera | 0x7F092274 | Copies a chunk into the buffer; refuses one past the declared size (0x201D); marks the file complete when the count reaches it (V) |
| 0x9121 | FirmwareCheck | none | 0x7F092322 | Posts type 3 (FIRMUP_CHECK: descramble and checksum, no write) to FIRMUP_SRV (V, 08 §1.4) |
| 0x9123, 0x9117 | UpdateInitiate | none | 0x7F092453 | Sets setting 40977 = 1, posts type 4 (FIRMUP_USBUP, write) with flag 1 (V, 02 §1.6) |

The handlers have the same shape and answers as mark-one's recording of OM Workspace (0x911C answers 1;
0x9125's 0x80000001/0xB001 words and its 0x80000001, 0, 0xFFFFFFF9 answer). So the E-M5's sequence applies
unchanged (I, strong).

Our tool already reaches this dispatcher: `epm2mod camera` sends PTP inside the Olympus SCSI wrapper (CDBs
0xC0–0xC4) on the Storage product id 0x012E, camera-tested 2026-12-07 (sdk-api §7, V camera). The dispatcher
0x7F08ECFD runs a registered op directly and sends only *unregistered* 0x9xxx ops to ADJ (08 §1.2, V), so the
firmware-update ops go to the TPC handlers above, not through ADJ. That the camera answers them over the wrapper
is **U** (probe 1).

## 2. The version string, and the version check

**GetVersions (V lab).** `scripts/getversions.mjs` boots stock v1.6 in the boot lab and calls the handler with the
USB send stood in for. It answers 0x2001 and one string (`results/getversions-lab.txt`):

    OLYE101000000000-00001600-00000001

The builder 0x7F0925F7 (V code) puts together: `OLY` (0x7F0D5DBB) + `E` (0x7F0D5DC4) + the hex digits of the
constant 0x1010 + `0000` + the u16 at offset 18 of the section header at 0x7E421000 (via the parser 0x7E506C33;
`extension`, 0 in the stock file) + `-` + the hex digits of the **immediate in `mov 0x1600,d2` at 0x7F0926F8**
(bytes `2E 00 16`) + `-` + setting 253 as text. The other three builders (lens and so on) gave nothing in the lab.
This is the same layout as mark-one's `OLYE0970000000000-00002300-…`, and 0x7F0926F9 is the E-PM2 place of
mark-one's `mov 0x2300,d2` trick. Setting 253 on a camera is **U** (the lab's is 1).

No build spec touches 0x7F080000–0x7F0DFFFF (grep of `data/specs/`, V), so our builds report 1.6 like stock (I).

**The camera has no version check (V code).** FIRMUP_SRV's package worker 0x7E543DDE reads header bytes 1, 2–3, 8,
12, 20, 22 and the maker byte, never the version bytes 16/17 (02 §1.4). The TPC handlers above compare no version
either. Mark-one's "same version or newer" check is OM Workspace's side: it offers an update only when Olympus's
server has a newer version than GetVersions reports. A host tool of our own skips that, so the version trick is
not needed (I).

**What the camera checks in the file:**

| Check | Where | Our builds |
|---|---|---|
| 0x9125: magic word, type word, size ≤ 0x1CA60E00 | 0x7F0924FB (V) | Host-chosen words; size far below the limit (V) |
| 0x9119: chunks within the declared size | 0x7F092274 (V) | Host side |
| Sections: maker `O`, kind, id 0x1010, header copy in the trailer, word sum 0, descramble | worker 0x7E543DDE, mode 2 (check) then mode 1 (write) (V, 02 §1.4–1.5) | The card update runs the same worker in mode 0 and accepts our builds (V camera, every pinned build); mode 2 is the same checks without the write (V code) |

So our builds pass the camera's checks over USB (I, strong). Which of the three type words is the E-PM2's own is
**U**; 0xB001 is what OM Workspace sent the E-M5. The USB write is mode 1 "write only, no descramble", which relies
on the check having descrambled the shared buffer in place (02 §1.6, I).

**After the install (V code, mark-one V camera on E-M5).** Flag 1 sends FIRMUP_SRV to the result screen
(0x7E8808C0(4,2)), which does not return: the camera shows OK and waits for the power switch. Mark-one made it
restart by arming the watchdog; for us a power cycle by hand is enough for a first test.

## 3. The emulator

What runs now (V lab): the boot lab maps overlay B (the PTP/ADJ/USB code) and a handler can be called from the
S_SHELL task with stand-ins for the USB data helpers (0x7F08EAA5 buffer, 0x7F08EAF5 send), as
`../2026-12-07-sdk-api/scripts/adjrun.mjs` does for ADJ and `scripts/getversions.mjs` does here. The card update
path (`emulator/update-path-test`) runs FIRMUP_SRV's worker on our builds up to the body-controller step.

Missing for an emulated USB update:

1. **No USB device**: no controller model, no SCSI wrapper, no PTPCOM task fed by the host, no `TPC_ON`. Ops can
   only be called as functions (above).
2. **The data phase in**: 0x9119 and 0x9125 receive through 0x7F08EBB8/0x7F08EC2E; stand-ins that copy a host
   buffer are needed (the same kind as the send stand-in, small).
3. **The write**: the worker's write order starts with the stabilizer (BURE) over serial, which the lab cannot do
   (update-path-test stops there). Whether the lab models flash writes after it is **U**.

A lab test of "our file passes the USB check" needs only 2: call 0x9125, 0x9119 × n and 0x9121 with stand-ins,
then call 0x9122 until it reports state 2 (ready). That is test 3 below.

## 4. Memory reads over USB, and macOS without root

**Memory reads without card files.** No stock route is known.

- U_SHELL has no command that prints RAM as hex (I: `data/cam/family.tsv`). `shell` enters a memory monitor
  whose prompt never came back in the lab (V lab); `flash dump` reads flash (I help text).
- The only RAM read so far is `file memdump` then `file rawread`, which writes a card file (V camera, sdk-api §11).
- ADJ ops other than 0x902A/0x902B were not read (sdk-api §4); 0x902B sub-op 14 is flash access (I).

Two mod routes, smallest first:

| Route | Size | Speed | Notes |
|---|---|---|---|
| A shell command `peek ADR LEN` in a taken U_SHELL handler, printing hex to the console | ~100 B in segment 2 or 3 | ~5 KB per round trip (the 16 KB capture holds hex) | Uses the camera-tested `epm2mod camera` path unchanged; segment 2/3 code (ranked first by recoverability) |
| A PTP op `peek` registered in builder A (and B for MTP), sending RAM in place with 0x7F08EAF5, as mark-one's 0x9484 | ~150 B plus a hook in overlay B | tens of MB/s on the E-M5 (mark-one: 36.5 MB/s) | Overlay B is loaded on USB connect: whether our hook tooling covers overlay addresses is **U** |

**macOS without `sudo`.** Today `epm2mod camera` detaches macOS's mass-storage driver, which needs root (V camera,
sdk-api §7, §20). Mark-one avoids root with MTP mode: macOS's ImageCaptureCore owns a PTP-class device and lets an
app send any op with `ICCameraDevice.requestSendPTPCommand` (V camera on the E-M5, per mark-one).

On the E-PM2 stock firmware, MTP mode reaches neither route: builder B has no firmware-update ops (V), and ADJ
answers only when the PTPCOM mode is 2, which type 4 sets to 1 (10f §1.4, V code). Storage mode is mass storage,
so ImageCaptureCore sees a disk and not a camera (I). So working without root needs a mod. The mod registers the
firmware-update block and a peek op in builder B, as mark-one does in its MTP setup. Two points are **U**: does
macOS present the E-PM2 in MTP mode as an `ICCameraDevice`, and does ImageCaptureCore pass vendor ops to it.

## 5. Next probes, smallest first

1. **Do the firmware-update ops answer in Storage mode?** (U → camera, read-only.) Camera in USB mode Storage, card
   disk ejected, then `scripts/fwprobe.py` (its docstring has the commands for Linux and macOS). It sends only
   OpenSession, 0x911C, 0x9120, CloseSession. Expected: `0x911C -> 0x2001 params [1]` and
   `0x9120 -> 0x2001 ['OLYE101000000000-00001600-…']`. A 0x2005 (not supported) means Storage does not get builder A
   on this body. The string's last part is setting 253 on a real camera.
2. **Does macOS see the E-PM2 in MTP mode as a camera?** (U, no command sent.) Set the camera's USB mode to MTP
   and open Image Capture on the Mac. If the camera is listed as a device (not a disk), ImageCaptureCore owns it.
   Then a mod-registered op can be sent without root.
3. **Does our build pass the USB check?** (I → V lab, no camera.) Add stand-ins for the receive helpers
   0x7F08EBB8/0x7F08EC2E to `scripts/getversions.mjs`. Then call these handlers on a pinned build, with stock first
   as the reference:
   - 0x9125 with 0x80000001, 0xB001 and the size
   - 0x9119 for each chunk
   - 0x9121, then 0x9122 until it reports state 2
4. **Which type word is the E-PM2's?** (U.) Read where 0xA06E02DC (the stored type word) is used after 0x9125.
   Static, no camera.

Never sent by these probes: 0x9119, 0x9121, 0x9122, 0x9123, 0x9125, 0x9117. A camera test of a real USB install
is a separate step after 1 and 3 pass.

## Files

- `scripts/getversions.mjs`: calls GetVersions in the boot lab. Run `emulator/emu-run stock
  $PWD/experiments/2026-12-11-usb-update/scripts/getversions.mjs` from the repository root.
- `scripts/fwprobe.py`: the read-only camera probe (section 5, probe 1). Not run on a camera.
- `results/getversions-lab.txt`: the lab output of 2026-12-11.
