# The webcam in the menu bar (2026-12-16)

The owner's decision (2026-12-16): the webcam must work without the web app open. The web app sets the webcam up,
installs firmware and helps; a small menu bar app inside EPM2Mod.app runs the webcam every day. This replaces the web
app's webcam control screen ([app modes](../2026-12-16-app-modes/DESIGN.md), W1 to W6). Labels: **V** verified,
**I** inferred, **U** unknown.

## 1. Stories

| Id | As a photographer, I ... |
|---|---|
| U1 | open EPM2Mod once, choose **Set up the webcam**, and read before I start that it needs EPM2Mod firmware on the camera. |
| U2 | connect the camera and have the setup check its firmware; with the wrong firmware, one button takes me to install it. |
| U3 | allow the camera in macOS once, with the steps shown for my macOS version. |
| U4 | turn on the menu bar app, and the last screen tells me the webcam is in my menu bar and to choose EPM2Mod E-PM2 in any video app. |
| D1 | with EPM2Mod's window closed, open a video app, choose EPM2Mod E-PM2, and see my camera's picture with no other step. |
| D2 | close the video app, and the camera goes back to normal by itself. |
| D3 | see in the menu bar whether the webcam is live, stopped, has no camera, or has a problem in a few words. |
| D4 | start or stop the webcam, and choose the picture size, from the menu bar. |
| D5 | open EPM2Mod from the menu bar when I need firmware or help. |
| D6 | find the menu bar icon after I restart my Mac. |
| D7 | turn on Mirror in the menu, and every video app shows my picture flipped left to right, as a mirror does. |
| D8 | turn Start at Login off or on in the menu, and see which it is. |
| D9 | copy the stream address from the menu, to paste into a streaming app. |
| D10 | see a small live picture when I open the menu during a call, and opening the menu never turns the camera on. |
| D11 | see the camera's temperature in the menu while the webcam runs, so I know when to give it a rest. |
| R1 | remove the webcam from the first screen of EPM2Mod, and the menu bar icon and the camera in video apps go away. |
| E1 | with no camera connected, the menu says so, and a video app shows no picture but nothing breaks. |
| E2 | with the wrong firmware, the menu says the camera needs the webcam firmware, and Open EPM2Mod… gets it. |
| E3 | when the cable comes out during a call, the menu says so, and the picture comes back when I plug it in again. |
| E4 | with a low battery, the menu says so in a few words. |
| E5 | when the camera gets warm, the menu says so while the picture goes on. |

## 2. Decisions

- **The menu bar app is a login item inside EPM2Mod.app** (`Contents/Library/LoginItems/EPM2Mod Webcam.app`, AppKit
  `NSStatusItem`, `LSUIElement`), registered with `SMAppService.loginItem` by the app's own program
  (`EPM2Mod menubar on|off|status`), so one drag installs both and no admin password is needed (I: `SMAppService`
  login items need no approval; the user can turn them off under Login Items). It needs macOS 13, as the camera does.
