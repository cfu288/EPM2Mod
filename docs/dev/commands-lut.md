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

The command checks on the camera how the fitter's prediction holds. Its one hand step is a power cycle. It uses USB mode Storage. On Linux the card mounts with udisksctl and the camera's shell opens without root. On macOS the shell needs root, so the command asks the owner's cable helper (`serve.sh`, folder `~/usb-live`) to run `tools/lut_camera_shell.py` from this checkout. The checkout must be a folder of `~/usb-probe`. The command finds the camera's card as the mounted volume that holds DCIM on the camera's disk, never by its name. Connect the camera on the USB cable in USB Mode Storage, with a build that has the card runner and Load Looks. Name that build with `--build` (and add `--disable-ibis` for its variant), so that the card script carries the right stamp.

```sh
uv run epm2mod lut camera-check --transport storage --build NAME --disable-ibis --log LOG
```

The command:

1. Copies the test RAW to the card as the last picture of its last picture folder, with a card script and a look pack of the 12 fitted test LUTs in `data/films/lut-check`.
2. Sets White Balance Sunny over the shell, the white balance of the model's reading. It sets the shooting mode to P, because the card script starts only in still live view. It sets Debug Log On, so that the start leaves records. It sets USB Mode to Storage and arms the card script for the camera's next start.
3. Unmounts the card and prints the power cycle. It waits until the camera leaves USB. It waits until the camera is back in mode Storage. It waits until the card shows. The power cycle is "Pull the cable: the camera switches off. Press ON/OFF and keep your hands off the camera. When it has focused three times in a row, or after 5 minutes, press ON/OFF to switch it off. Plug the cable back in and press nothing." At that start the script loads the look pack and develops the test RAW with RAW Data Edit and ART BKT.
4. Reads the 13 JPEGs from the card, then deletes them and every file it copied, and puts back the EPM2LOOK.BIN and EPM2CMD.BIN that were on the card. Before it writes, it copies those two to a backup folder under the output folder and prints its path.
5. Writes back each setting it changed, also when the card does not come back, and asks the camera to load its look pack again at the next screen.

The command then scores each ART slot by color group. It compares the camera with the model, against the limit that `data/films/lut-model-accuracy.json` measured, and the camera with the LUT. A group over its limit fails, and the command names it and exits with status 1. With `--log LOG`, the command adds one `Tested:` line per checked source file to LOG ([camera log](../camera-log/README.md)).

The command keeps the 13 JPEGs in `output/lut-check/TIME/` and prints the folder.

## lut refit-model

The model predicts the camera. To tune the fitter against the camera, refit the model to a camera check's JPEGs. Then tune against the refitted model.

```sh
uv run epm2mod lut refit-model output/lut-check/TIME -o /path/to/model.json
uv run epm2mod lut tune --model /path/to/model.json --luts /path/to/luts --jobs 24
```

The refit takes the patch colors of Natural from the check's Natural JPEG. It adjusts three numbers of the model: the exposure scale `K`, the saturation per gain step `satPerGain` and the chroma clamp `clamp`. It keeps the values that lower the mean color difference between the camera and the model over the 12 slots. The command prints each color group's difference before and after.
