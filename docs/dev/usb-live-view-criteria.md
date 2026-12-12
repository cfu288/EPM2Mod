# USB live view, stage 1: acceptance criteria

These criteria define what a photographer gets from `epm2mod camera live` with firmware build `usb-tools-3`. They were written before the build and the camera test run. Each criterion has a pass rule computed by a program, so the verdict does not rely on human judgment. The camera test plan is in [usb-tools-3.md](../release-tests/usb-tools-3.md).

Stage 1 connects to the camera in USB mode Storage. On Linux, this requires no root access because a udev rule grants the user access to the device. On macOS, only root can access the camera's Storage interface, and Windows requires binding a WinUSB driver with an admin tool. Both are developer paths. A standard user path on macOS and Windows requires another transport (MTP), which a separate probe tests. The criteria below are written for the user path; wherever the Storage transport cannot meet a criterion without root or admin rights, the row notes this.

| Id | The photographer gets | Pass rule | How it is checked |
|---|---|---|---|
| Q1 | A 1920 x 1080 picture at 30 frames per second | Decoded frames are 1920 x 1080. Over 10 minutes, the command delivers at least 99 % of the frames the camera encoded (29.97 per second), keeping dropped frames under 1 % | `camera live --report FILE` records the encoder's number of each frame and when it was served; at the end the command prints the frame size, the frame rate and the dropped share, and writes them into FILE |
| L1 | A picture no more than 0.3 s behind the live scene, glass to glass | Across 20 changes in front of the lens, the median delay until the same change appears on the computer screen is 0.3 s or less | The command's page `/latency` turns the computer screen black and white once a second and reports the time of each change. The camera films that screen; the command finds each change in the decoded frames and prints the delay from the screen change to the served frame, plus one frame time for the viewer. The guide lists the measured median as the audio offset to set in OBS |
| D1 | A session that leaves the card and camera unchanged | With default options, the card's free space and file list are the same before and after a 10-minute session, apart from one empty movie file per recording. The camera's settings snapshot differs only in counters and battery | `camera snapshot` before and after, compared with `camera diff`; card file listings before and after (`file ls -l`); the camera's skip counter (read by the command) is above 0 |
| D2 | Photos taken during a session saved as normal | Each photo taken from the computer during a session adds one JPEG (and one ORF in RAW+JPEG) to the card, and increases the shutter count by one | Compare the card listing and shutter count before and after |
| D3 | Normal movies after a session, with no computer | After a session that ended without CloseSession (cable pulled, or battery pulled), a movie recorded with the movie button and no computer attached is written to the card: its MOV is over 1 MB | `stage1check.py handmovie`: the card listing after the owner records 10 s by hand |
| F1 | No stuck state when the session ends | After Ctrl-C, closing the page, or unplugging the cable, the camera stops recording (the stop press is printed with its timestamp, and the encoder is observed stopping while the cable is still connected), responds to its buttons, and streams again on the next plug-in with no computer restart | Check the command's log lines; after an unplug, the command waits and resumes streaming when the camera reconnects |
| F2 | One plain sentence stating the cause and fix when startup fails | When the camera is in the wrong USB mode, live view fails to start, the battery is low, no card is inserted, the firmware lacks the required operations, or the computer needs root for this transport: one line naming the cause and the fix, exit status 6, and no movie button press | Unit tests cover every cause; the camera run covers wrong USB mode, no card, and firmware without the operations |
| R1 | A picture that stays up for an hour on mains power | Over 60 minutes on a dummy battery, no gap between frames is longer than 2 s. The camera's recording limit (about 26 minutes) never ends the session: the command restarts recording before reaching the limit, and each restart leaves a gap under 2 s | `--report` records every frame's arrival time; the report lists every gap over 2 s and every restart along with its gap |
| C1 | Camera controls from the computer while streaming | Exposure compensation, shooting mode, white balance, a half press for focus, and taking a photo work from both the page and the command line. Every change goes through the shell's guard so only values in the allow-list are sent, and each setting reads back with the value sent | `camera live` responds to each control with the read-back value; the page and `curl` call the same endpoints |
| S2 | Use in OBS on macOS, Windows, and Linux | OBS displays the picture from both the page URL (Browser source) and the MJPEG URL (Media Source) | One OBS check per OS against a running `camera live`. With the Storage transport, OBS on Linux passes without root, and OBS on macOS or Windows passes when reading a stream served from that Linux computer; serving it from macOS or Windows needs the MTP transport |

## Tethering

These criteria define what a photographer gets from `epm2mod camera tether DIR` with firmware build `usb-tools-5`,
over USB mode MTP on macOS. They were written before the camera run. The camera run is
`stage1check.py tether OUT`: two photos with a `camera live` stream running and two with no stream, each time one
from the computer and one with the shutter button.

| Id | The photographer gets | Pass rule | How it is checked |
|---|---|---|---|
| T1 | Every photo on the computer | Each photo adds its JPEG to DIR, and its ORF when the camera records RAW+JPEG, with the camera's file name and all its bytes. The shutter count goes up by the number of photos taken | `stage1check.py tether`: the camera's shutter count before and after, one JPEG per photo, an ORF for every photo or for none, and each JPEG ends with FF D9. The command checks each file's length against the camera's object information before it writes the file |
| T2 | Photos within a few seconds | From the photo control's answer, the last file of a photo taken from the computer is in DIR within 5 s | `stage1check.py tether` times each photo from the computer. Photos taken with the shutter button are timed from the prompt and listed, not judged |
| T3 | A card that keeps every photo | Tethering removes and changes nothing on the card | Unit test: the command's session sends only the read operations GetStorageIDs, GetStorageInfo, GetObjectHandles, GetObjectInfo, GetObject and GetPartialObject, and refuses DeleteObject and SendObject. Camera: no object of the card's list before is missing after, and the card's free space falls by at least the bytes written into DIR |
| T4 | Tethering during a stream | With `camera live` running, T1 and T2 hold, and the stream keeps Q1's frame rate and R1's gaps outside the photos' pauses | `stage1check.py tether` judges the stream's report as the MTP run does |

Each file line of `camera tether` names the sign that found the photo: `event` (the camera's PTP ObjectAdded event),
`item` (ImageCaptureCore added it to its catalog), `list` (GetObjectHandles lists it) or `next` (GetObjectInfo
answers for one of the 4 handles above the highest seen). Over MTP the camera's object list held only the files
present at the connection (camera run, 2026-12-12). So `list` may never find a photo. Three things are not known
yet: whether the camera sends ObjectAdded, whether ImageCaptureCore's catalog grows, and whether the camera answers for
a file it does not list. The run's `signs that found the photos` line answers all three. If no sign finds a photo,
T1 fails.

## A photo pauses the stream (open)

A photo taken during a session ends the camera's movie. The camera records again only after it has left the photo
state (GUI state 0x5302), so the picture stops for a while: 4.8 s in the MTP camera run of 2026-12-12. The runs that
take a photo for D2 and C1 (`stage1check.py session` and `mtp`) therefore judge Q1's frame rate and R1's gaps
outside that pause, and list the pause itself. This changes the Q1 and R1 rules above for those runs only; the hour
run for R1 takes no photo and keeps the rule as written. Open: whether the pause can be shorter, and whether a photo can leave the movie running.

## Not in stage 1

- A webcam device that apps pick directly (OBS Virtual Camera covers this).
- Sound.
- Recording without a card (the encoder relies on the recorder, and the recorder needs a card: [ENCODER-NO-CARD.md](../../experiments/2026-12-11-usb-live-view/ENCODER-NO-CARD.md)).
