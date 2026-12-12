# USB live view: viewing the camera's live view on a computer over the USB cable (plan, 2026-12-11)

Goal (owner): display the E-PM2's live view on a computer over the USB cable—either as a webcam in any app or in a
viewer window—with no card in the loop. Give credit where due for any code or ideas taken from other projects.

Plan only: no build has been made, nothing has been flashed, and no commands have been sent to a camera. Labels: **V**
verified (firmware bytes read here or in a named note, or a named camera or lab run), **I** inferred, **U** unknown.
All addresses are E-PM2 1.6 runtime addresses; code was read with `tools/disasm.py`.

Sources:

- Mark One by Charlie Gleason (superhighfives), https://github.com/superhighfives/mark-one, MIT, read at commit
  `877e926f` (2026-11-23): `README.md`, `NOTES.md` ("USB path", "Shooting with USB connected", "Patch: usb-tools",
  "Live view buffers", "1080p frames while recording a movie", "Mark One (macOS camera)"), `asm/usb.s`,
  `scripts/live.py`, `scripts/ptp.py`, `mac/MarkOne/App/Camera.swift`. E-M5 Mark I, firmware 2.3, TruePic VI.
- Ours: `experiments/2026-12-11-usb-update/NOTES.md` (branch `exp/usb-update`), `experiments/2026-12-08-usb-live/PLAN.md`
  (branch `exp/usb-live-2`), `experiments/2026-12-09-usb-live-4/NOTES.md` (branch `exp/usb-live-4`), the camera logs
  `docs/camera-log/2026-12-08-usb-live-1.md` and `2026-12-09-usb-live-4.md` on those branches,
  `experiments/2026-12-08-screen-grab/NOTES.md`, `experiments/2026-12-08-myset-panel/NOTES.md`, `tools/shot2png.py`,
  `cli/src/epm2mod/camshell.py`, `docs/reference/code-space-map.md`, `experiments/2026-11-08-feature-map/sections/08-connectivity-libs-blocks.md`.

## 1. What the user gets

| Stage | What | Target | Evidence | Label |
|---|---|---|---|---|
| 1 | Live view in a viewer window (browser page at `http://localhost:PORT`), with no overlays | 720 x 480, 3:2, color | The live view image sits in the video page at 0, 0 of a 1024 x 768 page (720 x 480, packed YUYV). Screenshot runs decoded it with a mean difference of 0.4 to 0.8 out of 255 against Olympus's JPEG (myset-panel NOTES, camera run of release14), and the focus-peaking guide image is a live view frame from that page (commit 0e378e30). Menus and icons live on separate planes, so this page holds a clean image | V camera (page, layout); I (that every live view frame lands there) |
| 1 | Frame rate | At least 15 fps; aiming for 25 to 30 fps | One frame is 691,200 B (720 x 480 x 2), or 983,040 B when read with the page's 2,048-byte line width. On the E-M5, Mark One measured 20 MB/s with 64 KB reads and 36.5 MB/s with 1.5 MB reads, streaming a 568 x 480 image from the same kind of page at 27 fps. At 20 to 36 MB/s, our page gives 20 to 37 fps. The host reads 983,040 B a frame (480 full lines in one transfer), so the rate uses that size; a camera-side gather of 691,200 B is the fallback. Our transport (PTP inside SCSI commands 0xC0-0xC4) has not been timed yet | V on the E-M5 (Mark One); U on the E-PM2 (step 2) |
| 1 | Delay | About 100 ms | One frame interval plus one transfer (about 30 to 50 ms) plus decoding; Mark One measured 200 ms for its H.264 path, which buffers more | I |
| 2 | A webcam that any app can pick | The same image and frame rate | Varies by OS (see below) | I |
| 3 | 1080p at 30 fps | 1920 x 1080 | Mark One reads the movie recorder's H.264 ring while the camera records, with card writes disabled. The E-PM2 has the same kind of recorder (feasibility: 1080 at 30 fps) and the same buffer names in its strings (`M_VIDEOBASE`, `M_HDMIVIDEOBASE`, `PspJpeg`, found here at 0x7E80169F, 0x7E8018B7, 0x7EC2DE26), but none of its ring addresses are known | U: a later project |

