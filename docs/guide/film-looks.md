# Film Simulations

The camera comes with the Olympus art filters. A **look pack** (the file EPM2LOOK.BIN on the SD card) puts a film
simulation in each ART entry it lists. The camera keeps them, with their names, after power-off and without the card. They work for photos and live
view.

## Usage

1. Put the look pack on the card with the installer, or on the command line with `--film`
   ([install](../../README.md#using-the-command-line)). To change only the film simulations later, choose **Film
   simulations only** in the installer, or run `uv run epm2mod films set --card /path/to/card --film ART2=velvia`.
2. MENU → SETUP → Custom Menu → J → **Load Looks** → **Load** → OK. The row reads Loading, then **Loaded**.

   <img src="../images/ui/load-looks-list.png" width="320" alt="Load Looks with Off and Load">
   <img src="../images/ui/load-looks-loaded.png" width="320" alt="Load Looks reads Loaded">
3. In P, A, S or M mode, press **OK**, select **Picture Mode**, and scroll right past Custom. The film simulations
   are also in the **ART** mode list.

   <img src="../images/ui/quick-menu-portra.png" width="320" alt="The quick menu with Picture Mode on Portra 400">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

Each Load replaces the last one: an ART entry the file leaves out goes back to its Olympus art filter.

To keep an Olympus art filter, remove the film simulation from its row (×) in the installer, or write
`--film ART6=olympus` on the command line.

To get all 12 Olympus art filters back, choose **Film simulations only** in the installer and set all 12 to
**Olympus art filters**, or run `uv run epm2mod films set --card /path/to/card --olympus-filters`. Then do step 2.

A photo taken with a film simulation records the film's name in its metadata (EXIF Image Description, the caption in
Lightroom) and its art filter as Off. A JPEG made with **ART BKT** in RAW Data Edit
records the name of the film simulation it is developed with, not the name in the RAW file. **Current**, **Custom1** and
**Custom2** record it only in the pre-release
[2026.12.02-rc.1](https://github.com/cfu288/EPM2Mod/releases/tag/v2026.12.02-rc.1) and the command line install, not in
the latest release.

With [ART BKT](art-bkt.md#setup) while shooting, one press of the shutter button gives one JPEG in the current Picture
Mode and one per row that is On. Each JPEG of a film simulation records the name of its own film simulation, so a
photo viewer shows which is which.

## Available Film Simulations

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
<!-- END GENERATED: films -->

The installer of the latest release does not list Nostalgic Neg., Classic Neg. and Bleach Bypass. To use them with
that release, make a look pack on the [Films page](https://cfu288.github.io/EPM2Mod/films/) and load it with
**Load Looks**. The command line install lists them. They come from
[Fujifilm Camera Profiles](https://github.com/abpy/FujifilmCameraProfiles) by abpy and are for non-commercial use only
([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)). They are not made or endorsed by Fujifilm.

## Limits

- The simulations change color and tone only. There is no halation and no grain.
- There is no color wheel. The camera has a 12-color stage for photos only (not live view or movies), and EPM2Mod does not change it ([more](../dev/feasibility.md#colour-wheel-and-twelve-colour-editors)).
- Movies only get part of each simulation.
- Filter Type and Add Effects are not tested with the film simulations.
- The Load Looks row's texts are English in every menu language.

How the simulations were made and measured: [film emulation](../dev/film-emulation.md). The look pack's format:
[look-file-format.md](../reference/look-file-format.md).
