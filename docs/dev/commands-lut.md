# LUT command

Use `uv run epm2mod lut convert` to fit a `.cube` LUT or a HaldCLUT `.png` as a film simulation. It fits and scores the LUT the same way as "Create a film simulation from a LUT" on the website. Use `uv run epm2mod lut tune` to choose the fitter settings used by both. For details on how the fit works, see [film-emulation.md](film-emulation.md). For all options, see the [command-line reference](../reference/cli.md#epm2mod-lut).

## lut convert

This command reads the LUT the same way the website does. It reads a HaldCLUT picture at full size and takes its level from the picture's width: 512 pixels is level 8, 1728 pixels is level 12. If the file name and shape show that a LUT is made for F-Log2C or F-Log2 footage, the command converts it to sRGB input first using Fujifilm's F-Log2 C data sheet. It refuses any other LUT whose grays are those of a LUT for log footage. It refuses the FujifilmCameraProfiles LUTs for a linear tone curve, which it knows by file name or header only: a renamed file without its header is not detected. If you know a refused LUT is made for finished pictures, pass `--finished-pictures` to fit it anyway. On the website, press **It is made for finished pictures: fit it anyway** under the refusal. Next, it fits the LUT with the settings in `data/films/lut-fit-settings.json`. It writes a fit file for `epm2mod look pack` and prints the score of each color group with the website's notes.

```sh
uv run epm2mod lut convert Look_F-Log2C.cube -o look.npz
```

```text
Look_F-Log2C.cube is made for F-Log2C footage: converted for sRGB pictures
Look_F-Log2C.cube: close (206 s), fit file look.npz
  All colors               0.9 average,   2.0 worst 5%
  Skin tones               0.8 average,   2.0 worst 5%
  ...
  Highlights               0.7 average,   1.7 worst 5%
```

If any color group averages a color difference of 3 or more, or if the website would display a note, the command prints a `warning:` line for it and exits with status 1. An average of 3 or more means that group looks noticeably different from the LUT. Notes report when highlights miss the LUT or when the LUT asks for more saturation than the camera can produce. Pass `--json` to print the same result as a single document.

## lut tune

This command fits every test LUT in `web/packages/ui/src/test/luts` across each fitter configuration. Pass `--luts DIR` to include more LUTs, and run it on a computer with many cores. A configuration passes when no LUT gets worse than with the base configuration by more than these amounts:

- natural or skin score: that LUT's noise band or 0.10 ΔE2000, whichever is larger;
- red clipping: 0.25 percentage points;
- bright warm score: 0.10 ΔE2000.

The noise band is how far the score shifts when every LUT value changes by up to a quarter of an 8-bit code. Among the passing configurations, the one with the lowest sum of natural, skin, highlights, gray tint, bright warm colors and a tenth of the red clipping percentage wins. The command writes the winning settings to `data/films/lut-fit-settings.json` and the evidence table to `data/films/lut-fit-tuning.md`. Both the website and `lut convert` read the settings file.

```sh
uv run epm2mod lut tune --luts /path/to/more-luts --jobs 24
```
