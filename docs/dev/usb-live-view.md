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

In USB mode MTP the camera answers our operations through ImageCaptureCore, which needs no root (MTP probe, camera 2026-12-11: peek at 28.6 MB/s). macOS gives ImageCaptureCore only to the user's login session. So a small agent runs there and passes PTP transactions to `epm2mod camera live` from any session: ssh, a script or the web app. `--transport auto` (the default) picks MTP when the camera's USB product id is 0x012F, and on macOS when no USB backend can tell. The helper is `cli/src/epm2mod/ptp_helper.swift`, compiled with swiftc.

The owner does these steps once, logged in on the Mac's screen:

1. If `swiftc --version` fails in Terminal, run `xcode-select --install` and follow its window.
2. In Terminal, from the checkout: `uv sync --extra usb`, then `uv run epm2mod camera agent install`. It builds the helper and loads the agent with launchctl; no password.
3. Set the camera's USB screen to MTP, connect it, and run `uv run epm2mod camera agent status`. If macOS asks whether the helper may use the camera or its files, click Allow.

Install, reinstall and uninstall only from a Terminal on the Mac's screen. After a reinstall from ssh the agent saw no camera (2026-12-12; whether ssh was the cause is not known). The helper is always `~/Library/Application Support/EPM2Mod/ptp_helper`. Only `camera agent install` replaces it, so the permission macOS gives it holds.

To remove it: `uv run epm2mod camera agent uninstall`.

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

- Once live view runs, the command presses the movie button. The camera records without writing to the card. To record a normal movie to the card, add `--save-movie`.
- Before the recorder's own limit of about 26 minutes, the command stops and restarts the recording.
- The command prints each movie button press with the time of day.
- Ctrl-C, SIGTERM and SIGHUP stop the command. It presses the movie button once more and checks that the encoder stopped.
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
5. Checks the media state: 0xF000 is ready, and 0x1001 is no card. Then presses the movie button.
6. Finds the encoder's 60 video samples in the framework heap and reads them with one peek a poll. Without samples, it follows the ring by comparing it with what it read before. PyAV decodes each frame and encodes it as a JPEG.
7. At the end, presses the movie button once and checks that the encoder stopped. Waits 3 s for the camera to close the file. Then sends CloseSession, which turns the card writes back on.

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
