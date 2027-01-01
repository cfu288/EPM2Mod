# Command line

These commands write EPM2Mod and film simulations to an SD card. Use them instead of the graphical installer when you prefer a terminal or want to repeat the same install with one command.

First complete the clone step in [Using the command line](../../README.md#using-the-command-line). Run each command from that folder. For every command and option, see the [command-line reference](../reference/cli.md).

Use an SD card that was already used in the camera.

## cards

Find the folder of your SD card:

```sh
uv run epm2mod cards
```

The command prints one line per card with its name, size, free space, and folder. Use the folder at the end of the line in place of `/path/to/card` in the other commands. If no card is connected, the command prints `no SD card found: plug one in`.

## install

Write EPM2Mod and a look pack to your SD card. Pass one `--film` option for each ART slot you want to replace:

```sh
uv run epm2mod install --card /path/to/card --film ART1=portra-400 --film ART2=velvia-50
```

```text
1/5 stock firmware: ok
2/5 free-space check: not needed, the result is compared with the recorded sha256
3/5 applied 67 patch specs (76868 bytes changed)
4/5 sha256 1fc52fa21301b8ead269f14b4dbc7a14b72659c0e057ba629b5c09eff8e129fd: this is the build that was tested on 2027-01-01
5/5 on the card: /path/to/card  (written, flushed and read back)
On the camera:
  1. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.
  2. Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover.
  3. Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too. Keep holding both until the orange light on the front stays lit, then let go of both.
  4. Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit.
  5. Press ON/OFF to turn the camera off, then press it again to turn it back on.
  6. Find the MENU button at the lower left of the arrow pad. Go to MENU → SETUP → wrench tab → Firmware and check that it reads Body : 1.6  EPM2Mod 2027.04.21.
  7. If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. Then go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK. The row reads Loaded.
  8. Check that MENU → ART shows Portra 400 in ART 1.
wrote /path/to/card/DCOLYMP/E1019999.BIN (firmware, sha256 1fc52fa2...)
wrote /path/to/card/EPM2LOOK.BIN (films, sha256 b1fa08dd...)
  ART1  Portra 400
  ART2  Velvia 50
  ART3  Pale&Light Color (Olympus art filter)
  ...
```

`install` checks each file against a known sha256 checksum and reads it back from the card. Follow the steps printed under `On the camera`. Step 7 loads the look pack with **Load Looks**:

<img src="../images/ui/load-looks-list.png" width="320" alt="Custom Menu J with the Load Looks row">

If your camera has a broken image stabilizer, add `--disable-ibis` (see [Disable IBIS](disable-ibis.md)). To preview what the command writes without changing any files, add `--dry-run`.

## films

List the available film simulations and their command-line names:

```sh
uv run epm2mod films
```

```text
Menu name         Command-line name  Film                               Type
Portra 400        portra-400         Kodak Portra 400                   Color negative
Gold 200          gold-200           Kodak Gold 200                     Color negative
...
ART slot  Olympus art filter
ART1      Pop Art
...
```

Use a name from the second column after `ARTn=` in `--film`.

## films set

Change your film simulations without flashing firmware again. This command writes only the look pack:

```sh
uv run epm2mod films set --card /path/to/card --film ART3=tri-x
```

```text
On the camera:
  1. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.
  2. Put the card in the camera and switch it on.
  3. If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. Then go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK. ...
  4. Check that MENU → ART shows Tri-X in ART 3.
replaced /path/to/card/EPM2LOOK.BIN (films, sha256 4a5c2e7a...)
  ART3  Tri-X
  ...
```

Any slot you leave out reverts to its Olympus art filter. To restore all 12 Olympus art filters, pass `--olympus-filters` instead of `--film`.

## restore

Write the original Olympus firmware to the card so you can remove EPM2Mod:

```sh
uv run epm2mod restore --card /path/to/card
```

The command downloads the firmware from OM Digital Solutions and checks its checksum. Then it prints the camera steps. The final step resets the camera to factory defaults (including your personal settings):

```text
  Note that this also resets your own settings. To reset the settings that EPM2Mod added, go to MENU → SETUP → camera 1 tab → Reset/Myset → set Reset to Full → OK → Yes → OK.
```

Write down any settings you want to keep before you start.

## inspect

Check what firmware or look pack is on an SD card:

```sh
uv run epm2mod inspect --card /path/to/card
```

```text
/path/to/card/DCOLYMP/E1019999.BIN: firmware, 43319360 bytes, sha256 1fc52fa2...
  model E-PM2, build next-release-4, version 2027.04.21
/path/to/card/EPM2LOOK.BIN: films, 1740 bytes, sha256 4a5c2e7a...
  ART3  Tri-X (black-and-white)
```

The `build` field names the EPM2Mod build. To check a single file instead of a card, pass the file path without `--card`. If a file will not work on the camera, `inspect` prints `will not work` with the reason and exits with status 1.

## serve

Open the graphical installer in your browser:

```sh
uv run epm2mod serve
```

The installer page performs the same steps as `install`. Press Ctrl-C in the terminal when you are done.
