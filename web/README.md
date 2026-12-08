# The site and the local app

Two pages share one package of components and data:

| Folder                        | What it is                                                                                                                           | Served by                                                                                                 |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| `packages/ui` (`@epm2mod/ui`) | the ART-menu editor (`MenuEditor`, `useLooks`), the preview (`StripPreview`), the page frame, the film data and the look-file packer | both apps                                                                                                 |
| `apps/site`                   | the public site: Home, Features, Film Simulations, Install                                                                           | GitHub Pages, https://cfu288.github.io/EPM2Mod/ (`.github/workflows/site.yml`, on every change to `main`) |
| `apps/local`                  | the local app: make the firmware, add film simulations, write to an SD card or download a zip                                        | `epm2mod serve` (`cli/src/epm2mod/serve.py`), from the build in `cli/src/epm2mod/app/` (not in git)       |

Rules (the lint refuses a break of them): an app imports shared code only from `@epm2mod/ui` and
`@epm2mod/ui/theme.css`, never from another app and never from a path inside `packages/ui`. Code that both apps need
goes into `packages/ui` and is exported from its `src/index.ts`. Each app keeps only its own layout and text.

- React, Vite, Tailwind CSS, dnd-kit (drag and drop, with the keyboard too). The look follows the OM SYSTEM gallery
  pages: black and white, square buttons that invert on hover, sections under a thick black rule
  (`packages/ui/src/theme.css`). Fonts: Sora (headings) and Arimo (text), the free fonts nearest to that site's Neue
  Machina and Helvetica Neue (glyph overlap); computers with Helvetica Neue use it.
- `../data/films/film-records.json`: the film simulations and their look records, the same file that `epm2mod films set` reads. Made
  by `uv run python web/scripts/export_films.py` from `data/films/catalogue.json` (a test of the Python suite fails when it
  is out of date).
- `packages/ui/src/lib/lut/`: the "Bring Your Own LUT" page's fitter, a TypeScript port of the camera model
  (`experiments/2026-11-09-film-portra/model2.py`), the LUT fitter (`experiments/2026-11-22-lut-import/scripts/fit_lut.py`)
  and the record encoder (`cli/src/epm2mod/looks/`); it runs in a Web Worker. Its data: `../data/films/lut-model.json`
  and the camera's two stock tone tables, which are Olympus's data and never published. On the public site the page
  asks the reader once for a firmware file (Olympus's 1.6 file or EPM2Mod's `DCOLYMP/E1019999.BIN`), reads the tables
  from it in the browser (`firmwareFile.ts`; the file is not sent anywhere), checks their SHA-256 and keeps them in
  IndexedDB (database `epm2mod-camera`). The fit reads every LUT as one for finished sRGB pictures, so the page
  refuses a LUT whose grays show that it is made for linear or log input (`forFinishedPictures` in `cube.ts`). For development, `apps/site/public/lut/firmware-tables.json` holds them
  instead; git ignores it (it and the model data are made by `uv run python web/scripts/export_lut_model.py`).
  `experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py` compares the TypeScript fit with the Python one (a local tool, not in CI).
  `cli/tests/test_lut_parity.py` checks in CI that the TypeScript fitter and `scripts/fit_lut_lm.py` give the same fit, on made-up tone tables.
- `packages/ui/src/previews/`: the camera's Picture Mode strip, drawn by the emulator, in two layers: `menu/art<N>.png`
  (the strip at ART N, name box empty) and `name/<film>.png` (the film's name). The preview stacks the name of a row's
  film on the strip of the row's position. The pictures are bundled as assets, so each app serves them under its own
  base path. Made by `uv run python web/scripts/render_previews.py`, which checks the split.
- `apps/site/public/404.html` and the script in `apps/site/index.html`: the GitHub Pages redirect back to the page for
  any path.

Work on it with the Node version in `.nvmrc`, from `web/`. On another Node `npm ci`, `check`, `test` and `e2e` stop
and name the version. `../tools/node.sh COMMAND` runs a command with the
Node of `.nvmrc` from nvm, for example `../tools/node.sh npm run check`.

```sh
npm ci
npm run dev        # the site, local server
npm run build:app  # the local app, into cli/src/epm2mod/app; then: uv run epm2mod serve
npm run check      # format, lint, type check, unit tests, both builds
npm run e2e        # browser tests of both apps (Playwright; once: npx playwright install chromium)
```

CI runs `check` and `e2e`. The local app's browser tests answer the API calls themselves; the server and the real
firmware build are tested in Python (`cli/tests/test_serve.py`).

Two sets of committed pictures need files that are not in the repository, so only the owner can make them again:
the film photos (`web/scripts/film_photos.py` reads raw photos from `.local/raws/` and `.local/site-photos/`) and the
Picture Mode previews (`web/scripts/render_previews.py` needs the build `card-looks-4` and an emulator state that
the owner made by hand). A change that needs new pictures says so in its pull request.

To work on the local app against a real server: `uv run epm2mod serve --no-browser --port 8765`, then
`EPM2MOD_API=http://127.0.0.1:8765 npm run dev:app`, and open the dev address with the server's `#token=...`.

The look pack is byte-equal to `uv run epm2mod films set -o FILE` with the same `--film` choices (`packages/ui/src/lib/lookfile.test.ts`).
