# USB webcam rebuild: requirements, architecture, foundation, and test plans (2026-12-13)

This note begins the clean rebuild of the USB webcam. The proof of concept (POC) on `feat/usb-live-view` and `feat/camera-api` (closed PRs #104 and #105) serves only as a reference, not a code source: code is carried over only where this note explains why. Tethering is being rebuilt in parallel on `rebuild/tether`, and both branches build on the shared branch `rebuild/camera-foundation`.

Labels: **V** verified, with its record; **I** inferred; **U** unknown. Record names:

- *notes*: `experiments/2026-12-11-usb-live-view/NOTES.md` on `feat/camera-api`.
- *results-13*: `experiments/2026-12-11-usb-live-view/results/camera-2026-12-13.txt` on `feat/camera-api`.
- *log-N*: `docs/camera-log/2026-12-1x-usb-tools-N.md` on `feat/usb-live-view`.
- *owner*: the owner's messages in the session transcript from 2026-12-11 to 2026-12-13 (quoted).

## 1. Requirements

### 1.1 What the user expects

Written as the user would say it, from the owner's goal ("a webcam and tethering feature people can use with no
sudo", webcam first) and from what webcam tools on the market do (EOS Webcam Utility, OM Workspace's webcam mode,
Camo, Mark One for the E-M5).

| Story | I expect | Checks (1.2) | Met by this design? |
|---|---|---|---|
| S1 | I plug my camera into my Mac and pick it as my camera in OBS, Zoom or Meet, like any webcam. | W7, W15 | **Partly.** OBS: yes, as a Media or Browser source. Zoom and Meet list only camera devices: they see the camera only through OBS's Virtual Camera, or through our own camera device (a CoreMediaIO camera extension, as Mark One ships for the E-M5). Neither is built. |
| S2 | It starts with one click from the EPM2Mod app I already installed (the installer app: the Mac disk image), without a password or a terminal. | W1, W16, W17 | **Not yet.** Today it is a command, and the helper is built with the Xcode tools. The app (web/apps/local) gets a Webcam screen, and a release has to ship the helper already built. |
| S3 | The picture is sharp, smooth and in sync with my voice. | W3, W9, W18 | Sharp and smooth: yes (1080p, 29.9 fps measured). Sync: the computer's own delay is measured; the delay from the lens to the screen is not. |
| S4 | It keeps going for a whole meeting. | W4, W19 | 1,000 s measured. An hour needs mains power: the camera does not charge over USB, so a meeting needs a mains adapter (a dummy battery). |
| S5 | If the cable is knocked out, I plug it back in and the picture comes back by itself. | W10 | Yes, designed; R2 measures it. The camera switches off when the cable comes out, so the user switches it on again. |
| S6 | Nothing fills my card, and my normal movies still record fine. | W5, W6, W20 | Yes: no movie is written during the call, empty movie files are deleted, a movie afterwards records normally (R2). |
| S7 | I can take a photo during a call without the video dying. | W13 | Partly: the picture pauses for 3 to 4 s at each photo (measured), then comes back. |
| S8 | When something is wrong, it tells me in plain words what to do. | W11, W16 | Yes for the command; the app shows the same sentence. |
| S9 | I can make the picture smaller when my computer or my call is slow. | W12 | Yes. |
| S10 | Afterwards my camera is as I left it. | W8, W14 | Yes: card writes on again, Debug Log back to its old value. |

### 1.2 Checks

