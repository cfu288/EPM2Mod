# What the license covers

The [MIT license](LICENSE) covers all code and text written by the authors of this repository. This includes the tools and scripts and documentation and lab notes. Some material in this repository comes from or is derived from other projects. That material keeps its original license terms.

## Not covered by the MIT license

| Material | Where | Terms |
|---|---|---|
| **Olympus firmware.** No firmware image is in this repository. The patch specs hold short runs of original bytes (the `expect` fields, which the build tool checks before it writes, and one 512-byte tone table that is copied to other addresses). The firmware map and its notes describe the firmware and quote names and strings from it. | `data/specs/`, `docs/reference/firmware-map.md`, `experiments/2026-11-08-feature-map/` | Copyright Olympus / OM Digital Solutions. Included only as far as needed to identify and modify a firmware file that you supply yourself. This project is not affiliated with them. |
| **Camera screens.** Screenshots of the camera's menus and displays, drawn by the firmware in an emulator. | `docs/images/ui/`, the guides in `docs/` | The interface shown (fonts, icons, texts, layout) belongs to Olympus / OM Digital Solutions. Shown only to explain how to use this mod. |
| **Film simulation data from spektrafilm.** The matrices, curves and other values of these film simulations were fitted to reproduce spektrafilm output. | `data/films/fits/`, `data/specs/seven-films-*.json`, `data/specs/films12-looks.json`, `data/specs/films12bw-doublex*.json`, the film specs in `data/specs/` | Derived from spektrafilm by Andrea Volpato, https://github.com/andreavolpato/spektrafilm. Licensed CC BY-SA 4.0 (https://github.com/andreavolpato/spektrafilm/blob/main/SPEKTRAFILM_LICENSE.txt). Modified by the authors of this repository: fitted to the adjustable stages of the Olympus E-PM2. Double-X (`data/films/fits/doublex.npz` and `doublex2.npz`, `data/specs/films12bw-doublex.json`, `data/specs/films12bw-doublex2.json`) is fitted from `kodak_doublex` (Kodak Double-X 5222 negative) and `kodak_2302` (Kodak 2302 print film) of spektrafilm's `dev` branch, commit `6cd00c8d4f30b5b550f50f4bbd3753c9f2a48507` (CC BY-SA 4.0); modified into a gray mix and one tone curve for this camera. Tri-X (`data/films/fits/trix-n3.npz`) is fitted from `kodak_trix` (Kodak Tri-X Reversal Film 7266) of the same commit, rendered as reversal film without a print. |
| **Film simulation data from Spectral Film LUT.** The matrices, curves and other values of ten film simulations were fitted to reproduce Spectral Film LUT output. | `data/films/fits/velvia-50.npz`, `data/films/fits/natura-1600.npz`, `data/films/fits/pro-160s.npz`, `data/films/fits/superia-reala.npz`, `data/films/fits/agfa-vista-100.npz`, `data/films/fits/vericolor-iii.npz`, `data/films/fits/aerocolor-iv.npz`, `data/films/fits/eterna-500.npz`, `data/films/fits/exr-200t.npz`, `data/films/fits/fp-100c.npz` | Derived from Spectral Film LUT by Jan Lohse, https://github.com/JanLohse/spectral_film_lut, version 0.18.14, MIT License, Copyright (c) 2026 Jan Lohse (`third_party/spectral_film_lut/LICENSE`). Modified by the authors of this repository: fitted to the adjustable stages of the Olympus E-PM2. |
| **Film simulation data from Fujifilm Camera Profiles.** The matrices, curves and other values of Nostalgic Neg., Classic Neg. and Bleach Bypass were fitted to reproduce three LUTs from Fujifilm Camera Profiles. | `data/films/fits/nostalgic-neg.npz`, `data/films/fits/classic-neg.npz`, `data/films/fits/bleach-bypass.npz`, and their records in `data/films/film-records.json` | Derived from Fujifilm Camera Profiles by abpy, https://github.com/abpy/FujifilmCameraProfiles, commit `b5a1f16abfb2759b337c83d69d9dc49470e7e518` ("Provia to Nostalgic Neg sRGB.cube", "Provia to Classic Neg sRGB.cube", "Provia to Bleach Bypass sRGB.cube" in `provia conversion luts/`). Licensed CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/) as stated in its README. Modified by the authors of this repository: fitted to the adjustable stages of the Olympus E-PM2. No commercial use; adaptations keep CC BY-NC-SA 4.0. A look pack holding them is a collection whose parts keep their own licenses. The source README states that photographs made with these profiles belong to the photographer. "Fujifilm" and its film simulation names identify the looks and are not made or endorsed by Fujifilm. |
| **om-emu**, an emulator for Olympus and OM SYSTEM firmware. This repository holds only the git submodule link to our fork (branch `e101`). | `emulator/om-emu` | Upstream https://github.com/flatpanda/om-emu, MIT License, Copyright (c) 2026 om-emu contributors. Fork https://github.com/cfu288/om-emu under the same MIT terms. The license file `emulator/om-emu/LICENSE` travels with every checkout. Three upstream files use other terms (two GPL-2.0-or-later QEMU files and one MT19937 file), unchanged by the fork. Scripts in `emulator/e101/` and `emulator/boot/` are our own code and contain no om-emu code. |
| **Synthetic test RAW files.** The raw data is ours. The file header (EXIF and maker notes) uses the camera's layout and contents. | `emulator/testraw/PB130001.ORF`, `emulator/testraw/PB130002.ORF` | Raw data: MIT. Header format and contents: Olympus / OM Digital Solutions. |
| **Photographs** in the comparison sheet. | `docs/images/film-sim-comparison.jpg`, `docs/dev/film-sim-comparison.pdf` | Copyright the repository author. You may redistribute them unchanged with this repository. |

