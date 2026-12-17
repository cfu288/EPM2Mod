# Twelve film simulations from the RawTherapee Film Simulation Collection (2026-12-17)

Labels: V (verified here), I (inferred), U (unknown).

Owner decision (2026-12-16): add the 12 film simulations proposed in the look pack study on branch
`exp/lightroom-presets` (`experiments/2026-12-16-lightroom-presets/NOTES.md`, "Proposal: a look pack of 12") to the
catalogue. Leave all existing entries and the default look pack unchanged.

## 1. User stories

1. I open the Films page to choose film simulations and find the 12 new entries in the list of options to add, with the
   source and license shown under each name.
2. I assign any of them to an ART row, download `EPM2LOOK.BIN`, load it with Load Looks, and see its name in the
   Picture Mode strip.
3. I run `epm2mod films` and `epm2mod films set --film ART1=time-zero` on the command line and get the same film
   simulations.
4. I can see who created them and under which license, both on the site and in the repository.
5. I browse the photos on the Films page and see each new film simulation applied to the same photos as the existing
   ones.
6. On the camera, each film simulation matches its HaldCLUT as closely as the fit score indicates.

## 2. Acceptance checks

Desk checks (this pull request):

| Story | Check | Pass |
|---|---|---|
| 1 | `web/apps/site/src/App.test.tsx`, "lists all 47 film simulations" and "shows the license" | 35 available to add; 12 rows read "From RawTherapee Film Simulation Collection · CC BY-SA 4.0" |
| 2 | `cli/tests/test_lookfile.py` `test_every_film_of_the_records_makes_a_look` | All 47 film simulations each produce a look in a 12-slot pack |
| 2 | `web/scripts/render_previews.py` | Generates a name image for each new film simulation; the script's built-in checks pass |
| 3 | `uv run epm2mod films` | Lists the 12 rows, each ending with "(CC BY-SA 4.0)" |
| 4 | Credits in the site footer, `NOTICE.md`, `data/films/README.md`, and `docs/guide/film-looks.md` | Name the collection, its three authors, CC BY-SA 4.0, and the trademark note |
| all | The existing 35 entries and `data/films/card-looks.json` | No diff |
| all | `data/films/film-records.json` and the guide's films table | Built by their generators; the tests checking that they are up to date pass |

Camera checks (stories 5 and 6): one camera run, `.local/camera-queue/042-rawtherapee-films.md`. Until it passes, the
catalogue marks each new film simulation as "not camera-checked" and the Films page photos do not include the 12.

## 3. Method

- Sources (V): the 12 HaldCLUT `.png` files from the collection's mirror at github.com/cedeber/hald-clut, commit
  `3b3180f82d4dcea1e6e8c5648473539a910d7f49`. `third_party/rawtherapee-film-simulation/sources.tsv` lists each file
  and its sha256. The `README.txt` in that directory is the collection's original file, containing its credits and
  trademark disclaimer. The PNGs are not committed because they total 15 MB and the other sources keep only their
  licenses in the repository.
- Fit (V): `web/scripts/fit_haldcluts.py` downloads each file, verifies its sha256, and runs `epm2mod lut convert`
  using the HaldCLUT reader from PR #148. It writes `data/films/fits/<id>.npz`.
- Data (V): `web/scripts/export_films.py` writes `data/films/film-records.json`; `uv run epm2mod repo generate`
  writes the guide's films table; `web/scripts/render_previews.py` renders the name images in the emulator.

## 4. Fit scores

`web/scripts/fit_haldcluts.py` on this branch, 2026-12-17 (V). All colors of the test patches, the model against
the HaldCLUT applied to Natural, mean / worst 5 % ΔE2000. Every film grades close, and each score equals the study's
(`experiments/2026-12-16-lightroom-presets/results/picked.tsv` on `exp/lightroom-presets`).

| Film | Grade | All colors |
|---|---|---|
| Time Zero | close | 0.44 / 1.27 |
| PX-100 Cold | close | 0.49 / 1.53 |
| PX-70 | close | 0.56 / 1.92 |
| Soft Warming | close | 0.65 / 1.62 |
| Edgy Ember | close | 0.75 / 1.95 |
| Polachrome | close | 0.79 / 2.06 |
| Fuji 160C | close | 1.00 / 2.46 |
| Elite Color 400 | close | 1.02 / 2.65 |
| Crisp Winter | close | 1.17 / 2.86 |
| Futuristic Bleak | close | 0.71 / 1.81 |
| Moonlight | close | 0.73 / 1.77 |
| Smokey | close | 0.85 / 2.21 |

Expected on the camera (I): these plus up to the model's own error (0.61 mean, 1.33 worst 5 % on held-out looks,
`data/films/lut-model-accuracy.json`).

## 5. Not done

- Films page photos: `web/scripts/film_photos.py` generates them only from camera JPEGs (RAW Data Edit → ART BKT of
  the nine site RAWs), which will be produced by the camera task.
- `web/scripts/film_photos.py` asserts that every catalogue film simulation is present in every scene, so it stops
  until the camera photos are in `.local/site-photos/` (I: from its code).

## 6. Camera check (042c, 2026-12-17, V)

Developed `PB130001.ORF` and the eight remaining site RAWs one at a time over MTP using `epm2mod.lutcheck` primitives
(`PA300151.orf` came from 042b). Natural matched the model reading at 0.00 ΔE2000. Eleven of twelve films passed every
region in `lutcheck.score` (camera vs model 0.54 to 0.76, limit 1.33). Moonlight scored 0.47 on All colors and 1.25 on
Oranges and yellows (limit 1.13). All 9 site scenes were generated with `web/scripts/film_photos.py`.
Details: `docs/camera-log/2026-12-17-rawtherapee-films-042c.md`.
