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

## usb-tools-4 on the camera, and usb-tools-5 (2026-12-12, later)

usb-tools-4 was flashed. Over MTP, peek showed its gate jump at 0x7F08CDAF and the 0x6005 entry. `stage1check.py mtp`
stopped at the first shell line: `0x902B/15 'pwr level': response 0x2003` (Session Not Open). In the next client,
`live_on` and `writes_off` still read 1.

| Finding | Evidence | Label |
|---|---|---|
| The factory responder keeps its own session. The dispatcher's step after each operation, 0x7F08CE8A, tells it of an operation on its watch list through 0x7F08D214, only for operations from the Storage wrapper's queue (the same test 0x7F089321). The watch list 0x7F0D4DBA holds two operations: 0x1002 OpenSession and 0x1003 CloseSession | code; the list's bytes | V |
| So over MTP the responder never heard of a session and answered 0x2003 | the camera's answer | V camera; I the link |
| ImageCaptureCore keeps the camera's PTP session open after the agent's client leaves: CloseSession does not come, so it did not clear the words | `live_on` and `writes_off` 1 in the next client | V camera; I the cause |

usb-tools-5 (usb-tools-4 is the camera record and stays as it is):

- live, when it sets `live_on`, tells the factory responder of an OpenSession (session 1) with the message
  0x7F08CE8A builds ({u16 op, u16 parameter count, u32 parameters}) through 0x7F08D214 (`adjnote`).
- live with parameter 0x200 ends our session: it tells the responder of a CloseSession when `live_on` was 1, and
  clears `live_on` and `writes_off` (`liveend`). The CLI sends it when it closes the link. CloseSession does the same.
- The tail's code starts at 0x7F0EB488 (all of it one block; the free-space check takes code in the on-demand overlay
  only as one block that the overlay enters).

What could go wrong, beyond the list above: 0x7F08D214 posts to the responder's task and waits (0x7E50689F), from
the USB task, as the stock step does; if the responder does not take the message the USB task waits (U). A session
that ends without live 0x200 (the command killed) leaves the responder's session open until the next connection or
power-off; then the next live does not tell it again (`live_on` is still 1), which is what it needs.
