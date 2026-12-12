# USB live view (developers)

`epm2mod camera live` streams the camera's live view to a computer over USB. It serves a web page for a browser or an OBS Browser source, along with a motion JPEG stream for an OBS Media Source. It requires the developer build `usb-tools-3`. The user guide will follow the camera test ([test plan](../release-tests/usb-tools-3.md), [criteria](usb-live-view-criteria.md)). For evidence and design details, see the notes in [experiments/2026-12-11-usb-live-view/](../../experiments/2026-12-11-usb-live-view/PLAN.md) and the card-write switch documentation in [WRITES-OFF.md](../../experiments/2026-12-11-usb-live-view/WRITES-OFF.md).

## Camera-tested so far

| What | Build | Result |
|---|---|---|
| peek and live operations; page source at about 10 fps | usb-tools-1 | [camera log](../camera-log/2026-12-11-usb-tools-1.md) |
| H.264 source from the encoder's samples: 29.8 fps over 330 s, 0.1 % dropped, about 0.1 s delay to the page | usb-tools-2 | [FRAMES-SOURCE.md](../../experiments/2026-12-11-usb-live-view/FRAMES-SOURCE.md) |
| Recording with card writes disabled in RAM wrote nothing to the card | usb-tools-2 | [ENCODER-NO-CARD.md](../../experiments/2026-12-11-usb-live-view/ENCODER-NO-CARD.md) |
| Card-write switch in flash, restarts, controls, and reconnect | usb-tools-3 | not yet |

## Set up

1. Flash `usb-tools-3` with `uv run epm2mod install --card DIR --build usb-tools-3 --allow-untested` (add `--disable-ibis` for the Disable IBIS variant), then update the camera from the card.
2. From the repository root, run `uv sync --extra usb` to install pyusb with a bundled libusb, Pillow, and PyAV.
3. Connect the camera, turn it on, and choose **Storage** on its USB screen. On Linux, your user account needs access to the USB device (via a udev rule). On macOS, only root can claim the camera's Storage interface, making it a developer-only path: `sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera live`.

## macOS without root (MTP)

In USB mode MTP the camera answers our operations through ImageCaptureCore, which needs no root (MTP probe, camera 2026-12-11: peek at 28.6 MB/s). macOS gives ImageCaptureCore only to the user's login session. So a small agent runs there and passes PTP transactions to `epm2mod camera live` from any session: ssh, a script or the web app. `--transport auto` (the default) picks MTP when the camera's USB product id is 0x012F, and on macOS when no USB backend can tell. The helper's source is `cli/src/epm2mod/ptp_helper.swift`. A release carries the built helper `ptp_helper` next to the source, for Apple silicon and Intel Macs. In a checkout swiftc builds it.

The owner does these steps once, logged in on the Mac's screen:

1. In a checkout only: if `swiftc --version` fails in Terminal, run `xcode-select --install` and follow its window.
2. In Terminal, from the checkout: `uv sync --extra usb`, then `uv run epm2mod camera agent install`. It copies the release's helper (or builds it) and loads the agent with launchctl; no password.
3. Set the camera's USB screen to MTP, connect it, and run `uv run epm2mod camera agent status`. If macOS asks whether the helper may use the camera or its files, click Allow.

Install, reinstall and uninstall only from a Terminal on the Mac's screen. After a reinstall from ssh the agent saw no camera (2026-12-12; whether ssh was the cause is not known). The helper is always `~/Library/Application Support/EPM2Mod/ptp_helper`. Only `camera agent install` replaces it, so the permission macOS gives it holds.

To remove it: `uv run epm2mod camera agent uninstall`.

### The shipped helper and Gatekeeper

The Installer workflow builds the helper on a macOS runner with `release/mac/build-helper.sh`. It makes one universal file for arm64 and x86_64 (macOS 11 or later) and signs it ad hoc. The release zip carries it beside the source, as it carries the built installer page. For the disk image, `release/mac/make-dmg.sh` signs it again with the Developer ID and the hardened runtime (`release/mac/helper.entitlements`), so the disk image's notarization covers it.

