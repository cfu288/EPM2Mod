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

This command fits every test LUT in `web/packages/ui/src/test/luts` across each fitter configuration. Pass `--luts DIR` to include more LUTs, and run it on a computer with many cores. A configuration passes when no LUT gets worse than with the base configuration by more than these amounts:

- natural or skin score: that LUT's noise band or 0.10 ΔE2000, whichever is larger;
- red clipping: 0.25 percentage points;
- bright warm score: 0.10 ΔE2000.

The noise band is how far the score shifts when every LUT value changes by up to a quarter of an 8-bit code. Among the passing configurations, the one with the lowest sum of natural, skin, highlights, gray tint, bright warm colors and a tenth of the red clipping percentage wins. The command writes the winning settings to `data/films/lut-fit-settings.json` and the evidence table to `data/films/lut-fit-tuning.md`. Both the website and `lut convert` read the settings file.

```sh
uv run epm2mod lut tune --luts /path/to/more-luts --jobs 24
```

## lut camera-check

The command checks on the camera how well the fitter's prediction holds. It needs no hands. Connect the camera on the USB cable in USB mode Storage, with a build that has the USB tools and Load Looks (webcam-5 or later). On Linux the card mounts with udisksctl and the shell opens without root. On macOS the Storage shell needs root, so the command asks the owner's cable helper (`serve.sh`, folder `~/usb-live`) to run `tools/lut_camera_shell.py` from this checkout. The checkout must be a folder of `~/usb-probe`.

```sh
uv run epm2mod lut camera-check --log LOG
```

To see every screen of a run first, run the dry walk. It copies only the test RAW and changes no setting. It opens and leaves the menu. Then it goes by the menu path to ART BKT's Yes / No and leaves the menu without Yes. It logs the time, the GUI state, the menu's tab and row, and RAW Data Edit's cursor after every key:

```sh
uv run epm2mod lut camera-check --walk
```

The command:

1. Copies the test RAW to the card as the last picture of its last picture folder, and a look pack of the 12 fitted test LUTs in `data/films/lut-check`. It first copies the card's own EPM2LOOK.BIN to a backup folder under the output folder.
2. Switches the camera to MTP with the cable left in (`epm2mod camera usb-switch`).
3. Opens the cable-in shooting session and waits for live view.
4. Sets the settings the development uses (`lutcheck.DEVELOP`). Among them are Image quality LN and White Balance Auto, as the JPEG that the model data was read from had them. MENU opens the menu, and the camera loads the look pack. A half press of the shutter button leaves the menu. Then it takes the manual's menu path to ART BKT and Yes (Playback Menu → Edit → Sel. Image → RAW Data Edit). OK in playback is not used: with the cable in it goes to the USB screen. The arrows go by the menu's cursor bytes and RAW Data Edit's cursor. It reads the ART BKT run's state from camera memory and waits until the run has saved its 13 JPEGs. Then it presses No and leaves the menu with a half press. When a half press does not leave the menu in 3 s, it presses MENU once more. When the USB screen comes, it starts shooting again. Last, it reads the 13 new JPEGs over MTP and writes the settings back.
5. Switches the camera back to Storage. It deletes the new JPEGs and the files it copied. It puts back the card's EPM2LOOK.BIN. It writes USB Mode back and asks the camera to load its look pack again at the next screen.

A failed step or Ctrl-C still runs step 5. The command then checks the Natural JPEG. When its EXIF white balance or exposure compensation differs from the JPEG the model data was read from, or its colors differ from that reading by more than 1.0 ΔE2000, the command names the cause and exits with status 6. Then it scores each ART slot by color group. It compares the camera with the model, against the limit that `data/films/lut-model-accuracy.json` measured, and the camera with the LUT. A group over its limit fails, and the command names it and exits with status 1. With `--log LOG`, the command adds one `Tested:` line per checked source file to LOG, also when it stops ([camera log](../camera-log/README.md)). It keeps the 13 JPEGs in `output/lut-check/TIME/`. `--score output/lut-check/TIME` scores them again without the camera.

## camera develop

To develop your own RAWs on the camera in the film simulations of a look pack, use `camera develop`. It runs the steps of `lut camera-check` for several RAWs in one session. It needs the same camera, cable and helper. The camera restarts twice in all: once to MTP and once back to Storage.

```sh
uv run epm2mod films set -o /path/to/EPM2LOOK.BIN --film ART1=velvia
uv run epm2mod camera develop --pack /path/to/EPM2LOOK.BIN --out /path/to/jpegs A.ORF B.ORF
```

It copies the RAWs to the card's last picture folder as LUTC9999.ORF, LUTC9998.ORF and so on, and refuses a folder that already holds a picture numbered as high. It develops LUTC9999.ORF first. For each later RAW it steps back in Sel. Image past the RAWs already developed and their JPEGs. The development also sets Keep Warm Color Off and writes the camera's own value back. It writes each RAW's 13 JPEGs to a folder of the RAW's name: `00.JPG` is Natural, and `01.JPG` to `12.JPG` are ART 1 to 12. It scores nothing. The lab checks are `experiments/2026-12-17-camera-develop/NOTES.md`.

## lut refit-model

The model predicts the camera. To tune the fitter against the camera, refit the model to a camera check's JPEGs. Then tune against the refitted model.

```sh
uv run epm2mod lut refit-model output/lut-check/TIME -o /path/to/model.json
uv run epm2mod lut tune --model /path/to/model.json --luts /path/to/luts --jobs 24
```

The refit takes the patch colors of Natural from the check's Natural JPEG. It adjusts three numbers of the model: the exposure scale `K`, the saturation per gain step `satPerGain` and the chroma clamp `clamp`. It keeps the values that lower the mean color difference between the camera and the model over the 12 slots. The command prints each color group's difference before and after.
