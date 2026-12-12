# New photos in the PTP object list during a session (2026-12-12)

Labels: **V** read from the v1.6 bytes (`build/map/linear.txt`, `calls.tsv`) or a named camera run, **I** inferred,
**U** unknown. Nothing here has been run in the lab or on a camera. No files other than this note were changed.

## Question

In USB MTP mode, a photo taken during our session is written to the card, but it does not appear in GetObjectHandles
until the cable is unplugged and reconnected ([camera log 2026-12-12](../../docs/camera-log/2026-12-12-usb-tools-5.md),
D1). Where is this list built, does the firmware ever add to it or send ObjectAdded, and what is the smallest change
that can do both while our session stays live?

## Answer so far

- The list is a database of 48-byte nodes built by **OpenSession** in a single scan of the card. It is not built when
  USB connects or on the first GetObjectHandles call. GetObjectHandles reads this database fresh on every call (V code).
- No code adds a node when the camera takes a photo, and no code sends ObjectAdded (0x4002), even though GetDeviceInfo
  lists it as supported in every mode (V code, V bytes). The only event the firmware ever sends is 0x4009
  RequestObjectTransfer, used for PictBridge and X3C (V code).
- The database already has the building blocks needed to add entries: a free-slot finder, a node insertion routine, and
  an event sender all exist and work in every connection type (V code). The smallest change is a new vendor operation
  that scans the newest folder for names not yet in the database, inserts them, and sends ObjectAdded for each. It
  registers in overlay B's op list and keeps its code in segment 2 (candidate 1).
- One option requires no firmware change at all: calling CloseSession followed by OpenSession rebuilds the entire list
  (V code). Its impact on our live session is unknown (candidate 0).

## 1. Where the list is built