| Point | Finding | Label |
|---|---|---|
| A copy keeps the quarantine attribute | `shutil.copyfile` and `shutil.copy2` of a file with `com.apple.quarantine` gave copies with the attribute (macOS 15.7.1, 2026-12-12) | verified |
| Gatekeeper and an ad hoc helper | `spctl --assess --type execute` rejects the ad hoc helper (2026-12-12). So a quarantined ad hoc helper does not start | verified (spctl); inferred (start) |
| Which files are quarantined | A browser's download and the files Archive Utility unpacks from it have the attribute; `pip`, `uv` and `curl` set none | inferred |
| The disk image | The helper inside the notarized disk image has a Developer ID signature, so Gatekeeper accepts it, and its copy in the user's folders, by its notarization ticket. Stapling is not possible for a bare program, so the first check is online | inferred |
| ImageCaptureCore under the hardened runtime | Not known: the Developer ID helper has the camera and USB entitlements, as Mark One's app has. The disk image's helper has not yet reached a camera | unknown |

`camera agent install` copies the shipped helper only when Gatekeeper starts it: without the quarantine attribute, or with a passing `spctl` assessment. Otherwise it builds the helper with swiftc, and without swiftc it says to use the disk image. macOS keeps the camera permission for an ad hoc file by its hash, so each new helper asks again; a Developer ID helper keeps it across releases (inferred).

### From a release folder

The camera commands also run from an unpacked release: `./start.sh camera live`, `./start.sh camera tether DIR`. The first camera command downloads the camera packages into `.uv/camera`: 59 MB on macOS 15 (2026-12-12). `camera-requirements.txt` pins each file by its sha256. PyAV's wheel for Apple silicon needs macOS 14 or later. The licences are in [NOTICE.md](../../NOTICE.md).

## Tethering

`epm2mod camera tether DIR` writes each photo the camera takes into DIR with the camera's file names. It writes the JPEG, and in RAW+JPEG also the ORF. Its criteria are T1 to T4 in [usb-live-view-criteria.md](usb-live-view-criteria.md#tethering). Nothing here has been tested on a camera yet.

```sh
uv run --no-sync epm2mod camera tether ~/Pictures/tether
uv run --no-sync epm2mod camera control photo
```

- When `camera live` runs on the port (8484 by default), the command takes the photos from it, and `/controls` shows the newest photo in its corner.
- Otherwise, it opens the camera itself and sends live with 1. The camera then shoots with the cable in and records no movie. It writes photos to the card as usual. The command serves the controls on the port, so `camera control photo` works as with `camera live`.
- Each line names the file, its size, and the sign that found it (see the criteria). Photos already on the card stay there and are not copied.
- A photo stays on the card. A file in DIR with the same name and other bytes is kept; the new one gets a number (`P1010001-2.JPG`).
- Without a stream, a pulled cable ends nothing: the command says it is waiting until Ctrl-C. It does not open the camera again.

The live server's `/api/photos?after=N` lists the photos numbered above N. `/api/photos/N` sends photo N's file. The server reads it from the card with GetPartialObject in 1 MiB pieces, or with GetObject when the camera has no GetPartialObject. The helper answers request 0 itself with the PTP events and ImageCaptureCore's new items; it never sends it to the camera.

## Use it

What this section says of usb-tools-3 is checked in unit tests and the emulator's boot lab, not yet on a camera.

```sh
uv run --no-sync epm2mod camera live
```

| Address | What |
|---|---|
| `http://127.0.0.1:8484/` | Video only, scaled to the window (for an OBS Browser source) |
| `http://127.0.0.1:8484/stream.mjpg` | Motion JPEG stream (for an OBS Media Source; use input format `mpjpeg` if OBS asks) |
| `http://127.0.0.1:8484/controls` | Video with exposure compensation, shooting mode, white balance, Focus, and Photo controls |
| `http://127.0.0.1:8484/latency` | Delay test: the screen alternates between white and black every second |

By default, the command uses the movie encoder's 1920 x 1080 H.264 stream:

