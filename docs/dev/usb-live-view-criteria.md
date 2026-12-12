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
