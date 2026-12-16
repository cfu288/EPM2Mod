# The Mac app's two modes (2026-12-16)

The owner's review of the signed app (2026-12-16): a person opens EPM2Mod to do one of two things, install or update
the camera's firmware, or use the camera as a webcam. Until now the webcam was a box on the installer's first screen,
the header said "Installer" in webcam use, and the box named third-party apps. This note gives the two modes, the
way between them, and the checks. Labels: **V** verified, **I** inferred, **U** unknown.

## 1. Stories

| Id | Intent | As a photographer, I ... |
|---|---|---|
| S1 | Launch | open EPM2Mod and am asked what I want to do: install or update the firmware, or use the camera as a webcam. |
| S2 | Launch | see which choice fits when my Mac already uses the camera as a webcam, but I still choose myself. |
| F1 | Firmware | choose the firmware and see only the installer: its steps, its header, nothing about the webcam. |
| F2 | Firmware | go through Start, Firmware, Film simulations, Build and Install as before, and close the app at the end. |
| W1 | Webcam | choose the webcam and see only the webcam screen: the picture, one line, one button, Settings and Help. |
| W2 | Webcam | see no app names I may not use; the screen says "video apps" and "streaming app". |
| W3 | Webcam | when the camera needs newer firmware, one button takes me to the installer, and its last screen takes me back to the webcam. |
| W4 | Webcam | open the webcam and see the picture at once, with no Start press; Stop stays for when I want it off. |
| W5 | Webcam | see no empty picture box: a picture when there is one, otherwise one short line. |
| W6 | Webcam | read one short status ("Live", "Stopped", "Connecting…"), and the hint to choose EPM2Mod E-PM2 in my video app once, small, only while no app receives the picture. |
| M1 | Switch | switch to the other mode from the header in one click, and only that mode is then shown. |
| M2 | Switch | cannot switch while the camera streams or the firmware is being written, so I cannot lose either by accident. |
| M3 | Switch | come back to the firmware steps where I left them if I switch away and back in the same visit. |

## 2. Decisions

