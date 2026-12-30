# LUT command

The `uv run epm2mod lut` commands turn a color LUT (a lookup table that maps input colors to output colors, such as a `.cube` file or a HaldCLUT `.png` image) into a film simulation for the camera, and tune and test the fitter that builds it. The camera's image processor has no 3D lookup table, so it cannot apply a LUT directly. Instead, the fitter searches for the camera's own color settings that come closest and reports how close it got.

The website runs the same fitter in the browser under "Create a film simulation from a LUT" (see the film simulations guide). Use these commands when you want to work from the terminal or improve the fitter itself:

- `lut convert` is for anyone with a LUT who wants a fit file to pack onto a card with [commands-look.md](commands-look.md).
- `lut tune` chooses the fitter's settings across a set of test LUTs.
- `lut camera-check` tests the fitter's predictions on a real camera.
- `lut refit-model` corrects the camera model using the JPEGs from a camera check.

For how the fitting method works, see [lut-fitter.md](lut-fitter.md). For all command-line flags, see the [command-line reference](../reference/cli.md#epm2mod-lut).

## lut convert

Use `lut convert` to fit a `.cube` LUT or a HaldCLUT `.png` into a `.npz` fit file and score how closely the camera can match it. After converting, pack the fit file onto a card with `epm2mod look pack` as described in [commands-look.md](commands-look.md).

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

Color accuracy is reported in ΔE2000, a measure of color difference where about 1 is the smallest difference visible side by side. If any color group averages a ΔE2000 of 3 or more, or if the website would display a note, the command prints a `warning:` line and exits with status 1. An average of 3 or more means that group looks noticeably different from the LUT. Notes report when highlights miss the LUT or when the LUT asks for more saturation than the camera can produce.

The command reads the LUT the same way the website does:

- **HaldCLUT sizing:** It reads a HaldCLUT picture at full size and takes its level from the picture's width. A width of 512 pixels is level 8, and 1728 pixels is level 12.
- **Log-footage conversion:** If the file name and shape show that a LUT is made for F-Log2C or F-Log2 footage, the command first converts it to a LUT for the camera's Natural pictures. It uses the F-Log2 C data sheet from Fujifilm. A log LUT brings its own contrast, so the command first removes the contrast that Natural adds.
- **Possible log LUTs:** If the grays of any other LUT look like those of a LUT for log footage, the command fits it and prints a `warning:` line. A high-contrast look can have the same grays, so the command cannot tell the two apart. If you know the LUT is made for finished pictures, pass `--finished-pictures` to leave out the warning.
- **Refused LUTs:** It refuses FujifilmCameraProfiles LUTs for a linear tone curve. It detects them by file name or header only, so a renamed file without its header is not detected.
- **Overrides and output:** If you know a refused LUT is made for finished pictures, pass `--finished-pictures` to fit it anyway. On the website, press **It is made for finished pictures: fit it anyway** under the refusal. Pass `--json` to print the score and notes as a single JSON document.

The command fits the LUT using the settings in `data/films/lut-fit-settings.json`, then writes the fit file and prints the per-group scores.

## lut tune

Use `lut tune` to choose the fitter settings shared by both the website and `lut convert`. It fits every test LUT in `web/packages/ui/src/test/luts` across each candidate configuration, then writes the winning settings to `data/films/lut-fit-settings.json` and the evidence table to `data/films/lut-fit-tuning.md`.

```sh
uv run epm2mod lut tune --luts /path/to/more-luts --jobs 24
```

Pass `--luts DIR` to include additional LUTs, and run the command on a computer with many cores. A candidate configuration passes only when no LUT gets worse than the base configuration by more than these limits:

- **Natural or skin score:** that LUT's noise band or 0.10 ΔE2000, whichever is larger
- **Red clipping:** 0.25 percentage points
- **Bright warm score:** 0.10 ΔE2000

The noise band is how far the score shifts when every LUT value changes by up to a quarter of an 8-bit code. Among all passing configurations, the one with the lowest sum of natural, skin, highlights, gray tint, bright warm colors, and a tenth of the red clipping percentage wins.

## lut camera-check

Use `lut camera-check` to prove on a real camera how well the fitter's prediction holds. The command takes the camera over for the run: it switches USB modes, enters shooting, changes settings, triggers ART BKT (art bracketing, which develops one RAW into 13 JPEGs), and restores the card afterward.

Connect the camera over USB in USB mode Storage, running a firmware build that includes the USB tools and Load Looks (`webcam-5` or later). Platform behavior differs:

- **Linux:** The check needs no hands. The card mounts with `udisksctl` and the shell opens without root.
- **macOS:** The Storage shell needs root, so the command asks you twice to unplug and plug the camera back in using USB mode MTP. It reads and writes USB Mode and Load Looks over MTP, and leaves the camera in USB mode MTP when finished.

Run the check with `--log LOG` to append one `Tested:` line per checked source file to `LOG`, including when the run stops early (see [camera log](../camera-log/README.md)).

```sh
uv run epm2mod lut camera-check --log LOG
```

To preview every screen of a run before touching settings, run the dry walk. It copies only the test RAW, changes no setting, opens and leaves the menu, then walks the menu path to the ART BKT Yes / No screen and exits without pressing Yes. After every key, it logs the time, GUI state, menu tab and row, and RAW Data Edit cursor.

```sh
uv run epm2mod lut camera-check --walk
```

A full camera check runs these steps:

1. **Prepare the card:** Back up the card's `EPM2LOOK.BIN` (the look pack holding the camera's 12 ART simulations) to a backup folder under the output folder. Copy the test RAW as the last picture of the card's last picture folder, and write a look pack built from the 12 fitted test LUTs in `data/films/lut-check`.
2. **Switch to MTP:** Switch the camera to MTP with the cable left in using `epm2mod camera usb-switch`.
3. **Start shooting:** Open the cable-in shooting session and wait for live view.
4. **Run ART BKT and fetch JPEGs:** Apply the development settings in `lutcheck.DEVELOP`, including Image quality LN and White Balance Auto to match the JPEG the model data was read from. Press MENU so the camera loads the look pack, then half-press the shutter button to leave the menu. Follow the manual's menu path to ART BKT and Yes (Playback Menu → Edit → Sel. Image → RAW Data Edit) using the menu's cursor bytes and RAW Data Edit's cursor. OK in playback is not used because with the cable in it opens the USB screen. Read the ART BKT state from camera memory until all 13 JPEGs are saved, press No, and half-press to leave the menu. If a half press does not leave in 3 s, press MENU once more, and restart shooting if the USB screen appears. Read the 13 new JPEGs over MTP and restore the camera settings.
5. **Restore the card:** Switch the camera back to Storage, delete the new JPEGs and copied files, restore the card's `EPM2LOOK.BIN`, write USB Mode back, and ask the camera to load its look pack again at the next screen.

