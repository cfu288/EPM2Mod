# App menu and tethered shooting as a tool (2026-12-17)

Owner decisions (2026-12-17): the header's single "Switch to …" button implied there were only two modes. It is replaced by a menu on the left side of the header that lists every tool. Tethered shooting moves out of the firmware step "Where to put the files" into its own tool, which appears only when the connected camera runs a build that supports it. This note follows [app modes](../2026-12-16-app-modes/DESIGN.md) and [menu bar](../2026-12-16-menubar/DESIGN.md). Labels: **V** verified, **I** inferred, **U** unknown.

## 1. Stories

| Id | As a photographer, I ... |
|---|---|
| N1 | open EPM2Mod and see "What do you want to do?" with a card for each available tool. |
| N2 | open the menu on the left of the header from any tool, see all tools with the current one checked, and switch to another in one click. |
| N3 | return to a tool right where I left off after switching to another tool and back in the same session. |
| N4 | cannot leave the firmware tool by accident while firmware is being written, and the menu explains why. |
| N5 | pick Start over in the menu to return to "What do you want to do?". |
| N6 | pick Help in the menu to read the guide for the current tool. |
| N7 | see both the app name and the current tool at the top of the window. |
| T1 | plug in a camera running an EPM2Mod build with tethered shooting, and Tethered shooting appears on the start screen and in the menu without restarting. |
| T2 | never see Tethered shooting offered when no such camera is connected. |
| T3 | pick a folder, start, shoot, and stop in Tethered shooting just as before. |
| T4 | stay in Tethered shooting if the cable disconnects during a run. |
| T5 | see only firmware steps in the firmware tool, with no mention of tethering. |

## 2. Decisions

