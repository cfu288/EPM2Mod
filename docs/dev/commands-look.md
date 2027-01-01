# Look command

The `uv run epm2mod look pack` command builds a look pack (`EPM2LOOK.BIN`), which holds the film simulations for the 12 ART entries of the camera's ART menu. Because film simulations travel on the SD card separately from the firmware, you can test a new one on the camera with Load Looks without flashing.

For film simulations already in the catalog, use `epm2mod films set` ([command-line guide](../guide/command-line.md#films-set)). To make a fit file from a LUT, see [commands-lut.md](commands-lut.md). See [film-emulation.md](film-emulation.md) for how fits are generated, [look-file-format.md](../reference/look-file-format.md) for the binary format, and the [command-line reference](../reference/cli.md#epm2mod-look-pack) for every option.

## look pack

Use `look pack` to compile a JSON look list into `EPM2LOOK.BIN` and print the steps to load it on the camera. A fit file stores the color curves and matrix of one film simulation ([film-emulation.md](film-emulation.md)), and a look list maps each ART slot to a fit file.

To create your own look list, copy `data/films/card-looks.json` and update its fit file paths, then build the look pack:

```sh
uv run epm2mod look pack data/films/card-looks.json -o /path/to/EPM2LOOK.BIN
```

The command prints instructions for loading the file on the camera and lists the 12 ART entries it wrote:

```text
On the camera:
  1. Copy EPM2LOOK.BIN to the top of the SD card.
  2. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.
  3. Put the card in the camera and switch it on.
  4. If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. Then go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK. ...
  5. Check that MENU → ART shows Portra 400 in ART 1.
wrote /path/to/EPM2LOOK.BIN (films, sha256 d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598)
  ART1  Portra 400
  ART2  Gold 200
  ...
  ART12 Double-X
```

The command labels the file `films` in its output because a look pack holds film simulations. To write the look pack directly to an SD card listed by `epm2mod cards`, pass `--card /path/to/card` instead of `-o FILE`. The printed steps then start at ejecting the card.