- **No server runs while the webcam is idle.** The menu bar app listens on 127.0.0.1:8484 while no EPM2Mod server
  runs. The camera extension connects there each second while a video app uses EPM2Mod E-PM2 (V: MJPEG.swift
  reconnects every 1 s; task 034 showed the request). A request with the extension's User-Agent makes the menu bar
  app free the port and start the server through `launch.sh --background`; the server listens on 8484, the extension
  reconnects within 1 s, and the server's auto-start begins the session (V, task 034). Idle cost: one small app and a
  listening socket. The alternative (CoreMediaIO's "running somewhere" property) is U for extension cameras.
- **The server keeps its jobs:** auto-start, the 10 s auto-stop with the camera's settings restored, ending stale
  servers and helpers, the camera agent. `serve --background` opens no browser and ends 30 s after its session ends
  when no page has called it (180 s once a page has). The menu bar app's own calls (header `X-EPM2-Client: menubar`)
  do not keep a server alive. So the menu bar app starts at most one server (launch.sh's pid guard) and never ends
  one itself; the server's start ends leftovers (`macptp.end_stale`), so there are never two helpers.
- **One server for both:** a server the web app started is used the same way (the menu reads its address and token
  from start.log); Open EPM2Mod… while a background server runs opens that server's page (launch.sh's guard).
- **A Stop or an error holds the auto-start until the video app closes:** the server ends 30 s after a Stop or an
  error; the extension then reconnects to the menu bar app each second. While those requests keep coming with no gap
  over 5 s, the menu bar app does not start a server again, so a Stop stays stopped and a broken camera is not
  opened in a loop. Start in the menu clears the hold.
- **Picture size** is the menu bar app's (UserDefaults), passed to each server it starts (`serve --width`) and sent
  to a running server when no session runs.
- **Mirror** (owner, 2026-12-16): the server flips each frame left to right where it makes the stream (`Decoder`,
  FFmpeg's `hflip` filter), so every video app and streaming app gets the same picture, and the camera extension is
  unchanged. Default off; the menu bar app stores it, passes it to each server it starts (`serve --mirror`) and sends
  it to a running server at once (`POST /api/webcam {"action": "mirror"}`), also during a session.
- **Start at Login** (owner, 2026-12-16): a checkmark for the login item, on after the setup. The app's program
  switches only the registration (`EPM2Mod menubar login on|off`); if macOS ends the menu bar app when its login item
  goes, the program starts it again for this session. A second start of the menu bar app quits by itself, so the
  login item and an `open` never give two icons.
- **Preview** (owner, 2026-12-16): a 240 × 135 picture tops the menu only while the picture goes out, and only while
  the menu is open. It reads the server's stream with `?preview` (the server neither starts nor keeps a session for
  it), keeps at most 5 frames a second, and closes the connection when the menu closes. Mirror applies, because the
  server mirrors the stream itself.
- **Temperature** (owner, 2026-12-16): the server's state carries the body temperature of the session's last sample
  (`celsius`, the existing peeks about once a minute; no new camera reads). The menu shows "Camera about N °C" under
  the status while a session runs, changed at most once a minute, and nothing otherwise. The degrees are inferred, so
  the line says "about".
- **Wording** (owner, 2026-12-16): every menu and setup string was rewritten by agy for a formal tone and a concrete
  action, then checked for accuracy. Start is disabled while the camera needs the webcam firmware.
- **Copy Stream Address** (owner, 2026-12-16): copies http://127.0.0.1:8484/stream.mjpg; a streaming app reads it
  after Start.
- **Status words:** Live; Live: camera warm; Paused: saving a photo; Connecting…; Stopping…; Stopped; No camera
  (none on USB, the helper found none, or the camera left during a session); Needs webcam firmware; Battery low;
  Camera too warm; else the first clause of the server's sentence. One disabled line under it says what to do.
- **Setup checks the firmware before macOS is asked:** `POST /api/webcam {"action": "check"}` opens the camera,
  reads its build label (`cammovie.check_firmware`, peeks only), closes it, and installs the video decoder (PyAV)
  so the first call does not wait for a download.
- **Remove** (on the chooser's card once set up): unregister the login item and quit the menu bar app, then the
  existing camera deactivation.
- **Deleted:** the web webcam control screen (picture, Start/Stop, Settings, stream addresses, the OBS-only choice),
  its reducer parts and tests, the header's mode switch lock for a running webcam. The streaming address for OBS
  stays the same and is in the guide.

## 3. Acceptance criteria

Deterministic; where each is checked.

Setup (web, `setupFlow.test.ts`, `App.test.tsx`, `e2e/modes.spec.ts`):
- A1 (U1). The chooser's second card is titled "Set up the webcam" and its line says it needs EPM2Mod firmware on
  the camera; no screen has a picture, Start, Stop or a stream address.
- A2 (U2). The setup's first step shows the connect steps and "Check the camera"; checking → a firmware error shows
  "Install the firmware first", which opens firmware mode; no camera shows the server's sentence and "Check again".
- A3 (U3). After a passing check, the steps are those of the camera's switch (move, approve, problem, new copy) and
  skip to step 3 when the camera is already allowed.
- A4 (U4). Step 3 "Turn on the menu bar app" sends `menubar-on`; once the server reports `menubar: on` the done
  screen reads "The webcam is in your menu bar. Choose EPM2Mod E-PM2 in any video app."
- A5 (R1). With the camera on and the menu bar app on, the chooser's card says it is set up and has
  "Remove the webcam", which sends `remove`; the card goes back to "Set up the webcam" when both are off.
- A6. No screen names a third-party app (the existing scan); firmware mode's tests are unchanged.

Server (`test_serve.py`, `test_camdevice.py`, `test_camwebcam.py`):
- B1. `serve --background`: no browser; `App.idle` uses 30 s until a page calls, 180 s after; requests with
  `X-EPM2-Client: menubar` do not count as a page.
- B2. `POST /api/webcam {"action": "check"}` gives `check` = ok / error with `problem` firmware or no-camera, on a
  fake camera.
- B3. `GET /api/camera-device` has `menubar`; `menubar-on`, `menubar-off` and `remove` run the app's program.
- B4. `serve --width W` sets the size a video app's auto-start takes.

Menu bar app (`checks/menubar`, run in CI on macOS against a fake server and a fake launch script):
- M1 (D3). Each server state maps to its status words and hint (table test).
- M2 (D1). With no server, a request to 8484 with the extension's User-Agent runs the launch script once with
  `--background --width W`; a request with another User-Agent does not.
- M3 (D4). With a fake server, Start sends `start` with the chosen width, Stop sends `stop`, a size change sends
  `size` only while no session runs; every call carries the token and `X-EPM2-Client: menubar`.
- M4. Hold: after a Stop, requests that keep coming do not launch; after a 5 s gap one does; Start clears the hold.
- M5. While a server runs, the app does not listen on 8484.
- M6 (D6). The built disk image has the login item, signed, with `LSUIElement` (`check-dmg.py`).
- M7 (D7). A frame dark on the left comes out light on the left with Mirror on, and back with it off
  (`test_camwebcam.Mirror`, PyAV); Mirror turned on during a session is sent to the server within 3 s; the next
  server starts with `--mirror`; `POST mirror` sets the state (`test_webcam_app`).
- M8 (D4, D7 to D9). The menu's rows in order: status, hint, Start or Stop, Picture Size, Mirror, Start at Login,
  Copy Stream Address, Open EPM2Mod…, Quit; the checkmarks follow the settings; sizes are disabled during a session,
  Mirror is not; Start is disabled with the wrong firmware; the copied address is http://127.0.0.1:8484/stream.mjpg
  (`menuItems`, menubar-check).
- M9 (D10). The preview row tops the menu only while live; against a 30 fps stream it hands on 5 to 17 frames in
  3.2 s and none after `stop` (menubar-check with fake-stream.py); CPU time with the menu open on a live stream is
  recorded in CI.
- M10 (D11). `celsius` is the last sample's value while a session runs and null otherwise (`test_webcam_app`); the
  menu line shows the first value at once, keeps it for 60 s, then shows the new one, and is empty without a session
  (`Thermometer`, menubar-check).

On the camera (queue task, by program, web app not running):
- C1 (D1). A client with the extension's User-Agent on 8484 → first frame within 30 s.
- C2 (D2). Client closes → `stopped` with `ended` `no app` within 20 s, the server process gone within 60 s, the
  camera's settings restored (report lines as task 034).
- C3. Memory and CPU of the menu bar app idle and live, and of the server live.

## 4. Blind second opinion (haiku, 2026-12-16) and the answers

Taken: the doorbell rings only for a GET of `/stream.mjpg` with Host 127.0.0.1 and the extension's User-Agent, so a
web page (another Host, or a preflight for its own User-Agent) cannot start a server (1, M2); a server that cannot
take 8484 shows "Another program uses the webcam" in the menu, and the server tries the address for 5 s while the
menu bar app frees it (2, M1, M5); two requests at once start one server (3, M2); remove ends a running session
before the camera goes (9, B3); E3 to E5 have their status words in the table test (7, M1); the done screen says to
quit and reopen a video app that was open (13); the numbers in C1 to C3 are fixed: first frame within 30 s, stopped
within 20 s of the close, the server gone within 60 s; memory and CPU are recorded with `ps` (12).
Not taken now, for the camera test or later: sleep and wake (4), logout (10) and an update over a running menu bar app
(6) follow from launchd and launch.sh's pid guard (I) and are left to the owner's daily use; a login item the user
turned off shows its own setup screen (5); camera privacy is the video app's own prompt, not EPM2Mod's (8); an adopted
server's size (15) is sent by the menu bar app while no session runs (M3).

## 5. UX review (blind reviewer, novice persona, tasks T1 to T6, every state at 1280 and 390 px and the menu)

Round 1: four majors. Taken: the set-up card's "Set up" badge read as a button, so the card's heading is now "The
webcam is set up"; the done screen says how to connect the camera each time. Not taken: the installer's last screen
and its firmware choice (a fake job in the screenshots; firmware mode is unchanged by this work). Minor taken: a line
confirms the removal.
Round 2 (a new reviewer): two majors. Taken: the done screen and the card name the menu bar icon. Not taken: a
camera check on the set-up card (adds scope; Check the camera stays in the setup).
Round 3 (a new reviewer, with the menu captures from CI): no blocker; one major, two menu captures cut off, retaken
wider. Minors taken: the Stopped hint says that a video app starts the webcam, and the done screen says it starts by
itself. Left for the owner: the step name "Allow the camera on this Mac" beside the button "Add to video apps" (the
existing setup screens), the helper's sentence "No Olympus camera in USB mode MTP.", Start enabled in the
firmware state, and a hint while connecting.
Measured on a CI runner (macos-15): the idle menu bar app holds 27.0 MB resident and used 0.20 s of CPU in 30 s.
Round 4 (a new reviewer, the menu with Mirror, Start at Login and Copy Stream Address, tasks T5 to T10): every task
passes. One major taken: the No camera hint gives the setup's order (switch it off, plug it in, switch it on, choose
MTP). Minor taken: the Battery low hint says to charge it in its charger. Left for the owner: Start enabled in the
problem states, a hint while connecting, and a hint that also names Start in the Stopped state.
Measured on a CI runner after the settings were added: 27.0 MB resident, 0.15 s of CPU in 30 s, idle.
Round 5 (a new reviewer, after the agy rewording, the preview and the temperature; tasks T1 to T11): every task
passes, no blocker, no informal text. Majors taken: the setup's step 2 button is "Allow the camera", as the step's
name; the done screen lists the steps before each use and has "Back to the start". Not taken: a checkmark for Mirror
when it is off (a macOS menu shows a checkmark only when on). Left for the owner: Start enabled in the No camera and
battery states (it works once the camera is back), "Show the request again", the helper's MTP sentence.
Measured on a CI runner (macos-15) with the menu open on a 30 fps 1920 × 1080 test stream: the preview used 0.72 s
of CPU in 10 s (about 7 % of one core) and the app held 74.1 MB; idle, 27.1 MB and 0.20 s of CPU in 30 s.
