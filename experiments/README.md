# Experiments

Ad-hoc research lives in dated subfolders named `YYYY-MM-DD-short-slug/`.

- `NOTES.md` records the question, what you ran, and what you found (including dead ends).
- Commit scripts and notes only. Put large outputs and binaries in `out/` (git-ignored). `tools/ci.sh` rejects other file types added under `experiments/`.
- Nothing outside `experiments/` may import or read files here. Move any reusable code or data to `cli/`, `tools/`, `gen/`, `data/`, or `docs/`.
- Use `exp(<slug>): ...` commit subjects.
- Keep draft patch specs in `out/`. When a build is ready for a camera test, copy its spec to `data/specs/` and create a build description in `data/builds/`.
