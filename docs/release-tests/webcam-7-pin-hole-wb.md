# Release test plan for webcam-7-pin-hole-wb

Build: `webcam-7-pin-hole-wb` (myset-panel-14, the v2026.12.11 build, with the USB live view and webcam tool `usb-tools-12`, the card runner ending on the Firmware screen `card-runner-end-6`, and a film simulation in Pin Hole without Pin Hole's white balance `card-looks-11`).
Since: `v2026.12.11`.

This plan is written ahead of the camera run for the Disable IBIS image `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` (label 2027.02.15). Nothing carries over. This build replaces a spec from myset-panel-14 (card-looks-10 with card-looks-11), so every run is on this image. Each script is staged for this build using `tools/release-test/stage.py webcam-7-pin-hole-wb OUT --looks EPM2LOOK.BIN` (the release look pack, sha256 `fa7d950a…a199`).

Every criterion is decided automatically. For the camera scripts, `epm2mod script read` and `tools/release-test/release_check.py` output `PASS ID` or `FAIL ID`. For the webcam, `camwebcam.verdicts` evaluates two saved reports, both from e2e tests in `cli/tests/e2e/test_webcam.py` that run on macOS with mains power. One is from `test_soak`. The other is from `test_tether`: one `epm2mod camera webcam --tether` session with 2 photos. `test_photo_pause` evaluates that session for W13. `camwebcam.stop_rule` evaluates the soak's samples. The webcam tests write their lines for `epm2mod release record` to `build/test-reports/e2e/soak.read` and `tether.read`. The suite's `--record` writes the sealed camera run record with each script's end status. `epm2mod release record --record FILE --read FILE` writes the results into the Result section. When every line passes, it also writes the plan's `Tested` line into a camera log entry.

| Spec | For the photographer | Criterion | Success | Deterministic | Other evidence |
|---|---|---|---|---|---|
| `card-looks-11` | A film simulation loaded into ART 6 (Pin Hole) develops with the same white balance as in the other eleven entries | LOOK | LOOK (run 2): after running Load Looks with the release look pack, each JPEG's EXIF ImageDescription matches the exact name of the film simulation for the ART entry chosen by the script | yes | White balance check: on this image, LUT camera check run 12 (2026-12-15) read WB_RBLevels 520 470 256 256 on all 13 JPEGs, including ART 6 (compared with 506 424 on webcam-7), and ART 6 scored 0.65 on All colors ([camera log](../camera-log/2026-12-15-webcam-7-pin-hole-wb.md)) |
| `usb-tools-12` | Developer tool: in USB mode MTP, the Mac app streams the camera's live view to OBS as a webcam without restarting past the muxer's table, and supports taking a photo from the computer during the stream | W2, W3, W4, W5, W7, W8, W9, W13, W14, RULE | Soak: W2 USB product 0x012F; W3 1920 x 1080, at least 29.5 fps, under 1 % missed; W4 no gap over 0.5 s and no restart; W5 card free space unchanged and writes skipped; W7 a client received frames; W8 ended by Stop, switch word 0; W9 median delay 50 ms or less; W14 start and end lines present. RULE: `stop_rule` returns `pass` (at least 2 table wraps and a flat body thermistor for 15 min, within 2 h). W13: in the `--tether` session, each photo lands and the stream resumes within 5 s | yes | No camera run of the stream on this image or on webcam-7 yet (queue 003 requires the Mac). On webcam-5 and webcam-6, W13 failed at 5.07-5.50 s ([camera log](../camera-log/2026-12-14-webcam-6.md)) |
| `card-runner-end-6` | A Run Custom Script run ends on the Firmware screen instead of focusing three times | END | END (run 3): in the decoded Debug Log, `cmd_end` with status 0 is followed by `cmd_shown`, with no shutter key press between them | yes | release-3's END passed on webcam-7 (e2e camera run 2, 2026-12-14, on the `fix/e2e-camera-run-1` branch) |

## Regression

Every feature from v2026.12.11 is retested on this image.

| Run | Script | Criteria | Host checks |
|---|---|---|---|
| 1 | `release-1.src` | PRE C1 C2 C3 C4 C5 C6 C7 C8 C11 PNL GRB BTN LINES GATE B50 LIST | HLP STK |
| taps | after run 1, with the cable unplugged, five taps (`experiments/2026-12-09-release-test/NOTES.md`, section 9) | | TCH LIST |
| 2 | `release-2.src` | PRE ROWS FN DROP REC FNF PMF MOV LOOK GRB | LOOK |
| 3 | `release-3.src` | PRE RAW GRB END | RAW |
| 4 | `regression-shipped.src` | PRE IBS IV LG LBX SPT LSS PK LOOK ABK | IBS ABK |
| USB | `usb-probe.sh` after the last script run | | USB |
| webcam | `test_soak`, `test_tether` (one `camera webcam --tether` session with 2 photos), `test_photo_pause` | W2 W3 W4 W5 W7 W8 W9 W13 W14 RULE | |

Before the camera run, the following checks pass in the emulator on the Disable IBIS variant: `emulator/hookcheck.py`, `boot-test`, `update-path-test`, the menu comparison `tools/menu-check.sh release webcam-7-pin-hole-wb` (recorded in `webcam-7-pin-hole-wb.json` beside this plan), `tools/release-test/lab/run.sh webcam-7-pin-hole-wb`, and `script check` on all four scripts.

## Status of the criteria

| Criteria | State |
|---|---|
| Pin Hole white balance (card-looks-11) | Measured on this image: run 12, PASS |
| END | Passed on webcam-7, not yet on this image: needs run 3 |
| W2 W3 W4 W5 W7 W8 W9 W14 RULE | Needs the soak on the Mac on mains power |
| W13 | Known issue (see Known issues): its FAIL does not refuse the release. Needs the `test_tether` session for its record |
| Runs 1 to 4, taps, USB, invariance | Need to be run on this image. On webcam-7, e2e camera run 2 failed LSS, ABK, LOG, SETS, and PMFMODES |

No criterion has a sealed run file yet (`runchecks.SEAL`).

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
| LABEL | Running firmware | `test_label`: the label that `epm2mod camera label` reads over MTP is `2027.02.15` (the Firmware screen's `EPM2Mod 2027.02.15`), and `release record` refuses a record whose firmware is not the sha256 above | yes |

## Result

Firmware sha256: `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b`

```text
PASS      W2
PASS      W3
PASS      W4
PASS      W5
PASS      W7
PASS      W8
PASS      W9
PASS      W14
PASS      RULE
FAIL      W13
PASS      PRE
PASS      C1
PASS      C2
PASS      C3
PASS      C4
PASS      C5
PASS      C6
PASS      C7
PASS      C8
PASS      C11
PASS      PNL
PASS      GRB
PASS      BTN
PASS      LINES
PASS      GATE
PASS      B50
PASS      LIST
PASS      HLP
PASS      STK
PASS      SHUT
PASS      SETS
PASS      CARD
PASS      LOG
PASS      WEAR
PASS      PRE
PASS      ROWS
PASS      FN
PASS      DROP
PASS      REC
PASS      FNF
PASS      PMF
PASS      MOV
PASS      LOOK
PASS      GRB
PASS      SHUT
PASS      SETS
PASS      CARD
PASS      LOG
PASS      WEAR
PASS      PRE
PASS      RAW
PASS      GRB
PASS      END
PASS      SHUT
PASS      SETS
PASS      CARD
PASS      LOG
PASS      WEAR
PASS      PRE
PASS      IBS
PASS      IV
PASS      LG
PASS      LBX
PASS      SPT
PASS      LSS
PASS      PK
PASS      LOOK
PASS      ABK
PASS      SHUT
PASS      SETS
PASS      CARD
PASS      LOG
PASS      WEAR
PASS      LABEL
PASS      FLOW
the run ended with status 0
the run ended with status 0
the run ended with status 0
the run ended with status 0
```
