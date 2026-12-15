# The Webcam screen as controls (2026-12-15)

The owner's direction (2026-12-15): the Webcam screen in #127 reads like an essay, whereas a webcam tool should be a few controls. Documentation belongs in the guide (`docs/guide/webcam.md`). After the one-time setup, the screen holds only the controls, the settings, and, when needed, a single line about a problem. It is one destination in the installer app, alongside installing the firmware and Load Looks.

Labels: **V** verified (with its record), **I** inferred, **U** unknown.

## 1. Stories

| Id | Intent | I expect |
|---|---|---|
| U1 | Setup | On first use, the screen shows the one remaining setup step (firmware, or the camera for video apps) and handles it with one button, or sends me to the installer's firmware step and back. |
| U2 | Setup | Once setup is done, I never see it again. |
| U3 | Daily | I plug in the camera, open my call, choose EPM2Mod E-PM2, and the picture appears without needing to press Start first. |
| U4 | Daily | I see the picture, one line saying where it is going (my call, OBS), and one button: Stop. |
| U5 | Daily | When I press the shutter, the screen says a photo is saving, and the picture returns on its own. |
| U6 | Daily | When I stop, my camera's screen and settings return, and the screen says I can unplug. |
| U7 | Wrong | When something goes wrong, I see one line explaining it, one action to take, and a way to open the guide for more. |
| U8 | OBS | The stream address for OBS is in Settings with a Copy button. |
| U9 | Size | I can pick a smaller picture when my call stutters, without that control taking up space on the screen. |

## 1a. What mainstream tools do (2026-12-15)

From the vendors' own pages; (s): read from a search snippet of the official page, the page refused the fetch.

| Tool | First view | Behind settings | Setup | Errors |
|---|---|---|---|---|
| Fujifilm X Webcam [F1] | One dialog: camera name, a few picture controls | Launch when camera connected | Installer; allow the extension (macOS 14+); camera mode USB TETHER SHOOTING AUTO | A state per cause: waiting for connection, another app, wrong mode (names it), low battery |
| Sony Imaging Edge Webcam [S1, S2] | No window; the video app shows the picture | USB Reset | Camera USB Connection Mode by its menu path; allow on the Mac | Logo stays, no picture; fix: quit the other app, reset, power-cycle |
| Panasonic Lumix Webcam [P1] | Standby screen | not found | Install, restart; USB mode PC (Webcam) | Standby does not change: close other apps, reconnect |
| Canon EOS Webcam Utility Pro [C1(s), C2] | Preview, Stream and Scenes tabs, Settings button | Diagnostic logs | not found | not found |
| Camo [M1, M2] | Centered preview; menu-bar flyout | Device settings | Pair the phone once | One state line (Idle, Ready, Active, Warning) and named errors (No devices connected, Camera Extension Blocked) |
| Logi Options+ [L1, L2] | Pick the webcam, preview, its controls | Presets | Install | Not-detected article |
| OBS Virtual Camera [O1, O2] | Start Virtual Camera button, gear beside it | Output choice | Allow the system extension, restart OBS | The system prompt only |
| Continuity Camera [A1] | No Mac app | Effects in the video apps | Same Apple Account | A checklist if the iPhone is missing |

The common pattern: a preview and few controls first, everything else behind Settings; setup is the extension's Allow
step and a named USB mode; an error is one state with one fix. Only OBS needs a Start press; the camera tools wait for
the video app to pick the camera, which supports the auto-start of section 3.

[F1] https://fujifilm-dsc.com/en/manual/webcam/ ·
[S1] https://support.d-imaging.sony.co.jp/app/webcam/en/instruction/ ·
[S2] https://support.d-imaging.sony.co.jp/app/webcam/en/faqs/ ·
[P1] https://av.jpn.support.panasonic.com/support/global/cs/soft/download/lumix_webcam.html ·
[C1] https://www.usa.canon.com/content/dam/canon-assets/product-assets/Cameras/camera-misc-pages/ewu/pdf/How%20to%20Subscribe.pdf ·
[C2] http://www.canon.ca/en/products/Software-Solutions/Camera---Camcorder-Apps/EOS-Webcam-Utility-PRO ·
[M1] https://camo.com/support/camo/how-to-use-camo ·
[M2] https://camo.com/support/camo/troubleshooting-camo ·
[L1] https://www.logitech.com/en-us/discover/a/optimize-webcam-settings ·
[L2] https://support.logi.com/hc/en-us/articles/8375679361559 ·
[O1] https://obsproject.com/kb/virtual-camera-guide ·
[O2] https://obsproject.com/kb/virtual-camera-troubleshooting ·
[A1] Apple, "Use iPhone as a webcam for Mac" (support.apple.com)

## 2. The states

One reducer (`webcamFlow.ts`) holds the server's state; `screen(state)` picks the screen in this order (the first match wins).

