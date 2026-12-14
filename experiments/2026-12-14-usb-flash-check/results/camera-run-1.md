# Camera run 1: the read-only USB firmware check (2026-12-14, 04:45-04:51 UTC)

Camera: E-PM2 on build webcam-5 Disable IBIS (label 2027.02.07, sha256 `23080b8e…6399`), mains power, cable in, USB
mode Storage at the start. Mac checkout `usbflash` at ceb373ff; Storage steps through the cable helper (root).
No replug, no flash, no hands.

| Step | Request | Result |
|---|---|---|
| 1 | `flashcheck.py check fc1 build/webcam-5-no-stabilizer.BIN 23080b8e… 2027.02.07` | PASS. Label 2027.02.07. 0x911C 0x2001 [1]; 0x9125 0x2001 [0x80000001, 0, 0xFFFFFFF9]; 683 × 0x9119 0x2001 in 5.5 s, then complete = 1; 0x9121 0x2001. 0x9122 answered 1 (busy) to 29.6 s, then 2 at 30.6 s with state 0 and 0xA06E02EE = 1 (check passed). Block 0 pages that differ from the image: the same 41 before and after the check. Settings: only the battery readings moved (`out/camera-check.log`, `out/fc1.json`, not in git) |
| 2 | `reboot.cam` (82 = 0 both stores, `prm psave 8` status=0000, `file reboot`) | The transfer ended with Errno 5 (expected); the camera came back as Storage (0x012E) (`out/camera-restart.log`) |
| 3 | `flashcheck.py read fc2 …` | Label 2027.02.07. 39 pages differ, all of them among the 41 of step 1 (0x790000 and 0xBE0000 now match the image: pages the earlier session had written at run time, I). No page differs that matched before. TPC variables back to 0. Settings equal to step 1's except the battery readings (`out/camera-read.log`, `out/fc2.json`) |
| 4 | `to-mtp.cam` (82 = 4, save, `file reboot`) | Back as MTP (0x012F) |
| 5 | `epm2mod camera tether /tmp/fcshot --shoot 1` (twice) | Refused both times before any key: GUI state 0x6005, then 0x0002 |
| 6 | `scripts-run/livegui.py` (read-only plus `live 1`) | After `live 1` the GUI state is 0x0002 for about 1 s, then 0x5100. Tether's first shot checks the state inside that window: a race in `camera tether`, not a camera fault (V camera, this run) |
| 7 | `scripts-run/tether1.py` (tether with a wait for live view after `live 1`) | PASS. Live view after 0.78 s; PC130001.JPG and .ORF landed, latency 6.4 s, setting 31 restored (`out/camera-tether-report.json`) |

Verdict: the camera's own USB firmware check (0x9121) passes the image it runs, no write op was sent, and the camera
restarts and shoots normally afterwards. Wear: 2 restarts, 2 settings saves, 1 shutter press, no replug, no flash.

Defect found (tooling): `camera tether --shoot N` can fire its first shot in the GUI state 0x0002 that follows
`live 1` and refuse with "the camera does not show live view". A wait for `LIVE_VIEW_STATES` after `start_shooting`
fixes it (step 7).