| Id | The user gets | Measure and threshold | Where |
|---|---|---|---|
| W1 | No admin rights anywhere | Agent installation writes only under the user's home directory; no command, help text, or message in `camera webcam` or `camera agent` mentions `sudo`; neither command invokes `sudo` | fake (test), camera (run R1 uses only these commands) |
| W2 | The same transport professional tools use | The helper's hello message reports USB product 0x012F (MTP), and the report records it | camera R1 |
| W3 | 1080p at 30 fps | Decoded frames are 1920 x 1080; served frame rate over the run is at least 29.5 fps; missed encoder frames are under 1 % | fake (counters), camera R1 |
| W4 | No end, any length (owner, 2026-12-13: a webcam is unlimited by definition) | The run has no restart and no end the user did not ask for, whatever its length; no gap between served frames over 0.5 s; the frame limit is lifted while the card writes are off (usb-tools nolimit). Shown on the camera to 2,402 s with webcam-2 (0 restarts, longest gap 0.53 s from a host reader bug at the frame-number wrap, fixed) | fake (`test_no_restart_once_lifted`, `test_numbers_wrap_at_65536`), camera long3 |
| W5 | Card writes off | Card free space (GetStorageInfo) is identical before and after; the firmware's skip counter is above 0; the switch word reads 0 after the session | fake, camera R1 |
| W6 | Normal movies remain safe | After a session ends via (a) Ctrl-C, (b) unplugging the cable, or (c) pulling the battery, a movie recorded with the movie button and no cable is saved on the card and is larger than 1,000,000 bytes | camera R2 |
| W7 | A source OBS and meeting apps can use | `/stream.mjpg` serves `multipart/x-mixed-replace` with one JPEG per part; `/` is a page containing only the stream; a client that connects before the first frame receives the first frame as soon as it arrives (fixing the POC's black OBS page) | fake (HTTP test), camera R1 (report counts frames served to each client) |
| W8 | Start and stop with one command | One command starts the stream; Ctrl-C, SIGTERM, SIGHUP, and `--stop-file` stop it; at shutdown, recording has stopped (encoder frame number stays still for 1 s), live 0x200 ended the session, and the switch word is 0 | fake, camera R1 |
| W9 | Video without visible delay | Host delay from when a frame is first seen to when its JPEG is served has a median of at most 50 ms | fake (clock), camera R1 |
| W10 | Recovery after unplug | After the cable is pulled and the camera is reconnected (off, plug in, on), the running command resumes streaming within 20 s of reconnection with card writes off again, without restarting the command | fake, camera R2 |
| W11 | Clear error when unable to start | Wrong USB mode, missing agent, no card, firmware lacking the required operations, camera not in shooting live view, or battery below 10 %: prints one line naming the cause and the fix, exits with status 6, and presses no keys | fake |
| W12 | Selectable resolution | `--width` 1920, 1280, or 640 outputs JPEGs of that width while preserving the camera's aspect ratio | fake |
| W13 | No freeze from pressing the shutter | Pressing the shutter during a stream: the camera answers peek within 10 s and the stream resumes within 5 s | camera R2 |
| W14 | Logs for every decision | Firmware: `usb_tools_reg`, `usb_live_start` (with parameter), and `usb_session_close` (with switch value) appear in EPM2LOG.BIN when Debug Log is On. Host: every key press, restart, reconnect, refusal, and session end is logged as a timestamped line on stderr and in the report | fake (host lines), camera R1 (log file) |
| W15 | Zoom or Meet lists the camera | The camera appears in Zoom's and Meet's camera list and shows the picture | camera, not designed yet (gap S1) |
| W16 | One click in the app, with the state shown | The Webcam screen: Start, then "Waiting for the camera" / "Streaming" / "Camera unplugged" / the error sentence, then Stop; each state reached in the flow test and shown in a screenshot; a blind review round with no blocker or major finding | fake (flow and UI tests), review loop |
| W17 | No Terminal, no password | A release folder runs the webcam with no swiftc and no admin prompt | release check, not built yet (gap S2) |
| W18 | In sync | The delay from the lens to the computer's screen, median at most 0.2 s (the camera films a flashing page) | camera, not built yet |
| W19 | A whole meeting | 3,600 s on mains power with W3 and W4 | camera R3 |
| W20 | No card clutter | 0 empty movie files on the card after a session and a reconnect | camera R2 (card listing over MTP) |

Out of scope for this rebuild (each would be a scope change for the owner): a system camera device that apps can select without OBS (OBS Virtual Camera covers this; a macOS camera extension is a separate project, and it is U whether it requires admin approval); sound; Windows and Linux hosts (Linux requires a udev rule, which is an admin step; Windows MTP from Python is U); and glass-to-glass latency (the POC's `/latency` page; median was about 0.1 s to the page in the POC, I).

## 2. Architecture

### Firmware: usb-tools-6, unchanged

| Fact | Label and record |
|---|---|
| usb-tools-6 is myset-panel-14 (the pinned build) plus one spec, `usb-tools-6.json`, generated by `gen/usb-tools/mkspec.py` | V, POC build description |
| 0x9484 peek, 0x9487 live (1, 2, 0x101, 0x102, 3, 0x200), the card-write switch, and the shell over MTP are what the webcam uses | V camera, log-5 (1,119 s at 29.86 fps, free space unchanged) and results-13 |
| 0x9489 objsync is used by tethering only | V camera, results-13 runs 2 and 3 |
| Calling objsync during a photo save froze usb-tools-6; the host waits for the card to finish first | V camera, log-6; host wait V, results-13 |
| usb-tools-7 (where objsync refuses during a save) has not been flashed | V, log-7 |

The webcam uses usb-tools-6 because it is the newest build verified on the camera and one build serves both features, so a single flash covers both camera test runs. Because the firmware already works, it is brought over byte for byte along with its generator, and `gen/run.sh --check` verifies the spec. No firmware changes are planned for the webcam.

Firmware Debug Log events (defined in `data/logdict/events-d9a728ab19e4181d.json`): `usb_tools_reg` (at each op list), `usb_peek_refused`, `usb_live_start` (with its parameter), `usb_session_close` (with the switch value), and `usb_objsync`. These satisfy the firmware side of W14; no events are missing for the webcam (I: none of W1 through W13 depends on a firmware decision outside these events).

### Transport: MTP through ImageCaptureCore, per-user agent

| Fact | Label and record |
|---|---|
| Storage mode requires root on macOS to claim the USB interface | V, POC developer notes (`docs/dev/usb-live-view.md`) |
| ImageCaptureCore sends our vendor ops without root; peek runs at 28.6 MB/s | V camera 2026-12-11 (MTP probe) |
| ImageCaptureCore works only in the GUI login session; a per-user LaunchAgent bridges SSH and scripts | V camera 2026-12-12 |
| An agent reinstalled over SSH did not see the camera | V once; cause U |
| The helper protocol (length-prefixed frames, hello, op 0 for events) | V camera, every MTP run |

The helper `ptp_helper.swift` is kept unchanged because it has been tested on the camera and this host cannot compile Swift. The Python side is rebuilt from scratch.

### User surface: a Webcam screen in the installer app

The webcam is not a separate program. It is a new screen of the app users already install (the installer app:
`web/apps/local` with the CLI behind it, shipped as the Mac disk image and in the Windows and Linux release folders).
The app's server (`serve.py`) runs in the user's own session, which on macOS is also where ImageCaptureCore sees the
camera, so the app needs no agent; the agent stays for ssh and scripts.

- Server: `GET /api/webcam` the state (idle, starting, streaming, waiting, stopping, stopped, error with its
  sentence, unavailable), `POST /api/webcam` start and stop, `GET /webcam/stream.mjpg` the stream for the page and
  for OBS (built, `7dd7b5b0`).
- Page: the first screen offers "Use the camera as a webcam" only where this copy can drive a camera. The Webcam
  screen has three steps (plug in, size and Start, paste into OBS), the live picture, the state in one line, Stop,
  and Back to the installer. Its state is one reducer (`webcam.ts`), as the installer's (built, `af80e4ca`,
  `a0b0b963`).
- The command `epm2mod camera webcam` stays for developers and the camera runs.

### Zoom and Meet on macOS (story S1): the options, not built yet

| Option | What it needs | Admin rights |
|---|---|---|
| OBS Virtual Camera, fed by our stream as an OBS Media Source | The user installs OBS (free) and selects Start Virtual Camera; macOS asks once to allow OBS's camera extension (I) | No sudo for our part. Whether macOS's approval of OBS's extension asks for an admin password: U |
| Our own CoreMediaIO camera extension, so the app itself is a camera Zoom and Meet list | A camera extension inside the signed, notarized app (Developer ID, the system-extension entitlement, as Mark One ships for the E-M5); activated with an `OSSystemExtensionRequest`; the user allows it once in System Settings (I) | No sudo. Whether the approval asks for an admin password: U; the smallest probe is Apple's camera-extension template signed with the owner's Developer ID |

### Per operating system (Windows and Linux: notes for later)

Scope this round (owner, 2026-12-13): macOS only. The app offers the Webcam screen only on macOS (`serve.make_webcam`); Windows and Linux are built, tested and packaged later. The table stays as the notes for that work.

The transport stays behind `camlink.Transport` (peek, live, shell, read, events, close): one link class per system,
nothing above it changes.

| | macOS | Windows | Linux |
|---|---|---|---|
| Reach the camera in MTP without admin | ImageCaptureCore through the Swift helper. V: every MTP run (peek at 28.6 MB/s, the 1,119 s run, R1 2026-12-13) | WPD (the Windows MTP driver) with vendor operations through `WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITH_DATA_TO_READ` and its siblings. I: Microsoft documents these for vendor operations; U: whether WPD passes 0x9484/0x9487 and 2 MiB reads for the E-PM2, and the rate | libusb on the camera's interface. I: distributions' libmtp udev rules give the logged-in user access to MTP devices (`uaccess`); U: whether 0x07B4:0x012F is matched (by the rules or `mtp-probe`), and whether gvfs or KDE's MTP service holds the interface and must let go |
| Helper | Swift helper, built today with Xcode tools; a release ships it built and signed (gap S2) | a small WPD helper (C# or C++), shipped built | none: pyusb in the release (libusb bundled) |
| Video to OBS | Media Source or Browser source on `http://127.0.0.1:PORT/webcam/stream.mjpg`, the same on all three. V: served to `curl` and counted in R1; U: OBS itself showing it (the POC's Browser source stayed black once) | same | same |
| A camera device Zoom and Meet list | CoreMediaIO camera extension in the signed app (as Mark One for the E-M5). I: the user allows it once in System Settings; U: whether that asks for an admin password | Media Foundation virtual camera, `MFCreateVirtualCamera`, Windows 11 only. I: a session-lifetime camera needs no admin, a system-wide one does | v4l2loopback: a kernel module, so loading it needs admin. V (it is a kernel module). No admin-free device known; OBS's own virtual camera uses the same module |
| Through OBS Virtual Camera | I: OBS installs a camera extension on first use, approved once by the user | I: OBS registers its camera at install (the OBS installer runs as admin) | needs v4l2loopback (admin) |

Smallest probe per system:

- macOS, camera device: build Apple's camera-extension template signed with the owner's Developer ID, activate it,
  and note every prompt (admin password or not). No camera needed.
- Windows: a 50-line helper that opens the E-PM2 in MTP through WPD and sends 0x9484 peek (1 KiB, then 2 MiB) on
  usb-tools-6; record the answers and the rate. Then `MFCreateVirtualCamera` with session lifetime from a normal
  account, noting any prompt.
- Linux: plug the camera in MTP, `ls -l` its `/dev/bus/usb` node (is it the user's?), then open and claim the
  interface with pyusb as the user and send one peek; if the claim fails, see which process holds it.

### Host layers

| Layer | Module | Holds | Never holds |
|---|---|---|---|
| 0 link | `camlink` | `Link` protocol: `transact(op, params, out) -> Reply`, `close()`; `PtpError` | checks, waits |
| 0 link, macOS | `macptp` | `AgentLink` (frames sent over the agent's socket), `agent_install/uninstall/status` | checks |
| 1 primitives | `camprim` | One typed function per firmware op and per allow-listed shell line it sends; typed memory words. Its only checks are the allow list and never-send list (`camshell.Guard`, `data/cam/allow.json`) and vendor-op parameter ranges | camera-state checks, waits |
| 2 recipes | `camrecipes` | `Cam` context (link, clock, wait, say); all camera-state checks before actions; all waits; typed `CameraStateError` subclasses carrying the words read and the fix | HTTP, decoding |
| 3 feature | `camwebcam`, `cli` | Session loop, frame reader, restarts, reconnect, decoder, HTTP server, report | direct movie, photo, power, or card-write primitives (enforced by a test) |

Camera rules enforced by the recipes, with their records and corresponding recipes:

| Rule | Record | Recipe |
|---|---|---|
| Press the movie key only in GUI state 0x5100 or 0x5300 | V: pressing it on the USB screen froze the camera, log-2 | `start_recording` raises `NotInLiveView` |
| Start recordings with the movie key (`ui key skey 4617`), never `mov exec` | V: taking a photo during a `mov exec` recording hung the camera twice; with button start, 6 photos caused no hang (results-13) | `mov exec` is excluded from layer 1 |
| A movie can start only in media state 0xF000; 0x1001 means no card | V lab; V camera (0xF000) | `start_recording` raises `CardNotReady` |
| Send nothing except peek while the card is being written (word 0xA02B0D08 is 1) | V camera, log-6 and the mediaflag probe | `wait_card_idle` before every shell line |
| After a shot (0x5302), one movie-key press returns to 0x5300 | V camera, results-13 run 1 | `return_to_live_view` |
| Restart recording before the muxer reaches its limit: at 600 s | V: recording self-stopped at 780 s in one run; reached 1,119 s with a 600 s restart (log-5) | `camwebcam` schedule |
| The camera cannot be powered off while the cable is connected; `sdk api A02` is never sent | V camera, POWEROFF.md | never-send list |
| End a session with live 0x200 | V camera, log-5 | `end_session` |
| Each new recording resets frame numbering to 1 | V camera, log-5 runseg | frame reader |

## 3. Foundation

The foundation is shared with tethering on `rebuild/camera-foundation` (worktree `.worktrees/camera-foundation`).
The tethering session created that worktree first and builds F2 to F6 there
(`experiments/2026-12-13-tether-rebuild/` on `rebuild/tether`), so this rebuild does not duplicate them. It uses their
interfaces: `camlink.Transport` (peek, live, shell, read, events, close), `camprim.gui_state`, `media_writing`,
`live`, `ui_key`, `free_bytes`, `object_handles`, `object_info`, and `camrecipes.Cam`, `CameraStateError`,
`NotInLiveView`, `CardBusy`, `wait_card_idle`.

| Item | Why it is needed first | Who |
|---|---|---|
| F1 usb-tools-6 firmware (generator, spec, build description, log dictionary) | The camera runs need a build the repository can make and check | done (owner decision): `aa0fa172`; `build make usb-tools-6` gives c0754e2f (Disable IBIS) and 72b6d3ac (standard), the flashed sha256s; boot-test and update-path-test pass on both |
| F2 `camlink`, F3 `macptp` and `ptp_helper.swift` | The only no-root transport | tethering session |
| F4 `camprim`, F5 `camrecipes` | Layers 1 and 2 | layer 1 checks only the allow-list and the never-send list, layer 0 none (owner decision; tethering session, `4d341ad6`). One typed primitive per allowed line, DeleteObject, coverage test: webcam session, `85283410` (owner decision); `camprim.py` is the webcam session's until it reports done |
| F6 fake camera, golden transcripts | Tests follow camera records | tethering session (`cli/tests/fakecam.py`); the webcam's encoder fake is `cli/tests/fake_encoder.py` |
| F7 `camprim.Key.MOVIE = 4617` | The movie key is the only way the webcam starts a recording | webcam, one commit on the foundation |
| F8 the helper's hello (USB product id) kept on the transport | W2 reads it | done, `e32c3789` |

Webcam-only layers live in their own modules, so the two features do not edit the same file: `cammovie` (layer 1
words of the encoder and the card, layer 2 `MovieRecorder`) and `camwebcam` (layer 3).

Left unchanged: `camshell.py` (its Guard and allow list are reused; its Storage session stays for `camera run`) and
`data/cam/allow.json` (the webcam sends `ui key skey 4617/256/257` and `pwr level`, both allowed). Layer 1 covers
only the lines the two features send (open question 1).

## 4. Test plan, emulator and fake camera

One command runs the webcam's checks: `uv run python -m unittest test_camwebcam test_cammovie test_camlayers` from
`cli/tests` (pass: exit 0); the whole suite is `uv run python -m unittest discover -s cli/tests`. The firmware is not
changed, so no hook check applies; when usb-tools-6 comes into the repository (F1), `gen/run.sh --check` and
`uv run epm2mod build check usb-tools-6` with and without `--disable-ibis` must exit 0.

| Requirement or rule | Test (module.Class.method) | Pass criterion |
|---|---|---|
| W1 | `test_camwebcam.NoAdmin.test_no_sudo` | no `sudo` in the webcam module |
| W3 | `test_camwebcam.Stream.test_counts` | fake encoder at 29.97 fps for 20 s: served above 29.5 fps, 0 missed, 1920 x 1080 |
| W4 | `test_camwebcam.Stream.test_no_restart_once_lifted`, `.test_restart_gap` | the limit lifted after the start, no restart in 30 s past the stock limit; on a firmware without nolimit, the fallback restart's gap at most 1.45 s |
| W8 | `test_camwebcam.Stream.test_end`, `test_cammovie.Session.test_golden` | ends with finish then close; transcript ends with the stop press, live 0x200, close; switch word 0 |
| W5 | `test_cammovie.Session.test_golden` | skipped writes above 0, switch word 0 after live 0x200 |
| W7 | `test_camwebcam.Http.test_early_client`, `.test_page` | a client connected before frame 1 gets it as one `image/jpeg` part; `/` holds only the stream |
| W9 | `test_camwebcam.Stream.test_delay` | median served minus seen at most 50 ms |
| W10 | `test_camwebcam.Stream.test_reconnect` | 5 s without camera: one reconnect, a second start, frames after it |
| W11 | `test_cammovie.Refusals.*`, `test_camwebcam.Stream.test_first_start_fails` | one error class per cause (no live view, no card, low battery, old firmware); no movie key sent |
| W12 | `test_camwebcam.Decode.test_width` (skipped without PyAV) | a 1920 x 1080 stream at width 1280 gives 1280 x 720 JPEGs |
| W13 | `test_camwebcam.Stream.test_resume` | the camera ends the recording: the run calls resume |
| W14 | `test_camwebcam.Stream.test_lines`, `test_cammovie.Session.test_lines` | a timed line for start, restart, reconnect, camera left, end, each key and live 0x200 |
| Movie key only in 0x5100/0x5300 | `test_cammovie.Refusals.test_not_live_view` | NotInLiveView, no key sent |
| 0x5302 to 0x5300 by one press | `test_cammovie.Live.test_after_shot` | one press to leave, one to start; recording runs |
| An ignored start press gets one more | `test_cammovie.Session.test_second_press` | recording runs, the line says "again" |
| A new recording renumbers frames | `test_camwebcam.Reader.test_new_recording`, `.test_reconnect` | frame 1 of the new recording is served; stale frames are not |
| Layer boundary | `test_camwebcam.Boundary.test_no_actions` | `camwebcam` holds no primitive, recipe, key, live or shell call |
| The verdicts | `test_camwebcam.Verdicts.*` | a good report passes all; a long gap, a card write and Storage mode fail W4, W5, W2 |
| Golden transcript | `test_cammovie.Session.test_golden` | equals `cli/tests/golden/webcam-transcripts.json` |

Story checks for the app (W16): `flow.test.ts` drives the Webcam reducer through every state; `App.test.tsx`
renders each state; screenshots of each state at desktop and phone width go to a blind reviewer with a novice
persona and tasks ("start the webcam and get it into OBS", "the cable came out, get the picture back", "stop it"),
round after round, until no blocker or major finding remains (the owner's review loop).

## 5. Test plan, in the camera

The owner handles only the physical actions a program cannot perform: plugging the cable, flipping the power switch, pulling the battery, and pressing the shutter. Everything else is run by the CLI on the owner's Mac (`ssh USER@HOST`, checkout `/path/to/buildtest`). Plug-in sequence, every time: camera off, plug in the cable, switch the camera on. Firmware: usb-tools-6 Disable IBIS (`c0754e2f4027649bb96e5c5db18f74ef34248bade6f79d7ffbcc3d4626cdfbdb`). Before R1, the CLI checks the build label; flashing is needed only if it does not read 2027.01.29.

Results go into one camera-log entry, `docs/camera-log/YYYY-MM-DD-webcam-1.md`, with one row per run plus one line per file tested by the run, following the format in `docs/camera-log/README.md` (branch `ci/camera-evidence`):
`Tested: experiments/2026-12-13-webcam-rebuild/check.py SHA256 PASS run R1 commit ABC`.

**R1, the long run (W1 to W5, W7 to W9, W14).** Owner: camera off, plug in, switch on. Then the CLI runs:

1. `uv run epm2mod camera webcam --seconds 1100 --report r1.json`, with `curl -s -m 30 -o /dev/null http://127.0.0.1:8484/stream.mjpg` alongside as a second client. The command sets Debug Log On at the start (setting 447 over the cable) and writes the user's value back at the end; at the session start it deletes every 0-byte MOV of earlier sessions.
2. `uv run python experiments/2026-12-13-webcam-rebuild/check.py r1.json`.

Pass: `check.py` prints PASS for W2, W3, W4, W5, W7, W8, W9, and the W14 host lines, and exits 0. The CLI then reads EPM2LOG.BIN over MTP and decodes it with `uv run epm2mod log decode` (U: GetObject of the log file over MTP; if it fails, this one check needs the card in the Mac). Pass (W14): all three firmware events appear, and `usb_session_close` has a value above 1.

**R2, recovery and movies (W6, W10, W13).** The run script `experiments/2026-12-13-webcam-rebuild/r2.py r2.json`
drives the webcam session in-process, prints each hand step as a prompt, waits for Enter and records the time. Hand
steps, in order:

1. Camera off, plug the cable in, switch the camera on. The script starts the stream.
2. "Press the shutter button fully once." Pass (W13): peek answers within 10 s; the stream is back within 5 s.
3. "Pull the cable. Switch the camera off, plug the cable in, switch it on." Pass (W10): the stream is back within
   20 s of the reconnection, writes off again.
4. The script ends the session (case a). "Pull the cable. Press the movie button, wait 10 s, press it again."
5. "Switch the camera off, plug the cable in, switch it on." The script starts a session. "Pull the cable (case b).
   Press the movie button, wait 10 s, press it again."
6. "Switch the camera off, plug the cable in, switch it on." The script starts a session. "Pull the battery (case c)
   and the cable. Put the battery back, switch the camera on, press the movie button, wait 10 s, press it again."
7. "Switch the camera off, plug the cable in, switch it on." The script lists the card over MTP.

Pass (W6): `check.py r2.json` finds three new MOV files, from steps 4, 5 and 6, each larger than 1,000,000 bytes.

**R3, a whole meeting (S2, S4, W16, W19).** On mains power. Owner: camera off, plug in, switch on. The CLI opens
the app's server and presses Start through `POST /api/webcam`, reads the stream for 3,600 s, then Stop, and judges
the report with `check.py --seconds 3600`.

**R4, Zoom and Meet (S1, W15).** Only after the owner decides the camera device: OBS Virtual Camera or our own
extension.

## 6. Build status

Built on `rebuild/webcam` (local): `cammovie.py`, `camwebcam.py`, the `camera webcam` command, the `webcam` extra
(PyAV), `cli/tests/fake_encoder.py`, `test_cammovie.py`, `test_camwebcam.py`, the golden transcript
`cli/tests/golden/webcam-transcripts.json`, and the run scripts `check.py` and `r2.py`. The branch is rebased on the
foundation (with F7 and F8 committed there); the whole suite passes (598 tests, 24 skipped), black and mypy --strict
are clean.

## 7. Open questions

Decided by the owner (2026-12-13): the firmware is in the repository (F1); checks are in layer 1 (allow-list only)
and layer 2 (state), none in layer 0; layer 1 has one primitive per allowed line; the empty-MOV cleanup runs at the
start of every writes-off session; Debug Log is set over the cable, never by hand; the agent is already installed on
the owner's Mac.

1. Physical shutter press during a button-started stream (W13): not yet measured (U); R2 settles it.
2. Reading EPM2LOG.BIN over MTP for W14's firmware events (U).
3. Release item, out of scope now: a shipped, signed helper, so a release needs no Xcode tools (the POC's
   `release/mac` scripts; the hardened-runtime helper has not reached a camera, U).
4. The 9 screen-grab lines of the allow-list have no layer 1 primitive: the guard lets only card runner scripts send
   them, never the cable.

## 8. Decision on the muxer tables (2026-12-13)

The long run on webcam-2 recorded 2,402 s with the frame limit lifted and no other change: the muxer's sample table
(53,947 frames, about 1,800 s) did not end it. webcam-3's add-sample hooks are therefore not needed; webcam-2 is the
build to pin, and webcam-3 stays only as a record (its lab scripts and RECORDING-END.md sections 7 and 8). Why the
table does not cap is in RECORDING-END.md section 9.

## 9. The photo pause during a stream (2026-12-13)

A photo during the stream pauses the picture for about 4 s, and W13 allows 5 s. The pause runs from the photo's
request to the next recording's first frame. On the camera (T3 at 47493d75, 2026-12-13) it was 4.08 s and 4.23 s.
The first photo, step by step from the run log's times:

| Step | Time | Why it cannot be shorter |
|---|---|---|
| Shutter key levels (half, full, release, release) | 0.75 s | 0.25 s between levels, as in the proven photos (camera 2026-12-12) |
| Card idle read twice, then the movie key to leave the shot screen (0.5 s hold) | 0.73 s | In the shot screen a start press only returns to live view (results-13 run 1) |
| The camera's save, until live view is back | 1.65 s | The camera's own time; the stream sends only peeks, and the tether nothing (objsync during a save froze the camera, camera log usb-tools-6) |
| Start key (0.5 s hold) and the first new frame | 0.95 s | The movie key's hold, then the encoder's first frame 0.37 s after the release |

From the full press to live view is 2.88 s of camera time. The first T3 run (55e8c2f6) pressed the movie key to end
the recording before the shutter. That made the pauses 4.51 s and 4.40 s, because of the key's 0.5 s hold and the
wait for live view after it. 47493d75 presses the shutter during the recording, and the photo ends the recording. The
POC paused 3.77 s and 3.76 s with tethering (its run log of 2026-12-13 at 9f055d37), and 3.23 s and 3.61 s without it
(POC results, run 1).

Unknown: the card's write flag read 0 twice within 0.23 s of the last shutter level, though it read 1 for 1.24 s
after a full press on 2026-12-12 (tether design note). The smallest probe: log the flag at each poll during T3's photo.

## 10. The Webcam screen in the shipped app (2026-12-13)

The installer app's Webcam screen runs `camwebcam.Controller` in the app's own server, with the release folder's
allow-list and a pinned PyAV that the app installs into the folder on the first start (hashes checked by uv). The OBS
address is fixed (`http://127.0.0.1:8484/stream.mjpg`, Browser Source `http://127.0.0.1:8484/`), so OBS needs no new
setup after a restart of the app. Closing the app ends the camera session, so Debug Log, the brightness and Rec View
come back. A camera whose build label is not a webcam build gets one sentence that says what to install.

UX review loop: five rounds of a blind reviewer (screenshots of every state from `e2e/webcam.spec.ts`, novice persona,
tasks A to E). Round 1: 5 majors; round 2: 5; round 3: 4; round 4: 5; round 5: 0 blockers, 0 majors, 14 minors.

Camera run A1 (`appcheck.sh DMG`): the shipped disk image, no hands. Not yet run.

## 11. The camera device for Zoom, Meet and FaceTime (2026-12-13)

Owner's goal (2026-12-13): Zoom, Meet, FaceTime and OBS list "EPM2Mod E-PM2" as a camera, fed by the existing
1080p30 stream, with no sudo; one approval in System Settings is the only extra step. macOS only. Branch
`feat/camera-extension`.

### 11.1 Stories

| Story | I expect | Checks |
|---|---|---|
| C1 | I install the EPM2Mod Camera app, allow it once in System Settings, and from then on "EPM2Mod E-PM2" is in the camera list of every app. | W21, W25, W26 |
| C2 | When I pick it while the webcam runs, I see my camera's picture, sharp and smooth, with no visible delay. | W22, W23 |
| C3 | When I pick it before I start the webcam, the picture comes by itself when the webcam starts. | W24 |
| C4 | I never type a password or a Terminal command to set it up. | W26 |
| C5 | I can remove it as easily as I added it. | W27 |

C4 is not met yet: this first build is activated with one Terminal command (a button in the app comes later), and
whether the approval asks for the administrator's password is U.

### 11.2 Design

| Part | What it is | Where |
|---|---|---|
| EPM2Mod Camera.app | A small app (no window) that sends `OSSystemExtensionRequest` activate or deactivate and prints the result | `release/mac/camera-extension/app` |
| The camera extension | A CoreMediaIO camera extension after Apple's template: one device "EPM2Mod E-PM2", one 1920 x 1080 BGRA stream at 30 fps, a fixed device ID so apps remember the choice | `release/mac/camera-extension/extension` |
| Frame path | While an app streams from the device, the extension reads `http://127.0.0.1:8484/stream.mjpg` (TCP client, Network framework), splits the parts by their Content-Length, decodes each JPEG with ImageIO into a pooled pixel buffer, and sends it with the host time its last byte arrived. It reconnects 1 s after the stream ends or is missing | `extension/MJPEG.swift` |
| Build | `build.sh`: swiftc, universal (arm64 and x86_64), macOS 13+; ad hoc, or Developer ID with two provisioning profiles, hardened runtime and notarization | `release/mac/camera-extension/build.sh` |
| CI | `.github/workflows/camera-extension.yml`: the ad hoc build and the reader check on every push; signing and notarization in the `release` environment when asked | |

Why the extension reads the HTTP stream, not a sink stream or a shared IOSurface: the Python side is unchanged and
already serves this stream to OBS and `curl` (W7, V); no second user process is needed. A sink stream needs a Swift
client in the user's session that decodes the same stream and pushes buffers through the CMIO C API, which is one more
process to start, keep running and test. The extension starts reading only when an app starts the camera and stops
when the last app stops, so it costs nothing while unused. The cost: the extension's sandbox must allow a TCP
connection to 127.0.0.1. I: Apple's developer forum threads show camera extensions refused only when they *listen*
(network-bind); outgoing connections are allowed with `com.apple.security.network.client`. If the camera test shows
the connection refused, the fallback is the sink stream of Apple's sample "Creating a camera extension with Core Media
I/O", fed by a small client.

Signing (I, from Apple's developer forums for Developer ID system extensions): `com.apple.developer.system-extension.install`
is a restricted entitlement, so the app and the extension each need a Developer ID provisioning profile embedded, and
the app must be notarized. The repository's secrets have the certificate and the notarization login but no profiles
(V: `gh secret list --env release`, 2026-12-13). The `release` environment admits only `main` and `v*` tags (V:
its branch policies), so the branch cannot sign until the owner admits it.

Out of scope here: the button in the installer app (S2) and moving the extension into EPM2Mod.app. I: moving it
changes the extension's bundle ID, so users approve once more.

### 11.3 Checks

| Id | The user gets | Measure and threshold | Where |
|---|---|---|---|
| W21 | The camera is listed | `systemextensionsctl list` shows `io.github.cfu288.epm2mod.camera.extension` `[activated enabled]`; `system_profiler SPCameraDataType` lists "EPM2Mod E-PM2"; `capture-check` lists it | Mac |
| W22 | 1080p at 30 fps in the app | `capture-check 60`: every frame 1920 x 1080, at least 29 fps, no gap over 0.5 s | fake (reader check), Mac |
| W23 | No visible delay added | `capture-check`: median from a frame's arrival in the extension to the app at most 50 ms; reader check: median decode at most 33 ms | fake, Mac |
| W24 | The picture comes by itself | The reader starts 3 s before the stream: first frame at most 2 s after the stream's start command (Python's start and the reader's 1 s retry) | fake |
| W25 | Every app lists it | FaceTime, Zoom, Meet (in Chrome or Safari) and OBS list "EPM2Mod E-PM2" and show the picture | Mac, screenshots |
| W26 | One approval only | Every prompt from copying the app to the first picture is written down; pass: one System Settings switch and no password | Mac |
| W27 | Removal | `epm2mod-camera deactivate` exits 0; then W21's two listings no longer show it | Mac |
| W28 | Logs for every decision | `log show --predicate 'subsystem == "io.github.cfu288.epm2mod.camera"'` has the start, each stream start and stop, connected or no stream, and every 300th frame with the rate | Mac |

### 11.4 Test plan, no camera (CI)

`.github/workflows/camera-extension.yml` on macos-15, every push of the branch:

| Check | Command | Pass |
|---|---|---|
| Builds universal, signed ad hoc, entitlements as designed | `release/mac/camera-extension/build.sh OUT` | exit 0; `lipo -verify_arch` and `codesign --verify --strict --deep` inside it |
| W22, W23, W24 on a stream in the webcam's format | `reader-check make-jpeg` a 1920 x 1080 noise JPEG (about 0.9 MB); `checks/fake-stream.py` (Apple's Python 3.9) serves it in `camwebcam.send_mjpeg`'s format at 30 fps, started 3 s after `reader-check read 20 5` | exit 0: first frame by 5 s, at least 29 fps, only 1920 x 1080 buffers, no gap over 0.5 s, median decode at most 33 ms |
| Signed build (when asked) | the `sign` job | notarization Accepted, `stapler staple`, `spctl --assess` passes, and the signed app starts (proves macOS accepts the profiles) |

Measured 2026-12-13 on the owner's Mac (macOS 15.7.1, arm64; built in a temporary folder, nothing installed, folder
deleted): all four Swift programs compile with no warning; the reader check passed against a stdlib server of the same
format (first frame 0.01 s after the server started, 356 frames at 30.00 fps, longest gap 0.044 s, median decode
15.8 ms). CI run 49145474360 on macos-15 passed: first frame 1.31 s after the stream's start command, 472 frames at
29.88 fps, longest gap 0.109 s, median decode 19.9 ms.

A finding on the way (V, 2026-12-13): on macOS 15, run from ssh or a CI step, a server in a non-Apple Python
(Homebrew's 3.14 on the owner's Mac, ad hoc signed; GitHub's 3.12.10 on macos-15, CI run 49145214234) accepted no
connection from another process: `curl -m 2` timed out, while the same five-line server in Apple's `/usr/bin/python3`
answered at once. The firewall on the owner's Mac is off (`socketfilterfw --getglobalstate`). Cause U. So the CI
check serves with Apple's Python, in a copy of `send_mjpeg`'s format, since `camwebcam` needs Python 3.10. R1 counted
frames served to `curl` from `camera webcam` on the owner's Mac, so the launch context may matter; M1 step 5 shows
whether the extension reaches it.

What CI cannot test: activation needs a user's approval, which a CI Mac cannot give.

### 11.5 Test plan, on the Mac

Once, by the owner (in the Apple Developer account, then GitHub):

1. Certificates, IDs & Profiles > Identifiers: add App ID `io.github.cfu288.epm2mod.camera` with the System
   Extension capability, and App ID `io.github.cfu288.epm2mod.camera.extension`.
2. Profiles: add a Developer ID profile for each, with the Developer ID Application certificate of the release
   secrets. Download both.
3. `base64 -i APP.provisionprofile | gh secret set MAC_CAMERA_APP_PROFILE --env release`, and the same for the
   extension's as `MAC_CAMERA_EXT_PROFILE`.
4. Admit the branch to the signing environment, and turn on signing for pushes:
   `gh api -X POST repos/cfu288/EPM2Mod/environments/release/deployment-branch-policies -f name=feat/camera-extension -f type=branch`
   and `gh variable set CAMERA_SIGN --body true`.

Then the signed zip is copied to the Mac, and the run, M1, goes (hand steps marked "Owner"):

1. Owner: `ditto -x -k ~/Downloads/EPM2Mod-Camera.zip /Applications`
2. Owner: `"/Applications/EPM2Mod Camera.app/Contents/MacOS/epm2mod-camera" activate`. When it prints "Allow the
   camera", open System Settings > General > Login Items & Extensions > Camera Extensions (the i button), and turn on
   EPM2Mod Camera. Write down every window and whether it asks for a password or Touch ID (W26). Pass: it prints
   "done".
3. CLI over ssh: `systemextensionsctl list | grep epm2mod` and `system_profiler SPCameraDataType | grep -A3 "EPM2Mod E-PM2"` (W21).
4. Owner: camera off, plug the cable in, switch the camera on. CLI: `uv run epm2mod camera webcam --report m1.json`.
5. Owner, in Terminal: `"/Applications/EPM2Mod Camera.app/Contents/MacOS/capture-check" 60` (macOS asks once to
   let Terminal use the camera: this test tool only). Pass: exit 0 (W22, W23).
6. Owner: pick "EPM2Mod E-PM2" in FaceTime (Video menu), Zoom (Settings > Video > Camera), Meet (the camera menu
   before joining), and OBS (a Video Capture Device source); a screenshot of each (W25).
7. CLI: Ctrl-C the webcam; start `capture-check 30` first, then the webcam 5 s later: frames arrive (C3 on the device).
8. CLI: `log show --last 15m --predicate 'subsystem == "io.github.cfu288.epm2mod.camera"'` (W28).
9. Owner: `"/Applications/EPM2Mod Camera.app/Contents/MacOS/epm2mod-camera" deactivate`, then step 3 again shows
   nothing (W27).

`Tested:` lines go into `docs/camera-log/YYYY-MM-DD-camera-extension-1.md`, one per check, with the zip's sha256.

### 11.6 Unknowns

| Unknown | Smallest probe |
|---|---|
| Whether the approval asks for the administrator's password (W26) | M1 step 2 |
| Whether the extension reaches the server of `camera webcam` (a non-Apple Python; see 11.4's finding) | M1 step 5 with `curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8484/stream.mjpg` alongside |
| Whether the sandboxed extension may connect to 127.0.0.1 | M1 step 5; if refused, the log line "no stream (...)" names it and the sink stream replaces the HTTP reader |
| Whether one Developer ID profile per bundle is enough, and whether the team-prefixed app group needs to be in the profile on macOS 15 | the `sign` job's start of the signed app, then M1 step 2 |
| Whether the activation works from an app started in Terminal (no app window) | M1 step 2; else `open -a "EPM2Mod Camera"` |
| What apps show while no stream runs (I: black, no frames) | M1 step 7 |
| Copying to /Applications as a standard (non-admin) user asks for a password (I) | not needed for the owner; a release question |

## 12. The camera for calls in the shipped app (2026-12-13)

The probe of section 11 passed on the owner's Mac (coordinator's run, 2026-12-13): macOS listed "EPM2Mod E-PM2";
`capture-check 60` received only 1920 x 1080 frames, 1,764 frames at 30.41 fps, longest gap 0.226 s, delay median
15.6 ms and 95th percentile 19.7 ms; the sandboxed extension reached 127.0.0.1. Now the extension ships inside
EPM2Mod.app, with a switch on the Webcam screen.

### 12.1 Stories

| Story | I expect | Checks |
|---|---|---|
| C6 | On the Webcam screen I check one box, allow it once in System Settings with the page guiding me, and every call app lists "EPM2Mod E-PM2". | W29, W30, W33 |
| C7 | The page tells me what the camera is doing: off, waiting for my approval, on, or what went wrong and what to do. | W30, W33 |
| C8 | If I opened EPM2Mod from the disk image, the page tells me to move it to Applications first. | W30, W33 |
| C9 | I uncheck the box, and the camera leaves my call apps. | W29, W32 |
| C10 | The page says whether my call or OBS receives the picture. | W31 |

### 12.2 Design

| Part | Choice | Why |
|---|---|---|
| Who asks macOS | EPM2Mod.app's own program (`release/mac/camera-extension/app/main.swift`) replaces the AppleScript applet: with no arguments it starts launch.sh as the applet did; `EPM2Mod camera activate` or `deactivate` sends the request | macOS takes an activation only from the app that holds the extension in `Contents/Library/SystemExtensions`, and a restricted entitlement is valid only on a bundle's main program with its profile (I, Apple's forums). A nested helper app was not chosen: the app must be in /Applications, and products ship such helpers at the top of /Applications (I) |
| Its state | `camdevice.Device` reads `systemextensionsctl list` (no admin rights; V, the format on the owner's Mac) and the program's exit | No private API; the listing names the state macOS shows |
| Server | `GET/POST /api/camera-device` (on, off, settings) in `serve.py`; launch.sh exports `EPM2MOD_APP` | The page talks to the server only |
| Who receives | `camwebcam` counts the extension (its User-Agent) as `calls`, not as OBS `viewers` | Before, a call counted as OBS |
| Page | Step 1 "For Zoom, Meet or FaceTime, do this once" with a checkbox (role switch), the approval steps by macOS version (15+: Login Items & Extensions > Camera Extensions, V from the listing's own header; 13 and 14: Privacy & Security > Allow, I), Open System Settings, a sentence per state, OBS behind "For OBS Studio". On macOS 12 or outside the app, the screen is as before | |
| Signing | `make-dmg.sh` compiles with `camera-extension/build.sh`, signs the extension, then the app with `system-extension.install`, embeds both profiles, and starts the signed program once; it refuses to sign without both profiles | A release without them would ship a broken switch |
| Bundle ID | The extension keeps `io.github.cfu288.epm2mod.camera.extension` (prefixed by the app's `io.github.cfu288.epm2mod`); the app needs a new Developer ID profile with System Extension (secret `MAC_APP_PROFILE`) | The probe's profile is for `...camera` |
| Version | The extension's version is the release's date | macOS replaces an active extension only for another version: two dev builds of one day do not replace each other |

### 12.3 Checks

| Id | The user gets | Measure and threshold | Where |
|---|---|---|---|
| W29 | The switch drives macOS | `test_camdevice`: off, turning-on, waiting, on; turning-off, off; a refusal shows the program's line; exit 3 is not an error; a second press sends nothing; outside /Applications nothing is sent; no `sudo` | unit |
| W30 | Each state says the next action | `webcam.test.ts`, `Webcam.test.tsx`, `e2e/webcam.spec.ts` (screenshots `c1` to `c8` at 1280 and 390 px) | unit, e2e |
| W31 | Calls and OBS told apart | `test_webcam_app.Server`: a client with the extension's User-Agent counts in `calls`, not `viewers` | unit |
| W32 | The disk image holds the camera | `release/mac/check-dmg.py DMG`: program, no applet, universal, the extension's bundle, SYSX, Mach service under its app group, sandbox and network client, signature verifies; with `--signed` also Developer ID and hardened runtime on both, both profiles embedded and allowing the entitlements, Gatekeeper | CI (ad hoc), release (signed) |
| W33 | A novice finishes every task | Blind review rounds on the screenshots until no blocker or major (12.5) | review |
| W34 | It works on a Mac from the release | M2 below | Mac |

### 12.4 Test plan, no camera

| Check | Command | Pass |
|---|---|---|
| W29, W31 | `uv run python -m unittest test_camdevice test_webcam_app` in `cli/tests` | exit 0 |
| W30 | `npx vitest run` and `npx playwright test e2e/webcam.spec.ts` in `web/apps/local` | exit 0 |
| W32 | the installer workflow's dmg job: `/usr/bin/python3 release/mac/check-dmg.py dist/*.dmg` (`--signed` in a release) | exit 0 |

Measured 2026-12-13: the unit and e2e checks pass; `make-dmg.sh` on the owner's Mac (ad hoc, a stand-in zip, in a
temporary folder, deleted after) made a disk image that `check-dmg.py` passed, and its program printed its usage
(exit 2). The signed path (profiles, the signed program's start, `--signed`) runs only in a release.

### 12.5 UX review

A blind reviewer per round, with the screenshots, a novice persona and tasks A to E (Zoom in 10 minutes; from the
disk image; the approval on macOS 15 and 14; remove it; a refusal).

| Round | Blocker | Major | Minor | Fixed |
|---|---|---|---|---|
| 1 | 0 | 6 | 8 | the top line names step 3; waiting and move sentences; how to remove it; a plain sentence per macOS refusal code (I: the codes of `OSSystemExtensionError` from memory); the approval steps; one line per call app; OBS behind a summary |
| 2 | 0 | 4 | 9 | the move steps as a list; the download link and Replace; where System Settings opens; the switch first ("do this once"); check and uncheck |
| 3 | 0 | 7 | 6 | "Close EPM2Mod" (the server's quit) in the move steps; the per-app list only while live; the top line names the state of step 1; "Removed" after unchecking |
| 4 | 0 | 5 | 9 | close after the drag; "changes to On by itself"; one line for "On" |
| 5 | 0 | 5 | 10 | "check this box"; the per-app list under the status line; no OBS in the call path |
| 6 | 0 | 5 | 9 | close before Replace; the box is locked while live; a way out on macOS 15 |
| 7 | 0 | 1 | 13 | the newest download |
| 8 | 0 | 1 | 11 | quit and reopen the call app before the call |
| 9 | 0 | 3 | 9 | after Close, the page shows only the steps left |
| 10 to 14 | 0 | 2, 2, 2, 2, 1 | 9 to 15 | the closed page's order and the new tab; Meet reloads its tab; eject the old disk image; one action per approval step; download again |
| 15 | 0 | 1 | 11 | Zoom > Quit Zoom, as the menu says |
| 16 to 26 | 0 | 1 or 2 each | 10 to 13 | only step 1 while the app must move; Start waits while macOS asks for the approval; the box is hidden when only a new copy helps; trash old downloads first; eject before opening; the removal line in the status |

Not converged: from round 7 on, each round found one or two new majors, often one wording choice that the round before had asked for (the Start hint, the Meet line). Round 26's finding (Start blocked for OBS in the error state) is fixed and has had no round of its own. Open minors: the quit-and-reopen advice twice (c5, c6), the small "Keep this page open" line from the OBS screen, and the System Settings labels, which no round could check against a real Mac (M2 checks them).

### 12.6 Test plan, on the Mac (M2, after merge)

Before: the owner adds the Developer ID profile of App ID `io.github.cfu288.epm2mod` with the System Extension
capability as `MAC_APP_PROFILE` in the release environment. A release dry run from main then makes the signed disk
image (artifact `release-dmg`). The only hand step is the approval.

1. CLI: remove the probe: `"/Applications/EPM2Mod Camera.app/Contents/MacOS/epm2mod-camera" deactivate`, then
   delete that app.
2. CLI: copy EPM2Mod.app from the disk image to /Applications; open it (`open -a /Applications/EPM2Mod.app`); the
   run drives the page's calls with its token: `POST /api/camera-device {"action":"on"}`.
3. Owner: turn on EPM2Mod under System Settings > General > Login Items & Extensions > Camera Extensions; note any
   password prompt (W26).
4. CLI: `GET /api/camera-device` reads `on` within 10 s; `systemextensionsctl list` shows `[activated enabled]` with
   the release's version; `system_profiler SPCameraDataType` lists EPM2Mod E-PM2.
5. CLI: start the webcam (`POST /api/webcam`), then `capture-check 60` (compiled from
   `release/mac/camera-extension/checks/capture`): pass as W22, W23; `GET /api/webcam` shows `calls` 1 and
   `viewers` 0.
6. CLI: `POST /api/camera-device {"action":"off"}`: `off` within 10 s, and the listing no longer shows it enabled
   (note any prompt).

### 12.7 The Webcam screen: stories, settled decisions and pass criteria (2026-12-13)

After 26 open review rounds did not converge (12.5), each round now checks these criteria only. A finding is major
only if it breaks one; anything else goes to the owner as a proposed criterion.

Stories:

| Story | I expect |
|---|---|
| U1 | I use OBS only. I start the webcam and show it in OBS, and I never need the call-app box. |
| U2 | I use Zoom, Meet or FaceTime. I check one box, allow it once on my Mac with the page guiding me, start the webcam, and pick EPM2Mod E-PM2 in my call. |
| U3 | I come back another day. The box is still on; I plug in, select Start, and pick the camera in my call. |
| U4 | My camera is unplugged or in the wrong USB mode. The page says what to do, and the picture comes back. |

Settled decisions (reviewers do not reopen them):

- D1. Start works without the box: OBS needs no camera extension.
- D2. The box is independent of Start. It only installs or removes the camera for call apps.
- D3. Meet's line names the camera in Meet's camera list, not a button.
- D4. The install path is: drag to Applications, then eject the disk image, then open the installed app. It is the same on the move path (c1, c10) and the new-copy path (c8, c11). Closing the running copy comes before the eject; on the new-copy path it also comes before the drag, because the running copy is the one replaced.

Pass criteria (checked on the e2e screenshots, 1280 and 390 px):

| State | Criteria |
|---|---|
| All | P1: the status line names one next action. P2: no raw error code alone, and no "extension" or "virtual camera" on the call path, except in macOS's own labels quoted as they appear (Camera Extensions). P3: nothing on the 390 px shot is cut off. |
| c1 move | Only step 1 shows; no box, no Start. Its steps are in D4 order: drag, Close EPM2Mod, eject, open from Applications. |
| c2 off | The box is unchecked and enabled; its text says it adds a camera to call apps and that the Mac asks once. Start is enabled (D1). OBS is behind "For OBS Studio". |
| c3 waiting, macOS 15 | The box is checked. An Open System Settings button. One action per line: Login Items & Extensions, Camera Extensions, ⓘ, turn on EPM2Mod, password if asked, Done. It says the page shows On by itself, and what to do if EPM2Mod is missing. Start is enabled. |
| c4 waiting, macOS 14 | As c3, with Privacy & Security, Security and Allow. |
| c5 on | It says On, how to make an open call app see the camera, and how to remove it (uncheck). |
| c6 live, no call | The status says to choose EPM2Mod E-PM2. One line each for Zoom, Meet (D3) and FaceTime. "Keep this page open". Stop is shown. The box is locked, and the page says why. |
| c7 live, in a call | The status says the call receives the picture. Stop is shown. |
| c8 new copy needed | A plain problem sentence. Steps in D4 order: Close EPM2Mod, trash old downloads, download (Assets, .dmg), open it, drag and Replace, eject, open from Applications. Start is enabled (D1). |
| c9 removed | The status says it is removed and how to make an open call app drop it. Nothing tells her to check the box again unless she wants the camera back. |
| c10 closed, move | Only the steps left, in D4 order: drag if not done, eject, open. It says the app opens a new tab and which tab to close. |
| c11 closed, new copy | Only the steps left, in D4 order: trash, download, open, drag and Replace, eject, open. |
| Added by the owner (2026-12-13) | P4: Start looks the same in every state where it is enabled. P5: a grayed control has its reason next to it ("Back to the installer" while live). c2: step 1 says it is for Zoom, Meet or FaceTime only. c5: one short line per call app. c9: says "check the box" once. |

Task scripts (each round walks all five, from these states): A Zoom in 10 minutes (c2, c3, c5, c6, c7); B opened from the disk image (c1, c10); C the approval (c3, c4); D remove it for good (c6, c9); E a refused copy (c8, c11).

Criteria rounds (12.7): round 1 broke P1 in c2, c5, c10 and c11 (fixed); round 2 broke P1 in c9 (fixed); round 3 broke
c6's "says why" (fixed: the box keeps the call's picture). Round 3 was the last allowed round, so the c6 fix has not had
a round of its own. The proposed criteria from the three rounds went to the owner.
Confirming round (owner's added criteria): every criterion passed except c7 P1 (the status line named no action); fixed by adding "When you are done, select Stop." to it, without a further round.

Deferred until M2 passes (AGENTS.md rule 21, owner 2026-12-13), proposed criteria from the confirming round: PC1 every step starts with a verb; PC2 the camera name never breaks across lines; PC3 hint text has body size and contrast; PC4 each "check the box" once per screen; PC5 c9 lists the call apps one per line; PC6 every drag step on the c10 path ends with "If your Mac asks, select Replace."

## 13. The whole webcam flow for a first-time Mac user: stories and pass criteria (2026-12-13)

Sections 11 and 12 (on `feat/camera-extension`, draft #127) judge the Webcam screen by itself. This section judges the
whole path from "I have an E-PM2 with EPM2Mod and a cable" to unplugging it after the call. It covers the site, the
disk image, the app, the camera and OBS or the call app, and the gaps between them. It is numbered 13 so that it does
not collide with #127's sections 11 and 12. The review walks the Webcam screen of #127 (`968113ff`), because that is
the screen a release would ship.

Camera facts come from the E-PM2 manual (`manual_epm2_ENU.pdf`, pages as printed). P. 97: "Turn the camera off and
connect it to the computer. Turn on the camera. The selection screen for the USB connection is displayed. Press FG to
select [Storage]. Press Q." The screen is titled USB and lists MTP, Storage, Print and Exit. P. 73 and p. 113: USB Mode
in Custom Menu tab U (Disp/8/PC), default Auto ("Choose [Auto] to display USB mode options every time the camera is
connected"). P. 70: the Custom Menu is shown only after Setup Menu > c/# Menu Display > c Menu Display > On (default
Off, p. 112). P. 97: "Data transfer is not guaranteed ... Computers with a USB port added by means of an extension
card". Owner, 2026-12-12: the USB screen appears only when the cable is plugged in while the camera is off.

### 13.1 Stories

| Story | I expect |
|---|---|
| F1 | I read on the EPM2Mod site that my camera can be a webcam, and what I need: a Mac, the cable, and the right firmware. |
| F2 | I download EPM2Mod and install it as the site says, and it is ready for both the installer and the webcam. |
| F3 | I open EPM2Mod and find the webcam on the first screen, with no developer words. |
| F4 | Before I plug anything in, I know whether my camera's firmware can do the webcam, and if not, EPM2Mod puts the right firmware on my card. |
| F5 | I plug the camera in, the camera asks how to connect, I make the choice the page told me, and the page shows me it works. |
| F6 | I show the picture in OBS, or I pick the camera in Zoom, Meet or FaceTime. |
| F7 | During the call I know what the camera does (its screen, its battery, a photo if I press the shutter). |
| F8 | When I am done I stop, close EPM2Mod and unplug, and my camera is as before. |
| F9 | When something goes wrong (wrong choice on the camera, a dock, old firmware, another app holding the camera, EPM2Mod closed during the call, a low battery), the page says what happened and what I do next, and that works. |

### 13.2 Settled decisions (reviewers do not reopen them)

- G1. Start works without the Zoom, Meet and FaceTime box (12.7 D1); the box only adds the camera to call apps (D2).
- G2. Install is: drag EPM2Mod to Applications, eject the disk image, open EPM2Mod from Applications (12.7 D4).
- G3. macOS only this round (owner, 2026-12-13). Windows and Linux are out of scope.
- G4. The app is a page in the browser with EPM2Mod's server behind it (section 2).
- G5. The per-screen criteria of 12.7 stay as written; this section adds flow criteria.
- G6. The camera's monitor is dimmed during a session to save the battery (`cammovie._screen_off`); the page shows the
  picture instead.
- G7. The Webcam screen has no photo button; a press of the camera's shutter takes a photo and pauses the picture about
  4 s (section 9).
- G8. Which firmware a release ships is the owner's decision. The criteria judge only what the user is told and
  whether the path works.

### 13.3 Pass criteria

Each criterion is checked on the e2e screenshots (1280 and 390 px), the site page, or the server's own sentence (the
real text from `cli/src/epm2mod`, not the e2e fake's text). A finding is major only if it breaks one of them.

| Id | Step | Pass when |
|---|---|---|
| X1 | F1 site | The site names the webcam on a page a visitor reaches from the home page, with what it needs: a Mac, the USB cable, and the firmware it needs (name or date as the camera's Firmware screen shows it). |
| X2 | F2 site | The site's macOS Start step says what G2 says: drag to Applications, eject, open from Applications. It does not say that dragging is optional. |
| X3 | F2 Gatekeeper | The site or the app says what to select when macOS asks about opening an app from the internet, using macOS's own button names. |
| X4 | F3 entry | The first screen's webcam entry has no "developer", "build" or "release" words, and does not say the feature cannot work. |
| X5 | F4 firmware | Before Start, the user can learn which firmware date the webcam needs; when the camera's firmware lacks it, the sentence names a path that EPM2Mod itself offers (no build name such as webcam-2, no "flash" without the steps). |
| X6 | F5 order | The plug step names the physical order of manual p. 97 and the owner's note: camera off, cable in, camera on, then the USB screen. |
| X7 | F5 choice | The plug step names the camera's own screen and choice: on the USB screen, MTP, with the arrow pad and OK. |
| X8 | F5 no menu | The page says what to do when the USB screen does not appear (USB Mode not Auto), with the camera's menu path: Custom Menu > U > USB Mode > Auto (and how to show the Custom Menu). |
| X9 | F5 feedback | After Start the page says what the user should see on the camera, including that its monitor goes dark during the stream (G6). |
| X10 | F6 OBS | The OBS steps reach a picture with OBS's own names (Sources, +, Media Source, Local File, Input), and say what to do if it stays black. |
| X11 | F6 calls | Call apps: one line each for Zoom, Meet and FaceTime saying where to choose EPM2Mod E-PM2 (12.7 c6). |
| X12 | F7 battery | Before or during a long session the page says the camera does not charge over USB, so a long call needs a full battery or mains power. |
| X13 | F7 photo | The page says what a shutter press does during the stream (a photo, the picture pauses for a few seconds) or the press is harmless and needs no word. Passes if no criterion breaks when the user presses it. |
| X14 | F8 stop | Stop is shown while live, and the stopped state says what the call or OBS now shows. |
| X15 | F8 close | The page says how to close EPM2Mod when done, and what happens to the camera if the tab is closed while streaming. |
| X16 | F8 unplug | The page says when it is safe to unplug, and that the camera's settings come back. |
| X17 | F9 Storage | Error after the user chose Storage (or Print): the sentence says to unplug, switch off, plug in, switch on and choose MTP (the order of X6). |
| X18 | F9 dock | The no-camera sentence or the plug step names a direct cable to the Mac as the thing to try when a hub or dock is used. |
| X19 | F9 other app | When another app (Photos, Image Capture) holds the camera, the sentence names the app or the action (quit it), not only "the operation couldn't be completed". |
| X20 | F9 tab closed | Reopening EPM2Mod after the tab was closed during a session shows the running session and Stop, within one action. |
| X21 | F9 low battery | The low-battery sentence says how to charge (the camera does not charge over USB: take the battery out and use the charger) and is one sentence with one Start. |
| X22 | F9 battery dies | When the battery dies during the stream, the page does not tell the user only that the cable is out; it names the battery too. |
| X23 | F9 no card | The no-card sentence names the steps in the camera's order (unplug, off, card, then the plug step). |
| X24 | All | Every error state shows one next action that works, and no raw code, internal name (helper, ImageCaptureCore, port, build name) or "Then select Start" after an instruction that already says to start again. |

Task scripts for the reviewer rounds (each round walks all of them):

- T1 First time, OBS: from the site's home page to the picture in OBS (site text, first screen, 01, 02, 05, 06, 08).
- T2 First time, Zoom: from the disk image to a picture in Zoom (site text, 12, 01, 03, 04, 05, 06, 07).
- T3 The camera: every hand step on the camera, from the camera in a bag to the end of the call (the plug step text, the manual facts above, 05, 06, 10).
- T4 Something is wrong: each error screen (11-*, 09), say what you would do next and whether it works.
- T5 Done: stop, close EPM2Mod, unplug, and the next day start again (10, 04, the first screen).
### 13.4 The walk (2026-12-13)

Screenshots: a capture spec run against the built app of `feat/camera-extension` (`968113ff`) with a fake server
answering the real sentences of `cli/src/epm2mod` (not the e2e fake's), at 1280 and 390 px, 39 files (kept outside
the repository). Physical steps: from 13's manual quotes.

The physical steps, in order: format the card in the camera, put it in, check Firmware (Setup Menu); show the Custom
Menu if needed; check USB Mode (Custom Menu tab U) is Auto; camera off; cable straight into the Mac; camera on; on
the USB screen press up or down to MTP, press OK; the monitor then goes dark once the session starts; at the end, Stop,
then unplug (the camera switches off with the cable).

Verdicts: 7 pass (X3, X6, X10, X11, X13, X14, X20), 17 fail. My walk, round 1 and round 2 agree on every criterion,
except that round 1 failed X20 for want of a screenshot. Round 2 had the screenshot (reopened while live, then one
press shows Stop) and passed it. No code changed between rounds, so a third round was not run.

| Id | What the user sees | Why it fails | Label |
|---|---|---|---|
| X1 | No site page names the webcam, OBS, Zoom or USB | The user never learns the feature exists or what it needs | V (site source) |
| X2 | Site Start step: "Drag it to Applications if you want to keep it." | Contradicts G2; the call-app box then sends the user to the move steps (screen 12) | V |
| X4 | First screen: "It needs EPM2Mod's developer webcam firmware on the camera, which is not in a release yet." | Says the feature cannot work, in developer words | V |
| X5 | Nothing before Start names the firmware. With the release firmware (pinned `myset-panel-14`, no webcam spec): "flash the EPM2Mod build webcam-2 ..." | A build name, "flash" with no steps; Back to the installer offers only the pinned build, so there is no way forward (e2e's fake text, "install this installer's firmware", applies only when a webcam build is pinned) | V (`serve.webcam_firmware`, `cammovie.Firmware`) |
| X7 | "If the camera's screen asks how to connect, choose MTP (not Storage)." | No USB screen name, no arrow pad and OK (manual p. 97) | V |
| X8 | Nothing about USB Mode | With USB Mode on Storage or MTP the USB screen never appears; the Custom Menu is hidden by default (p. 70, p. 112) | V |
| X9 | Nothing about the camera's monitor | The session dims it and turns the backlight off; the user may think the camera froze | V (`cammovie._screen_off`) |
| X12 | Nothing about battery or mains | The camera does not charge over USB; a long call drains it | V |
| X15 | "Keep this page open during the call." only | No way to close EPM2Mod is named; a closed tab leaves the session running (the server's idle stop skips a running webcam) | V (`serve.App.idle`) |
| X16 | Stopped state says nothing about unplugging | The user does not know when it is safe, or that the settings come back | V |
| X17 | No-camera sentence: "connect it, switch it on and choose MTP on its USB screen" | After Storage the camera is already on and plugged in; without "unplug, switch off" the USB screen does not appear again | V (`ptp_helper.swift`) |
| X18 | No mention of a hub or dock | Manual p. 97 does not guarantee added USB ports | V |
| X19 | "The camera's session: The operation couldn't be completed." | No cause and no action; whether Photos or Image Capture holds the camera is U | I (text) |
| X21 | "Battery low: charge the battery, then start again. Then select Start." | No charger step; two starts | V |
| X22 | Dead battery shows "The camera is unplugged." | The battery is not named; the session reads a dead camera as a pulled cable | I (no camera run) |
| X23 | No card: "... then do step 1 again" | Step 1 is the call-app box in #127; the plug step is step 2 | V |
| X24 | "port 8484 ... (an epm2mod camera webcam in a Terminal window, for example)", "build webcam-2", "start again. Then select Start" | Internal names and a doubled action | V |

Proposals (not criteria; for the owner): a webcam page on the site with a link from the home page; a firmware line on
the Webcam screen before Start ("Needs EPM2Mod DATE: Setup Menu > Firmware"); a firmware-error button that opens the
installer with the webcam firmware chosen; on the first screen, say which USB choice is for which task (the card path
says Storage, the webcam says MTP); "No shooting live view" in plain words; the waiting state (09) also says "choose
MTP"; drop "developer build" from the Shoot tethered line; a line in the stopped state that the camera may be
unplugged and its screen settings are back; a card in the camera named in the plug step; a word about the 4 s pause
at a shutter press.

Unknowns: whether Photos or Image Capture opening on plug-in blocks the session, and the sentence the user then sees
(smallest probe: Image Capture set to open Photos, plug in, Start, read `GET /api/webcam`); what a dead battery shows
(a session run to an empty battery, reading the status line).

## 14. A webcam of any length: the muxer's sample table (2026-12-14)

The 4 h run of 2026-12-13 (the Mac app, webcam-2) ended at 1,799 s after the recording started: the camera ended the
recording (the run saw the shot screen and pressed the movie key), and the next start press did not start a new one.
1,799 s is the video sample table's capacity of 53,947 samples at 29.97 fps (RECORDING-END.md row T). The 2,402 s run of
2026-12-13 passed that point, but its host still wrote the table counts from 1,752 s on (`tables: emptied at 52155 of
53947 samples`, five times); the host's later code no longer did. So section 8's conclusion, that the table does not end
a writes-off recording, does not hold: the logs leave open whether those writes or something else let that run go on (I).
Either way the table fills while nothing is written, and that is what to change.

The fix is webcam-5: usb-tools-10's gates (section 7, webcam-3's code under a new name and label). In each track's
add-sample (video 0x7EEAE2D8, audio 0x7EEB117D) a gate runs before the capacity test, in the muxer's own call. While the
card writes are off and a session is open, a full table gets its sample and chunk counts set to 0, so it fills again
from its start, and usb_table_wrap is written. With the card writes on, the gates send nothing and add-sample answers as
stock: the code differs (each add-sample calls the gate), the answers, counts and memory do not (lab).

| Check | Result |
|---|---|
| Boot lab, video, table shrunk to 1,000 samples, 2,500 adds, card writes off and a session (`lab/longlab.mjs`) | V: every add taken, the count never passes 1,000, two wraps logged |
| The same with the card writes on | V: the 1,001st add refused with 0xAB010003, as on webcam-2 and on Olympus's firmware |
| Video gate keeps a1 (add-sample's sample record), audio gate keeps the caller's (0,sp) and mdr (`gatelab.mjs`, `audiolab.mjs`) | V lab |
| Audio add-sample past the gate | U: the emulator stops at the `udf` at 0x7EEB11EA |
| What the muxer does with tables that start again mid-recording (chunk offsets, its flush) | U: nothing reaches the card with the writes off; the camera run settles it |
| A normal movie (card writes on) | U on the camera; V lab as above |

Camera test plan, one flash of webcam-5 (Disable IBIS), plug-in order as section 5:

1. Restore journal first: start the app once (`appcheck.sh DMG 60`). Pass: the start log has three `restore:` lines for
   the values in camera-restore.json, and the file is gone after the clean end.
2. A run past the table: `appcheck.sh DMG 2400`. Pass: A1.1-A1.9 pass, the Debug Log has usb_table_wrap events near
   1,800 s, and the stream has no gap over 0.5 s around them.
3. The 4 h run: `appcheck.sh DMG 14400` into `~/usb-live/a1-4h.log`. Pass: as 2, with wraps every 1,800 s.
4. A normal movie: `moviecheck.py` (card writes on, 20 s). Pass: the MOV on the card is complete (movie verdicts).
5. Restores: after 2 and 3 the log shows Rec View, brightness and Debug Log written back and the session ended.
