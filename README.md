<h1><img src="docs/images/banner.png" alt="EPM2Mod"></h1>

Repository containing the current work for creating a custom firmware mod for the Olympus PEN **E-PM2**. It swaps the art filters for [film simulations](https://cfu288.github.io/EPM2Mod/films) and adds interval shooting, a level gauge, focus peaking, a lowest shutter speed and AF-point spot metering. Light Box shows two photos side by side in playback, and ART BKT in RAW Data Edit develops one RAW in several film simulations. For a camera with a broken stabilizer, the installer can disable IBIS.

> This project was created with heavy use of AI assistance.

## Added Features

### In the latest release

| Feature | |
|---|---|
| [Film simulations](docs/guide/film-looks.md) | <img src="docs/images/ui/quick-menu-portra.png" width="240" alt="The quick menu with Picture Mode on Portra 400"> |
| [Interval shooting](docs/guide/interval-shooting.md) | <img src="docs/images/ui/time-lapse-settings.png" width="240" alt="The Time Lapse Settings screen"> |
| [Level gauge](docs/guide/level-gauge.md) | <img src="docs/images/ui/level-gauge.png" width="240" alt="The level gauge in live view"> |
| [Focus peaking](docs/guide/focus-peaking.md) | <img src="docs/images/ui/peaking-list.png" width="240" alt="Custom Menu A with the Peaking list"> |
| [Lowest shutter speed for ISO Auto](docs/guide/lowest-shutter-speed.md) | <img src="docs/images/ui/lowest-ss-list.png" width="240" alt="Lowest S/S Setting set to 1/15"> |
| [Spot metering at the AF point](docs/guide/spot-metering.md) | <img src="docs/images/ui/spot-metering-page.png" width="240" alt="The Spot Metering page with Spot, Spot Hilight and Spot Shadow"> |
| [Light Box](docs/guide/light-box.md) | <img src="docs/images/ui/light-box-info.png" width="240" alt="The ▶ Info list with Light Box set to On"> |
| [ART BKT in RAW Data Edit](docs/guide/art-bkt.md) | <img src="docs/images/ui/art-bkt-raw-edit.png" width="240" alt="RAW Data Edit with Current, Custom1, Custom2, ART BKT and No"> |
| [Disable IBIS](docs/guide/disable-ibis.md)<br>For a camera whose stabilizer is broken. | <img src="docs/images/ui/image-stabilizer-gray.png" width="240" alt="Shooting Menu 2 with Image Stabilizer grayed out"> |

### Experimental or not yet released

| Feature | |
|---|---|
| [Snap focus](docs/guide/snap-focus.md) (experimental)<br>Only in the pre-release [2026.12.02-rc.1](https://github.com/cfu288/EPM2Mod/releases/tag/v2026.12.02-rc.1) and the command line install, not in the latest release. Tested with some success on three Olympus M.Zuiko lenses: 17 mm f/2.8, 45 mm f/1.8 and 40-150 mm. | <img src="docs/images/ui/preset-mf-live-view.png" width="240" alt="Live view in MF with PreMF 2m 1.7-2.5m at the top left"> |
| [ISO LOW](docs/guide/iso-low.md)<br>One stop more exposure than ISO 200, for a slower shutter speed or a wider aperture in bright light. The RAW has 1.33 stops less highlight room. Not in the latest release or the command line install. | <img src="docs/images/ui/iso-low-live-control.png" width="240" alt="The live control with LOW selected in the ISO strip"> |
| [Mysets on Fn and the mode screen](docs/guide/mysets.md)<br>Switch to a saved Myset with one press of Fn, or choose it on the mode screen in place of iAUTO. Only in the command line install, not in the latest release. | <img src="docs/images/ui/myset-live-view.png" width="240" alt="Live view in A with My1 above the mode letter"> |
| [Film simulation names with ART BKT](docs/guide/film-looks.md#usage)<br>With ART BKT while shooting, each JPEG records the name of its own film simulation. Only in the command line install, not in the latest release. | <img src="docs/images/ui/art-bkt-rows.png" width="240" alt="The ART BKT screen with Portra 400 and Velvia set to On"> |

[![Nine photos, each developed in the camera with Natural and the film simulations](docs/images/film-sim-comparison.jpg)](https://cfu288.github.io/EPM2Mod/films)

## Landscape of Olympus Custom Firmware

The E-PM2 came out in 2012. The [landscape page](docs/reference/landscape.md) lists the other Olympus custom firmware projects we know of. One of them, [pen-ep-mods](https://github.com/Ilia/pen-ep-mods), is a port of EPM2Mod to the E-P1, E-P2 and E-P3.

[![A timeline of Olympus and OM SYSTEM cameras that have custom firmware projects, one lane per TruePic generation, from the E-P1 in 2009 to the OM-5 Mark II in 2025](docs/images/landscape.png)](docs/reference/landscape.md)

## Install

This firmware is only for an E-PM2. The firmware is unofficial, use it at your own risk. Ensure your battery is full prior to flashing. You can either use the installer or the CLI/command line. CLI is preferred.

### Using the installer

Download from the [latest release](https://github.com/cfu288/EPM2Mod/releases/latest): the `.dmg` for a Mac, the zip for Windows and Linux. On a Mac, open the `.dmg` and double-click **EPM2Mod** (drag it to Applications to keep it), then select **Open** when macOS asks. On Windows, unzip and double-click **Start (Windows).bat** (Linux: `./start.sh`). Follow the page that opens.

### Using the command line

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and [git](https://git-scm.com/downloads).

Format the card in the camera and put it in the computer. Then:

```sh
git clone https://github.com/cfu288/EPM2Mod.git && cd EPM2Mod
uv run epm2mod cards
uv run epm2mod install --card /path/to/card --film ART1=portra-400 --film ART2=gold-200 --film ART3=superia-400 --film ART4=superia-reala --film ART5=natura-1600 --film ART6=kodachrome --film ART7=ektachrome --film ART8=velvia-50 --film ART9=vision3-500t --film ART10=fp-100c --film ART11=tri-x --film ART12=double-x
```

`cards` shows the card's folder. Put that folder in place of `/path/to/card`. Do the steps that `install` prints. To use other film simulations, change the names ([film table](docs/guide/film-looks.md#available-film-simulations)). To disable IBIS, add `--disable-ibis`.

To go back to the original firmware, see [docs/user/install.md](docs/user/install.md).

## The epm2mod CLI

Type `epm2mod` commands in a terminal to install EPM2Mod or change its film simulations without the installer.

### Commands for camera owners

The [command line guide](docs/guide/command-line.md) shows each command with its output:

- `epm2mod cards`: list the SD cards in this computer.
- `epm2mod install`: write EPM2Mod and a look pack to the SD card.
- `epm2mod films`: list the film simulations and their names for `--film`.
- `epm2mod films set`: change the film simulations on a card that already has EPM2Mod, without writing the firmware again.
- `epm2mod restore`: write the original Olympus firmware.
- `epm2mod inspect`: say what a firmware file, a look pack or a card holds.
- `epm2mod serve`: open the installer page in the browser.

### Commands for developers

To use these, set up a clone as in [For developers](#for-developers). Each namespace below has a guide:

- [`epm2mod build`](docs/dev/commands-build.md): list, make, check, lint and pin firmware builds, and apply patch specs.
- [`epm2mod repo`](docs/dev/commands-repo.md): set up a clone, generate the documents, run the checks of CI, download Olympus's firmware.
- [`epm2mod look`](docs/dev/commands-look.md): make a look pack from fit files.
- [`epm2mod log`](docs/dev/commands-log.md): decode a Debug Log, keep old event dictionaries compact.
- [`epm2mod camera`](docs/dev/camera-shell.md#using-epm2mod-camera): run shell lines on a camera over USB, save and compare its settings.
- [`epm2mod script`](docs/dev/camera-scripts.md): check, stage and read a test that the camera runs from its card.
- [`epm2mod release`](docs/dev/commands-release.md): check that a release can be made, and make its zip.

For help with a command, add `--help`, for example `epm2mod install --help`. The [command-line reference](docs/reference/cli.md) lists every option.

## For developers

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), git, gcc, make, m4, bison and flex, and [nvm](https://github.com/nvm-sh/nvm) or Node of the version in `.nvmrc`, on Linux or macOS.

`epm2mod repo init` uses those tools to build the assembler for the camera's processor. It also sets up Node, the emulator, Olympus's firmware and the commit hooks.

```sh
git clone https://github.com/cfu288/EPM2Mod.git && cd EPM2Mod
uv run epm2mod repo init            # sets up the assembler, Node, the emulator, Olympus's firmware, the firmware map and the commit hooks (about 3 minutes)
uv run epm2mod build make myset-panel-11  # makes the pinned build, which `uv run epm2mod build list` names
uv run epm2mod build check myset-panel-11  # the check before a flash: free space, load order, start-up and the update path in the emulator
uv run epm2mod repo check python     # the checks of CI, before a pull request
```

See our [CONTRIBUTING.md](CONTRIBUTING.md).

| | |
|---|---|
| Rules and limits | [Conventions](docs/dev/conventions.md), [what the camera can do](docs/dev/feasibility.md), [rules for AI agents](AGENTS.md), [open work](TODO.md) |
| Firmware | [Format](docs/reference/firmware-format.md), [map](docs/reference/firmware-map.md), [free code space](docs/reference/code-space-map.md), [load order](docs/dev/load-order.md), [color pipeline](docs/dev/colour-pipeline.md), [how the film simulations are fitted](docs/dev/film-emulation.md), [look pack format](docs/reference/look-file-format.md) |
| Tools | [Command-line reference](docs/reference/cli.md), [camera shell over USB](docs/dev/camera-shell.md), [Debug Log](docs/user/debug-log.md) and [its format](docs/reference/logging.md), [emulator](emulator/README.md), [spec generators](gen/README.md), [website and installer page](web/README.md) |
| Test logs | [Camera log](docs/camera-log/README.md), [tested builds](data/builds/README.md), [experiments](experiments/README.md) |
| Reference data | [Film data](data/films/README.md), [features of other Olympus bodies](docs/reference/model-matrix.md) |
