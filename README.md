<h1><img src="docs/images/banner.png" alt="EPM2Mod"></h1>

EPM2Mod is custom firmware for the Olympus PEN **E-PM2**. It focuses on camera ergonomics over adding every possible feature. It updates outdated features: for example, one press of the Fn button loads your saved settings from an Olympus Myset. It also adds tools such as focus peaking, snap focus, and [film simulations](https://cfu288.github.io/EPM2Mod/films).

> This project was created with heavy use of AI assistance.

## Added features

| Feature | |
|---|---|
| [Film simulations](docs/guide/film-looks.md)<br>Replace the Olympus art filters with film simulations such as Portra and Ektachrome. | <img src="docs/images/ui/quick-menu-portra.png" width="240" alt="The quick menu with Picture Mode on Portra 400"> |
| [Interval shooting](docs/guide/interval-shooting.md)<br>Take up to 240 photos for a time-lapse without a remote. | <img src="docs/images/ui/time-lapse-settings.png" width="240" alt="The Time Lapse Settings screen"> |
| [Level gauge](docs/guide/level-gauge.md)<br>See when the camera is tilted, to keep horizons straight. | <img src="docs/images/ui/level-gauge.png" width="240" alt="The level gauge in live view"> |
| [Focus peaking](docs/guide/focus-peaking.md)<br>Outline what is in focus, so manual focus is easier with any lens. | <img src="docs/images/ui/peaking-live-view.png" width="240" alt="Live view in MF on the camera, with red peaking lines around each patch of a color chart"> |
| [Lowest shutter speed for ISO Auto](docs/guide/lowest-shutter-speed.md)<br>Set how slow ISO Auto lets the shutter go before it raises the ISO. | <img src="docs/images/ui/lowest-ss-list.png" width="240" alt="Lowest S/S Setting set to 1/15"> |
| [Spot metering at the AF point](docs/guide/spot-metering.md)<br>Meter the light at your AF point, so an off-center subject is exposed correctly. | <img src="docs/images/ui/spot-metering-page.png" width="240" alt="The Spot Metering page with Spot, Spot Hilight and Spot Shadow"> |
| [Light Box](docs/guide/light-box.md)<br>Show two photos side by side to compare them. | <img src="docs/images/ui/light-box-camera.png" width="240" alt="Light Box on the camera: two photos of a color chart side by side, the right one framed in green"> |
| [ART BKT in RAW Data Edit](docs/guide/art-bkt.md)<br>Develop one RAW in each film simulation you choose, to compare them in the camera. | <img src="docs/images/ui/art-bkt-raw-edit.png" width="240" alt="RAW Data Edit with Current, Custom1, Custom2, ART BKT and No"> |
| [Edits in RAW Data Edit](docs/guide/raw-edits.md)<br>Finish a RAW photo in the camera, also with a film simulation: adjust sharpness and saturation, change one color at a time, crop wide, and add film grain, a soft glow around bright lights, or a date. | <img src="docs/images/ui/raw-edit-color.png" width="240" alt="The settings of Custom1 with blue selected: H+3 S0 L-4"> |
| [Disable IBIS](docs/guide/disable-ibis.md)<br>Turn off a broken image stabilizer so the camera starts faster without a blinking icon. | <img src="docs/images/ui/image-stabilizer-gray.png" width="240" alt="Shooting Menu 2 with Image Stabilizer grayed out"> |
| [Mysets on Fn and the top menu](docs/guide/mysets.md)<br>Switch to a saved Myset with one press of Fn, step through all of them with it, or select one on the top menu in place of iAUTO. | <img src="docs/images/ui/myset-top-menu-camera.png" width="240" alt="The camera's top menu with My1 to My4 where iAUTO was"> |
| [Mysets by Lens](docs/guide/mysets-by-lens.md)<br>Link a lens to a Myset so the camera loads your settings for that lens when you attach it. | <img src="docs/images/ui/myset-lens-list.png" width="240" alt="Reset/Myset with Myset1 reading Set 17mm and Mysets by Lens On"> |
| [Snap focus](docs/guide/snap-focus.md)<br>Focus at a preset distance with one press of Fn so you can shoot without waiting for AF. Works with the five Olympus M.Zuiko lenses tested so far, but not with Panasonic Lumix lenses. | <img src="docs/images/ui/preset-mf-live-view.png" width="240" alt="Live view in MF with PreMF 2m 1.7-2.5m at the top left"> |
| [Webcam](docs/guide/webcam.md)<br>Use your camera with your own lenses as a webcam on your Mac over USB. | <img src="docs/images/ui/webcam-menu.png" width="240" alt="The EPM2Mod menu in the menu bar: a small live picture, Webcam live, Camera about 31 °C, Webcam (Stop Webcam, Picture Size, Mirror, Copy Stream Address), Tethering (Start Tethering, Take Photo, Choose Folder, Files to Copy, Open Folder), Start at Login, Open EPM2Mod, Quit"> |
| [Tethered shooting](docs/guide/tethered-shooting.md)<br>Send each photo over USB to a folder on your Mac as you shoot, ready for your editor. | <img src="docs/images/ui/tethered-shooting.png" width="240" alt="The EPM2Mod menu in the menu bar while tethering: Tethering: 12 photos copied, Press the shutter button, or select Take Photo, Webcam (Start Webcam, Picture Size, Mirror, Copy Stream Address), Tethering (Stop Tethering, Take Photo, Choose Folder, Files to Copy, Open Folder), Start at Login, Open EPM2Mod, Quit"> |
| [Playback over USB](docs/guide/playback-over-usb.md)<br>Check your photos on the camera during tethered shooting without unplugging the cable. | <img src="docs/images/ui/playback-raw-menu.png" width="240" alt="The menu of a RAW photo in playback with the cursor on RAW Data Edit"> |

[![Nine photos, each developed in the camera with Natural and the film simulations](docs/images/film-sim-comparison.jpg)](https://cfu288.github.io/EPM2Mod/films)

## Landscape of Olympus custom firmware

Olympus released the E-PM2 in 2012. The [landscape page](docs/reference/landscape.md) lists other Olympus custom firmware projects. One of them is [pen-ep-mods](https://github.com/Ilia/pen-ep-mods). It ports EPM2Mod to the E-P1, E-P2, and E-P3.

[![A timeline of Olympus and OM SYSTEM cameras that have custom firmware projects, one lane per TruePic generation, from the E-P1 in 2009 to the OM-5 Mark II in 2025](docs/images/landscape.png)](docs/reference/landscape.md)

## Install

This firmware is only for the Olympus PEN E-PM2. It is unofficial software that you use at your own risk. Charge your battery fully before you flash the camera. You can install EPM2Mod with the graphical installer or the command line. The command line is preferred.

### Using the installer

1. Download the [latest release](https://github.com/cfu288/EPM2Mod/releases/latest). Choose the `.dmg` file for macOS or the zip archive for Windows and Linux.
2. Start the installer:
   - On macOS, open the `.dmg` file and drag **EPM2Mod** to Applications. Eject the `.dmg`, then open **EPM2Mod** from Applications. Select **Open** when macOS prompts you.
   - On Windows, unzip the archive and double-click **Start (Windows).bat**.
   - On Linux, unzip the archive and run `./start.sh`.
3. Follow the instructions on the page that opens in your browser.

### Using the command line

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and [git](https://git-scm.com/downloads).

1. Put an SD card that was already used in the camera into your computer.
2. Clone the repository and list your SD cards:

```sh
git clone https://github.com/cfu288/EPM2Mod.git && cd EPM2Mod
uv run epm2mod cards
```

3. Replace `/path/to/card` with the folder that `epm2mod cards` prints and run `install`:

```sh
uv run epm2mod install --card /path/to/card --film ART1=portra-400 --film ART2=gold-200 --film ART3=superia-400 --film ART4=superia-reala --film ART5=natura-1600 --film ART6=kodachrome --film ART7=ektachrome --film ART8=velvia-50 --film ART9=vision3-500t --film ART10=fp-100c --film ART11=tri-x --film ART12=double-x
```

4. When `install` finishes, follow the camera steps it prints.

To use other film simulations, change the names in the `--film` options. The [film simulation table](docs/guide/film-looks.md#available-film-simulations) lists every name. If your camera has a broken stabilizer, add `--disable-ibis`.

To restore the original Olympus firmware, see the [install guide](docs/user/install.md).

## The epm2mod CLI

Use `epm2mod` in a terminal to install EPM2Mod and change film simulations without the graphical installer. The [command-line guide](docs/guide/command-line.md) shows an example of each command:

- `epm2mod cards`: List the SD cards connected to your computer.
- `epm2mod install`: Write EPM2Mod and a [look pack](docs/guide/film-looks.md) to an SD card.
- `epm2mod films`: List the available film simulations and their command-line names.
- `epm2mod films set`: Change the film simulations on a card that already has EPM2Mod.
- `epm2mod restore`: Write the original Olympus firmware to an SD card.
- `epm2mod inspect`: Show what a firmware file or look pack or SD card contains.
- `epm2mod camera snapshot` and `epm2mod camera restore`: [Save your camera settings](docs/guide/save-settings.md) in a file and put them back over USB (Myset contents: tested only in the emulator).
- `epm2mod serve`: Open the installer page in your browser.

To see the options for any command, add `--help` (for example `epm2mod install --help`). The [command-line reference](docs/reference/cli.md) documents every option.

## How EPM2Mod is tested

We want every firmware release to be reasonably safe to flash on your camera. There are no guarantees, but this is how we test each release:

1. We start every build in an emulator first: a program that runs the camera's real firmware on a computer. If it fails to start, or would stop the camera from accepting a firmware update, it is rejected before anyone can install it.
2. Before a final release, we run automated testing on a real E-PM2: tests run by software instead of by hand. It follows a test plan, a written list of what each changed feature must do. The camera runs most of the test on its own from the SD card. Our tools check every result, not a person. The release is rejected until every test passes.
3. We also run regression testing: re-checking earlier features with every release. Features from earlier releases have their own test plan that runs on the camera too.
4. If an update ever goes wrong, a normal firmware update from the SD card restores the camera. That has worked for every faulty test build so far.

The photo shows the front of the test rig, a real E-PM2 in a 3D-printed frame. The recording shows the back of the camera during an automated [Mysets](docs/guide/mysets.md) test. A Raspberry Pi controls the camera over USB and checks the results, so nobody presses the camera's buttons. The recording plays at 2.5 times normal speed and skips some waiting.

| Front of test rig | Mysets test recording |
|---|---|
| <img src="docs/images/test-rig-front.jpg" width="360" alt="The front of the camera with a 17 mm lens sits in a black 3D-printed frame, with cables tied on top."> | <img src="docs/images/test-rig-run.webp" width="480" alt="The back of the camera sits in the frame with a Raspberry Pi beside it. The camera screen switches between live view and the top menu, then moves through My1 to My4."> |

See the [testing flow](docs/dev/testing.md) for details.

## For developers

On Linux or macOS, install uv and git. You also need Node at the version in `.nvmrc` (or install it with [nvm](https://github.com/nvm-sh/nvm)). To build the assembler for the camera processor, `repo init` also requires these tools:

- gcc
- make
- m4
- bison
- flex

```sh
git clone https://github.com/cfu288/EPM2Mod.git && cd EPM2Mod
uv run epm2mod repo init                   # sets up the assembler, Node, the emulator, the Olympus firmware and the commit hooks (about 3 minutes)
uv run epm2mod build make next-release-4   # builds the pinned firmware; `uv run epm2mod build list` shows its name
uv run epm2mod build check next-release-4  # checks the build in the emulator before you flash it
uv run epm2mod repo check python           # runs the CI checks before you open a pull request
```

### Build and test EPM2Mod

Run these commands from your clone, for example `uv run epm2mod build make NAME`. Each command has a guide:

- [`epm2mod build`](docs/dev/commands-build.md): Build, check, lint, and pin firmware builds, or apply patch specs directly.
- [`epm2mod repo`](docs/dev/commands-repo.md): Set up a clone and regenerate docs. Run CI checks and download Olympus firmware.
- [`epm2mod look`](docs/dev/commands-look.md): Build a look pack from fit files.
- [`epm2mod lut`](docs/dev/commands-lut.md): Fit a .cube LUT or a HaldCLUT .png as a film simulation and score it. Choose the fitter's settings.
- [`epm2mod log`](docs/dev/commands-log.md): Decode a Debug Log and compact old event dictionaries.
- [`epm2mod camera`](docs/dev/commands-camera.md): Control a camera over USB. Save and restore its settings, record its screen, read its log, and update its firmware.
- [`epm2mod script`](docs/dev/camera-scripts.md): Check, stage, and read a test script that runs on the camera.
- [`epm2mod release`](docs/dev/commands-release.md): Check release readiness and build the release zip archive.

For the full contribution workflow, see [CONTRIBUTING.md](CONTRIBUTING.md).

### Documentation

| Topic | Pages |
|---|---|
| Rules and limits | [Conventions](docs/dev/conventions.md), [what the camera can do](docs/dev/feasibility.md), [rules for AI agents](AGENTS.md), [open work](TODO.md) |
| Firmware | [Format](docs/reference/firmware-format.md), [map](docs/reference/firmware-map.md), [free code space](docs/reference/code-space-map.md), [load order](docs/dev/load-order.md), [color pipeline](docs/dev/colour-pipeline.md), [how we fit film simulations and LUTs](docs/dev/lut-fitter.md), [how close film simulations get](docs/dev/film-emulation.md), [look pack format](docs/reference/look-file-format.md) |
| Tools | [Camera automation overview](docs/dev/camera-automation.md) (start here), [camera commands](docs/dev/commands-camera.md), [camera scripts](docs/dev/camera-scripts.md), [developer recipes](docs/dev/recipes.md), [camera shell reference](docs/reference/camera-shell.md), [Debug Log](docs/user/debug-log.md) and [its format](docs/reference/logging.md), [emulator](emulator/README.md), [spec generators](gen/README.md), [website and installer page](web/README.md) |
| Test logs | [Camera log](docs/camera-log/README.md), [tested builds](data/builds/README.md), [experiments](experiments/README.md) |
| Reference data | [Film data](data/films/README.md), [features of other Olympus bodies](docs/reference/model-matrix.md) |

## License

The code and documentation of EPM2Mod are under the [MIT License](LICENSE). Material from other projects keeps its own license:

- Most film simulations are adapted from [spektrafilm](https://github.com/andreavolpato/spektrafilm) and the RawTherapee Film Simulation Collection, under CC BY-SA 4.0.
- Nostalgic Neg., Classic Neg., and Bleach Bypass are adapted from Fujifilm Camera Profiles, under CC BY-NC-SA 4.0. You can't use them commercially.
- Positive Film is adapted from [retro-ingenierie-boitiers](https://github.com/ThomasHMD/retro-ingenierie-boitiers) by ThomasHMD, under CC BY-NC-SA 4.0. You can't use it commercially.

For the full list of sources and terms, see [NOTICE.md](NOTICE.md).
