# LUT command

Use `uv run epm2mod lut convert` to fit a `.cube` LUT as a film simulation. It fits and scores the LUT the same way as "Create a film simulation from a LUT" on the website. Use `uv run epm2mod lut tune` to choose the fitter settings used by both. For details on how the fit works, see [film-emulation.md](film-emulation.md). For all options, see the [command-line reference](../reference/cli.md#epm2mod-lut).

## lut convert

This command reads the LUT the same way the website does. If the file name and shape show that a LUT is made for F-Log2C or F-Log2 footage, the command converts it to sRGB input first using Fujifilm's F-Log2 C data sheet. It refuses any other LUT for linear or log footage. Next, it fits the LUT with the settings in `data/films/lut-fit-settings.json`. It writes a fit file for `epm2mod look pack` and prints the score of each color group with the website's notes.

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

This command fits every test LUT in `web/packages/ui/src/test/luts` across each fitter configuration. Pass `--luts DIR` to include more LUTs, and run it on a computer with many cores. A configuration passes when no LUT's natural or skin score gets worse than the base configuration's by more than that LUT's noise band. The noise band is how far the score shifts when every LUT value changes by up to a quarter of an 8-bit code. Among the passing configurations, the one with the lowest sum of natural, skin, highlights, and gray tint wins. The command writes the winning settings to `data/films/lut-fit-settings.json` and the evidence table to `data/films/lut-fit-tuning.md`. Both the website and `lut convert` read the settings file.

```sh
uv run epm2mod lut tune --luts /path/to/more-luts --jobs 24
```

## lut camera-check

The command checks on the camera how the fitter's prediction holds. Before you run it, prepare the camera:

- Connect it on the USB cable in USB Mode MTP.
- Flash a firmware with Load Looks in Custom Menu J.
- Make `PB130001.ORF` (the test RAW, from `experiments/2026-11-09-film-portra/testraw`) the card's only picture in `DCIM/100OLYMP`.
- Set the white balance and the exposure as for the reading in `data/films/lut-model.json` (White Balance Sunny, 5300 K).

```sh
uv run epm2mod lut camera-check --transport mtp --log docs/camera-log/2026-12-13-lut-check.md
```

The command writes a look pack of the 12 fitted test LUTs in `data/films/lut-check` to the card over the cable and loads it. It then prints three steps for you, because the cable cannot press the playback button:

1. Pull the USB cable.
2. On the camera, develop PB130001 with RAW Data Edit and ART BKT, and wait until 13 JPEGs are written.
3. Switch the camera off, plug the cable in, and switch the camera on.

When the camera is back on the cable, the command reads the 13 new JPEGs and scores each ART slot by color group. It compares the camera with the model, against the limit that `data/films/lut-model-accuracy.json` measured, and the camera with the LUT. A group over its limit fails, and the command names it and exits with status 1. With `--log FILE`, the command adds one `Tested:` line per checked source file to FILE ([camera log](../camera-log/README.md)).

