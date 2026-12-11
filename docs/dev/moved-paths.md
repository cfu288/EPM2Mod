# Moved paths

Dated notes (`experiments/` and `docs/camera-log/`) keep the paths that existed when they were written. This table maps each moved path to its current location. A folder row covers every file inside it.

| Old path | New path | Since |
|---|---|---|
| `patches/history/NAME.json` | `data/specs/NAME.json`, marked `history` in `tools/space-ledger/superseded.tsv` | 2026-11-19 |
| `patches/history/README.md` | `data/specs/HISTORY.md` | 2026-11-19 |
| `raws/`, `references/` | `.local/raws/`, `.local/references/` (not in git) | 2026-11-19 |
| `tools/doclint.py` | `.githooks/doclint.py` | 2026-11-19 |
| `tools/doc_links.py` | `.claude/hooks/doc_links.py` | 2026-11-19 |
| `tools/doc_links.json` | `docs/links.json` | 2026-11-19 |
| `tools/third_party/ste100/` | `third_party/ste100/` | 2026-11-19 |
| `experiments/2026-11-17-auto-iso-min-shutter/scripts/mkspec_lss_core.py`, `scripts/lss.s` | `gen/lss-core/mkspec.py`, `gen/lss-core/lss.s` | 2026-11-19 |
| `experiments/2026-11-19-build-label/scripts/mkspec_label.py` | `gen/build-label/mkspec.py` | 2026-11-19 |
| `experiments/2026-11-18-stock-filters/scripts/mkspec_structure.py`, `scripts/mkspec_loader.py` | `gen/stock-films/structure.py`, `gen/stock-films/loader.py` | 2026-11-19 |
| `tools/build.py`, `tools/make_firmware.py`, `tools/fetch_stock.py` | removed: `uv run epm2mod make`, `uv run epm2mod fetch-stock` | 2026-11-19 |
| `tools/emu/` | `emulator/` | 2026-11-19 |
| `third_party/om-emu/` | `emulator/om-emu/` | 2026-11-19 |
| `docs/camera-log.md` | `docs/camera-log/`, one file per flash | 2026-11-19 |
| `docs/install.md`, `docs/flashing.md`, `docs/debug-log.md` | `docs/user/` | 2026-11-19 |
| `docs/cli.md`, `docs/look-file-format.md`, `docs/firmware-format.md`, `docs/firmware-map.md`, `docs/logging.md`, `docs/model-matrix.md`, `docs/code-space-map.md`, `docs/code-space-map.tsv`, `docs/memory-map.svg` | `docs/reference/` | 2026-11-19 |
| `docs/conventions.md`, `docs/feasibility.md`, `docs/verification.md`, `docs/art-filter-slots.md`, `docs/art-slots-evaluation.md`, `docs/film-emulation.md`, `docs/film-sim-comparison.pdf` | `docs/dev/` | 2026-11-19 |
| `docs/todo.md` | `TODO.md` | 2026-11-19 |
| `docs/space-candidates.tsv`, `docs/space-bounds.tsv`, `docs/space-pointer-waivers.tsv`, `docs/space-superseded.tsv` | `tools/space-ledger/candidates.tsv`, `bounds.tsv`, `pointer-waivers.tsv`, `superseded.tsv` | 2026-11-19 |
| `patches/` | `data/specs/` | 2026-11-19 |
| `builds/` | `data/builds/` | 2026-11-19 |
| `pinned-build.json` | `data/pinned-build.json` | 2026-11-19 |
| `looks/` | `data/films/` | 2026-11-19 |
| `logs/` | `data/logdict/` | 2026-11-19 |
| `src/epm2mod/` | `cli/src/epm2mod/` | 2026-11-19 |
| `tests/` | `cli/tests/` | 2026-11-19 |
| `pyproject.toml` (the package) | `cli/pyproject.toml`; the root `pyproject.toml` is the uv workspace | 2026-11-19 |
| `docs/dev/art-filter-slots.md` | removed (the compiled-slot design of 2026-11-12); the stage dispatch and today's routing are in `docs/dev/colour-pipeline.md` §2; the old text is in git at d7dc900 | 2026-11-20 |
| `docs/dev/art-slots-evaluation.md` | removed (a dated evaluation of 2026-11-12, superseded by films-12 and the card path); the text is in git at d7dc900 | 2026-11-20 |
| `data/films/fits/`: 33 fits no list names (the films' fits before 2026-11-21 and their `-c1` corrections, e.g. `portra.npz`, `portra160-c1.npz`) | removed; the catalog uses `*-n2.npz` (`data/films/README.md`); the files are in git at d38cf0a | 2026-11-21 |
| `experiments/2026-11-21-peaking-mf/scripts/mkspec.py` | `gen/peaking/mkspec_mf.py` (writes only the spec; the build description is `data/builds/peaking-mf.json`) | 2026-11-21 |
| `tools/setup.sh`, `emulator/setup.sh` | removed: `uv run epm2mod init` | 2026-11-25 |
| `tools/checks.py`, `emulator/opcheck.py` | removed: `uv run epm2mod make NAME` holds these checks of a candidate, `tools/ci.sh` runs them on a tested build | 2026-11-25 |
| `emulator/hookcheck-allow.tsv` | removed: the check compares with the pinned build; the evidence is in git at f41e8fd and in `docs/dev/load-order.md` section 5 | 2026-11-25 |
| `experiments/2026-11-14-focus-peaking/scripts/scen_guard.py` | `emulator/scenarios/scen_guard.py` | 2026-11-25 |
| `data/builds/films-start-texts-artbkt.json` | removed; in git at b1b8b1e as `experiments/2026-11-20-raw-edit-art-bkt/films-start-texts-artbkt.json` (a record: the load-order check refuses its specs against film-tables-fix, so it is not a build to make again) | 2026-11-26 |
| `data/builds/raw-edit-film-name.json` | removed; in git at b1b8b1e as `experiments/2026-12-01-raw-edit-film-name/raw-edit-film-name.json` (a record of the candidate on peaking-mf, never flashed: the load-order check refuses its specs against the pinned build, so it is not a build to make again) | 2026-12-02 |
| `data/builds/snap-probe-2.json` | removed; in git at b1b8b1e as `experiments/2026-11-28-snap-focus/snap-probe-2.json` (a record of the probe on light-box-dial: the free-space check refuses its specs against raw-edit-film-name, so it is not a build to make again) | 2026-12-02 |
| `data/builds/snap-probe-3.json` | removed; in git at b1b8b1e as `experiments/2026-11-28-snap-focus/snap-probe-3.json` (a record of the probe on light-box-dial: the free-space check refuses its specs against raw-edit-film-name, so it is not a build to make again) | 2026-12-02 |
| `gen/snap-probe/mkspec.py` | `experiments/2026-11-28-snap-focus/scripts/mkspec_snap_probe.py` (a record: the probes do not ship, and the generator writes the current event dictionary's build id, so it no longer makes the flashed probe specs) | 2026-12-02 |
| `docs/guide/preset-mf.md` | `docs/guide/snap-focus.md` (the feature is called snap focus; the camera menus keep Preset MF) | 2026-12-02 |
| `experiments/2026-12-07-sdk-api/family.tsv`, `experiments/2026-12-07-sdk-api/sdk-api.tsv` | `data/cam/family.tsv`, `data/cam/sdk-api.tsv` | 2026-12-07 |
| `experiments/*/`: every file that is not a script or a note (results, images, test RAWs, draft specs, tables made from the firmware) | removed in two steps; the files are in git at 0fe516d (the 413 images, test RAWs and large results) and at b1b8b1e (the rest) | 2026-12-08 |
| `experiments/2026-11-09-film-portra/calib/model3.npz` | `data/films/lut-model-calib.npz` | 2026-12-08 |
| `experiments/2026-12-07-sdk-api/scripts/epm2usb.py` | `cli/src/epm2mod/camshell.py`, the command `uv run epm2mod cam` (the old script stays as a record) | 2026-12-07 |
| `experiments/2026-12-08-runner-2/scripts/myset40.src`, `experiments/2026-12-08-runner-2/scripts/smoke.src` | `gen/card-runner/tests/myset40.src`, `gen/card-runner/tests/smoke.src` (the unit tests and the guide read them) | 2026-12-08 |
| `experiments/2026-12-04-myset-latch/` to `experiments/2026-12-08-runner-2/`: every file that is not a script or a note | removed; the files are in git at ef5ea69 | 2026-12-08 |
| `data/builds/myset-button-4.json`, `data/builds/myset-issue40.json` | removed: candidates whose specs the pinned build `runner-2` replaces (`myset-log-2`, `myset-modescreen-2`), so they can no longer be made; the camera log keeps their rows, and the files are in git at ef5ea69 | 2026-12-08 |
| `gen/card-runner/script.py`, `gen/card-runner/source.py` | the command `uv run epm2mod script` (`cli/src/epm2mod/camscript.py`, `cli/src/epm2mod/scriptlab.py`); `script.py blocklist` is `gen/card-runner/screens.py` | 2026-12-08 |
| `experiments/2026-12-08-myset-panel/scripts/myset-panel-4.src` | `gen/card-runner/tests/myset-panel-4.src` (the unit tests and the guide read it) | 2026-12-09 |
| `experiments/2026-12-08-myset-panel/scripts/arm-4.txt`, `experiments/2026-12-08-armed-start/scripts/after.txt` | `data/cam/script-arm.txt` (without the check of the script's length), `data/cam/script-after.txt` | 2026-12-09 |
| `experiments/2026-12-08-screen-grab/scripts/grab2png.py`, `experiments/2026-12-08-screen-grab/scripts/shot2png.py` | `tools/grab2png.py`, `tools/shot2png.py` | 2026-12-09 |
| `experiments/2026-12-08-armed-start/` to `experiments/2026-12-08-screen-grab/`: every result file, the other test sources (`*.src`) and the other arm scripts (`arm*.txt`) | removed; the files are in git at 5918889 | 2026-12-09 |
| `gen/card-runner/replay.mjs`, `gen/card-runner/deny.json`, `gen/card-runner/destructive.json` | `emulator/script-replay.mjs`, `data/cam/script-deny.json`, `data/cam/script-screens.json` | 2026-12-08 |
| `data/builds/combined-2.json` | removed: a candidate whose text runner (`card-runner`) takes bytes that the pinned build `myset-panel-6` uses for the Myset place (`myset-panel-4`), so it can no longer be made; the camera log keeps its rows, and the file is in git at 1b231d81 | 2026-12-09 |
| `experiments/2026-12-09-release-test/scripts/` (`release-1.src` to `release-3.src`, `release_check.py`), `expected.json`, `host/` | `tools/release-test/`; the ISO LOW scripts `release-4*.src` are removed (in git at test/release-test 8d0d2dd8) | 2026-12-10 |
| `experiments/2026-12-10-probe-159/probe-159.src`, `probe-159b.src`, `experiments/2026-12-10-help-box/scripts/help-box.src`, `experiments/2026-12-10-card-corruption/usb-probe-on.txt` | removed: one-time probes, recorded in their notes; the files are in git at c0b0f007 | 2026-12-10 |
| `experiments/2026-12-10-myset-touch/scripts/touch.sh`, `label.sh`, `touch-probe.mjs` | `tools/release-test/lab/`; `tools/release-test/lab/run.sh NAME` runs them, and `tools/ci.sh` runs it on the pinned build | 2026-12-10 |

## Renamed commands

Developer commands moved into command groups on 2026-12-10. The old command names no longer work. Commands for camera owners kept their original names.

| Old command | New command |
|---|---|
| `epm2mod builds` | `epm2mod build list` |
| `epm2mod make` | `epm2mod build make` |
| `epm2mod lint` | `epm2mod build lint` |
| `epm2mod pin` | `epm2mod build pin` |
| `epm2mod apply` | `epm2mod build apply` |
| `epm2mod init` | `epm2mod repo init` |
| `epm2mod generate` | `epm2mod repo generate` |
| `epm2mod fetch-stock` | `epm2mod repo fetch-stock` |
| `epm2mod films pack` | `epm2mod look pack` |
| `epm2mod log` | `epm2mod log decode` |
| `epm2mod cam run, cam snapshot, cam diff` | `epm2mod camera run, camera snapshot, camera diff` |
| `epm2mod package` | `epm2mod release package` |
| `epm2mod release` | `epm2mod release check` |
