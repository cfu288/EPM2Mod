# Tethering in the Mac menu bar app (2026-12-31)

Design for [#194](https://github.com/cfu288/EPM2Mod/issues/194). Built on the branch `mac-tethering`. The server and the browser page are tested with a made-up camera, and the menu bar app on macOS in CI with a made-up server. Nothing has run on a Mac with the camera yet. Labels: **V** verified, **I** inferred from code, **U** unknown.

The browser page keeps setup and updates. The menu bar app gets the everyday controls of tethering, beside those of the webcam ([menu bar design](../2026-12-16-menubar/DESIGN.md)).

## 1. Stories

| Id | As a photographer, I ... |
|---|---|
| T1 | start tethering from the menu bar and keep working in my photo editor. No browser page opens. |
| T2 | choose the folder once. The next time, I only select Start Tethering. |
| T3 | choose to copy the JPEG files, the RAW files, or both. |
| T4 | start before the camera is connected, and it begins when the camera is there. |
| T5 | take a photo with the shutter button or from the menu, and see how many photos arrived. |
| T6 | see at once which one uses the camera, tethering or the webcam. The other one can't start until I stop it. |
| T7 | see a small window when the cable comes out, with the time I have left. It closes by itself when the camera is back. |
| T8 | learn why tethering stopped, which photo is missing, and that it is still on the card. |
| T9 | stop at any time, also while the camera is disconnected. |
| T10 | quit the menu bar app during tethering, and the camera is free. |
| T11 | update EPM2Mod once, and the webcam and tethering are both new. |
| T12 | open the browser page where tethering was, and see where it is now. |

## 2. States and events

The app asks the server once a second and shows the answer. It stores three settings: the folder, the files to copy, and Start at Login. Beyond those it remembers one thing it saw: a run that was going when its server ended, or the error the server gave last. That opens the Error window. Closing the window or a new start clears it.

| Event | Idle | Waiting for the camera | Connected | Copying | Reconnecting | Error | Webcam in use |
|---|---|---|---|---|---|---|---|
| **Start Tethering** | Waiting. With no folder, or a folder that is gone, the folder dialog opens first | Shows Stop | Shows Stop | Shows Stop | Shows Stop | Waiting | Off |
| **Plug in, select MTP** | Same, "Camera connected" | Connected. Firmware with no tethering: Error | – | – | Connected. Another camera: same | Same | Same |
| **Unplug** | Same, "No camera connected" | Same | Reconnecting. During Take a Photo: Error, "check the card" | Reconnecting. The file is copied again | Same | Same | The webcam waits for the camera |
| **Camera off, battery out** | As with Unplug | Same | Reconnecting | Reconnecting | Same | Same | As with Unplug |
| **Card full or taken out** | – | – | U | U | U | Same | As today |
| **5 minutes pass** | – | Same, no limit | – | – | Error | – | – |
| **Stop Tethering** | – | Idle | Idle | Idle, after the files that are being copied | Idle (today: V, only after the 5 minutes) | – | Off. Stop Webcam: Idle |
| **Shutter button** | Not copied | Not copied | Copying | Copied next | Copied after the camera is back | Not copied | Not copied. The webcam pauses |
| **Take a Photo** | Off | Off | Copying. A menu open on the camera: no photo, the run goes on, and the second line says "Close the menu on the camera, then try again" | Off | Off | Off | Off |
| **A video app opens the webcam** | Webcam in use | Tethering keeps the camera, and the video app has no picture. The menu says to stop tethering, then reopen the video app | Tethering keeps the camera | Tethering keeps the camera | Tethering keeps the camera | Webcam in use | Same |
| **Folder gone** | Same. Start asks for a folder | Same, then as Connected | Error at the next photo | Error | As Connected, after the camera is back | Same | – |
| **Disk full** | – | – | Error at the next photo | Error | As Connected, after the camera is back | Same | – |
| **Mac sleeps, wakes** | Same | Same | U: expected Reconnecting, then Connected | U: as Connected | Same. The countdown rests during sleep (I) | Same | U, as today |
| **New version of EPM2Mod opened** | The menu bar app starts again as the new version | Same, new version after the run | Same, new version after the run | Same, new version after the run | Same, new version after the run | New version once the window is closed | New version after the webcam stops |
| **Menu bar app quits** | It ends | Tethering stops first | Tethering stops first | Tethering stops first, after the files that are being copied | Tethering stops first. Photos taken while disconnected stay on the card | It ends | As today: the webcam goes on until the video app closes |
| **Menu bar app crashes, starts again** | Same | Same, the run went on | Same | Same | Same | Idle. The error is gone | Same |
| **Server stops unexpectedly** | Same | Error | Error | Error | Error | Same | As today |
| **Camera too hot** | – | – | Error | Error | – | – | The webcam stops and says so, as today |

Two short states have no column. **Starting** is the time until the server answers. It shows "Starting tethering…", and Stop works. **Stopping** shows "Stopping tethering…" until the run ends, then goes to Idle. All its buttons are off.

Error texts, as "cause" and "what about my photos". The window shows both, and the menu shows the cause.

| Cause | Second sentence |
|---|---|
| The folder "Shoot 12" is gone | P1010235.JPG and any later photos were not copied. They are still on the camera's card. |
| The disk with the folder "Shoot 12" is full | The same |
| The camera did not come back within 5 minutes | Any photos you took after the disconnect are on the camera's card. |
| The camera was disconnected while taking a photo | Check the card before you take it again. |
| The camera is too hot | Let it cool for 30 minutes out of the sun. |
| The camera's firmware has no tethering | Select Open EPM2Mod… and install the firmware. |
| EPM2Mod stopped unexpectedly | Any photos you took since then are on the camera's card. |

If the camera saves only files that Files to Copy leaves out, Connected says so in the menu and in the small window.

## 3. Mockups

The rows that exist keep their names, except Start and Stop, which become Start Webcam and Stop Webcam. "Live" becomes "Webcam live", so the first line names the user of the camera.

The mockups are in [mockups.html](mockups/mockups.html). The CI job "Camera extension" makes pictures of the built menu in each state (artifact `menubar-shots`).

- **The window** is a floating panel. It never takes the keyboard from the photo editor. It opens by itself for Reconnecting, Error, and no matching files. If the user closes it, it stays closed until the state changes. OK on "no matching files" lets tethering go on.
- **The first line** says "Tethering: connected" until the first photo arrives.
- **With nothing running,** the two lines fit the webcam and tethering. With no camera: "No camera connected", "Turn off, connect USB, turn on, and select MTP". With the camera: "Camera connected", "Start Tethering, or select EPM2Mod in a video app". Start Webcam is off with no camera. Start Tethering is on, because it can wait for the camera.
- **The icon** is a video camera, as today. It is a filled photo camera while tethering is connected, and a warning triangle in Reconnecting and Error.
- **Folder** opens the macOS folder dialog from the app. The server's dialog call goes away.

## 4. What must change

**Server** (`serve.py`, `camtether.py`). The menu keeps its one call each second, `GET /api/webcam`. `GET /api/tether` is not usable for that: with no run it opens the camera to read the firmware (V), which blocks a start.

1. `GET /api/webcam` also gives `tether`: the run's state, or null.
2. The run's state also has `copying` (a file name or null) and `stopping`.
3. Stop works while the camera is disconnected. Today it takes about 5 minutes and ends as a failure (V, `scripts/probe_run.py`).
4. A folder that is gone and a full disk get plain sentences that name the photo. Today the user sees "[Errno 2] No such file or directory: …" (V). The same goes for firmware with no tethering: its text names a developer build (V).
5. `serve --background` can start with a tethering run (`--tether FOLDER --only KIND`). Otherwise an open video app gets the camera in the second between the server's start and the menu's start call (I).
6. When the server ends, it stops the run and closes the camera first. Today it stops only the webcam (V).
7. Calls that go with the page: `/api/tether/choose`, `/api/tether/open`, and `supported`. Start, stop, and shoot stay as they are.

**Menu bar app** (`Webcam.swift`, `main.swift`): the tethering rows, the panel, Quit that stops tethering first, and a restart when the EPM2Mod.app around it has another version and nothing uses the camera. Today an update leaves the old menu bar app running (V: `Device.launch` starts it only when it is not running), so without this an update brings no tethering.

**Browser page:** delete `Tether.tsx`, `tetherFlow.ts`, their tests, and the tether parts of `mode.ts` and `App.tsx`.

**Guides:** `tethered-shooting.md`, `webcam.md`, the two lines in `README.md`, `docs/dev/local-app.md`, and `cli/tests/features/states/tethering.md`. The menu's pictures come from the existing `--menu-shot`.

## 5. The browser page where tethering was

- The Tethered shooting card and menu row go. The setup card and its tool are now "Set up webcam and tethering".
- After setup, the card says: "Use the webcam and tethering from the camera icon in the menu bar."
- A page that opens during a run shows nothing special. Closing it leaves the run going (V, as today).
- On Windows and Linux nothing changes.

## 6. Test plan

| Where | What it checks |
|---|---|
| Unit, `test_camtether.py`, `test_serve.py`, `test_webcam_app.py` | Changes 1 to 6: Stop while disconnected ends within 2 s as stopped; folder gone and disk full give their sentence and keep the photo on the card; the start with `--tether` beats a waiting video app; the server's end closes the camera |
| Unit, web | No tethering tool or card; the setup card's new texts; the lint tests for user texts |
| `menubar-check` on macOS in CI, no camera | Each cell of the table that the app decides: a row per state → first line, hint, and which rows are on; Start sends the folder and files; no folder → dialog asked; both start rows never on together; server gone during a run → Error; Quit sends stop and waits; a webcam "busy" refusal is not shown as an error; each line fits (40 and 55 characters) |
| `--menu-shot` in CI | A picture of the menu in each state and of the panel, for the review and the guides |
| On a Mac with the camera, once | See below |

Steps on the Mac, each with one answer:

1. Start Tethering with no camera, then plug in and select MTP. The first line says "Tethering: connected".
2. Press the shutter button 3 times and select Take a Photo once. 4 photos are in the folder, and the menu says 4.
3. Pull the cable, take a photo, and plug it in within a minute. The window shows the countdown and closes by itself. The photo is in the folder.
4. Pull the cable and select Stop Tethering. The menu is idle within 5 seconds.
5. Open a video app during tethering, and Start Tethering during a call. The first user keeps the camera both times.
6. Choose a folder in Desktop, then one on an external drive. Does macOS ask for permission, and in whose name (U)? Take a photo in each.
7. Remove the external drive and take a photo. The window names the photo.
8. Close the lid for a minute during tethering (U). Record what the menu says and whether the next photo arrives.
9. Install a newer build over a running menu bar app and open it. The menu is the new version without a new login.
10. Use a card with room for one photo, and take 2. Then take the card out during tethering (U). Record what the camera and the menu say each time.

`scripts/mac_run.py` does what needs no person: steps 1 to 5, step 7 with a disk image as the drive, a full disk, and the end of the server. It takes its photos with Take a Photo's call and works the cable with the test rig's relay. A person does steps 6, 8, 9, and 10, the presses of the shutter button, the folder dialog, the open menu, and Quit. The script prints that list at its end.

## 7. Decisions for the owner

Both are built as recommended, each in its own commit, until the owner decides.

1. **Tethering needs macOS 13 and the menu bar app.** Before, the page also offered it on an older macOS and with no setup. `epm2mod camera tether` stays for older Macs.
2. **The menu bar app is turned on in step 2,** and macOS allows the webcam in step 3. In the other order, a Mac that forbids added cameras would have no tethering.

## 8. Not included

- A keyboard shortcut for Take a Photo, a preview of the last photo, and a list of recent folders.
- Keeping the Mac awake during tethering. Step 8 shows whether it is needed.
- The app keeps its name "EPM2Mod Webcam" in Login Items, because a new name would register a second login item (I).