- **The chooser opens at every launch.** Camera makers' desktop apps with several jobs open on a launcher every time
  (Canon EOS Utility's main window, Sony Imaging Edge Desktop's launcher). The firmware is installed rarely and the
  webcam is used often, so remembering the last mode would open the installer for most users after their install. A
  page reload also opens the chooser (the webcam's state comes back from the app; the installer starts again).
- **The webcam choice is suggested, never chosen for the user,** when this Mac already uses it: the camera
  EPM2Mod E-PM2 is added to the video apps, or a session is running (a video app started it). The chooser does not
  read the camera's firmware: that needs a camera connection the user has not asked for (I). A camera with old
  firmware gets the webcam's firmware screen, which leads to the installer (W3).
- **Where there is no webcam** (not the Mac app, or macOS cannot drive the camera), there is one job, so the app opens
  the installer at once with no chooser and no switch.
- **The switch** is a button at the right of the header that names the other mode ("Switch to Webcam", "Switch to
  Firmware"). While a session runs or a firmware job writes (M2) it is grayed, with its reason beside it ("Stop the
  webcam first", "Writing, please wait"). After a switch, focus moves to the new mode's heading.
- **The probe** that picks the first screen: `GET /api/webcam` (status `unavailable` or a failed call: no webcam here;
  `starting`, `streaming` or `waiting`: suggest "Live now") and `GET /api/camera-device` (`on`: suggest "Set up on
  this Mac"; a failed call: no suggestion). The chooser waits for both (each a local call, I: well under a second).
- **A video app that starts the camera while firmware mode is open** streams as before. Firmware mode is
  not locked by it, and switching to the webcam shows the running session.
- **The webcam's firmware button** is the one deliberate path from one mode's content into the other: it is labelled
  with what it does ("Install the webcam firmware") and returns by "Back to the webcam".
- **Names:** header "EPM2Mod" plus "Firmware" or "Webcam"; the browser tab "EPM2Mod", "EPM2Mod Firmware",
  "EPM2Mod Webcam". The word "installer" is not used in webcam mode.
- **The installer's last button** is "Back to the webcam" instead of "Close the installer" when the user came from
  the webcam's firmware screen: closing the installer quits the app, which would end the webcam too.
- **No third-party app names on any screen.** The OBS-only steps (Media Source, Local File) move to the guide.

## 3. State

One reducer, `web/apps/local/src/mode.ts`: `loading` until the app answers whether the webcam works here, then
`chooser`, `firmware` or `webcam`. The installer's reducer (`flow.ts`) and the webcam's (`webcamFlow.ts`) keep their
own states inside their modes; the installer's state lives in App, so it survives a switch (M3).

| From | Action | To |
|---|---|---|
| loading | probe: webcam works here | chooser (suggestion set) |
| loading | probe: no webcam | firmware |
| chooser | choose firmware / webcam | that mode |
| firmware / webcam | switch to the other | the other, unless locked or no webcam |
| webcam | firmware for the webcam | firmware, remembers the way back |
| firmware (from webcam) | back to the webcam | webcam |
| any | lock on / off | same mode; switching blocked while on |

## 4. Acceptance criteria

Deterministic, page tests (`mode.test.ts`, `App.test.tsx`, `Webcam.test.tsx`) and the e2e contact sheet
(`e2e/modes.spec.ts`, 1280 and 390 px):

- C1 (S1). With the webcam available, the first screen is the chooser: heading "What do you want to do?", two
  buttons, no installer step and no webcam control.
- C2 (S2). With the camera added to video apps or a session running, the webcam choice carries the mark
  "Set up on this Mac" or "Live now"; the screen stays the chooser.
- C3 (F1). In firmware mode the header shows "Firmware", the tab title is "EPM2Mod Firmware", and `main` has no
  text "webcam" (default path; the from-webcam path has "Back to the webcam").
- C4 (F2). On the default path the installer's steps and their tests are unchanged (`flow.test.ts`, `App.test.tsx`,
  `e2e/install.spec.ts`).
- C5 (W1). In webcam mode the header shows "Webcam", the tab title is "EPM2Mod Webcam", and the page has no text
  "installer" (any case).
- C6 (W2). No screen of the app contains Zoom, Meet, FaceTime, OBS, Teams, Skype or Webex (a test scans every state).
- C7 (W3). The webcam's firmware button opens firmware mode; the Install step's primary button is "Back to the
  webcam" and leads to webcam mode without quitting the app.
- C8 (M1). The header's switch changes the mode in one click, and the other mode's content is not in the page.
- C9 (M2). The switch is disabled, with its reason as visible text, while a session runs and while a firmware job
  writes.
- C10 (M3). Firmware mode at the Firmware step, switch to Webcam and back: the Firmware step shows, with the same card.
- C11. No webcam here: the first screen is the installer's Start step, with no switch.
- C12. Every mode transition has a reducer test, including the blocked ones.
- C14 (W4). When the webcam screen first shows a set-up camera (ready or stopped), it sends Start once; after a Stop it
  stays stopped (`Webcam.test.tsx`, `e2e/webcam.spec.ts`).
- C15 (W5). No screen shows an image or "No picture" unless the webcam is live, paused for a photo, or warm.
- C16 (W6). The status of the running states is one of: Ready, Connecting…, Live, Live: the camera is warm…,
  Paused: the camera is saving a photo, Camera disconnected…, Stopping…, Stopped (`webcamFlow.test.ts`).
- C13. After a mode change, the new mode's `h1` has focus; the header fits 390 px without horizontal scrolling
  (e2e: `scrollWidth <= clientWidth`).

## 5. Blind second opinion (haiku, 2026-12-16) and the answers

Taken: the probe is specified (1); the lock is shown with its reason instead of hidden (5); focus moves to the new
heading and the header width is checked at 390 px (6, 7); C3 and C5 are scoped to the page's content and the default
path (8, 9); the firmware button is named as the one deliberate cross-mode path (11).
Not taken: reading the camera's firmware in the chooser (2): it needs a camera session the user has not started, and
a wrong firmware already has its own screen. Error paths (3, 4) are the two modes' existing screens, unchanged
(`webcamFlow.ts` section 2 of experiments/2026-12-15-webcam-controls/DESIGN.md; the installer's Build step). M3 (10) costs
no state: the installer's reducer moves up to App. The launcher decision (last point) is by mainstream practice, as
the owner asked.

## 6. UX review (blind reviewer, novice persona, tasks T1 to T5, every state at 1280 and 390 px)

Round 1: one major. The closed screen kept a switch that could not work; the switch now hides there (C8). Taken
minors: the switch stays grayed while the webcam stops (C9); the chooser's cards carry an arrow; the contact sheet
shows the EPM2Mod path from the webcam's firmware screen. Not taken: a line about the missing webcam on other
computers (settled), and the server's problem sentences and the installer's steps (out of scope).

Round 2 (a new reviewer): no blocker or major; every criterion passes. The nine minors are wording proposals
(the secondary buttons on setup screens, the Start line, the grayed switch's reason while connecting or stopping,
the streaming-app sentences in Settings) and are left for the owner's read.

Owner's test of the signed build 54756b7e (2026-12-16): the stream works in a video app. Added from it: W4 to W6 and
C14 to C16 (auto-start on open, as Elgato Camera Hub, Logitech G Hub and OBSBOT Center show the live picture on open;
no empty box; one short status). Round 3 reviews them with task T6.

Round 3 (a new reviewer, with T6 for W4 to W6): no blocker or major; C1 to C16 pass. Taken: the camera's name no
longer breaks at its hyphen in the hint. Left for the owner: "Live" alone when a call receives the picture (the
owner asked for one short line), the grayed switch's reason while the camera is disconnected, and the repeated
"Webcam" in the header and the title.
