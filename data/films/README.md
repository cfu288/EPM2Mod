# Film simulation data

Files in this folder store film simulation metadata and fitted parameters:

- `catalogue.json`: Lists every fitted film simulation available for look packs with its CLI ID (such as `velvia-50`) and camera menu name (`epm2mod films`). `fits` lists the fit files of an entry, one for each revision, oldest first.
- `card-looks.json`: Developer look list mapping each ART slot to a fit file for `epm2mod look pack`.
- `film-records.json`: Generated look records for every revision of every catalog entry, stock Olympus art filter metadata, and the final firmware releases with their [look level](../../docs/reference/look-file-format.md#revisions-and-firmware-versions). `epm2mod install` and `epm2mod films set` and the web apps read this file without `numpy`. Regenerate it with `uv run python web/scripts/export_films.py` (CI fails if stale).
- `fits/*.npz`: Fitted camera parameters per film simulation. Each file stores three 1,024-point tone curves plus a saturation gain and six-axis saturation/hue values and a 3 × 3 matrix and two chroma curves.
  - `fits/doublex3.npz` encodes Double-X as a color look with saturation gain `0` and an art matrix gray mix (`experiments/2026-11-17-card-looks/design.md`).
  - `fits/*-n2.npz` are the active catalog fits calibrated without the 12-region stage (`films-twelve-off`, measured 2026-11-21 in `experiments/2026-11-20-model-calibration/NOTES.md` §9–11).
  - Remaining `.npz` files are earlier fits still referenced by older specs or tests (unreferenced fits were removed on 2026-11-21).
- `lut-model.json`: Camera model used by the website "Bring your own LUT" fitter. It bundles `lut-model-calib.npz` constants and stock Natural test-RAW patches and a Portra 400 starting fit (derived from spektrafilm under CC BY-SA 4.0). Regenerate with `uv run python web/scripts/export_lut_model.py --outputs DIR`. The script also writes stock tone tables to git-ignored `web/apps/site/public/lut/firmware-tables.json` for local dev. On the public site, the browser extracts those tables locally from a firmware file the user selects ([web/README.md](../../web/README.md)).
- `lut-model-accuracy.json`: Measured camera ΔE2000 error on unseen film simulations (2026-12-01), shown next to computed fit metrics on the site.

For fitting procedures, see `experiments/2026-11-09-film-portra/` and `experiments/2026-11-16-films-max/` and `experiments/2026-11-18-more-films/`.

## Licensing of fit data

- **spektrafilm (CC BY-SA 4.0).** Unless listed below, all fit data is derived from [spektrafilm](https://github.com/andreavolpato/spektrafilm) by Andrea Volpato and modified by fitting to the Olympus E-PM2 (see [NOTICE.md](../../NOTICE.md)). `fits/doublex.npz` and `fits/doublex2.npz` and `fits/doublex3.npz` derive from `kodak_doublex` and `kodak_2302` (`dev` commit `6cd00c8d4f30b5b550f50f4bbd3753c9f2a48507`). `fits/trix-n3.npz` derives from `kodak_trix` of the same commit rendered as reversal film (`experiments/2026-11-18-more-films/NOTES.md`).
- **Spectral Film LUT (MIT).** Ten fits derive from [Spectral Film LUT](https://github.com/JanLohse/spectral_film_lut) by Jan Lohse (version 0.18.14; Copyright (c) 2026 Jan Lohse; `third_party/spectral_film_lut/LICENSE`). Modified: fitted to this camera.
  - `velvia-50.npz` and `natura-1600.npz` and `pro-160s.npz` and `superia-reala.npz` and `agfa-vista-100.npz`
  - `vericolor-iii.npz` and `aerocolor-iv.npz` and `eterna-500.npz` and `exr-200t.npz` and `fp-100c.npz`
- **Fujifilm Camera Profiles (CC BY-NC-SA 4.0).** `fits/nostalgic-neg.npz` and `fits/classic-neg.npz` and `fits/bleach-bypass.npz` derive from Provia conversion LUTs in [Fujifilm Camera Profiles](https://github.com/abpy/FujifilmCameraProfiles) by abpy (commit `b5a1f16abfb2759b337c83d69d9dc49470e7e518`), fitted with `web/scripts/fit_lut_lm.py` (`experiments/2026-12-07-fuji-films/NOTES.md` §9). Modified: fitted to this camera. These three fits are licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (non-commercial use only; adaptations keep CC BY-NC-SA 4.0; not MIT) and are not made or endorsed by Fujifilm.
- **RawTherapee Film Simulation Collection (CC BY-SA 4.0).** Twelve fits derive from HaldCLUTs of the [RawTherapee Film Simulation Collection](https://rawpedia.rawtherapee.com/Film_Simulation) version 2015-09-20 by Pat David and Pavlov Dmitry and Michael Ezra. `third_party/rawtherapee-film-simulation/sources.tsv` names each file and its sha256. `web/scripts/fit_haldcluts.py` downloads them and fits them with `epm2mod lut convert`. Modified: fitted to this camera. These fits are licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). They are not yet checked on the camera (`experiments/2026-12-17-rawtherapee-films/NOTES.md`).
  - `time-zero.npz` and `px-100-cold.npz` and `px-70.npz` and `soft-warming.npz` and `edgy-ember.npz` and `polachrome.npz`
  - `fuji-160c.npz` and `elite-color-400.npz` and `crisp-winter.npz` and `futuristic-bleak.npz` and `moonlight.npz` and `smokey.npz`