## Credits for code written here

- **dcraw** by Dave Coffin. `experiments/2026-11-09-film-portra/orfcodec.py` ports the Olympus raw decoder `olympus_load_raw` to Python with a matching encoder. The dcraw notice states that all code except its Foveon functions "remains free for all uses".
- **GRKit** by ahonn (https://github.com/ahonn/GRKit, MIT). The fit sample set and weights follow GRKit (gray 150 and chart 20 and skin 60 and random natural colors 1) in a Python re-implementation.
- **Mark One** by Charlie Gleason (https://github.com/superhighfives/mark-one, MIT, read at commit `877e926f`). USB live view (`gen/usb-tools/usb.s`, `cli/src/epm2mod/camlive.py` and `cli/src/epm2mod/camh264.py`) uses five of its ideas in code written here. The first is a PTP memory-read operation (0x9484 peek). The second starts shooting through the PC link callback's status 50. The third streams the shown screen buffer as motion JPEG. The fourth is the webcam approach with ImageCaptureCore and a camera extension. The fifth follows the movie encoder's H.264 stream in RAM while the camera records. No Mark One code is copied.
- **spektrafilm** (GPL-3.0) runs as an external program to generate target LUTs (`bake_slide.py`, `spektrafilm-lut`). None of its code or generated LUTs are in this repository.

## Included tools and style references

- `third_party/ste100/ste_lint.py` is the linter from https://github.com/danyuchn/asd-ste100-skill by Dustin Yuchen Teng under the MIT license (`third_party/ste100/LICENSE`). It checks repository documentation.
- `third_party/google-dev-style/` holds pages from the Google developer documentation style guide (https://developers.google.com/style) under CC BY 4.0.

## Packages the release's start script downloads

The first camera command that the release's start script runs (`start.sh camera ...`) downloads these packages from PyPI into `.uv/camera`. The release zip holds none of them, only their versions and sha256 in `camera-requirements.txt`.

| Package | Terms |
|---|---|
| PyAV (`av`) | BSD-3-Clause. Its wheels hold FFmpeg's libraries (LGPL-2.1-or-later), built with libx264 and libx265 (GPL-2.0-or-later), so these builds of the libraries are under the GPL. The sources are at https://github.com/PyAV-Org/PyAV and https://ffmpeg.org |
| Pillow | MIT-CMU |
| pyusb | BSD-3-Clause |
| libusb-package | Apache-2.0. It holds libusb (LGPL-2.1-or-later) |
| importlib-resources | Apache-2.0 |

## Tools you install yourself

- **GNU binutils for MN10300** (`third_party/binutils-gdb` release 2.43.1 under GPL-3.0-or-later). `uv run epm2mod repo init` builds it into `build/toolchain/`. None of its code is copied into tracked files.
- **Node.js** (the version in `.nvmrc`, for om-emu).
- **ExifTool**.
- **Python packages**:
  - numpy
  - scipy
  - numba
  - Pillow
  - rawpy
