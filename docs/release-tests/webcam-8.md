# Release test plan for webcam-8

Build: `webcam-8`, which is the pinned webcam-7-pin-hole-wb with three more specs:
- `usb-lcd`: the screen dims while the camera is connected over USB.
- `frame-list`: the webcam's frame list.
- `usb-flash-mtp`: the firmware update over USB in MTP.

The build keeps the card runner (`developer_tool`), as myset-panel-14 did for v2026.12.11. Its release needs `--developer-tool`.
Since: `v2026.12.11`.

This plan is written ahead of the camera run for the Disable IBIS image `2a8d0d03ae6903cc7fca2e81f58e986b4455852c54fe18c365a2fe8563ffb1b3` (label 2027.02.25; standard `f9123c20608502610c7a7a2e8cc0024c1b1725e214d67587a3a400acc8c04530`). Nothing carries over: every run is on this image, and the sealed camera run record comes from it. Each script is staged for this build using `tools/release-test/stage.py webcam-8 OUT --looks EPM2LOOK.BIN` (the release look pack).

Every criterion is decided by a program. For the camera scripts, `epm2mod script read` and the e2e suite output `PASS ID` or `FAIL ID`. The webcam criteria come from the e2e tests in `cli/tests/e2e/test_webcam.py` on macOS on mains power, as for webcam-7-pin-hole-wb. The scripts named in the table decide the screen, frame list and update criteria as in camera task 047c. The CLI stack adds them to the e2e suite before this run. `epm2mod release record --record FILE --read FILE` writes the results into the Result section.

| Spec | For the photographer | Criterion | Success | Deterministic | Other evidence |
|---|---|---|---|---|---|
| `card-looks-11` | A film simulation loaded into ART 6 (Pin Hole) develops with the same white balance as in the other eleven entries | LOOK | LOOK (run 2): after running Load Looks with the release look pack, each JPEG's EXIF ImageDescription matches the exact name of the film simulation for the ART entry chosen by the script | yes | White balance check: on this image, LUT camera check run 12 (2026-12-15) read WB_RBLevels 520 470 256 256 on all 13 JPEGs, including ART 6 (compared with 506 424 on webcam-7), and ART 6 scored 0.65 on All colors ([camera log](../camera-log/2026-12-15-webcam-7-pin-hole-wb.md)) |
| `usb-tools-12` | Developer tool: in USB mode MTP, the Mac app streams the camera's live view to OBS as a webcam without restarting past the muxer's table, and supports taking a photo from the computer during the stream | W2, W3, W4, W5, W7, W8, W9, W13, W14, RULE | Soak: W2 USB product 0x012F; W3 1920 x 1080, at least 29.5 fps, under 1 % missed; W4 no gap over 0.5 s and no restart; W5 card free space unchanged and writes skipped; W7 a client received frames; W8 ended by Stop, switch word 0; W9 median delay 50 ms or less; W14 start and end lines present. RULE: `stop_rule` returns `pass` (at least 2 table wraps and a flat body thermistor for 15 min, within 2 h). W13: in the `--tether` session, each photo lands and the stream resumes within 5 s | yes | No camera run of the stream on this image or on webcam-7 yet (queue 003 requires the Mac). On webcam-5 and webcam-6, W13 failed at 5.07-5.50 s ([camera log](../camera-log/2026-12-14-webcam-6.md)) |
| `card-runner-end-6` | A Run Custom Script run ends on the Firmware screen instead of focusing three times | END | END (run 3): in the decoded Debug Log, `cmd_end` with status 0 is followed by `cmd_shown`, with no shutter key press between them | yes | release-3's END passed on webcam-7 (e2e camera run 2, 2026-12-14, on the `fix/e2e-camera-run-1` branch) |
| `usb-lcd` | While the camera is plugged in over USB in MTP with no webcam session, and after a webcam session, the screen dims after the Backlit LCD time and a button press wakes it; nothing changes in Storage or during a webcam session | LCD1, LCD2, LCD3, LCD4 | LCD1: in MTP with no session, the level word 0x605A5C74 reads 1 at the Backlit LCD time + 3 s after the connection, and the Debug Log has `usb_lcd` action 1. LCD2: during a webcam session the mode word 0x605A5C70 reads 0 and the log has action 4 or 5, never 1. LCD3: after the session, the log has action 6 and the level reads 1 at the Backlit LCD time + 3 s after `live 0x200`. LCD4: in Storage, mode 0 and level 0 at the Backlit LCD time + 3 s, and only action 3 | yes | usb-lcd-frames 2027.02.22, camera task 047c: F2, F5, F7 (047), F8 pass ([camera log](../camera-log/2026-12-18-usb-lcd-frames.md)) |
| `frame-list` | The webcam's picture has no broken or repeated frames: the camera lists each finished frame, and the Mac cuts every frame at its exact size | FL1, FL2, FL3, FL4, FL5, FL6 | From the soak's probe files (`analyze_047.py`): FL1 no hole and no repeated frame number after the first frame; FL2 `cuts.stale` 0 and every frame after the first poll cut from the list; FL3 0 decode errors in the client's stream; FL4 every list entry ends 1 byte before the next listed frame (at least 1,000) and every frame given out has its listed size; FL5 the median gap before a wrap frame within 10 ms of the others. FL6: no word of 0xBE4F7198-0xBE4F9000 outside the list changes around the soak, and the magic word is set | yes | usb-lcd-frames 2027.02.22, camera task 047c: S1-S7 and M1 pass |
| `usb-flash-mtp` | A computer can update the camera's firmware over the same USB mode the webcam uses (MTP), without switching to Storage | MTP1, MTP2, MTP3 | MTP1: `mtpflash.py probe` prints `0x911C 0x2001`. MTP2: `mtpflash.py write` finishes with 0x9123 taken after the camera's check passed (results/webcam-8.jsonl), and after the camera restarts `epm2mod camera label` reads 2027.02.25. MTP3: the Debug Log read after the restart has `usb_fw_reg` and `usb_fw_op` records and no `usb_fw_refused` | yes | Emulator only so far: `fwmtplab.mjs` passes on this image (experiments/2026-12-18-usb-flash-mtp/NOTES.md) |

