# The look command

`uv run epm2mod look pack` writes a look pack (`EPM2LOOK.BIN`) from a look list of fit files. Use it to try a film
simulation that is not in the catalogue yet. For the films of the catalogue, use `epm2mod films set`
([command line](../guide/command-line.md#films-set)). How a film is fitted is in
[film-emulation.md](film-emulation.md), and the file format in [look-file-format.md](../reference/look-file-format.md).
Every option is in the [command-line reference](../reference/cli.md#epm2mod-look-pack).

## look pack

A fit file holds the color curves of one film simulation; [film-emulation.md](film-emulation.md) says how to make
one. A look list is a JSON file in the clone that names one fit file for each ART slot. Copy
`data/films/card-looks.json` and change its file names to make your own.

```sh
uv run epm2mod look pack data/films/card-looks.json -o /path/to/EPM2LOOK.BIN
```

```text
On the camera:
  1. Copy EPM2LOOK.BIN to the top of the SD card.
  2. Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject) and take it out.
  3. Put the card in the camera and switch it on.
  4. MENU → SETUP → gears tab → J → Load Looks → Load → OK. The row reads Loaded. ...
  5. Check that MENU → ART shows Portra 400 in ART 1.
wrote /path/to/EPM2LOOK.BIN (films, sha256 d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598)
  ART1  Portra 400
  ART2  Gold 200
  ...
  ART12 Double-X
```

The file is `films` in the output: a look pack holds film simulations. Use `--card /path/to/card` in place of
`-o FILE` to write the pack to the top folder of a card that `epm2mod cards` lists. Step 1 is then left out.