| Point | Finding | Label |
|---|---|---|
| Who builds it | OpenSession 0x7F09368A (registered by all four builders, MTP included; feature map 08 section 1.2) calls the locked wrapper 0x7F08FA0B, which calls the open routine 0x7F08FE2E. That routine populates a database descriptor and scans the card via 0x7F08FFCB → 0x7F08FFF2 | V code |
| When | Only during OpenSession, and again after FormatStore (0x7F0940EC → 0x7F08FBC0 → 0x7F090B96 formats the card, resets the descriptor, and runs the same scan 0x7F08FFCB). OpenSession fails with 0x201E while the session word 0xA06E034C is 1, so rebuilding requires CloseSession first | V code |
| Who empties it | CloseSession 0x7F0937BE → 0x7F08FA37 → 0x7F090139 zeroes both descriptors (calling 0x7F09153E for each) | V code |
| Fits the camera run | A new USB connection issues a new OpenSession, so the rebuilt list includes the new photo | V camera (the list after replug); I (the link) |
| Descriptors | Two 48 B descriptors at 0xA06DFD98: +0 u16 mode (0 plain, 1 PictBridge, 2 X3C, chosen by OpenSession from 0x7F089318), +4 storage id, +8 u16 in use, +10 u16 status, +20 capacity, +24 count, +28 node pool, +32 first handle, +36 last handle, and +40 the scan filter 0x7F08A7E3 | V code (offsets); I (names) |
| Node pool | OpenSession passes 0xBDDD6000 and 0xEA660 B: 20,002 slots of 48 B each. Capacity is the slot count minus 12, giving 19,990 objects | V code; I (the arithmetic of 0x7F08FE8C-0x7F08FEEB) |
| Node | +0 handle, +4 parent handle, +8 next sibling, +12 first child, +16 first cluster, +20 size (corrected by the lab, see the usb-tools-6 table), +24 8.3 name (11 B), +36 and +40 two time values, +44 flags. The low 16 bits of flags hold the PTP format code (0x3001 for a folder, otherwise 0x7F095CED applied to the extension), bit 16 marks a folder, and bit 17 marks read-only. The slot after the last node holds 0xDEADDEAD (corrected 2026-12-12, see the usb-tools-6 table) | V code (the scan's per-entry routine 0x7F090E7B); I (field names) |
| Scan order | 0x7F08FFF2 lists a folder using the stock folder lister 0x7F0958AB and the per-entry routine 0x7F090E7B, which appends each entry as a node, then recurses into each subfolder in turn. The filter 0x7F08A7E3 decides by name and depth which entries are included (DCIM, based on its strings) | V code; I (what the filter admits) |
| Handles | The scan assigns the entry in slot n the handle (first handle − 1 + n). The first handle is 1 above the last handle of any already-open database, so it starts at 1 in a fresh session. Handles are therefore sequential in scan order | V code |
| Storage table | GetObjectHandles 0x7F093B30 walks a second table at 0x602C1B18 (2 entries of 12 B, in-use flag at +8), then calls the count routine 0x7F08FA4B and the list routine 0x7F08FA6B. Both acquire the database lock 0x7F091736 and release it with 0x7F0917C5 (strings `TPCdisdp`, `TPCenadp`) | V code; I (the lock disables task dispatch) |

## 2. Adds and events after the build

| Point | Finding | Label |
|---|---|---|
| Insert | 0x7F09165C (a0 = descriptor, d0 = handle, a1 = 48-byte node) copies the node into its slot, increments the count by 1, and links it under its parent. 0x7F0914D5 (a0 = descriptor) returns the handle of the first free slot, or 0 if the database is full | V code |
| Who inserts after the build | Only the PictBridge and X3C script file routines (0x7F08FC7C, 0x7F08FD55, 0x7F0909EF, 0x7F090A5F) and close_object 0x7F0907F9. close_object inserts a file sent by the host via SendObject, then reads its size, cluster, and times from the card (0x7F095819). Nothing in the still-capture pipeline calls any of these | V code (`calls.tsv` callers) |
| Remove | DeleteObject → 0x7F09033C → 0x7F091295 → 0x7F0915DF clears the node and decrements the count by 1. This leaves a hole, so the scan's append logic (slot = count) would overwrite a live node | V code; I (the overwrite) |
| Event sender | 0x7F08ECAF (d0 = code, d1, a0, a1 = three parameters) → 0x7F08F272 builds a 24-byte event container (type 4, transaction id 0xFFFFFFFF) and posts it as message 0x08010001 to the queue at 0x7E43ED3C. The PC_EVENT task (0x7F0969C3, 0x7F096A3C) receives that message and forwards it through 0x7F096BA0 | V code |
| Which events are sent | The only callers of 0x7F08ECAF are 0x7F093313 (`tpc_ptp_pict_cb_requestObjectTransfer`), 0x7F096890, and 0x7F0968EB (the DPS and X3C script files). Each sends 0x4009 | V code |
| No ObjectAdded | No other code posts 0x08010001 to 0x7E43ED3C (all other posts to that queue are 0x06010001). The two loads of 0x4002 in overlay B (0x7F08C5F7, 0x7F08CD3F) write the PTP data type AUINT8 in the factory DeviceProp code. No immediate 0x4008 or 0xC1xx is used as an event code | V code |
| Events the camera lists | GetDeviceInfo's event list for MTP (0x7F095165, type 4) is at 0x7F0D614C: 0x4004, 0x4005, 0x4002, 0x4009. Every mode lists the same four | V bytes |
| Interrupt endpoint | The high-speed configuration template includes interrupt endpoint 0x83 (feature map 08 section 1.1). Whether 0x7F096BA0's queue 0x7E43ED3E ultimately writes to it has not been traced | V (template); I (the path) |
| Mark One | Its NOTES.md, README.md, TODO.md, and scripts/ptp.py (fetched 2026-12-12 with `gh api`) make no mention of ObjectAdded or GetObjectHandles | V |

Stock PC mode never anticipated new photos arriving during a session: it rebuilds the database only on OpenSession and
FormatStore, and it sends no event when an object is added (V code). Being able to take a photo while connected over
MTP is our own modification (status 50 → `startCameraControl`, [MTP-FIRMWARE.md](MTP-FIRMWARE.md)).

## 3 and 4. Candidate changes, ranked by recoverability

Overlay B (0x7F080000-0x7F0EB800) holds the database and the op lists. It is copied on every normal boot after
segments 2 and 3 (22.8 ms in the lab) and never on the update path ([NOTES.md](NOTES.md) section 2, V lab). As with
segments 2 and 3, a mistake there can be recovered with a card update. Overlay B's tail has only 24 B free because
usb-tools-5 uses 852 of 876 B (`data/specs/usb-tools-5.json`, V). New code must therefore go into segment 2's free
regions ([load-order.md](../../docs/dev/load-order.md) section 3: 976 B in the `sdk` name list), which overlay B code
can safely call since both are late-loaded (V rule).

| Rank | Candidate | Where | What it does and calls | Risk | Label |
|---|---|---|---|---|---|
| 0 | Host only: CloseSession, then OpenSession, then GetObjectHandles | none (no flash) | Triggers the stock rebuild. Handles remain unchanged only if no folder is added and no entry is deleted, because the scan assigns handles in scan order | Our CloseSession hook clears `live_on` and `writes_off`, so live must be re-enabled. Whether that resends status 50 to a camera already shooting is U. OpenSession also remounts the card (0x7F0960FE `tpc_ptp_utl_dcf_mount`) and calls 0x7E680765, whose effect during shooting is U. Whether the macOS helper can send CloseSession through ImageCaptureCore is U. Scan time on a full card is U | V code; U (effects) |
| 1 | New vendor operation `objsync` (for example 0x9489), registered by REG_A and REG_B like 0x9484-0x9488 | op list registration: overlay B (existing REG hooks); handler: segment 2 | While holding lock 0x7F091736, scans the DCIM folder and then its last subfolder using 0x7F0958AB with a custom per-entry routine. That routine skips names already among the parent's children and skips files still being written (size U). For each new entry, it obtains a handle from 0x7F0914D5, fills the node just as 0x7F090E7B does (size, cluster, and times from the entry; format from 0x7F095CED), and inserts it with 0x7F09165C. After releasing the lock, it sends ObjectAdded via 0x7F08ECAF(0x4002, handle, 0, 0) for each new handle, and returns the count and first new handle as response parameters | A malformed node could break GetObjectInfo, GetObject for that file, or the list itself. The card is only read. Recoverable by reconnecting (the next OpenSession rebuilds) or via a card update. Runs only when requested by the host. Estimated size is 250-350 B (I). Calling 0x7F0958AB from the USB task outside OpenSession is inferred to be safe because OpenSession calls it from the same task (I) | V (the parts); I (size, safety) |
| 1b | Same routine, also called at the start of GetObjectHandles 0x7F093B30 and GetNumObjects 0x7F093A3B while a session is open | overlay B, two 7-byte hooks; code in segment 2 | Lets a host that polls with stock operations see new files without using our vendor operation | Every list call reads the card's folders, and the cost on a full card is U. A host that does not poll gets no benefit without the event | V (sites); U (cost) |
| 1c | Smaller version of 1: reuse the stock per-entry routine 0x7F090E7B behind a filter that skips names already present | as 1 | Avoids duplicating the node-filling code. Because the stock routine appends at slot count + 1, it is valid only when the database has no holes. A guard checks that the slot after the last node still holds 0xDEADDEAD and refuses otherwise | Its context layout ({parent, descriptor, first, last, flags, depth}, as built on the stack by 0x7F08FFF2) is read from code and not yet tested | V (the append); I (the context) |
| 2 | Automatic trigger: hook `call 0x7EA7887B` at 0x7EA797DE, which runs `RecordController::EvRecRecordMedia` for event 0x3EC4 | segment 2 (5-byte hook, code in segment 2) | After the stock call, if an MTP session is open, runs the candidate 1 routine (or sets a word checked by the next PTP operation). Delivers ObjectAdded to any host (Image Capture, gphoto2) with no host action | Whether this fires during PC shooting (request 28), and whether both JPEG and ORF are closed by then, is U. Which task runs it, and whether the database lock and folder lister are safe from that task, is U. A bug here breaks shooting until a card update | V (the call and the event number); U (the rest) |
| 3 | Automatic trigger at the end of `REC MEDIA close` 0x7E7144CF (REC_FILE task 0x7E712270, one call per closed file) | segment 1 | Exact timing: runs once per JPEG and once per ORF, right after the file closes (0x7E5ADE0E, 0x7E5BB51A) | Segment 1 is in RAM on the update path. Jumping from it into segment 2 or overlay B requires proof that the path only runs after Usr1, and segment 1 has only 366 B free across three runs. Last resort | V (the function); I (one call per file) |

Recommended order: run candidate 0 and the read-only probe below first, then build candidate 1. Candidate 1 is the
single change that fully serves our own tool (`camtether.py` already waits for ObjectAdded or a new handle). Candidate
2 can then add automatic events for other programs once candidate 1 works.

## 5. What the lab can show, and what only the camera can

The lab has no USB connection, so TPC_ON never runs (NOTES.md section 9, V lab). Instead, the lab scripts call handlers
directly with the send routine 0x7F08EAF5 stubbed out (`writeslab.mjs`, `toolslab.mjs`, V).

| Candidate | The lab can show | Only the camera can show |
|---|---|---|
| 0 | Call OpenSession 0x7F09368A, then inspect descriptor 0xA06DFD98 and node pool 0xBDDD6000. Write a file to the lab card (as the Debug Log flush does), call CloseSession and OpenSession, and compare the handles returned by GetObjectHandles (with send hooked to capture the array). U: whether DCF mount 0x7F0960FE completes in the lab | How CloseSession and OpenSession affect PC shooting and `live`, and whether the macOS helper can send them |
| 1, 1b, 1c | Use the same setup, then call the new handler. Read back the count (+24) and the new nodes, and verify GetObjectInfo 0x7F093CE8 on a new handle. Capture the event post by hooking 0x7F08F272 or 0x7E50689F: {24, 4, 0x4002, 0xFFFFFFFF, handle}. Test the hole guard after DeleteObject 0x7F0940BA. Run hookcheck, boot-test, and update-path-test | Whether the event reaches the host on endpoint 0x83, and how Image Capture and the helper handle it. Scan time on a full card, whether it drops live frames, and behavior when a photo's ORF is still being written |
| 2 | Call the hook routine directly. Because the lab cannot take a photo (artbkt-capture-names NOTES.md, V lab), event 0x3EC4 does not fire on its own | Whether 0x7EA7887B runs once per photo during PC shooting and after both files are closed |
| 3 | As 2 | As 2, plus the update path on the camera |

## Next probe

Verify the camera side of finding 2 without flashing new firmware. On usb-tools-5 over MTP, during a `camera live`
session:

1. Use peek to read the database count and the first handle: 0xA06DFD98 + 24 and + 32, 4 B each (both addresses fall
   within peek's 0x80000000-0xBFFFFFFF range).
2. Take one photo (D2 of `stage1check.py`), then read the count again.
3. Read the last node (48 B at 0xBDDD6000 + 48 × count) along with the 4 B immediately after it (0xDEADDEAD expected).

Expected result: the count remains unchanged after the photo, and the node layout matches section 1. If the count
changes, the camera is already adding the photo and the gap is on the host side. Next, run candidate 0's setup in the
lab to check the rebuild and node layout before building anything.

## usb-tools-6 (2026-12-12)

The build adds objsync (0x9489) and live 3. Nothing here has run on a camera. The table corrects sections 1 to 3
where the lab and the code read here differ.

| Point | Finding | Label |
|---|---|---|
| Files at OpenSession | The stock scan lists the files of DCIM's folders when OpenSession runs (the recursion 0x7F08FFF2 goes to depth 3). GetObjectHandles lists nothing more (lab: GetObjectHandles after OpenSession left the count as it was) | V code; V lab |
| The lab's folder lister | It returned no entries on some calls, OpenSession's too ([results/objlab.txt](results/objlab.txt)). The camera listed the files at each connection (camera run, 2026-12-12) | V lab; I (lab only) |
| Node fields and the end marker | +16 is the first cluster, +20 the size, +44 bit 16 a folder. The slot after the last node holds 0xDEADDEAD (not 0xDEADBEEF), which the stock insert 0x7F09165C tests | V lab; V code |
| DeleteObject | Clears its node's slot and keeps every other handle where it was | V lab |
| The insert | 0x7F09165C (a0 descriptor, d0 handle, a1 node; `call ...,[d2,d3,a2,a3],28`) copies the node into the slot of its handle when that slot holds the end marker or is cleared, adds 1 to the count, links it under the parent its +4 names, and writes the end marker after it; it answers 1, or 0 when the list is full or the slot is in use | V code; V lab |
| The lock 0x7F091736 | Each stock list routine (open, close, count, list, insert) takes and gives back the lock itself, and OpenSession and CloseSession call them with no lock of their own. The lock's strings are `TPCdisdp` and `TPCenadp` (task dispatch off and on), so holding it across the scan, which waits for the file task, would stop the scan. Every caller of the list routines is a PTP operation of the USB task (`calls.tsv`), so none runs during objsync | V code; I (dispatch) |
| What objsync does | Scans into the pool's upper half and keeps the list of before in the lower half; puts the descriptor of before back; looks up each scanned object in the whole list of before by first cluster and 11-byte name (not size); gives a matched node the card's size; adds each other object with the stock insert at the end slot and sends ObjectAdded for it. Files of size 0 or cluster 0 wait. It refuses while a movie writes to the card (MOV_TASK state 5 to 10 with writes_off 0), at its start and again after the scan, before any insert | V lab |
| A file that grows | Matched by cluster and name, so it keeps its handle; the list takes its new size at the next objsync (lab: a size of 10 put back to 13,632,500 with no second entry). A file whose directory entry has no size or cluster yet waits | V lab; I (when the camera writes a photo's size) |
| A new object before an old one | Card order [A removed, B new, C]: B gets a new handle and C keeps its | V lab |
| The insert bound | An insert that would put the end marker at or past the scan's half stops objsync with 0x2002 | V code (not reached in the lab) |
| The strings under objsync | objsync and its registration replace `sdk` name strings at 0x7EBF2280-0x7EBF2511 (M68 ctrlMovieEffect among them); `sdk api M67`, `M68`, `M69` and `sdk` answer the same on usb-tools-5 and usb-tools-6 ([results/sdklab.txt](results/sdklab.txt)); `tools/freespace.py area` rates the list USABLE-CODE (no reader, pointer or operand). copy12 is in segment 2's 0xFF tail at 0x7ECB0FED | V lab; V tool |
| Handles | None shifts and none is used again: after DeleteObject of handle 3 and handle 5 taken out of the list, the file came back as handle 6 | V lab |
| Limits | 0x2002 when the end marker is not within 9,000 slots or the scan fills its 10,000 slots | V lab (the marker case) |
| The open's arguments | objsync's call of 0x7F08FA0B has OpenSession's d0, d1, a0, a1 and stack words (lab trace of both callers), except the pool (the upper half) and its size | V lab |
| live 3 | Opens our session only: live_on 1, the factory responder told of an OpenSession, no PC link callback, writes_off as it was | V lab (`objlab.mjs`, `writeslab.mjs` with OPEN=1) |
| The tether watcher | Sends objsync when the card's free space changed, and again at the next poll after 0x2019 | V unit tests |
| On the camera | Whether the scan's time during a stream causes frame drops, whether ImageCaptureCore passes ObjectAdded to the helper, and whether a photo's files are complete when objsync runs | U |
