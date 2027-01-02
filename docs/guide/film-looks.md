# Film simulations

The E-PM2 ships with 12 Olympus art filters. A **look pack** (`EPM2LOOK.BIN` on the SD card) loads film simulations into the ART entries it lists. The camera keeps the film simulations and their names after power-off and without the card. They work for photos and live view.

## Create a look pack

You can build `EPM2LOOK.BIN` in three ways:

- **Website tool.** Open the [Film Simulations page](https://cfu288.github.io/EPM2Mod/films) in your browser. Pick film simulations or fit a `.cube` LUT or a HaldCLUT `.png`. If your camera has an older firmware version, select it at the top of the page. Download `EPM2LOOK.BIN` and copy it to the top folder of your SD card.
- **Downloadable installer.** Download the [latest release](https://github.com/cfu288/EPM2Mod/releases/latest) and open the installer ([steps](../../README.md#using-the-installer)). Choose your SD card and select **Next**. Select **Film simulations only** and then **Next**. Choose the entries and select **Write to SD card**. This writes the look pack without flashing firmware.
- **Command line.** Run `epm2mod films set` to write a look pack from your terminal ([install](../../README.md#using-the-command-line)):

  ```sh
  uv run epm2mod films set --card /path/to/card --film ART2=velvia-50
  ```

  The command reads the firmware version from a connected camera. Without one, it uses the version of the update file on the card, or else the newest version. To set the version yourself, add `--firmware 2026.12.29`.

To find the firmware version on the camera, go to **MENU → SETUP → wrench tab → Firmware**. The tools use it to offer only film simulations that work on your camera.

## Usage

1. Put `EPM2LOOK.BIN` in the top folder of your SD card using one of the options above.
2. Go to **MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load** and press **OK**. The row reads **Loading** and then **Loaded**.

   <img src="../images/ui/load-looks-list.png" width="320" alt="Load Looks with Off and Load">
   <img src="../images/ui/load-looks-loaded.png" width="320" alt="Load Looks reads Loaded">
3. In P, A, S, or M mode, press **OK** and select **Picture Mode**. Scroll right past **Custom**. The film simulations also appear in the **ART** mode list.

   <img src="../images/ui/quick-menu-portra.png" width="320" alt="The quick menu with Picture Mode on Portra 400">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

Each load replaces the previous one. Any ART entry left out of the look pack reverts to its Olympus art filter.

When you update EPM2Mod, the film simulations in your camera stay the same until you use **Load Looks**.

If your SD card already has a look pack, **Install or update firmware** shows its film simulations, including your own LUTs. When a film simulation has a newer version, the installer shows both versions, and you select **Update** or **Keep current**. To choose other film simulations, edit the list or create a new one from the defaults. The new look pack replaces the one on the card.

To keep an Olympus art filter, remove the film simulation from its row (**×**) in the installer. On the command line, pass `--film ART6=olympus`.

To restore all 12 Olympus art filters in the installer, select **Film simulations only** and set all 12 rows to **Olympus art filters**. On the command line, run `uv run epm2mod films set --card /path/to/card --olympus-filters`. Then load the file as in step 2.

A photo taken with a film simulation records the film simulation name in its EXIF Image Description. The metadata lists Art Filter as Off.

Every JPEG that RAW Data Edit creates records the name of the film simulation it was developed with. It does not copy the name stored in the RAW file. This applies to all four options:

- **Current**
- **Custom1**
- **Custom2**
- **ART BKT**

With [ART BKT](art-bkt.md#setup) while shooting, one shutter press saves one JPEG in the current Picture Mode and one for each enabled row. Each JPEG records the name of its film simulation so a photo viewer shows which is which.

## Available film simulations

<!-- BEGIN GENERATED: films -->
| Menu name | Command-line name | Film | Type |
|---|---|---|---|
| Portra 400 | `portra-400` | Kodak Portra 400 (negative, on Kodak Portra Endura paper) | Color negative |
| Gold 200 | `gold-200` | Kodak Gold 200 (negative, on Fuji Crystal Archive paper) | Color negative |
| Superia 400 | `superia-400` | Fujifilm Superia X-tra 400 (negative, on Fuji Crystal Archive paper) | Color negative |
| Superia Reala | `superia-reala` | Fuji Superia Reala (negative, on Fuji Crystal Archive paper) | Color negative |
| Natura 1600 | `natura-1600` | Fuji Natura 1600 (negative, on Fuji Crystal Archive paper) | Color negative |
| Kodachrome | `kodachrome` | Kodak Kodachrome 64 (slide) | Slide |
| Ektachrome | `ektachrome` | Kodak Ektachrome 100 (slide) | Slide |
| Velvia 50 | `velvia-50` | Fuji Velvia 50 (slide) | Slide |
| Vis 500T | `vision3-500t` | Kodak Vision3 500T (cinema negative, on Kodak 2383 print film) | Cinema, tungsten light |
| FP-100C | `fp-100c` | Fuji FP-100C (instant peel-apart film) | Instant |
| Tri-X | `tri-x` | Kodak Tri-X Reversal 7266 (black-and-white reversal film) | Black and white |
| Double-X | `double-x` | Kodak Double-X 5222 (black-and-white negative, on Kodak 2302 print film) | Black and white |
| Portra 800 | `portra-800` | Kodak Portra 800 (negative, on Kodak Portra Endura paper) | Color negative |
| Ektar 100 | `ektar-100` | Kodak Ektar 100 (negative, on Kodak Portra Endura paper) | Color negative |
| UltraMax 400 | `ultramax-400` | Kodak UltraMax 400 (negative, on Kodak Portra Endura paper) | Color negative |
| Pro 400H | `pro-400h` | Fujifilm Pro 400H (negative, on Fuji Crystal Archive paper) | Color negative |
| Portra 160 | `portra-160` | Kodak Portra 160 (negative, on Kodak Portra Endura paper) | Color negative |
| Pro 160S | `pro-160s` | Fuji Pro 160S (negative, on Fuji Crystal Archive paper) | Color negative |
| C200 | `c200` | Fujifilm C200 (negative, on Fuji Crystal Archive paper) | Color negative |
| Agfa Vista 100 | `agfa-vista-100` | Agfa Vista 100 (negative, on Kodak Portra Endura paper) | Color negative |
| Vericolor III | `vericolor-iii` | Kodak Vericolor III (negative, on Kodak Portra Endura paper) | Color negative |
| Aerocolor IV | `aerocolor-iv` | Kodak Aerocolor IV 2460 (aerial negative, on Kodak Portra Endura paper) | Color negative |
| Portra 800 +1 | `portra-800-push1` | Kodak Portra 800, pushed 1 stop (negative, on Kodak Portra Endura paper) | Color negative, approximate colors |
| Portra 800 +2 | `portra-800-push2` | Kodak Portra 800, pushed 2 stops (negative, on Kodak Portra Endura paper) | Color negative, approximate colors |
| Velvia | `velvia` | Fujifilm Velvia 100 (slide) | Slide |
| Provia | `provia` | Fujifilm Provia 100F (slide) | Slide |
| Vis 250D | `vision3-250d` | Kodak Vision3 250D (cinema negative, on Kodak 2383 print film) | Cinema, daylight |
| Vis 200T | `vision3-200t` | Kodak Vision3 200T (cinema negative, on Kodak 2383 print film) | Cinema, tungsten light |
| Vis 50D | `vision3-50d` | Kodak Vision3 50D (cinema negative, on Kodak 2383 print film) | Cinema, daylight |
| Verita 200D | `verita-200d` | Kodak Verita 200D (cinema negative, on Kodak 2383 print film) | Cinema, daylight |
| EXR 200T | `exr-200t` | Kodak EXR 200T 5293 (cinema negative, on Kodak 2383 print film) | Cinema, tungsten light |
| Eterna 500 | `eterna-500` | Fuji Eterna 500 (cinema negative, on Fuji Eterna-CP 3513DI print film) | Cinema, tungsten light |
| Nostalgic Neg. | `nostalgic-neg` | Fujifilm Nostalgic Neg. (Fujifilm Camera Profiles by abpy) | Color negative |
| Classic Neg. | `classic-neg` | Fujifilm Classic Neg. (Fujifilm Camera Profiles by abpy) | Color negative |
| Bleach Bypass | `bleach-bypass` | Fujifilm Eterna Bleach Bypass (Fujifilm Camera Profiles by abpy) | Cinema, bleach bypass |
| Time Zero | `time-zero` | Polaroid Time Zero, expired (RawTherapee Film Simulation Collection) | Instant |
| PX-100 Cold | `px-100-cold` | Polaroid PX-100UV+, cold (RawTherapee Film Simulation Collection) | Instant |
| PX-70 | `px-70` | Polaroid PX-70 (RawTherapee Film Simulation Collection) | Instant |
| Soft Warming | `soft-warming` | Soft Warming (RawTherapee Film Simulation Collection) | Creative |
| Edgy Ember | `edgy-ember` | Edgy Ember (RawTherapee Film Simulation Collection) | Creative |
| Polachrome | `polachrome` | Polaroid Polachrome (RawTherapee Film Simulation Collection) | Instant |
| Fuji 160C | `fuji-160c` | Fuji 160C (RawTherapee Film Simulation Collection) | Color negative |
| Elite Color 400 | `elite-color-400` | Kodak Elite Color 400 (RawTherapee Film Simulation Collection) | Color negative |
| Crisp Winter | `crisp-winter` | Crisp Winter (RawTherapee Film Simulation Collection) | Creative |
| Futuristic Bleak | `futuristic-bleak` | Futuristic Bleak (RawTherapee Film Simulation Collection) | Creative |
| Moonlight | `moonlight` | Moonlight (RawTherapee Film Simulation Collection) | Creative |
| Smokey | `smokey` | Smokey (RawTherapee Film Simulation Collection) | Creative |
| Positive Film | `positive-film` | Ricoh GR III Positive Film (GR III measurements by ThomasHMD) | Color slide |
<!-- END GENERATED: films -->

Nostalgic Neg. and Classic Neg. and Bleach Bypass come from [Fujifilm Camera Profiles](https://github.com/abpy/FujifilmCameraProfiles) by abpy. They are for non-commercial use only ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)). Fujifilm does not make or endorse them.

Positive Film comes from measurements of a Ricoh GR III in [retro-ingenierie-boitiers](https://github.com/ThomasHMD/retro-ingenierie-boitiers) by ThomasHMD. It is for non-commercial use only ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)). Ricoh does not make or endorse it.

The film simulations from the [RawTherapee Film Simulation Collection](https://rawpedia.rawtherapee.com/Film_Simulation) are by Pat David, Pavlov Dmitry, and Michael Ezra ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)). Their film names only indicate which film each one approximates, and the owners of those names do not make or endorse them.

## Limits

- Film simulations change color and tone only. You can add grain and a soft glow to a RAW photo with the [edits in RAW Data Edit](raw-edits.md).
- There is no color wheel. To change one color in a RAW photo, use the [hue, saturation, and luminance edits](raw-edits.md#change-one-color) in RAW Data Edit. Live view and movies do not show these edits ([details](../dev/feasibility.md#color-wheel-and-twelve-color-editors)).
- Movies apply only part of each film simulation.
- Filter Type and Add Effects are not tested with film simulations.
- The **Load Looks** row text stays in English in every menu language.

To learn how the film simulations are fitted and measured, see [film emulation](../dev/film-emulation.md). For the binary layout, see the [look pack format](../reference/look-file-format.md).
