# Look command

Use `uv run epm2mod look pack` to build a look pack (`EPM2LOOK.BIN`) from a list of fit files. Use this command to test a film simulation that is not in the catalog yet. For film simulations already in the catalog, use `epm2mod films set` ([command-line guide](../guide/command-line.md#films-set)). See [film-emulation.md](film-emulation.md) for how fits are generated and [look-file-format.md](../reference/look-file-format.md) for the binary format. For every option, see the [command-line reference](../reference/cli.md#epm2mod-look-pack).

## look pack

A fit file stores the color curves and matrix of one film simulation ([film-emulation.md](film-emulation.md)). A look list is a JSON file that maps each ART slot to a fit file. To create your own look list, copy `data/films/card-looks.json` and update its fit file paths.

```sh
uv run epm2mod look pack data/films/card-looks.json -o /path/to/EPM2LOOK.BIN
```

```text
On the camera:
  1. Copy EPM2LOOK.BIN to the top of the SD card.
  2. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject) and take it out.
  3. Put the card in the camera and switch it on.
  4. If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. Then go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK. ...
  5. Check that MENU → ART shows Portra 400 in ART 1.
wrote /path/to/EPM2LOOK.BIN (films, sha256 d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598)
  ART1  Portra 400
  ART2  Gold 200
  ...
  ART12 Double-X
```

The command labels the file `films` in its output because a look pack holds film simulations. To write the look pack directly to an SD card listed by `epm2mod cards`, use `--card /path/to/card` instead of `-o FILE`. The printed steps then start at ejecting the card.