- Once live view runs, the command starts a recording with `mov exec 1`. This movie task command works in any GUI state. The camera records without writing to the card. To record a normal movie to the card, add `--save-movie`. If the camera does not take `mov exec`, the command presses the movie button instead.
- Before the recorder's own limit of about 26 minutes, the command stops and restarts the recording.
- The command prints each start and stop line with the time of day.
- Ctrl-C, SIGTERM and SIGHUP stop the command. It sends `mov exec 2` (or presses the movie button, for a recording it started with the button) and checks that the encoder stopped.
- When the cable is unplugged, the page stays open. Streaming resumes when the camera comes back.
- A photo ends the movie on the camera (camera run, 2026-12-12). When the encoder stops by itself, the command starts the recording again.
- `--stop-file FILE` ends the session as Ctrl-C does when FILE appears, for a session that another program started.

To read the screen's 720 x 480 video page instead, use `--source pages` (no recording, about 10 fps).

`--report FILE` writes these into FILE:

- each served frame: its encoder frame number, the time it was served and its mean luma
- the restarts
- the screen changes of the delay test

When the session ends, the command prints the frame rate, the dropped share and the longest gap. After `/latency` was open, it also prints the median delay.

`epm2mod camera control` sends a control to the running command: `show`, `set ID VALUE`, `focus` or `photo`. Every setting passes through the shell's guard ([camera-shell.md](camera-shell.md)). The guard allows the allow-list's values and the values this camera answered during the session.

## What the command does

1. Opens a session over the camera link, `camlink.Transport`. A link does five things: peek, live, op list, shell line and close. The Storage transport uses the Olympus SCSI wrapper. An MTP or WebUSB link only needs the same five things.
2. Reads the op list with peek to check for live. Checks that the battery (`pwr level`) is at 10 % or more.
3. Sends `0x9487` live with 0x101. The PC link callback gets status 50 with parameter 1 (start shooting with the cable in), and the card-write switch goes on.
4. For H.264, waits until a video page changes, which shows that live view runs. Stops a recording that an earlier session left running.
5. Checks the media state: 0xF000 is ready, and 0x1001 is no card. Then sends `mov exec 1`, or presses the movie button when the camera does not take it.
6. Finds the encoder's 60 video samples in the framework heap and reads them with one peek a poll. Without samples, it follows the ring by comparing it with what it read before. PyAV decodes each frame and encodes it as a JPEG.
7. At the end, stops the recording the way it started it, once, and checks that the encoder stopped. Waits 3 s for the camera to close the file. Then sends CloseSession, which turns the card writes back on.

## The operations

| Op | Parameters | Answers |
|---|---|---|
| `0x9484` peek | address, length | `0x2001` with `length` bytes from `address`; `0x201D` with no data if the address is odd or outside `0x80000000`-`0xBFFFFFFF`, the length is 0 or over 2 MiB, or the range extends past `0xC0000000` |
| `0x9487` live | 1, 2, 0x101 or 0x102 | `0x2001` after invoking the callback with the low byte; with 0x100 the card-write switch turns on, and without it the switch turns off. Returns `0x201D` for any other parameter, or `0x2019` if the PC object word `0x605EFEB0` is 0 or holds an object of another class |
| `0x9488` gather | address, rows, row bytes, stride | Same as on usb-tools-2; the command no longer uses it |

The build registers these operations whenever a USB connection builds its op list, in both Storage and MTP mode. These clear the card-write switch: CloseSession, the USB task's disconnect command (TPC_OFF), a new op list (a new connection) and power-off. The movie writer also writes normally when no PTP session is open. The switch's word `0xBF0EB7FC` counts the skipped writes, and the command prints that count when the recording stops. With Debug Log On, the log records `usb_tools_reg`, `usb_peek_refused`, `usb_live_start` (with the parameter), `usb_gather_refused`, and `usb_session_close` (with the switch's value).

Only `epm2mod camera live` sends these operations. Its session permits only OpenSession, CloseSession, peek, and live, and validates their parameters before sending anything. The shell's session refuses them, so `camera run` scripts cannot send them, and card scripts cannot send PTP operations at all.

Based on Mark One by Charlie Gleason (superhighfives), which does the same for the E-M5.

## Notes for the user guide

- The camera shows its USB menu (MTP or Storage) only when the cable is plugged in while the camera is off (camera 2026-12-12).
- After a pulled cable and a replug, a running `camera live` streams again with the card writes off. It prints "streaming again: movies recorded on the camera now are not saved until this command stops".
- A photo during a session ends the movie, and the picture pauses until the camera records again: 4.6 to 4.8 s over MTP (camera 2026-12-12).
