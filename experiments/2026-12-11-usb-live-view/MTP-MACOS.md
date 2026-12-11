# USB live view without root on macOS: MTP through ImageCaptureCore or WebUSB (research, 2026-12-11)

Question: Can a regular macOS app (no `sudo`) send usb-tools-2's vendor operations (0x9484 `peek`, 0x9487 `live`,
0x9488 `gather`) to the E-PM2 in MTP mode fast enough for live view—30 frames per second of 75 to 110 KB each,
plus one small read per frame? And can a web page do the same over WebUSB with nothing installed?

Nothing here has been sent to a camera yet. Labels: **V** verified (from a source read here or a cited measurement),
**I** inferred, **U** unknown. "V (E-M5)" means Mark One measured it on the E-M5, not on our camera.

## Answer so far

ImageCaptureCore is the most likely route. Mark One already streams 1080p H.264 frames from the E-M5 (about 75 KB each,
with keyframes around 170 KB) at 30 frames per second through `requestSendPTPCommand` without root, which matches our
workload. Two unknowns remain for the E-PM2, and the probe is designed to settle them: whether ImageCaptureCore passes
0x9484 when GetDeviceInfo does not list it, and how fast 128 KiB reads run. WebUSB should work on Linux (with a udev rule)
and Windows (using WinUSB via Zadig, which disables Windows' own MTP access), but on macOS `ptpcamerad` holds the
interface, so a web page can claim it only in the brief gap after a `killall`.

## Sources

- Mark One, https://github.com/superhighfives/mark-one at commit `877e926f`: `mac/MarkOne/App/Camera.swift`,
  `mac/MarkOne/App/MarkOne.entitlements`, `mac/MarkOne/App/Streamer.swift`, `scripts/ptp.py`, `NOTES.md` (the
  "Patch: usb-tools", "Mac side", and "Mark One (macOS camera)" sections), and `README.md`.
- Apple's documentation data for ImageCaptureCore: `ICCameraDevice.requestSendPTPCommand(_:outData:completion:)`
  and `ICDeviceBrowser.requestControlAuthorization(completion:)`, read as JSON from
  `https://developer.apple.com/tutorials/data/documentation/imagecapturecore/...`.
- WebUSB specification, https://github.com/WICG/webusb `index.bs`, the "Protected interface classes" table.
- web-gphoto2 (libgphoto2 on WebUSB), https://github.com/GoogleChromeLabs/web-gphoto2, and its write-up
  https://web.dev/articles/porting-libusb-to-webusb ("Important cross-platform compatibility notes").
- Our own files: [NOTES.md](NOTES.md) §4 (the peek addresses), [PLAN.md](PLAN.md) §1 and step 3,
  `data/specs/usb-tools-2.json`, `docs/camera-log/2026-12-11-usb-tools-1.md`, and
  `experiments/2026-12-07-sdk-api/NOTES.md` (product IDs).

## 1. ImageCaptureCore

| Point | Finding | Label |
|---|---|---|
| The call | `requestSendPTPCommand(_ command: Data, outData: Data?, completion: (Data, Data, Error?))` sends a complete PTP command container (length, type 1, code, transaction, parameters) and returns both the data phase and the response container. Requires macOS 10.15 or later | V (Apple docs) |
| Root | Not needed. Mark One's app is unsandboxed (its entitlements are `system-extension.install`, `device.camera`, and `device.usb`, with no `app-sandbox`) and runs as the current user | V (E-M5, Mark One) |
| macOS authorization prompt | `ICDeviceBrowser.requestControlAuthorization` exists only on iOS, iPadOS, Mac Catalyst, and visionOS, so a macOS command-line tool needs no permission grant | V (Apple docs); I (no other prompt) |
| `ptpcamerad` | ImageCaptureCore communicates through macOS's camera service, so it shares the camera with `ptpcamerad` instead of competing for the interface | V (E-M5, Mark One NOTES "Mark One (macOS camera)") |
| Vendor ops and data-in phases | Mark One sends 0x9484 (data in), 0x9485 (data out), and 0x9486 (no data) through it | V (E-M5) |
| Live-view rate | Mark One's app polls a frame list and peeks each H.264 frame (50 to 80 KB, keyframes about 170 KB) through ImageCaptureCore: "all 30 frames a second arrive" | V (E-M5) |
| An op not listed in GetDeviceInfo | Mark One's ops replaced three registrations that were already listed, so they were advertised. usb-tools-2 adds new nodes to the op list without changing the E-PM2's advertised lists (0x7F0D6066-0x7F0D6102, usb-live-4 NOTES §3), so GetDeviceInfo probably does not list 0x9484. Whether ImageCaptureCore still sends it is unknown | I (not listed); U (passes) |
| Large single transfers | Mark One's ImageCaptureCore reads are at most about 170 KB. Whether a 1 MiB read works through it is unknown | U |
| Rate of a 128 KiB read | Mark One measured 20 MB/s with 64 KB reads and 36.5 MB/s with 1.5 MB reads, but over libusb (`scripts/ptp.py`), not ImageCaptureCore | V (E-M5, libusb); U (ImageCaptureCore, E-PM2) |
| ImageCaptureCore's own traffic | After opening the session, ImageCaptureCore reads the card's catalog; its commands share the pipe until `deviceDidBecomeReady` | I |
| Mach ports | Each command leaves autoreleased objects that hold Mach ports; without an autorelease pool per command, Mark One's app ran out of ports in about 8 minutes | V (E-M5) |
| The E-PM2 in MTP mode as a camera | MTP mode uses product ID 0x012F (shared with Print). Whether ImageCaptureCore lists it is covered by PLAN.md step 3 | V (ID); U (listed) |
| `live` in MTP | 0x9487 sends status 50 to the PC object. Mark One had to give MTP's sub-state the Storage sub-state's list; whether the E-PM2's MTP sub-state accepts 0x0300004F is unknown | U (a separate probe) |

## 2. libusb and gphoto2 on macOS

| Point | Finding | Label |
|---|---|---|
| Claiming without root | libusb can claim the still-image interface without detaching a kernel driver (macOS allows detaching only as root), but `ptpcamerad` claims every camera as soon as it connects | V (E-M5, Mark One `ptp.py`) |
| Taking it from `ptpcamerad` | Run `killall -9 ptpcamerad` (no `sudo`, since it runs as the user) and retry the claim every 5 ms; launchd restarts the daemon within a fraction of a second, so the claim must land in that gap | V (E-M5, Mark One `ptp.py`) |
| gphoto2 | Uses libusb the same way, so it runs into the same daemon | I |

This works without root, but it has to race a system daemon on every connection; ImageCaptureCore does not.

## 3. WebUSB (Chrome and Edge)

| Point | Finding | Label |
|---|---|---|
| Still image (class 0x06) | Not protected. The protected classes are 0x01 audio, 0x03 HID, 0x08 mass storage, 0x09 hub, 0x0B smart card, 0x0E video, 0x10 audio/video, and 0xE0 wireless controller. Storage mode is therefore out of reach of WebUSB, while MTP mode is not | V (spec) |
| The E-PM2's MTP interface class | The E-M5 reports class 6 in MTP (checked by Mark One `ptp.py`); the E-PM2 has not been read yet. The probe page prints each interface's class | V (E-M5); U (E-PM2) |
| macOS | Chrome claims the interface through IOKit just as libusb does, so `ptpcamerad` blocks it. The page retries the claim for 15 s, so running `killall -9 ptpcamerad` during that window lets it through if the claim wins the race. web.dev says the demo "should work out of the box" on macOS, but that text predates Mark One's finding | I; U (probe) |
| Windows | The MTP driver owns the camera; WebUSB requires binding WinUSB with Zadig, which removes Windows' own MTP access until undone | V (web.dev); I (for the E-PM2) |
| Linux | A udev rule grants user access, though a desktop's gvfs gphoto2 monitor may claim the interface first | V (web.dev, udev); I (gvfs) |
| Rate | Not measured anywhere for this camera. The page times the same reads as the Swift probe | U |

## 4. The probes (`mtp-probe/`)

Both probes require usb-tools-2 on the camera and the camera set to MTP mode. Each probe lists the camera, opens a
session, sends GetDeviceInfo, and prints whether 0x9484, 0x9487, 0x9488, and 0x902B are listed. It then sends 0x9484 to
read 4 bytes at 0xBE421020 and 1 MiB at 0xBD73E000 (a video page; both were read in the boot lab, NOTES.md §4), and
times 100 reads of 128 KiB from that page. Both print the transfer rate and whether one 128 KiB read plus one small read
fits 30 times per second.

| File | What |
|---|---|
| `mtp-probe/probe.swift` | ImageCaptureCore probe, built as a command-line tool. Compiled without warnings using Swift 6.2 on macOS 15.7 (`swiftc -O`); not yet run |
| `mtp-probe/webusb.html` | WebUSB probe using raw PTP over the bulk endpoints. Its script passes `node --check`; not yet run |

| Result (step numbers of probe.swift; the page numbers each one higher from the 4-byte peek) | Meaning |
|---|---|
| Step 1 "no Olympus camera" | ImageCaptureCore does not list the E-PM2 in MTP mode, so the ImageCaptureCore route is closed (PLAN.md step 3 answered no) |
| 0x9484 "not listed", then the 4-byte peek returns 4 bytes | ImageCaptureCore passes unlisted ops, so the route is open |
| The 4-byte peek fails with an error or 0x2005 | ImageCaptureCore or the camera rejects the op; the next step is adding 0x9484 to the advertised list (a firmware change) |
| Step 5 fails, step 4 works | ImageCaptureCore does not accept a 1 MiB data phase, so frames must be read in smaller pieces |
| Step 6 "meets 30" | The transfer rate is fast enough for live view through this route |
| WebUSB "claimInterface failed" after 15 s | `ptpcamerad` held the interface; WebUSB on macOS requires stopping the daemon |

### Owner steps (Mac, no `sudo`)

The camera is running usb-tools-2 (flashed). The card can stay in the camera.

1. In Terminal on the Mac, copy and build the probe:
   `scp -r USER@HOST:/path/to/epm2-tools/experiments/2026-12-11-usb-live-view/mtp-probe /tmp/mtp-probe && cd /tmp/mtp-probe && swiftc -O probe.swift -o mtp-probe`
2. Connect the camera to the Mac with the USB cable and turn it on. On the camera's USB screen, select **MTP**.
3. Run `/tmp/mtp-probe/mtp-probe`. It prints steps 1 to 7 and exits with status 0 when all 100 reads succeed.
   Copy the full output into the chat.
4. For WebUSB, run `cd /tmp/mtp-probe && /usr/bin/python3 -m http.server 8765 --bind 127.0.0.1`, open
   `http://localhost:8765/webusb.html` in Chrome, click **Connect and run**, and pick the Olympus camera. If it prints
   "claimInterface failed", run `killall -9 ptpcamerad` in a second Terminal window within 15 s. Copy the page's
   output into the chat, then press Ctrl-C in the first window.
5. Turn the camera off.