Per OS (stages 1 and 2):

| OS | Connection | Viewer | Webcam | Label |
|---|---|---|---|---|
| Linux | Storage mode using our transport; the user needs access to the USB device (a one-time udev rule), just as `epm2mod cam` requires today | The browser page | v4l2loopback (run `modprobe` once as root) so the host tool writes YUYV frames to `/dev/videoN`; or OBS | V transport (camera-tested shell over Storage); I webcam |
| macOS | Storage mode requires `sudo` because the tool must detach Apple's mass-storage driver (sdk-api NOTES §7, §20, V camera). Without root, it can use MTP mode and ImageCaptureCore's `requestSendPTPCommand`, as Mark One does. That requires registering our read operation in the MTP table as well (section 2a), and requires macOS to recognize the E-PM2 in MTP mode as a camera | The browser page | OBS Virtual Camera fed by the page (OBS ships its own signed extension, so no signing by us; I). A native webcam requires a Core Media IO camera extension like Mark One's, which requires an Apple developer team that can sign a system extension (Mark One README) | V Storage needs root; U MTP and ImageCaptureCore (step 3) |
| Windows | libusb can reach the camera only when WinUSB is bound to its interface (via Zadig), which removes the card's drive for that camera. MTP vendor operations through Windows Portable Devices need no driver change | The browser page | OBS Virtual Camera; on Windows 11, a Media Foundation virtual camera | I; last |

Route per OS: on Linux and Windows, Storage mode with route L's card gate (section 2b), so the host never mounts the card; on macOS without root, MTP mode, where the camera keeps the card. MTP on Linux (libusb or libgphoto2, no driver to detach) is the same no-gate option once step 3 shows MTP works.

The OBS route provides a webcam on all three operating systems without any code of ours beyond the browser page, so it
comes first. Native per-OS webcam code is stage 2b, after stage 1 works.

## 2. The design, piece by piece

### 2a. A memory-read USB operation

**Recommendation: add a new PTP operation 0x9484 `peek` (address, length), registered in the table builders, with its
handler in segment 2.** Using the same operation number and behavior as Mark One lets its host code and notes apply
directly.

| Point | Finding | Label |
|---|---|---|
| No stock read | U_SHELL has no command that prints RAM; the only RAM read is `file memdump`, which writes to a file on the card (usb-update NOTES §4) | V |
| A shell extension instead? | A `peek` shell command that prints hex returns about 5 KB per round trip inside the 16 KB capture buffer, requiring about 140 round trips per frame—too slow for video | I |
| The dispatcher | 0x7F08ECFD looks up the operation in the registered list first and runs its handler; only unregistered 0x9xxx operations fall through to ADJ (feature map 08 §1.2) | V |
| Registration | Builder A at 0x7F089754 (connection types 0, 5, 6: Storage) and builder B at 0x7F08993C (type 4: MTP) call 0x7F08E975 with d0 = operation, d1 = phase (0 none, 1 camera to host, 2 host to camera), a1 = no-session flag, and a0 = handler via `call 0x7F08E975,[d2,d3,a2,a3],20`. Example: 0x9117 at 0x7F0898D6-0x7F0898E4 runs `mov 0x9117,d0; clr d1; mov 0,a1; mov a2,a0; call` | V (read here) |
| Hook | Change the 4-byte target of one registration call in each builder (in builder A, the 0x9117 call at 0x7F0898E0) to a routine REG that performs the stock call and then registers 0x9484 (plus 0x9485 and 0x9486 in developer builds). The 0x9117 slot is too small to rewrite in place as Mark One did (15 bytes available, 21 needed) | V bytes; I design |
| Handler | Our own `peek`, written for the E-PM2's handler convention (no Mark One code). E-PM2's GetVersions at 0x7F09210B sends with `call 0x7F08EAF5,[d2,d3,a2,a3],24` (a0 = data, d0 = this chunk, d1 = total), frees with 0x7F08EACE, and writes the response code at (a1) and the parameter count at (12,a1); the dispatcher enters a handler with `calls (a2)` at 0x7F08ED72. The RAM test's version is `scripts/ramtools.s` | V code; V lab (NOTES.md §4) |
| Address rule | The E-M5's transfer driver rejects odd addresses and cached ones (bit 30 set), so reads use the uncached mirror (+0x40000000). The E-PM2 has the same driver string `[USB]DATA Cache Address` (0x7F0D723C) and the same alias rule in our load map. `peek` returns 0x201D for such addresses, matching Mark One | V string; I rule (static step 1) |
| Size | `peek` is about 50 B, REG is about 40 B per builder, and `poke` plus `run` add about 100 B | from Mark One's 145 B for all three |
| Where | Segment 2 has 573 B of USABLE-CODE (code-space-map §4), including a single 501 B block in the 0x7EBF1090-0x7EBF3BAD range where code already runs on the camera (log-core). All three handlers and two REG routines need about 230 B. Overlay B, which holds the builders, is copied at every normal start, at 22.8 ms of lab time, after segments 2 (16.8 ms) and 3 (17.8 ms), and never on the update path; the builders run only when a USB connection starts (TPC_ON). So the hook cannot affect start-up or card updates | V lab (NOTES.md §2) |
| Overlay B on a camera | usb-live-1 patched overlay B (the media routine at 0x7F097C87) and ran on the camera | V camera (usb-live-1 log) |
| Developer tools | `poke` (0x9485) and `run` (0x9486) enable RAM-only tests over the cable, as in Mark One. Because they can write and call anything, they go only in builds marked `"developer_tool": true` | design |