## Regression

Every feature from v2026.12.11 is retested on this image.

| Run | Script | Criteria | Host checks |
|---|---|---|---|
| 1 | `release-1.src` | PRE C1 C2 C3 C4 C5 C6 C7 C8 C11 PNL GRB BTN LINES GATE B50 LIST | HLP STK |
| taps | after run 1, with the cable unplugged, five taps (`experiments/2026-12-09-release-test/NOTES.md`, section 9) | | TCH LIST |
| 2 | `release-2.src` | PRE ROWS FN DROP REC FNF PMF MOV LOOK GRB | LOOK |
| 3 | `release-3.src` | PRE RAW GRB END | RAW |
| 4 | `regression-shipped.src` | PRE IBS IV LG LBX SPT LSS PK LOOK ABK | IBS ABK |
| webcam | `test_soak`, `test_tether` (one `camera webcam --tether` session with 2 photos), `test_photo_pause` | W2 W3 W4 W5 W7 W8 W9 W13 W14 RULE FL1 FL2 FL3 FL4 FL5 | |
| screen | after the soak: the Backlit LCD watch and the Debug Log read (`experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py`, as camera task 047c) | LCD1 LCD2 LCD3 LCD4 | |
| list RAM | before the first recording and after the soak (`listram.py save` and `compare`, as camera task 047c) | FL6 | |
| MTP update | last: `mtpflash.py write webcam-8 build/webcam-8-no-stabilizer.BIN --i-flash-a-known-build` right after a power-on, which writes this image again over MTP | MTP1 MTP2 MTP3 | |

Before the camera run, the following checks pass in the emulator on both variants: `emulator/hookcheck.py`, `boot-test`, `update-path-test`, `tools/freespace.py check --build`, `gen/usb-lcd/cells.py`, `gen/usb-lcd/lab.mjs`, `gen/frame-list/check.py`, `gen/frame-list/lab.mjs`, `fwmtplab.mjs`, and `script check` on all four scripts.

## Status of the criteria

| Criteria | State |
|---|---|
| LCD1-LCD4, FL1-FL6 | Passed on usb-lcd-frames 2027.02.22 (camera task 047c), not yet on this image |
| MTP1-MTP3 | Emulator only |
| Runs 1 to 4, taps, webcam, invariance | Need to be run on this image |

## Known issues

The owner accepted these criteria as failing. `release check` does not refuse the release on their FAIL, but the run must still give each a PASS or FAIL line.

| Criterion | Accepted | Measured |
|---|---|---|
| W13 | owner, 2026-12-15 | The stream comes back 5.07-5.50 s after a photo, against 5 s: webcam-5 5.13-5.20 s, webcam-6 5.07-5.50 s ([camera log](../camera-log/2026-12-14-webcam-6.md)). Card fill is not the cause (+0.13 s) |

## Invariance

| Criterion | What must not change | Success | Deterministic |
|---|---|---|---|
| SHUT | Shutter count | In each run, the `sdk api l06` RELEASE value after the run equals the pre-arm RELEASE value plus the run's pictures (`expected.json`) | yes |
| SETS | Every setting not written by the script | `release_check.py`: no setting outside the run's list in `expected.json` differs between the arm and post-run reads | yes |
| CARD | Files on the card | Only the run's pictures, screen dumps, and EPM2LOG.BIN are added or modified; nothing is deleted. No empty MOV remains after the webcam runs | yes |
| LOG | The run's Debug Log | One start entry for the run, no firmware errors other than the two stock DMA codes, and no gap markers | yes |
| FLOW | Camera state after the full flow | `test_flow`, after the session's camera scripts: from the session's start the shutter count rises by the runs' pictures, and no setting differs unless declared in `cli/tests/e2e/expected.json` "flow" | yes |
| LABEL | Running firmware | `test_label`: the label that `epm2mod camera label` reads over MTP is `2027.02.25` (the Firmware screen's `EPM2Mod 2027.02.25`), and `release record` refuses a record whose firmware is not the sha256 above | yes |
