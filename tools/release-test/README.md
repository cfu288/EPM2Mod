# Release test

The camera test of a release build. The release plan in `docs/release-tests/NAME.md` names its criteria; these files
run them.

| File | Use |
|---|---|
| `release-1.src` to `release-3.src` | The three camera scripts. Stage each with `uv run epm2mod script stage FILE CARD --build NAME --disable-ibis`; release-2 also needs `--looks EPM2LOOK.BIN` |
| `host/arm-1.txt` to `arm-3.txt`, `host/after.txt`, `host/after-taps.txt` | The cable scripts before and after each run, and after the taps of TCH that follow run 1: they read the settings, the shutter count and the label, and arm the run. Save the taps' transcript as `after-taps.log` in the run 1 folder: SETS then checks the run and the taps apart |
| `regression-shipped.src`, `host/arm-regression.txt` | The regression run over the features shipped before the Myset release, and its arm. Its plan is `docs/release-tests/regression-shipped.md`; `release_check.py --regression RUN LAB` gives its host checks, `--flow OUT --run regression` its FLOW |
| `host/help-on.txt` | The cable script before run 1 that turns menu help On, so the help box of stop 6 can open |
| `host/before-flow.txt`, `host/restore.txt`, `mkflow.py` | The first and the last cable step of a release flow, written by `mkflow.py` from the settings the test may change (`gen/run.sh` runs it). `before-flow.txt` reads the camera and saves those settings. The runs keep their test values. `restore.txt` writes the saved values back and reads the camera again. `release_check.py --flow FOLDER` compares the two reads (FLOW) |
| `expected.json` | What each run may change: pictures, settings and files; `taps`: the settings the taps of TCH may change |
| `release_check.py` | The host checks (HLP, STK, LOOK, SHUT, SETS, CARD, LOG, RAW) on the run folders and the emulator's replay; `--tch`, `--lbl` and `--list` read TCH, LBL and LIST from a Debug Log |
| `usb-probe.sh`, `host/debug-log-on.txt` | The USB probe, run on the Mac: Debug Log On by cable, a 43 MB copy to the card, the owner's cable pull and card move, then the checks in the card reader. `release_check.py --usb OUT` gives the verdict USB |
| `console_check.py`, `console_run.mjs`, `console-lines.txt` | CON: `uv run python tools/release-test/console_check.py NAME` boots stock and the build's Disable IBIS image in the emulator, 131 times each, types the 1,546 inventory lines and the shot sequence, and compares each answer with stock. Run it on a computer with many cores |
| `check-scripts.sh` | The emulator check of each release script on the build it names, with the release look pack (made by `epm2mod films set`). `tools/ci.sh` runs it |
| `lab/run.sh NAME` (`lab/touch.sh`, `lab/label.sh`, `lab/list.sh`, `lab/touch-probe.mjs`) | The emulator checks of the Myset touch, label and list specs on the build NAME's Disable IBIS image: each touch case, the label after each way in and out of a Myset (`label.sh`, up to myset-panel-13), the list at every cursor place with the mark of the Myset that is on and a touch with the cursor elsewhere (`list.sh`, from myset-panel-14), and the Myset banks after a load and leave. `tools/ci.sh` runs it on the pinned build |

After the runs: `uv run epm2mod script read EPM2LOG.BIN SOURCE --build NAME --disable-ibis` for each run, then
`uv run epm2mod release record NAME --read FILE ... --firmware E1019999.BIN`. The background is in
`experiments/2026-12-09-release-test/NOTES.md`.