- **How the app detects a build (V, firmware):** a camera's build is visible only over a camera connection, via the build label at `cammovie.LABEL` read with the peek operation. Without a connection, macOS reports only that an E-PM2 in USB mode MTP is on the bus (`macptp.camera_on_usb`, `ioreg`, no connection). The server therefore reads the label once per plug-in, when the page requests the tether state and an E-PM2 is on the bus. This read mirrors the webcam setup check without its decoder: open the link, peek 20 bytes, and close (I: about a second, same as the check).
- **Which builds support tethering:** tethering requires objsync (0x9489). Every build in `cammovie.WEBCAM_LABELS` includes usb-tools-9 to -12, and each of those specs registers objsync (V: data/builds, data/specs). The supported label set is therefore `WEBCAM_LABELS`. A camera with a different label, Olympus's firmware, or no peek operation does not support tethering.
- **No read while the camera is busy:** a webcam session, the webcam check, or a tether run holds the camera. An active webcam session or tether run already proves the build is supported; the check is waited out.
- **`GET /api/tether`** adds a `supported` field: true when a run is active, a webcam session is running, or the label read on this plug-in is in the set. The page polls it every 3 s, except in the webcam setup, so the read never overlaps the webcam check.
- **The menu** is a button on the left of the header (☰, labeled "Menu"), shown in every tool and hidden on the chooser. It lists the tools as radio items (with the current tool checked), followed by Help (the current tool's guide, opened in a new tab) and Start over. It follows the WAI-ARIA menu button pattern: arrow keys move through items, and Escape closes the menu and returns focus to the button.
- **Locked while writing:** the other tools and Start over are disabled, and the first line of the menu reads "Writing, please wait. You can change tools when it is done." The Menu button itself stays enabled so the user can read the reason, and the header's right side says "Writing, please wait" without opening the menu.
- **Start over** returns to the chooser and resets the installer's steps. An active tether run continues on the server; reopening Tethered shooting shows it again.
- **Tethered shooting stays listed** while it is the current tool or a run is active, so unplugging the cable (T4) does not close the tool under the user.
- **Where there is no webcam** (outside the Mac app), the app still opens directly to the installer with no chooser; the menu then contains only the firmware tool and Help, without Start over.
- **Names:** the header displays "EPM2Mod" alongside "Firmware", "Webcam", or "Tethered shooting", and the tab title matches.
- **Removed:** the header switch, the "Shoot tethered" line, the `#page=tether` address, the tether page's own header and "Back to the installer" buttons, and its "macOS only" screen (now unreachable because `supported` is false wherever tethering is not offered).

## 3. State

`web/apps/local/src/mode.ts`: modes `loading`, `chooser`, `firmware`, `webcam`, `tether`.

| From | Action | To |
|---|---|---|
| loading | probe: webcam works here | chooser |
| loading | probe: no webcam | firmware |
| chooser | choose a listed tool | that tool |
| a tool | open a listed tool (menu) | that tool, unless locked |
| a tool | start over (menu) | chooser, unless locked or no chooser exists here |
| webcam | firmware for the webcam | firmware, remembering the way back |
| any | tether: supported or not | same mode; the tool list updates to match |
| any | lock busy / closed / none | same mode |

## 4. Acceptance criteria

All checks are deterministic across the reducer (`mode.test.ts`), page (`App.test.tsx`, `Tether.test.tsx`), e2e (`e2e/modes.spec.ts`, `e2e/tether.spec.ts` at 1280 and 390 px), and server (`test_serve.py`) tests.

- K1 (N1, T2). The chooser shows the heading "What do you want to do?", one card per listed tool (2 without a tethering camera, 3 with one), and no Menu button.
- K2 (N2). In every tool, the first control in the header is the "Menu" button with `aria-haspopup="menu"`. It opens a `menu` containing one `menuitemradio` per listed tool (with the current one set to `aria-checked="true"`), followed by "Help" and "Start over". Pressing Escape closes the menu and returns focus to the button.
- K3 (N2, N7). Selecting a tool from the menu displays it, moves focus to its `h1`, and updates both the header and the tab title to match.
- K4 (N3). Navigating from "Choose what to install" in the firmware tool to the webcam tool and back shows the same step.
- K5 (N4). While a firmware job is writing, the other tools and Start over have `aria-disabled`, the menu and the header display "Writing, please wait", and the reducer ignores open and start over.
- K6 (N5). Choosing Start over returns to the chooser and resets the firmware tool's installer to its first step.
- K7 (N6). Help links to the current tool's guide: docs/user/install.md, docs/guide/webcam.md, or docs/reference/cli.md (`epm2mod camera tether`).
- K8 (T1, T2). The "Tethered shooting" card and menu item appear only while `GET /api/tether` returns `supported: true` or while it is the current tool; changes appear within 3 s outside the webcam setup.
- K9 (T3). The tether e2e test runs through its nine states starting from the chooser card.
- K10 (T4). In Tethered shooting, when `supported` is false, the tool stays open and its menu item remains checked.
- K11 (T5). The firmware tool page contains no text matching "tether" (in any case).
- K12. Server: `supported` is false with no E-PM2 on the bus; true after reading a label in the set; false for any other label or for firmware without peek; one read per plug-in; no read while a webcam session, webcam check, or tether run holds the camera; and true while a tether run or webcam session is active.
- K13. Every mode transition has a reducer test, including locked transitions.
- K14. No screen mentions a third-party app, and both the header and the open menu fit within 390 px without horizontal scrolling.

## 5. Blind second opinion (haiku, 2026-12-17) and the answers

Taken: a plug-in is defined as the server seeing no E-PM2 on the bus at one page poll and one at a later poll; a
firmware update needs the camera off and its card out, so it is always a new plug-in (1, 13); a camera that did not
open is read again at the next poll, and only a firmware without peek counts as "does not tether" (2); the read never
runs while the webcam check runs, and the page does not ask for it in the webcam setup, so the two never overlap (8).
Not taken: a lock timeout (3): the lock follows the job, which ends in done or an error, and both clear it; an
explanation for cameras without tethering (4): the owner chose to show it only with such a camera; Help targets are
the public GitHub pages, which open in the browser (6); the tether screens are unchanged, the disconnected state
included (7). Announcements for cards that appear (9) and the remaining minors are left for the UX review.

## 6. UX review (blind reviewer, novice persona, tasks T1 to T6, every state at 1280 and 390 px)

Round 1: three majors. Taken: the reason for the lock showed only inside the menu; the header now says "Writing,
please wait" too, and the menu's line reads "You can change tools when it is done.". Not taken: the install screen's
single step (test data of the e2e fake job), and Help in two places in the webcam setup (its own link on its screens,
unchanged by this work, and the menu's Help, which is in every tool). Minors left for the owner: the header's tool
name is short ("Firmware") where the menu says "Install or update firmware", and is light gray; no hint of tethered
shooting for a camera without it (the owner's decision).

Round 2 (a new reviewer): no blocker or major; every task succeeds. Minors left for the owner: the header's tool name
(light gray, shorter than the menu's), "Start over" beside the webcam setup's "Back to the start", the lock's reason
says when and not why, and "Writing, please wait" wraps under the header at 390 px. The others are screens this work
does not change (the IBIS option, the step line, the connect steps, the tether intro).