### 2b. Keeping live view running with USB connected

On the stock E-PM2, the shooting sub-app's USB-connect handler always exits shooting mode. Two workarounds are known.

| Step on the E-PM2 | Mark One's E-M5 equivalent | Label |
|---|---|---|
| Shooting state table entry 0x7EEEAFF0: event 0x01050001 (USB connect) → 0x7ECD735B → sub-app change request 24, `PC_START_PC_USB_SELECT` (jump table 0x7EED4828) | ShootingCommon table 0x7EF0013C, event 0x01050000 | V (usb-live PLAN §2) |
| PC sub-app `startInitProc` 0x7ECE0861, `checkPcMode` 0x7ECE0E8A, `startPc` 0x7ECE0F29 → link `connect` 0x7ECE09FC with callback 0x7ECE0A5A | `completedPcConnect` 0x7EDD5BF9, link callback 0x7EDD55BA | V |
| Link callback 0x7ECE0A5A, group 2, status 50: parameter 0 to 3 → event 0x0300004E to 0x03000051, otherwise 0x03000052, sent via the object's method +4 (0x7ECE0ADC-0x7ECE0B27) | group 2, id 50: parameter 1, 2 → 0x03000048, 0x49 (start camera control) | V (read here) |
| `startCameraControl` 0x7ECE1139 issues request 27 (back to shooting); nothing sends status 50 | `startCameraControl` 0x7EDD5C96, request 24 `PC_CAM_SHOOTING`, also never asked | V (usb-live PLAN §3) |
| Which PC sub-states accept 0x0300004E-51 (Mark One had to give MTP's sub-state the Storage sub-state's list) | sub-state table 0x7EEF371C, lists 0x7EEF30EC (0x6004) and 0x7EEF316C (0x6005) | U (static step 1) |
| Debug command `nfPcCbk statusID param` (handler near 0x7ECE0B2C) calls the callback | `nfPcCbk` 0x7EDD568C | V string and code; U whether the USB shell reaches it |

**Route L (ours): stay in shooting mode and start the link from there.** usb-live hooks table entry 0x7EEEAFF0, starts
the Storage or MTP link without entering the PC sub-app, and makes the card appear as "no medium" to the host in the
media routine 0x7F097C87. On the camera (usb-live-1, 2026-12-08), live view stayed up for 645 s, the shell responded
over Storage, the host saw no disk, and the camera did not sleep in 7 minutes (V camera). Its faults (shutter refused,
power-off on unplug, and one failed attach that became permanent in usb-live-2) are fixed in the candidate usb-live-4,
which is built and passes every check but has not been flashed. usb-live-4 is controlled by setting 583 (0 stock, 1
Storage, 2 MTP), logs every cable and link event, and lets the shell through over MTP. Its code sits in two dead pools
in segment 1, entered only from late code.

