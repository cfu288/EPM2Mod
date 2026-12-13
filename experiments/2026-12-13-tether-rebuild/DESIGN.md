# Tethering rebuild: design (2026-12-13)

Tethering copies every photo the camera takes during a USB session into a folder on the computer under its camera file name, whether the shutter was triggered on the camera or from the computer. This note describes the design for the rebuild from `origin/main`. The proof of concept (closed PRs #104 and #105; branches `feat/usb-live-view` and `feat/camera-api`) serves as a reference only. Another session is rebuilding the webcam stream in parallel; both share the camera layers on branch `rebuild/camera-foundation`.

Labels: **V** verified (a camera run, a lab run, or the firmware bytes, cited), **I** inferred, **U** unknown.
"POC results" refers to `experiments/2026-12-11-usb-live-view/results/camera-2026-12-13.txt` on `feat/camera-api`.
"MTP-OBJECTS" refers to `experiments/2026-12-11-usb-live-view/MTP-OBJECTS.md` on the same branch.

## 1. Requirements

### How photographers tether, and the stories

The sources are in [RESEARCH.md](RESEARCH.md). In short: photographers tether in the studio (product, food, portrait)
to check focus on a big screen, to show the client and to rate shots as they come in. The photos land in their
editor, Capture One or Lightroom, which names and files them. No editor tethers an Olympus PEN today: Lightroom's
list has no Olympus, Capture One has no plans for Olympus, and OM Capture covers only OM-1 and E-M1 bodies. For such
cameras the documented route is a small camera-control program that saves into a folder the editor watches: Capture
One's Hot Folder or Lightroom's Auto Import.

**So our tool fits in as that camera-control program:** it puts each photo into the folder the editor watches. It has
no viewer of its own.

| # | Story (first person) | Source | Checks |
|---|---|---|---|
| S1 | My E-PM2 isn't supported by Capture One or Lightroom tethering, so I point a small program at my Capture One session's Capture folder (Hot Folder) or a Lightroom Auto Import folder, and my editor does the rest. | Adobe tethered camera list; Capture One forum; Tether Tools hot folder tip | R3, R4, R15 |
| S2 | I take a photo and a few seconds later it is big on my screen in my editor, so I can check focus and show the client. | Tether Tools product and food guides; Fstoppers | R6 |
| S3 | I press the shutter on the camera, or trigger it from the computer when the camera is out of reach. | gphoto2 `--capture-tethered`; Smart Shooter in the Tether Tools tip | R1, R2 |
| S4 | Each photo arrives once and complete, JPEG and RAW as I shoot them; my editor names and files it. | Capture One Next Capture Naming; Lightroom Auto Import naming | R4, R5, R7, R8 |
| S5 | When the connection drops (cable, battery, the camera sleeping), I plug back in and carry on; nothing is lost and nothing comes twice. | Capture One troubleshooting; Tether Tools connectivity guide; Canon and Adobe forums | R8, R9, R10 |
| S6 | I install nothing that asks for an admin password, and the camera keeps working as before when I unplug it. | Capture One and Lightroom run as the user; the owner on sudo | R12, R13 |
| S7 | If I compose on the computer with live view, shooting does not break it. | Capture One Live View | R11 |

R15 is new: **the editor imports each file once, complete.** A file must appear in the folder in one step, under a
name the watcher takes only when it is whole. `save` writes `NAME.part` and renames it; whether Capture One's Hot
Folder and Lightroom's Auto Import skip `.part` files is unknown (U). Lightroom's Auto Import also needs an empty
folder and moves each file out (Adobe), so duplicates must never be judged by what is in the folder: the run's own
record of what it wrote decides (V in the code: `Watcher.taken`).

### What the owner said (session transcript)

- "tethering and live USB control would be very cool" (2026-12-10).
- "the goal was webcam first not tethering" (2026-12-12): tethering must not degrade or burden the webcam.
- The 2026-12-12 goal: "a webcam and tethering feature people can use with no sudo ... in MTP mode".
- "MTP is only accessible when the camera is off" (2026-12-12): the camera displays its USB screen only if the cable is connected while the camera is turned off. The required sequence is: turn the camera off, plug in the cable, and turn it on.
- Fix the root issue rather than adding a workaround (2026-12-12 goal note).

### The checks

Each check produces a programmatic verdict. "Fake" refers to the simulated camera used in unit tests (`cli/tests/fake_ptp_helper.py` and an in-process fake link). "Camera" refers to a run in section 6.

| # | Requirement | Measured value | Pass threshold | Where checked |
|---|---|---|---|---|
| R1 | Photos taken with the camera's shutter button land in the folder | new photos in DIR per shutter press, from the run report | each press produces its files (JPEG and ORF with RAW+JPEG set) | fake; camera T2 |
| R2 | Photos taken from the computer land in the folder (`--shoot N`) | files per computer-triggered shot | N photos, each with all of its files | fake; camera T1 |
| R3 | Camera file names are preserved; an existing file with different contents is never overwritten | file names in DIR compared against GetObjectInfo names | matching names; a name clash gets `-2`, `-3` | fake |
| R4 | Complete files | bytes written compared against the object's size | equal for every file; the `.part` file is renamed only when complete | fake; camera T1, T2 |
| R5 | JPEG, RAW, or both (`--only jpeg`, `--only raw`) | file types written | only the chosen type | fake |
| R6 | Latency | time from shutter press (computer shot) to the last file of the photo being written | at most 10 s per photo | camera T1 (the report's `latency_s`) |
| R7 | No photos from before the session | files in DIR whose name was already on the card at the start | 0 | fake; camera T1, T2 |
| R8 | No duplicates | files in DIR with equal name and size, or `-2` copies with identical bytes | 0 | fake; camera T2 (after the reconnect) |
| R9 | Nothing lost on reconnect: a photo taken while the cable was out, or during reconnect, lands afterward | photos on the card that are new since the start and missing from DIR when the command ends | 0 | fake; camera T2 |
| R10 | Never freeze the camera: objsync is sent only after the media-writing flag 0xA02B0D08 reads 0 twice in a row | the link transcript | no objsync unless the last two flag reads are both 0 | fake (transcript rule); camera T1, T2 (no freeze) |
| R11 | Works during the webcam stream; no tether traffic while the stream restarts after a photo | link calls while the stream's `flowing` event is clear | 0 calls | fake; camera T3 (blocked on the webcam rebuild) |
| R12 | No admin rights on the user path | `sudo` in the command, its help, or its guide | none | unit test over the command registry and the guide |
| R13 | Read-only card access: tethering sends no operation that writes to the card | ops sent, checked against `camlink.READ_OPS` plus the shell's shutter lines | only those | fake (transcript rule); `camprim` refuses anything else before it reaches the link |
| R14 | Logs | the run report (JSON) and, on the camera with Debug Log On, `usb_objsync` events | every objsync answer, every refusal, and every file with its time, size, and how it was found | fake (report keys); camera T1 (the report); with `--debug-log`, the `usb_objsync` events on the card (section 7) |
| R15 | The watching editor imports each photo once and complete | files Capture One's Hot Folder and Lightroom's Auto Import show, against the files written | each file once, its size equal | fake: a file appears only by rename (`test_camtether.Atomic`); desktop run D1 |

The R6 threshold comes from the POC's photo pause during a stream (3.8 s, POC results run 3 and the webcam spec), plus one poll and reading about 15 MB at 28.6 MB/s (peek rate, `macptp.py` docstring on `feat/camera-api`, V camera 2026-12-11), totaling about 5 s (I). The POC measured 6 to 9 s per photo during a stream: its tether log on the owner's Mac (`~/usb-live/tether2/tether.log`, run 2 of the POC results) has shots at 19:34:38 and 19:35:09 and their files written 19:34:44-46 and 19:35:16-18 (V POC camera run, as the coordinator read it). T1 decides R6.

## 2. Architecture

### Firmware

| Need | Build | Label |
|---|---|---|
| Our PTP session over MTP and PC shooting: 0x9487 live (1, 2, 3, 0x101, 0x102, 0x200) | usb-tools-5 and later | V camera 2026-12-12 (camera log `2026-12-12-usb-tools-5.md` on `feat/usb-live-view`) |
| Peek 0x9484 (the media-writing flag and GUI state) | usb-tools-1 and later | V camera |
| The shell over MTP (shutter keys `ui key skey 256/257`) while live holds our session | usb-tools-5 and later | V camera |
| 0x9489 objsync: adds new files on the card to the MTP object list and sends ObjectAdded for each | usb-tools-6 | V camera: POC results runs 2 and 3 (2 of 2 photos, no older ones) |
| objsync refuses (0x2019) while the flag is 1, checked at its start, before, and after the scan | usb-tools-7 | V lab (`MEDIA=1 objlab.mjs`); not flashed |
| Debug Log event `usb_objsync` (3845): answer, objects added, count | usb-tools-6 and -7 | V lab |

Measured camera facts the design respects:

- The MTP object list contains only the files present at OpenSession; a new photo appears only after objsync or a reconnect (V: camera log `2026-12-12-usb-tools-5.md`, D1; MTP-OBJECTS section 1).
- The camera does not write objects over MTP: SendObjectInfo answered 0x2005 (V: POC results run 6).
- Sending objsync while a photo was being saved froze the camera until a battery pull (V: camera log `2026-12-12-usb-tools-6.md`). The flag 0xA02B0D08 read 1 from +0.014 s to +1.255 s after a full shutter press (V: camera mflag1, 2026-12-12). Two consecutive reads of 0, 50 ms apart, mark the end of a save (the debounce length is I).
- A stale object list at startup caused the POC to download 4 old photos; running objsync before the first check fixed this (V: runs 2, 3).
- Tether reads during the stream restart after a photo extended the pause by 1.3 s and 0.9 s (V: run 3 compared to run 1); keeping tether quiet until the first frame kept pauses to 3.77 s and 3.76 s (V per the webcam spec, section 4).

**Firmware decision.** Tethering needs no new firmware. The host works on both usb-tools-6 (currently flashed) and usb-tools-7. A race condition remains on usb-tools-6 (I): a manual shutter press can start a save between the host's two 0 reads and the objsync call. usb-tools-7 closes most of this window in firmware, which is the root fix. Flashing it is run T0, offered only with the owner's agreement (one change: the guard; it is not camera-tested).

### Where the photographer meets it

From S1: the photographer works in Capture One or Lightroom, and our part is to fill the folder that it watches.
Photographers do not use Terminal, so the surface is a screen of the installer app that already ships (the Mac disk
image, and the release folder started with `start.sh` or `start.ps1` on macOS, Linux and Windows; built from
`web/apps/local`, served by `epm2mod serve`). The installer's first step links to it ("Shoot tethered"). The screen
has the folder (typed, or Choose… with the system dialog on macOS) with a hint for Capture One's Capture folder and
Lightroom's Auto Import folder, the files to keep, the steps to connect the camera, Start, and while it runs the
connection status, a photo count with the last file, Take a photo and Stop. No viewer: the editor shows the photos.
The screen's state lives in its own reducer (`tetherFlow.ts`, tests in `tetherFlow.test.ts`), as the installer's
does. The command `epm2mod camera tether DIR` stays for developers and camera runs.

A file is written in a hidden folder beside the chosen one (`.NAME.incoming`, same volume) and moved in with one
rename when complete, the usual way to feed a hot folder, so the editor never sees a part of a file (R15).

### How the app reaches the camera, per system

**Scope (owner, 2026-12-13): macOS only for this round.** The app offers the tether screen only on macOS (the
server's `available`, `serve.TETHER_AVAILABLE`); elsewhere the installer shows no link and the screen says
"Tethered shooting works on macOS only." The Windows and Linux rows below are notes for later: no probe, code path
or package for them is planned now.

The transport stays behind `camlink.Transport` (a wrap with `request`); only the wrap differs per system. No system
needs admin rights.

| System | Route | What is known | Label | Smallest probe |
|---|---|---|---|---|
| macOS | ImageCaptureCore through `ptp_helper.swift` (stdio, or the per-user agent for ssh) | peek, live, the shell, object reads and objsync over MTP: the POC camera runs | V | none |
| Windows | Windows Portable Devices with the inbox MTP driver: vendor ops through `IPortableDevice::SendCommand` with `WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE`, `..._WITH_DATA_TO_READ` (peek, GetPartialObject) and `..._WITH_DATA_TO_WRITE` (the shell line), documented by Microsoft for MTP vendor extensions | the commands exist (V, Microsoft docs); that the driver passes 0x9484 and 0x9487, which GetDeviceInfo does not list, is U; a helper is needed because Python's standard library has no COM (a small C# or C++ program, as the Swift one) | V docs; U camera | a PowerShell script with an inline C# class on any Windows PC with the camera in MTP: open the device, send GetDeviceInfo (0x1001) and peek 0x9484 of 4 bytes at 0xBE4FD096 through `..._WITH_DATA_TO_READ`; pass: 0x2001 and 2 bytes of GUI state |
| Linux | libusb on the camera's still-image interface, as gphoto2 does. Desktop distributions ship libgphoto2's udev rule, which tags interface class 06/01/01 (PTP) with `ID_GPHOTO2`, and systemd's `70-uaccess.rules` gives the logged-in user the device for `ID_GPHOTO2` (V: line 17 of `70-uaccess.rules` on Ubuntu 24.04; the libgphoto2 rule from the Debian and Arch packaging notes) | whether the E-PM2 in MTP mode shows interface class 06/01/01 is U; gvfs (GNOME) may hold the camera as ImageCaptureCore does on macOS (I, a common gphoto2 report); Python's standard library has no libusb, so the release would carry pyusb and libusb (the `usb` extra) | I | on the desktop runner, camera plugged in MTP: `lsusb -v -d 07b4:012f | grep bInterface`, `udevadm info -q property -n /dev/bus/usb/BUS/DEV | grep -E "ID_GPHOTO2|ID_MEDIA_PLAYER"`, `getfacl /dev/bus/usb/BUS/DEV`; pass: class 6/1/1 and the user in the ACL |

Windows and Linux: later, after the owner decides; their probes above are kept as notes.

### What the shipped app needs

The release zip carries `data/cam/allow.json` (named `cam_allow` in its manifest) and the macOS helper
`cli/src/epm2mod/ptp_helper`, built for arm64 and x86_64 by `release/mac/build-helper.sh` in the Installer workflow's
`helper` job (macos-15). `release package` refuses a zip without the helper (`release.MAC_HELPER`, test
`test_release.HelperTests`). `make-dmg.sh` refuses a zip without it and signs it with the Developer ID and the
hardened runtime (`release/mac/helper.entitlements`: camera and USB devices). `macptp.helper_binary` copies the
shipped helper unless Gatekeeper refuses it (quarantine without notarization), else swiftc builds it.

Release item, open: whether notarization accepts the helper with these entitlements, and whether macOS asks the user
for camera access on first use, are unknown until the next signed release builds the disk image.

### Host layers

| Layer | Module | Holds | Branch |
|---|---|---|---|
| 0, link | `camlink` (`Transport`, `PtpTransport`), `macptp` + `ptp_helper.swift` | The rootless MTP link via ImageCaptureCore. It sends what it is given and checks nothing | foundation |
| 1, primitives | `camprim` | One typed function per operation or memory word: `peek_word`, `media_writing`, `gui_state`, `live`, `objsync`, `storage_ids`, `free_bytes`, `object_handles`, `object_info`, `read_object`, `ui_key`, `events` | foundation |
| 2, recipes | `camrecipes` | `Cam`, `CameraStateError` with `CardBusy` and `NotInLiveView`; `wait_card_idle`, `take_photo` (foundation); `sync_objects` (tether) | both |
| 3, feature | `camtether`, `cli` | `Watcher` (detects new photos), `Tether` (writes them), `pull` (fetches from a server that owns the link), `camera tether DIR` | tether |

Layer 1 checks only the allow-list and the never-send list before anything reaches the link (for USB operations: peek's range, live's parameters, the read operations); it never reads camera state. Layer 2 reads whatever state it needs and raises a `CameraStateError` subclass containing the words read and what to do. Layer 3 goes through layer 2 for every action (shutter, objsync). A unit test fails if `camtether` or the CLI calls a layer-1 action (`ui_key`, `objsync`) directly.

### How the tether finds a photo

1. Startup: run `sync_objects` (wait for card idle, then objsync), then record the baseline—every (name, size) pair already on the card. Nothing in the baseline is ever downloaded (R7).
2. Polling (every 1 s): if the card's free bytes changed or an ObjectAdded event arrived, run `sync_objects` again (on 0x2019, retry on the next poll). Then read every unseen handle with GetObjectInfo. Any photo file (`.JPG`, `.ORF`) whose (name, size) is neither in the baseline nor already written is treated as new.
3. Fetch: read with GetPartialObject in 1 MiB chunks into `NAME.part`, and rename it once the written size matches (R4). If a file of the same name already exists with different bytes, keep the existing file and give the new one a `-2` suffix (R3).
4. Reconnect, bounded: at most 5 failures in a row with no good poll between, and at most 300 s waiting for the camera; then `CameraGone` ends the run with exit status 6 (when the link raises `UnavailableError`): wait for the camera, reopen the link, and restart from step 1's sync while keeping the baseline and the written set. Any photo shot while unplugged is detected as new and lands (R9); any photo already written is skipped (R8).

### With the webcam stream

Only one process can hold the camera link at a time. When the webcam's `camera live` runs, it owns the link and mounts the tether's watcher; `camera tether DIR --from URL` then pulls from it over HTTP. The webcam server exposes this contract:

- `GET /api/photos?after=N`: JSON `{"photos": [{"number", "name", "size", "found"}...]}` (`Watcher.listing`).
- `GET /api/photos/N`: the file's bytes, with header `X-File-Name` (`Watcher.fetch`).
- `POST /api/photo`: triggers one photo from the computer through the webcam's own photo recipe (which pauses and restarts the stream).

`Watcher(quiet=...)` accepts the webcam's "stream restarting" test: while it is true, polling sends nothing (R11).

### Logs

- The run report, `--report FILE` (JSON): start and end times, firmware answers for each objsync, each refusal (`CardBusy`, 0x2019), each reconnect, and per file: name, size, how it was found (`event` or `list`), shot time (for computer shots), and written time.
- On the camera with Debug Log On: `usb_objsync` (answer, added, count) and `usb_live_start` from the firmware (V lab).

## 3. Foundation work (branch `rebuild/camera-foundation`)

`origin/main` currently has only the Storage-mode shell (`camshell`: SCSI-wrapped PTP, the guard, and the allow-list), which needs root on macOS. Before building tethering:

| # | Work | Why | Shared with the webcam |
|---|---|---|---|
| F1 | `camlink`: `Transport`, `PtpTransport`, a plain link; the checks are `camprim.allowed_op` and `camprim.shell` (layer 1) | One link shared by every feature | yes |
| F2 | `macptp` + `ptp_helper.swift` + the per-user agent; `camera agent install/status/uninstall` | Rootless MTP access (R12) | yes |
| F3 | `camprim`: typed primitives for the ops and words in section 2 | Layer 1 | yes |
| F4 | `camrecipes`: `Cam`, `CameraStateError`, `CardBusy`, `NotInLiveView`, `wait_card_idle`, `take_photo` | Layer 2 rules needed by both features | yes |
| F5 | The fake helper for tests | Fake-camera testing without a Mac | yes |

Left out (not needed for tethering; the webcam adds what it needs): the Storage-mode link for live (which requires root on macOS), gather 0x9488, DeleteObject, the movie recipes, settings recipes, and `camera live`. The usb-tools specs and the generator remain on `feat/usb-live-view` until a build is pinned (working firmware stays as flashed).

## 4. What comes over from the POC, and what does not

Carried over as a guide, rewritten or trimmed: the helper frame format and `ptp_helper.swift` (camera-tested, kept as is), `HelperWrap`, the op check (moved from the link into layer 1), the dataset parsers, `wait_card_idle`, and the watcher's new-photo detection.

Not carried over: the `item` and `next` signals (`item`: ImageCaptureCore's catalog, never needed in runs 2 and 3, U; `next`: a guess at handles above the highest seen), the `Slot` class, `card_files`, the direct-recording checks (webcam only), camh264, camlive, and camh264's recorder. `wait_card_idle` no longer skips the debounce when the flag was never observed at 1: the brief's rule is two 0 reads, every time.

## 5. Test plan (a): fake camera and emulator

Run all tests with: `uv run python -m unittest discover -s cli/tests` (in the tether worktree). Each row is one test and passes when its assertion holds.

| Test | Requirement or rule | Pass criterion |
|---|---|---|
| `test_camtether.HandPress` | R1 | one shutter press on the fake adds JPG+ORF; both land in DIR |
| `test_camtether.Shoot` | R2, R6 | `--shoot 2` on the fake produces 2 photos, and the report includes `latency_s` per photo |
| `test_camtether.NameClash` | R3 | an existing file with the same name and different bytes stays untouched; the new one gets `-2` |
| `test_camtether.ShortRead` | R4 | an object returning fewer bytes than expected leaves no file and no `.part` |
| `test_camtether.Only` | R5 | `only="raw"` writes only `.ORF` |
| `test_camtether.Baseline` | R7 | photos already on the card at startup, and a stale list, are never written |
| `test_camtether.Reconnect` | R8, R9 | the link drops; a photo shot while disconnected lands once, with nothing written twice |
| `test_camtether.Freeze`, `test_camlayers.Recipes.test_idle_needs_two_zero_reads` | R10 | in the transcript, every objsync follows two 0 reads of 0xA02B0D08; a flag stuck at 1 raises `CardBusy` and sends no objsync |
| `test_camlayers.Recipes.test_photo_needs_live_view`, `test_camtether.Shoot.test_a_shot_outside_live_view_sends_no_key` | camera rule (GUI 0x5000-0x5FFF) | `take_photo` outside live view raises `NotInLiveView` and sends no key |
| `test_camtether.Quiet` | R11 | while `quiet()` is true, polling makes 0 link calls |
| `test_camtether.Pull` (not built: waits for the webcam rebuild's server) | R11 | `pull` against a local HTTP server over a `Watcher` writes the same files |
| `test_camtether.NoSudo` | R12 | no `sudo` in the tether or agent commands' examples and help |
| `test_camlayers.AllowList`, `test_camtether.ReadOnly` | R13 | layer 1 refuses ops outside its lists, peeks outside the range, unknown live parameters and never-send shell lines; the link receives nothing |
| `test_camtether.ReportKeys` | R14 | the report records every objsync answer, refusal, reconnect, and file |
| `test_camtether.Atomic` | R15 | while a file is written, the folder holds only `NAME.part`; `NAME` appears in one rename, complete |
| `test_camtether.Session` | S1, S5 | the app's run waits for the camera, takes a photo on request, stops; stop before a camera comes ends it |
| `test_serve.TetherTests` | S1, S3 | start, shoot and stop over the page's API with the made-up camera; one run at a time; wrong starts refused; Choose only on macOS |
| `web/apps/local/src/tetherFlow.test.ts` (`npm test`) | the screen | every move of the tether screen's reducer: the suggested folder, a reload during a run, a full path to start, Take a photo only when connected, Start again keeps the choices |
| `web/apps/local/src/Tether.test.tsx` | S1, S3 | the screen against a fake server: start, wait, connected, a photo counted, stop, start again; Choose fills the folder or says to type it; back to the installer |
| `web/apps/local/e2e/tether.spec.ts` (`npm run e2e`) | the screen | every state in a real browser at 1280 and 390 px, with a screenshot each, for the UX review |
| UX review | the screen | a blind reviewer with the screenshots, a novice persona and tasks, until a round reports no blocker or major |

UX review record (2026-12-13): 24 rounds, each a fresh blind reviewer with the screenshots of `e2e/tether.spec.ts`
(9 states at 1280 and 390 px), a portrait-photographer persona on a Mac and five tasks. No round found a blocker.
Rounds 22 and 24 found no major (converged); round 23's major (the way to a new folder) was fixed with a Change
folder or settings button. Minors left open from round 24: "Keeping:" could read "Files kept:", a link gap after the
folder path, the reconnect reassurance in the banner. Camera run T2 has since shown that photos taken
with the cable out arrive, and the reconnect screen says so.

The emulator has no USB host (MTP-OBJECTS section 5), so it cannot run the host code; the firmware lab checks for objsync are already recorded (`objlab.mjs`, V lab). Since no new firmware is offered, hookcheck, boot-test, and update-path-test have nothing new to check; T0 (usb-tools-7) has already passed them (camera log `2026-12-12-usb-tools-7.md`).

## 6. Test plan (b): camera runs

Each run executes a single command on the computer; the owner performs only the listed physical steps. Firmware: usb-tools-6 Disable IBIS, as flashed. The owner's hands set nothing. The camera keeps USB Mode MTP from the POC runs (setting 82 = 4, set over the cable, V: POC results run 5). `--raw-jpeg` and `--debug-log` set RAW+JPEG (settings 10 = 1, 22 = 1) and Debug Log On (447 = 1) over the cable for the run, read them back, and write the old values back at the end (`camrecipes.settings_for`). The report lists them.

Owner steps before each run: turn the camera off, plug the USB cable into the camera and the Mac, and turn the camera on. The Mac then recognizes the camera as MTP with no selection screen.

| Run | Command on the Mac (from the checkout, the agent loaded) | Owner's hands during it | Measured | Pass | Settles |
|---|---|---|---|---|---|
| T1 | `uv run epm2mod camera tether ~/tether/T1 --shoot 3 --raw-jpeg --debug-log --report ~/tether/T1.json` | none | photos and files in DIR; `latency_s` per photo; objsync answers; old photos | 3 photos, each with all its files, each size equal to GetObjectInfo's; every `latency_s` at most 10; 0 old photos; camera still responds at the end (exit 0) | R2, R4, R6, R7, R10, R13, R14 |
| T2 | `uv run epm2mod camera tether ~/tether/T2 --count 3 --raw-jpeg --debug-log --report ~/tether/T2.json` | 1. Press the shutter button. 2. Wait 15 s. 3. Unplug the cable. 4. Press ON/OFF, press the shutter button, wait for the save, press ON/OFF. 5. Plug the cable back in. 6. Press the shutter button. (Unplugging the cable switches the camera off and plugging it in switches it on, owner 2026-12-13; the photo of step 4 is on the card before the reconnect, and the new session's object list holds it) | photos in DIR; reconnects; duplicates | 3 photos, each with all its files, 1 reconnect in the report, 0 duplicates, 0 old photos, exit 0 | R1, R8, R9, R10 |
| T3 | (blocked on the webcam rebuild) `camera live` running, then `uv run epm2mod camera tether ~/tether/T3 --from http://127.0.0.1:8484 --shoot 2 --report ~/tether/T3.json` | none | same as T1, plus the stream's photo pauses | 2 photos; each pause at most 4 s (webcam spec A6) | R11 |
| D1 (desktop, no camera) | Capture One with a Session and its Hot Folder on the Capture folder, and Lightroom Classic with Auto Import on an empty folder; then `uv run python experiments/2026-12-13-tether-rebuild/scripts/hotfolder.py DIR` writes 10 photo files the way the tether does (`camtether.save`, from 1 to 30 MB, the `.part` step slowed to 2 s) | open Capture One or Lightroom and set the folder (once) | each file shows in the editor once, complete | 10 of 10, none twice, none broken | R15 |
| T0 (optional, needs the owner's agreement) | flash usb-tools-7, then T2 | as T2 | as T2 | as T2 | firmware guard |

Pass verdicts are produced programmatically: the command prints `PASS` or `FAIL` for each threshold from its report (`camtether.verdict`), and exits with code 1 on any FAIL. After each run, record the result in a camera-log entry with a `Tested:` line following the camera-log README on `ci/camera-evidence`: the run's report path, its sha256, PASS or FAIL, and the commit.

### Camera results

| Date | Run | Result | Record |
|---|---|---|---|
| 2026-12-13 | T1 at e859453e: `camera tether ~/tether/T1 --shoot 3 --raw-jpeg --debug-log --report ~/tether/T1.json`, usb-tools-6 Disable IBIS, MTP | Pass: exit 0; 3 of 3 shots landed; latency 3.44, 3.62 and 3.62 s (R6 threshold 10 s); 6 complete files; no duplicates; none of the 134 files on the card before. Gap: the report recorded the settings set (10, 22 and 447 to 1), but not that they were written back; the check "settings restored" (read back stored and current after the restore, against the values saved at the start) was added after this run, so T1 does not show it | `~/tether/T1.log` and `~/tether/T1.json` on the owner's Mac, as the coordinator reported them |
| 2026-12-13 | T2 at 603a871e: `camera tether ~/tether/T2 --count 3 --raw-jpeg --debug-log --report ~/tether/T2.json`, usb-tools-6 Disable IBIS, MTP; the owner pressed the shutter, unplugged, took a photo with the cable out, plugged back in, pressed the shutter | 3 photos landed (PC120167 before the unplug, PC120168 taken with the cable out, PC120169 after the replug), 6 complete files, no duplicates, none of the 140 files on the card before; the reconnect worked. FAIL "settings restored": 447 and 22 written back; 10 saved (5, 5) was refused after the reconnect ("value 5 for info 10 was neither seen in the lab nor read from this camera"), because the new link's guard had not seen it. Fixed in 402ec000 (the restore tells the new link's guard the values this run read at the start); fake test `test_camlayers.Settings.test_a_restore_after_a_reconnect_writes_a_value_the_lab_never_saw`. Setting 10 to be written back to 5 by hand after the run | `~/tether/T2.log` and `~/tether/T2.json` on the owner's Mac, as the coordinator reported them |

T1 settles R2, R4, R6, R7 and R13 on the camera (V). T2 settles R1, R8 and R9 (V): the photo taken with the cable out arrives after the replug, so the reconnect screen now says so. The settings restore after a reconnect waits for the next camera run. R10 has no freeze in 3 shots (V for this run). The settings
restore check runs from the next camera run on.

## 7. Open questions

| Question | Smallest probe |
|---|---|
| Does ImageCaptureCore pass ObjectAdded to the helper? (the POC runs found photos via list or event; which one is not in the results file) | T1's report: the `found` field of each file |
| Latency per photo without a stream | T1 |
| The race on usb-tools-6 between the host's idle reads and objsync | T0, or count freezes over T1 and T2 (0 expected) |
| Rootless tethering on Linux or Windows | Not built: macOS only (the PTP-NO-ROOT research on `feat/usb-live-view` outlines the routes) |
| Is EPM2LOG.BIN written when the run writes Debug Log back to Off at its end? (log-pc-off writes the log at the next start, I) | Run T1 once with the old value On, or read the card after T1 |
| Is a photo's ORF complete when the flag reads 0? | T1: compare sizes against GetObjectInfo after a later objsync |
