# Experiments

Ad-hoc work lives here, one folder per experiment: `YYYY-MM-DD-short-slug/`.

- `NOTES.md`: the question, what you did, and what you found, including dead ends.
- Scripts are committed. Outputs go in `out/`, which is git-ignored. Only scripts and notes are committed here:
  `tools/ci.sh` refuses another new file. Move a file that something else reuses to `data/`, `docs/` or its reader's
  folder: nothing outside `experiments/` reads a file here.
- When something proves out, promote it: code to `tools/`, mods to `data/specs/`, facts to `docs/`.
- Commit with `exp(<slug>): ...`.
- A draft patch spec stays in `out/`. When a build is offered for a camera test, the spec is copied to `data/specs/`
  and gets a build description in `data/builds/`.
