# Command Line

These commands put EPM2Mod and film simulations on an SD card. To get the commands, do the first step of [Using the command line](../../README.md#using-the-command-line): it copies the project to your computer. Then run each command in that folder. Each section shows one command and what it prints. All options are in the [command-line reference](../reference/cli.md).

Format the card in the camera before you start.

## cards

Find the folder of your SD card:

```sh
uv run epm2mod cards
```

The command prints one line per card. The line gives the name and size of the card, then its free space and folder. Use the folder at the end of the line in place of `/path/to/card` in the other commands. If no card is found, the command prints `no SD card found: plug one in`.

## install

Write EPM2Mod and a look pack to the card. Give one `--film` for each ART slot that you want to change:

```sh
uv run epm2mod install --card /path/to/card --film ART1=portra-400 --film ART2=velvia-50
```

```text
1/5 stock firmware: ok
2/5 free-space check: not needed, the result is compared with the recorded sha256
3/5 applied 37 patch specs (38082 bytes changed)
4/5 sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc: this is the build that was tested on 2026-12-08
5/5 on the card: /path/to/card  (written, flushed and read back)
On the camera:
  1. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject) and take it out.
  2. Open the cover on the bottom of the camera and put in a charged battery and the card.
  3. Hold OK (middle of the arrow pad) and ON/OFF together until the orange lamp on the front stays lit, then let go.
  4. Leave the camera alone until the lamp blinks (1 to 2 minutes).
  5. Turn the camera off and on.
  6. Check that MENU → SETUP → wrench tab → Firmware reads Body : 1.6  EPM2Mod 2026.12.30.
  7. MENU → SETUP → gears tab → J → Load Looks → Load → OK. The row reads Loaded. If there is no gears tab, set wrench tab → Menu Display → Custom Menu to On.
  8. Check that MENU → ART shows Portra 400 in ART 1.
wrote /path/to/card/DCOLYMP/E1019999.BIN (firmware, sha256 57248eeb...)
wrote /path/to/card/EPM2LOOK.BIN (films, sha256 02e4a8c2...)
  ART1  Portra 400
  ART2  Velvia 50
  ART3  Pale&Light Color (Olympus art filter)
  ...
```

The command checks each file that it writes against a known checksum (sha256), and reads it back from the card. Do the steps under `On the camera`. Step 7 loads the look pack with **Load Looks**:

<img src="../images/ui/load-looks-list.png" width="320" alt="Custom Menu J with the Load Looks row">

Add `--disable-ibis` for a camera with a broken image stabilizer ([Disable IBIS](disable-ibis.md) says how to tell). Add `--dry-run` to see what the command writes. It then writes nothing.

## films

List the film simulations and their command-line names:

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

Use a name of the second column after `ARTn=` in `--film`.

## films set

Change the film simulations and keep the firmware. The command writes only the look pack:

```sh
uv run epm2mod films set --card /path/to/card --film ART3=tri-x
```

```text
On the camera:
  1. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject) and take it out.
  2. Put the card in the camera and switch it on.
  3. MENU → SETUP → gears tab → J → Load Looks → Load → OK. The row reads Loaded. ...
  4. Check that MENU → ART shows Tri-X in ART 3.
replaced /path/to/card/EPM2LOOK.BIN (films, sha256 c81806a2...)
  ART3  Tri-X
  ...
```

A slot that you do not name gets its Olympus art filter again. To put the Olympus art filters back in all 12 slots, use `--olympus-filters` in place of `--film`.

## restore

Put the original Olympus firmware on the card, to remove EPM2Mod:

```sh
uv run epm2mod restore --card /path/to/card
```

The command downloads the firmware from OM Digital Solutions and checks it. Then it prints the steps on the camera. The last steps reset the camera to its factory settings, also your own settings:

```text
  Reset the settings that EPM2Mod added: MENU → SETUP → camera 1 tab → Reset/Myset → set Reset to Full → OK → Yes → OK. This also resets your own settings.
```

Write down the settings that you want to keep before you start.

## inspect

See what a card holds:

```sh
uv run epm2mod inspect --card /path/to/card
```

```text
/path/to/card/DCOLYMP/E1019999.BIN: firmware, 43319360 bytes, sha256 57248eeb...
  model E-PM2, build runner-2, version 2026.12.30
/path/to/card/EPM2LOOK.BIN: films, 1740 bytes, sha256 c81806a2...
  ART3  Tri-X (black-and-white)
```

The `build` is the name of the EPM2Mod version. Give a file in place of `--card` to see what one file holds. If a file will not work on the camera, the command prints `will not work` and the reason. It then exits with status 1.

## serve

Open the installer page in your browser:

```sh
uv run epm2mod serve
```

The page does the same steps as `install`. Stop the command with Ctrl-C when you are done.
