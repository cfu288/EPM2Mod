# 2026-12-30: next-release-2, the features for the next release in one build

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-30 | `data/builds/next-release-2.json`, label 2027.03.28: webcam-19 with `raw-edit-sharpness`, `myset-cycle`, `myset-lens`, `playback-cable` and `next-release-2-log` | Standard `e16ea4a59f176dcde7eb77653e83399c7fe248558e5761d40e49e3aa5be91a25`; Disable IBIS `932d38c3fb807af274f91c66b7ff07f8e6f30f87af16e09401df7d0c9f7b527d` | Disable IBIS flashed over USB in MTP from the Pi. 102 of the 106 cases of the full run passed, and three of the other four passed in a repeat (below). [next-release-3](2026-12-30-next-release-3.md) replaces it. |

Three of the features ran on the camera in two earlier builds: Sharpness in
[raw-edit-sharpness-1](2026-12-30-raw-edit-sharpness-1.md), and Myset Cycle and Mysets by Lens in
[myset-21](2026-12-30-myset-21.md). Their specs are the same here. Playback with the USB cable in is new and ran only in the
emulator ([plan](../../gen/playback-cable/PLAN.md)). The log spec names the log dictionary that has the events of all four.
[next-release-1](2026-12-30-next-release-1.md) is the same build without playback over USB, and stays as the fallback.

## Installation

The times are UTC, 5 hours after the clock of the rig. The image was written at 22:32:45, the screen said OK at 22:36, and
the label was read at 22:37:08. Every setting came back.

## First look by hand, over the cable

| Step | What the camera showed |
|---|---|
| PLAY in live view | GUI 0x3000: the newest photo with its histogram (setting 27 is 7) |
| RIGHT | GUI 0x3000: the list wraps round to the oldest file, a movie |
| INFO on the movie | Setting 27 changes between 0 and 4 only. The Light Box and the histogram do not come up on a movie |
| PLAY | Live view 0x5100. The settings came back, and no file was left on the card |

## The camera cases of playback over USB and the Light Box

Ten of the 12 cases passed. The two that failed:

- `the_computer_works_in_playback`: the computer had deleted the newest photo, and PLAY then asked for that photo. The camera
  keeps its list of photos from before the delete. [next-release-3](2026-12-30-next-release-3.md) fixes this.
- `raw_data_edit_from_playback`: the card had two files of one name in two folders, and the suite took them for one. The suite
  now compares the folder too.

## The full camera run

The run was driven by the Pi over MTP on 2026-12-30 and 2026-12-31 (UTC) and took 1 h 54 min: 102 passed, 2 failed, 2 were skipped.

| Case | First result | Cause | Then |
|---|---|---|---|
| `camera API.a_photo` | Failed: the photo had f/3.2, and the focus had said f/3.5, at the same shutter time | The case asked for the same aperture. It now compares the exposure as one value | Runs again on next-release-3 |
| `camera restore.session_end` | Failed: `FileExistsError: EPM2CMD.BIN` | A script file of an earlier manual run was on the card, and the case does not replace a file it did not write | The file was removed. Passed at 01:43 |
| `card over USB.write`, `card over USB.remove` | Skipped | The same file | Passed at 01:46 |

`session_end` now looks for that file before it starts. The results are in `docs/camera-runs/cases/`.
