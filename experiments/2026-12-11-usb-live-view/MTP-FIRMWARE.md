# The shell and live view over USB mode MTP: usb-tools-4 (2026-12-12)

The camera run of 2026-12-12 over MTP (no root, ImageCaptureCore) showed peek and live answer, but the shell
(0x902B, 0x902A) got an empty response, and live view did not start: the GUI state stayed 0x6005. usb-tools-4 is
usb-tools-3 plus two changes, both active only while our session holds live view. Nothing here has run on a camera.
Labels: **V** firmware bytes or a named lab run, **I** inferred, **U** unknown.

| Change | Where | What | Label |
|---|---|---|---|
| The word `live_on` | overlay B tail, 0x7F0EB7F4 (uncached 0xBF0EB7F4) | live sets it to 1 when it answers 0x2001; CloseSession, TPC_OFF and a new op list set it to 0; power-off too (overlay B is copied at every start) | V lab |
| The ADJ gate | 0x7F08CDAF (overlay B): `call 0x7F089321,[],4` becomes `jmp adjgate` | The gate 0x7F08CDAC hands a 0x9xxx operation that no responder registered to the factory responder 0x7F08D080 only when 0x7F089321 answers 2 (the Storage wrapper's queue). `adjgate` answers 2 for 0x902B and 0x902A while `live_on` is 1; for every other operation (MTP's own 0x98xx included), and while `live_on` is 0, it makes the stock call and jumps back to 0x7F08CDB4. The 7 other callers of 0x7F089321 (0x7F08CE8A and the handlers at 0x7F0940EC-0x7F094512) are not changed | V code; V lab (the gate with the queue test stood in for) |
| State 0x6005's events | segment 3, the PC sub-app's table 0x7EEDAD70: the entry of 0x6005 at 0x7EEDADAC, its list word 0x7EEDA7C0 → 0x7EEDA740 and count 3 → 8 | 0x6005 (MTP connected) takes the list of 0x6004 (Storage connected): its own 3 events with the same handlers, and the link callback's status-50 events 0x0300004E-52 (handlers 0x7ECE10CB and startCameraControl 0x7ECE1139). Mark One gave the E-M5's MTP state the Storage state's list in the same way | V bytes; V lab (the table) |

## What could go wrong

- **Start-up:** none of the changed code runs at start. The gate runs only for a PTP vendor operation; the state
  table is read only by the PC sub-app after a USB connection; `live_on` is data. boot-test and update-path-test
  pass on both variants (V lab).
- **A normal MTP connection** (Image Capture, Photos): the gate changes only while `live_on` is 1, which only our live
  operation sets. Image Capture and Photos send standard operations (0x1001-0x101C, 0x98xx); the gate changes the path
  of 0x902B and 0x902A only, so MTP's own operations keep their stock path even during our session (V lab: 0x9805
  and 0x9999 are not passed). The state list change adds events that only status 50 produces, and stock
  firmware never sends status 50 (PLAN.md section 2b, V code); the 3 stock events keep their handlers. **I**: that
  no other code posts 0x0300004E-52; the camera test checks an Image Capture import with no session of ours.
- **A normal Storage connection:** the gate answers as stock when `live_on` is 0, and for the wrapper's queue the
  stock answer is 2 anyway (V lab: entered in both live_on states).
- **Our session over MTP:** the factory responder's replies go out through the PTP send routines (0x7F08EAF5 and
  the receive pair); whether they work for the MTP class's queue as they do for the wrapper's is **U**: the camera
  test shows it. If they do not, the shell line gets no answer (as now), and the camera keeps running.
- **startCameraControl over MTP** (request 28, shooting) with the computer holding an MTP session: **U**, the
  camera test shows it. A freeze here would be recovered by a battery pull.
- **A session that ends without CloseSession or TPC_OFF:** `live_on` stays 1 until the next connection or power-off;
  then a vendor operation from an MTP computer reaches the factory responder. Stock firmware treats such operations
  from Storage the same way, and Image Capture sends none (I).

## Checks (all exit status 0)

| Check | Result |
|---|---|
| `epm2mod build make usb-tools-4` and `--disable-ibis`; `build check` both | free-space check, boot-test, update-path-test pass |
| `emulator/hookcheck.py data/builds/usb-tools-4.json` | 0 new early-to-late transfers |
| `MTP=1 scripts/writeslab.mjs` ([results/writeslab-4.txt](results/writeslab-4.txt)) | the usb-tools-3 checks, and: live sets `live_on`, refusals leave it, the op list build, CloseSession and TPC_OFF clear it; the gate passes an MTP-queue operation to the factory responder only with `live_on` 1, and a wrapper-queue operation always; state 0x6005's list is 0x6004's 8 entries |
| `GATHER=1 scripts/toolslab.mjs` ([results/toolslab-4.txt](results/toolslab-4.txt)) | peek, live and gather as on usb-tools-3 |
