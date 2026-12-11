# Regression test plan for the features shipped before the Myset release

Build: `myset-panel-14` in its Disable IBIS variant, sha256 `ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e`.
The standard image has sha256 `1ea258a6775d1ded2930be0fdb7a136b1e000e5ad27c8f617d8a912a78c48873`.
The card holds the release look pack EPM2LOOK.BIN, sha256 `fa7d950a43149ba061e715e9bb2e1407a75d4ad5d28878bb9f9a6c0bb69ea199`.

This plan is written before the camera run. The run is one camera script of about four minutes,
[regression-shipped.src](../../tools/release-test/regression-shipped.src). It starts in P or A, which the arm script
checks. It ends with the values the owner's camera held after the myset-panel-14 flow.
`epm2mod script read` gives the verdicts of the log and the settings. `release_check.py --regression` gives the
verdicts of the pictures and the screen dump. An expectation marked camera has no emulator reference. The
emulator has no picture pipeline, autofocus or playback.

| Feature | Criterion | Success | Deterministic | Not covered |
|---|---|---|---|---|
| Card runner | PRE | The run ends with status 0, and live view (0x5100) after the first MENU, OK | yes | |
| [Disable IBIS](../guide/disable-ibis.md) | IBS | Stop 1, Shooting Menu 2: both dump files are written, and their menu planes equal the emulator replay's in every pixel (Image Stabilizer gray, the Time Lapse Settings row) | yes | |
| [Interval shooting](../guide/interval-shooting.md) | IV | Time Lapse Settings On by its row: `get 482 == 1`, live view becomes the interval standby (state 0x5B00). Off, then MENU, OK: an `iv_end` event and live view | yes | A sequence of frames: no shot is taken in the standby |
| [Level gauge](../guide/level-gauge.md) | LG | Level Gauge On by its row in LV-Info: `get 273 == 1` | yes | The gauge display: its bars depend on the camera's tilt, and it has no log event |
| [Light Box](../guide/light-box.md) | LBX | Light Box On by its row in ▶ Info: `get 257 == 1` | yes | The two-picture display: playback has one GUI state (0x3000) for every display, and no log event |
| [Spot metering](../guide/spot-metering.md) | SPT | Spot On by its row on the Spot Metering page: `get 593 == 1` | yes | Where the camera meters: the reading depends on the scene |
| [Lowest S/S Setting](../guide/lowest-shutter-speed.md) | LSS | The row's picker one step down from Auto: `get 653 == 1` (60"). Camera: START is P or A; a half press with Auto gives an `iso_exposure` with `iso.used >= 0x700` (ISO 400 or more); a half press with 60" gives `iso.used == 0x600` (ISO 200) | yes, in a room where ISO Auto goes above ISO 200 (myset-panel-14 run 1: ISO 3200 at 1/54 s) | |
| [Focus peaking](../guide/focus-peaking.md) | PK | AF Mode MF (written, then a mode change there and back) and Peaking Red: `get 291 == 1`; camera: `get 25 == 1` and 3 or more `pk_stats` events in 10 s (myset-panel-14 run 1: 38 in 30 s) | yes | |
| [Load Looks](../guide/film-looks.md) | LOOK | Load Looks: `get 449 == 1` and a `card_task` event with `flags.mode == load`. The names of the film simulations: ABK | yes | |
| [ART BKT in RAW Data Edit](../guide/art-bkt.md) | ABK | Image quality RAW: `get 10 == 4`. Camera: one RAW (`shoot_cbs` 219); playback, RAW Data Edit, ART BKT, Yes: three or more `iso_frame_tone` events with `flags.from_raw == 1`, and live view after. Host: the run wrote 3 JPEGs, and their ImageDescriptions hold `Portra 400` and `Velvia` (ART1 and ART2) once each | yes | |

## Invariance

| Criterion | What must not change | Success | Deterministic |
|---|---|---|---|
| SHUT | The shutter count | It rises by 1 from the arm to the after read | yes |
| SETS | Every setting the script does not write | No setting outside `expected.json` "regression" differs between the arm and the after read | yes |
| CARD | The files on the card | Only EPM2LOG.BIN, EPM2MEM.BIN, EPM2S1A.BIN, EPM2S1B.BIN, 3 JPEGs and at most 1 ORF are new or changed; nothing is deleted | yes |
| LOG | The run's Debug Log | One session holds the run, with one boot record, no firmware error other than the two stock DMA codes, and no gap marker | yes |
| FLOW | The camera after the whole flow | From `host/before-flow.txt` to `host/restore.txt` the shutter count rises by 1, and no setting differs unless `expected.json` "flow" declares it | yes |

## Emulator check

`epm2mod script check` runs the script from three starts (`tools/release-test/check-scripts.sh`). Every criterion
passes there. The check lists the expectations marked camera as left to the camera.

## Commands

```sh
uv run epm2mod script stage tools/release-test/regression-shipped.src CARD --build myset-panel-14 --disable-ibis
uv run epm2mod script read EPM2LOG.BIN tools/release-test/regression-shipped.src --build myset-panel-14 --disable-ibis
uv run --with pillow --with numpy python tools/release-test/release_check.py --regression RUN LAB
uv run --with pillow --with numpy python tools/release-test/release_check.py --flow OUT --run regression
```

`RUN` is the run's folder, with the files that run 1 of the release test has. `LAB` is the `cardout` folder of the
script's emulator lab run. `OUT` holds the transcripts before-flow.log and restore.log.

## Result

Not run yet.