A failed step or Ctrl-C still runs step 5 to restore the card. The command keeps the 13 JPEGs in `output/lut-check/TIME/`, and you can pass `--score output/lut-check/TIME` later to score them again without the camera.

After collecting the JPEGs, the command checks the Natural JPEG first. If its EXIF white balance or exposure compensation differs from the reference JPEG the model data was read from, or its colors differ by more than 1.0 ΔE2000, the command names the cause and exits with status 6. Next, it scores each ART slot by color group against the LUT and against the model using the limits measured in `data/films/lut-model-accuracy.json`. If any group exceeds its limit, the command names it and exits with status 1.

## lut refit-model

Use `lut refit-model` to correct the camera model from a `lut camera-check` run so you can tune the fitter against real camera output.

```sh
uv run epm2mod lut refit-model output/lut-check/TIME -o /path/to/model.json
uv run epm2mod lut tune --model /path/to/model.json --luts /path/to/luts --jobs 24
```

The refit reads the patch colors of Natural from the check's Natural JPEG. It adjusts three model parameters: the exposure scale `K`, the saturation per gain step `satPerGain`, and the chroma clamp `clamp`. It keeps the values that lower the mean color difference between the camera and the model across the 12 slots, then prints each color group's difference before and after. You can then pass the refitted model file to `lut tune --model` to tune the fitter against it.