**Route M (Mark One's): enter the PC sub-app as stock, then send status 50.** Mark One calls the callback from the host
using `run` (`ptp.py shoot`) with no hook. On the E-PM2, the same call is 0x7ECE0A5A with d0 = 2, d1 = 50, a1 = the
parameter, and a0 = the PC object. Two gaps remain: which parameter and sub-state lead to `startCameraControl` (U), and
in Storage mode the host still has the card mounted while the camera shoots, so route M needs either MTP mode or route
L's card gate (I).

| | Route L | Route M |
|---|---|---|
| Camera evidence | Live view with USB up for 645 s (V) | None on the E-PM2; works on the E-M5 (V there) |
| Firmware | usb-live-4: 6 hooks, 816 B in segment 1 pools, state table in segment 3 | `peek` + `run` only (segment 2, overlay B) for a RAM test; a release needs a trigger (a new operation that sends status 50) |
| Card safety in Storage | Gate built in | Needs MTP or the gate |
| Rank by recoverability | Lower (segment 1 code, a GUI table hook) | Higher (segment 2, overlay B) |

**Recommendation:** test route M in RAM only after the first flash (step 5). Use it if it keeps live view and the link
running; otherwise use route L (usb-live-4), whose camera test is already due.

### 2c. Which buffer to read

| Buffer | Address | Size, format | How to find the current frame | Label |
|---|---|---|---|---|
| **Video page (stage 1)** | Memory area Video (id 0x0F): 0xBD73E000 and 0xBD8BE000, 0x180000 each | 1024 x 768 x 2, packed YUYV, image 720 x 480 at 0, 0 | RAM word 0x60505F40 (read as 0xA0505F40) holds the displayed page's address; display controller register +0x3C (0x9A90003C) receives it | V camera (addresses, layout, word on the mode screen); I for live view. Light Box showed that the word can point to another area (0xB7636240) while the image is in page 1 (commit 16e25405), so the host checks that the reported address is one of the two pages |
| Tearing | Two pages only (the E-M5 has three) | | Reading 983,040 B at 30 MB/s takes 33 ms, longer than one frame at 60 Hz, so a page can be overwritten mid-read. Read the word before and after; if it changed, read again. If that is not enough, copy into our own buffer on the camera and send from there | U (step 5) |
| Live view rate on the panel | | | Not measured on this body | U (step 5: read the word in a loop) |
| Hardware JPEG of live view (`PspJpeg`, multi-preview) | U | JPEG | U | Would cut bytes per frame by about 10; a later step if the frame rate falls short |
| H.264 movie ring (stage 3) | U | Annex B, 1080 at 30 fps | Mark One: a frame descriptor table and a ring; card writes switched off | U on the E-PM2 |
| HDMI buffers (`M_HDMIVIDEOBASE1-3`) | U | 1920 x 1080 4:2:2 | Filled only while HDMI output is active (Mark One, I there) | U |

### 2d. Host side

| Part | Design | Label |
|---|---|---|
| Transport | `camshell.Wrap.request` already runs one PTP transaction through the SCSI wrapper, with a data phase from the camera. A new `LiveSession` class uses it while allowing only OpenSession, `peek`, and CloseSession (just as `Session.OPS` restricts the shell), with its own size limit (1 MB rather than the shell's 16 KB `CAPTURE`) and a host-side address check (uncached RAM only, even address). Production code goes in `cli/src/epm2mod/` | V transport; design |
| Command | `epm2mod cam live [--port N] [--v4l2 /dev/videoN]`: opens the camera, reads the displayed page in a loop, converts YUYV to JPEG, and serves a motion-JPEG page, as Mark One's `scripts/live.py` does. YUYV decoding uses `tools/shot2png.py`'s packed layout | design |
| Viewer | The browser page, with one `<img>` pointed at the motion-JPEG stream | design |
| Webcam | OBS (Browser or Media Source pointing at the page, then Virtual Camera) on every OS; v4l2loopback on Linux (raw YUYV, no JPEG); a Core Media IO extension on macOS later | I |
| macOS without root | MTP mode: register `peek` in builder B too (the REG hook in builder B), start the link as MTP (usb-live-4's value 2 or route M in MTP mode), and send `peek` through ImageCaptureCore `requestSendPTPCommand` from a small Swift helper, as in Mark One's `Camera.swift`. Whether ImageCaptureCore passes an operation not listed by GetDeviceInfo is U; Mark One also added its operations to the advertised list, and the E-PM2's lists are at 0x7F0D6066-0x7F0D6102 (usb-live-4 NOTES §3) | U (step 3, then step 9) |
| Debug Log | Log events at registration, at each session open and close, and at each refused `peek` (address, length): one record per session, never one per frame | design (rule: logs are part of the design) |

## 3. What we take from Mark One, and how it is credited

| What | Kind | E-PM2-specific part |
|---|---|---|
| Operations 0x9484 `peek`, 0x9485 `poke`, 0x9486 `run`: numbers, parameters, responses | Idea and interface | None |
| Memory-read handler | Idea only; our own code (`scripts/ramtools.s`) | The E-PM2's send routine, handler convention and placement |
| Uncached-mirror rule and 0x201D refusal | Idea | The E-PM2's driver rule (static step 1) |
| Shooting with USB connected via the PC callback's status 50 (route M) | Idea | Callback 0x7ECE0A5A, events 0x0300004E-52, sub-state lists (U) |
| Panel buffer read by index (`scripts/live.py`): read the displayed page, crop, serve motion JPEG over HTTP | Idea; host code may be adapted | Two pages and a shown-address word instead of three pages and an index; 720 x 480 instead of 568 x 480 |
| ImageCaptureCore sharing on macOS (`Camera.swift`), the Core Media IO extension (`Extension/`) | Idea; Swift code may be adapted later | The E-PM2's product IDs and MTP table |
| H.264 ring follower (`scripts/stream.py`), card-free recording | Idea, stage 3 | Every address |

Owner decision (2026-12-11): not a port. We write our own code and credit Mark One for the ideas. No Mark One
code is copied, so no copyright block and no `third_party/mark-one/` are needed. Credit, in the same change as the code:

1. Each source file that uses one of the ideas names it in its header: "The idea of ... comes from Mark One by Charlie
   Gleason (MIT, https://github.com/superhighfives/mark-one); no Mark One code is copied here" (as `ramtools.s` does).
2. `NOTICE.md`, under "Credits for code written here": one line for Mark One (Charlie Gleason, MIT, commit `877e926f`)
   that names the ideas used: the memory-read operation, the keep-live-view trick (the PC callback's status 50), the
   streaming of the shown screen buffer, and the webcam approach (ImageCaptureCore, a camera extension).
3. The user guide `docs/guide/usb-live-view.md` ends with one line: "Based on Mark One by Charlie Gleason
   (superhighfives), which does the same for the E-M5." `docs/reference/landscape.md` already lists Mark One.
4. Our host code does not copy Mark One's Python or Swift either; where it follows one of its designs, the header says
   which.

## 4. The probe ladder

Smallest and safest steps come first; steps 2 and 3 need nothing from step 1. Steps 1 to 4 do not write to flash. Nothing goes on a camera until the checks in
AGENTS rule 7 pass.

| # | Step | Proves | Risk |
|---|---|---|---|
| 1 | **Static reading** (no camera): the E-PM2 transfer driver's address rule near 0x7F0D723C; the PC sub-state table and which state accepts 0x0300004E-51; the receive pair for `poke`; what writes 0x60505F40 during live view; one free registration call in builder B; the largest data phase the send routine 0x7F08EAF5 takes in one call (983,040 B needed) | The addresses needed for `peek`, REG, and route M | None |
| 2 | **Read-only cable probe, stock firmware** (owner, Storage mode): check link speed from the host (`/sys/bus/usb/devices/*/speed` or `lsusb -v`), then run OpenSession, GetObjectHandles, a timed GetObject of one JPEG through the wrapper, and CloseSession | A first estimate of our transport's MB/s (GetObject reads a card file; the `peek` path is timed in step 5)—and thus the frame-rate ceiling—before any flash; that 1 MB data phases succeed | None: stock read operations only |
| 3 | **Does macOS see MTP as a camera?** (owner, stock): set USB mode to MTP and open Image Capture | Whether the no-root route exists (usb-update probe 2) | None |
| 4 | **RAM test, no flash** (owner approved 2026-12-11; NOTES.md §4): the factory shell's `file memload` copies our 512-byte blob over overlay B's three firmware-update handlers in RAM, so op 0x9124 answers as `peek`. Checked in the boot lab on myset-panel-14 (memload, the op list, every answer). On the camera: `peek` reads code back (the blob itself), the shown word and both video pages, and times them. A power-off undoes it | `peek` works; the transport's rate on this body; what the pages hold in the PC sub-app | Low: RAM only; a hang is recovered by a battery pull; the only USB firmware update path is off until power-off |
| 5 | **Route M in RAM**: a second blob adds `run` (or `poke`) on the 0x9121 or 0x9119 slot, then the host calls the callback 0x7ECE0A5A with status 50, parameter 1 or 2: in PC sub-state 0x6004 that event reaches `startCameraControl`, which asks for request 28 (PC_CAM_SHOOTING by the name order, I). Read 0xA0505F40 in a loop to see live view run, its rate and tearing. Then the emulator checks of a flash build (`usb-tools`: REG hooks, `peek` in segment 2, hookcheck, boot-test, update-path-test, menu crawl) | whether route M keeps live view with the link up; the flash build is correct where the lab reaches | Low: RAM only until the flash build |
| 6 | **Route L instead, if route M fails:** flash usb-live-4 (already a candidate) and repeat the `peek` reads (usb-live-4 + usb-tools as one developer build, after usb-live-4's own test sheet passes) | Live view with the link up, staying in shooting mode | Same as usb-live-4's sheet |
| 7 | **Host tool** `epm2mod cam live` with tests; owner runs it on Linux, then macOS with sudo | The viewer works at the measured rate | None (no firmware change) |
| 8 | **Firmware spec for release**: `peek` only, the chosen route, Debug Log events, and the trigger (route M: an operation that sends status 50; route L: setting 583 or a menu row); all rule 7 checks plus screenshot comparison if adding a menu row | A build users can run | Normal flash risk |
| 9 | **Webcam**: OBS on each OS, v4l2loopback on Linux; then macOS MTP + ImageCaptureCore (needs `peek` in builder B and step 3) | Webcam support per OS | None on the camera |
| 10 | **Stage 3**: locate the H.264 ring with `peek` while recording (RAM-only diffing as Mark One did), then add card-free recording | 1080p | Later project |

## 5. Effort

| Step | Effort |
|---|---|
| 1 Static reading | 0.5 day |
| 2, 3 Probe scripts and sheets | 0.5 day (owner: 10 minutes) |
| 4 Spec, generator, lab calls, checks | 1 day |
| 5 Flash 1 and the RAM-only tests | 0.5 day to prepare; one camera run |
| 6 Route L with `peek` (if needed) | usb-live-4's own sheet first (one camera run; it may need a usb-live-5), then 1 day and one more camera run |
| 7 Host tool with tests and the CLI reference | 1 day |
| 8 Release spec, log events, guide, credits | 1.5 days; one camera run |
| 9 Webcam per OS | Linux and OBS 0.5 day; macOS MTP 2 days; Windows 1 day, after a probe of WinUSB and WPD on a Windows host, which this plan does not schedule yet |
| 10 1080p | About a week, not planned in detail |

**First three steps:** 1 (static reading: done, NOTES.md §1), 4 (the RAM test: lab-checked, ready for the owner,
NOTES.md §4), then 5 (route M in RAM). Step 2's stock speed probe is no longer needed: step 4 measures the real
`peek` path. Step 3 rides along with step 2 when the owner is at the
Mac.

## 6. Unknowns and the step that settles each

| Unknown | Step |
|---|---|
| Our transport's throughput, and therefore the frame rate | 2, then 5 |
| The E-PM2 driver's address rule | 1, then 5 (a refused odd address returns 0x201D) |
| Whether every live view frame lands in the two video pages, the panel's refresh rate, and tearing | 5 |
| Whether status 50 leads to shooting with the link up (route M), and in which sub-state | 1, then 5 |
| Whether macOS shows the E-PM2 in MTP mode as a camera, and passes unlisted operations | 3, then 9 |
| The H.264 ring and HDMI buffers | 10 |