| Screen | When | Line | Action |
|---|---|---|---|
| unavailable | not the Mac app | The webcam works on a Mac. | Back |
| closed | the user closed this copy to move or replace it | EPM2Mod is closed. + the remaining hands-on steps | none |
| firmware | the camera reported firmware that is too old | This camera needs the webcam firmware. | Install the webcam firmware (installer's firmware step) |
| move | the app is running from the disk image | Move EPM2Mod to Applications to use it in video apps. + 3 steps | Close EPM2Mod |
| new-copy | macOS rejected this copy (error 8, 9) | Your Mac did not accept this copy of EPM2Mod. + steps | Close EPM2Mod |
| turn-on | the camera for video apps is off, was not turned off during this visit, and was not skipped | Add the camera EPM2Mod E-PM2 to your video apps, once. | Add to video apps; secondary: Use with OBS only |
| approve | macOS is waiting for approval | Allow the camera on your Mac. + its System Settings steps | Open System Settings |
| ext-problem | another rejection from macOS | the plain sentence for its code | Try again |
| ready | idle, set up | Switch the camera off, plug it into this Mac, switch it on and choose MTP. Then choose EPM2Mod E-PM2 in your video app. | Start |
| connecting | starting | Connecting to the camera. | Stop |
| live | streaming | Live in your call. / Live in OBS. / Live. Choose EPM2Mod E-PM2 in your video app. | Stop |
| photo | streaming, no frame for over 1 s | The picture paused: the camera is saving a photo. It comes back by itself. | Stop |
| warm | streaming with the heat warning | Live. The camera is warm: a cooler place helps. | Stop |
| unplugged | waiting (the camera disconnected) | The camera stopped answering. Check its cable and battery: the picture comes back by itself. | Stop |
| stopping | stopping | Stopping. | (Stop, disabled) |
| stopped | stopped | Stopped. The camera's settings are back, and you can unplug it. A video app that chooses EPM2Mod E-PM2 starts it again. | Start |
| problem | other errors (no camera, battery, heat, card) | the server's sentence | Try again |

Every screen also includes the Help link (the guide). Every screen except unavailable and closed also includes Settings (picture size, OBS address, and removing the camera from video apps) and Back to the installer (disabled while a session is running).

## 3. Auto-start (I, from the code)

This is feasible. When a video app starts its stream (`Provider.swift`, `startStreaming`), the camera extension begins reading `http://127.0.0.1:8484/stream.mjpg` with the User-Agent `EPM2Mod camera extension` and retries every second. The server already counts this as a call. Two things were missing: the server only started listening after the first Start press, and nothing started a session on that request. Now `Controller.listen` runs when the app starts, and a new request from the camera extension while no session is running starts one at the last chosen size. Pressing Stop while the call is still open does not restart the session, because the extension keeps its existing request open and does not make a new one. The camera test (U) is: with the camera plugged in (MTP) and the app idle, open FaceTime, choose EPM2Mod E-PM2, and verify that `GET /api/webcam` changes to `streaming` with `calls` equal to 1 without pressing Start.

## 4. Acceptance criteria

Emulator and page checks (deterministic, `webcamFlow.test.ts`, `Webcam.test.tsx`, `e2e/webcam.spec.ts`, pytest):

- A1 (U1). Each screen has at most one primary button (a page test counts them).
- A2 (U1). The firmware screen's button opens the installer's Firmware step, and the installer's finished screen offers Back to the webcam when entered from the webcam.
- A3 (U2). When the camera for video apps is on (or skipped), no setup text appears on ready, live, or stopped.
- A4 (U3). The server starts a session on a new camera-extension request when idle, stopped, or in an error state, and does not start one while a session is already running (pytest).
- A5 (U4). The live screen shows the preview, one line, and one primary button: Stop.
- A6 (U5). `paused` is true while streaming if the last frame is over 1 s old, and the screen then shows the photo line.
- A7 (U6). The stopped screen states that the settings are back and the camera can be unplugged.
- A8 (U7). Each problem screen has one line in `role=status`, one action button, and the Help link to the guide.
- A9 (U8). Settings holds the Media Source address and the Browser address, each with a Copy button.
- A10 (U9). The size setting is inside Settings, cannot be changed while a session is running, and is accepted by the server before an auto-start.
- A11. Every reducer transition has a test; the e2e test asserts each screen's line at 1280 and 390 px and saves its
  screenshot for the contact sheet.

Camera checks (U, for the next camera run): A4 on the camera (section 3); pressing the shutter during a stream shows the photo screen and then returns to the stream (A6).

## 5. Second opinion (blind haiku reviewer, 2026-12-15) and the answers

1. Unwanted start: only an app the user pointed at EPM2Mod E-PM2 opens it; the live screen then says "Live in your
   call" and Stop ends it. No setting is added (the camera tools above behave the same).
2. Stop and auto-start: the stopped line says a video app that chooses EPM2Mod E-PM2 starts it again.
3. Loop after an error: auto-start runs from idle and stopped only; after an error the user selects Try again.
4. Order: unplugged comes before photo, photo before warm, warm before live. Photo's line says the picture comes back
   by itself, true for a restart as well. Another app holding the camera and a closed EPM2Mod are problem screens with
   the server's or the page's sentence.
5. The ready line gives the physical order: switch off, plug in, switch on, choose MTP.
6. A1 now reads: each screen has at most one primary button (a page test counts them). A11: the e2e test asserts each
   screen's line and saves its screenshot to the contact sheet.
7. The photo line names no time.
8. Not taken: Start again after Stop works as the first Start (existing test).
9. While a session runs, Settings says "Stop to change the size."
