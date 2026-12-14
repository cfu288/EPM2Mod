# Generators

Scripts in this folder generate shipping patch specs in `data/specs/` from committed inputs (stock Olympus firmware and assembly sources and the `epm2mod` package). CI runs `gen/run.sh --check` and fails if any committed spec (or generated build description such as `snap-focus/`) differs from its generator output. Each generator produces only the current version of its specs while older camera-tested versions remain committed under their previous names.

| Folder | Writes | Notes |
|---|---|---|
| `lss-core/` | `data/specs/lss-core.json` | Lowest S/S Setting exposure code (`lss.s`) assembled into reclaimed `exp` debug printers (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` §12) |
| `build-label/` | `data/specs/build-label.json` | Firmware screen label with placeholder date replaced by `epm2mod build make` (`experiments/2026-11-19-build-label/NOTES.md`) |
| `stock-films/` | `data/specs/stock-films-structure-4.json`, `data/specs/looks-menu-4.json`, `data/specs/card-looks-10.json` | Film simulation routing and look-pack loader (`structure.py` then `loader.py` assembling `loader.s`). Version 10 places text tables and Picture Mode map in handler `p32` and exposes `_symbols` for `log-menu/` (`experiments/2026-11-18-stock-filters/design.md`, `experiments/2026-12-08-myset-panel/NOTES.md` §9.9) |
| `interval/` | `data/specs/interval-timelapse-v2.json`, `data/specs/interval-frames-240.json` | Interval shooting (`mkspec_v2.py` then `mkspec_frames240.py`; optional E-PL6 comparison argument; `experiments/2026-11-13-intervalometer/README.md`) |
| `level-gauge/` | `data/specs/level-gauge-lvinfo-row.json`, `data/specs/level-adjust-row.json` | Level gauge and Level Adjust menu rows (`experiments/2026-11-14-level-gauge/NOTES.md`) |
| `peaking/` | `data/specs/peaking-direct-4.json`, `data/specs/peaking-colours.json`, `data/specs/peaking-fast.json`, `data/specs/peaking-save-guard.json`, `data/specs/peaking-mf-2.json` | Focus peaking chain in order (`experiments/2026-11-14-focus-peaking/NOTES.md`, `experiments/2026-11-24-slow-boot/NOTES.md` §8) |
| `log-menu/` | `data/specs/log-menu-3.json`, `data/specs/log-menu-4.json` | Debug Log row and logger (`log-menu-4` adds per-CPU `film_stage` filtering). Runs after `stock-films/` and reads `_symbols` from `card-looks` (`experiments/2026-11-18-log-menu/`) |
| `raw-edit-art-bkt/` | `data/specs/raw-edit-art-bkt-3.json` | RAW Data Edit ART BKT row and EXIF naming (`artbkt.s`). Production code checked with black, `mypy --strict`, and `cli/tests/test_gen_raw_edit_art_bkt.py` |
| `lss-menu/` | `data/specs/custom-menu-rows-3.json`, `data/specs/lss-menu.json` | Custom Menu table with added rows and Lowest S/S Setting picker (`experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` §11) |
| `gauge-info/` | `data/specs/gauge-info.json`, `data/specs/gauge-bar-left-2.json` | Live-view shooting info on the level gauge screen (`experiments/2026-11-19-gauge-info/NOTES.md`) |
| `spot-core/` | `data/specs/spot-core-2.json` | AF-point spot metering exposure hook (`spot.s`, supporting single AF target and touch frame; `experiments/2026-11-24-af-spot-metering/NOTES.md`) |
| `spot-menu/` | `data/specs/custom-menu-rows-4.json`, `data/specs/spot-menu.json` | Custom Menu E Spot Metering row and its three On/Off sub-rows (`experiments/2026-11-24-af-spot-metering/NOTES.md`) |
| `light-box/` | `data/specs/light-box-row-2.json`, `data/specs/light-box-switch.json` | Single-switch Light Box row in ▶ Info and INFO key rule (`experiments/2026-11-19-light-box/NOTES.md`) |
| `raw-edit-name/` | `data/specs/raw-edit-film-name.json` | Records developed film simulation name in EXIF for RAW Data Edit (`rawname.s`; `experiments/2026-12-01-raw-edit-film-name/design.md`) |
| `iso-low/` | `data/specs/iso-low.json`, `data/specs/iso-low-play.json` | ISO LOW for stills (`isolog.s`, `isoplay.s`, `events-3ad11fb97713be8b.json`). Production code with `cli/tests/test_gen_iso_low.py` |
| `artbkt-names/` | `data/specs/artbkt-names.json`, `data/logdict/events-74b462f0a246a54f.json`, `data/builds/artbkt-names.json` | Records each JPEG's film simulation name during ART BKT shooting (`bktname.s`; `experiments/2026-12-07-artbkt-capture-names/NOTES.md`) |
| `myset/` | `data/specs/myset-button-2.json`, `myset-coverage.json`, `myset-log-2.json`, `myset-modescreen-2.json`, `myset-panel*.json`, `myset-touch.json`, `myset-label.json`, `myset-list.json`, `myset-cycle.json` (with `data/builds/myset-cycle.json`), `data/logdict/events-94121f4d3a8b1d4f.json`, `events-d20a652cbe347de4.json`, `events-5599fe70d5b57907.json`, `events-1cb4a101dfc0829c.json` | One-press Myset toggle, custom-row Myset coverage, top-menu Mysets for iAUTO, panel display, touch selection, and the Fn Function entry Myset Cycle |
| `card-runner/` | `data/specs/custom-menu-rows-9.json`, `data/specs/card-runner-10.json`, `data/logdict/events-89a8d9a41211de44.json`, `data/builds/myset-panel-6.json` | On-camera card runner developer tool (`runner.s`, `mkspec.py`, `tests/`). See [docs/dev/camera-scripts.md](../docs/dev/camera-scripts.md) |
| `lv-closeup-texts/` | `data/specs/lv-closeup-texts.json`, `data/builds/myset-panel-7.json` | Moves Hyperfocal and Run Custom Script help strings off text IDs 1476–1477 so LV Close Up Mode keeps its stock text |
| `shell-inventory/` | `data/cam/shell-commands.tsv` | Every word the stock firmware's shell accepts, found in the emulator by the strcmp oracle (`probe.mjs`), with the outcome of each bare command. Not in `run.sh` (an emulator crawl of about 40 minutes): run `uv run python gen/shell-inventory/inventory.py WORKDIR`. The status of each command is hand-kept in `data/cam/shell-status.tsv`; `cli/tests/test_shell_inventory.py` fails on a command without one |

To run all generators, run `gen/run.sh`. It requires MN103 binutils (`uv run epm2mod repo init`) and stock Olympus firmware (`uv run epm2mod repo fetch-stock`).

`data/specs/peaking-gain-2x.json` is a single hand-written byte. Older specs without a generator here were written by experiment scripts recorded in `experiments/`.

Two scripts (`interval/mkspec_v2.py` and `level-gauge/mkspec_step_b.py`) accept an optional E-PL6 firmware path (`uv run python gen/interval/mkspec_v2.py /path/to/OLY_E_112_1400_0000_0000.BIN.lzma`). Because E-PL6 firmware is not in the repository, `gen/run.sh` runs them without that argument.
