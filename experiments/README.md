# Experiments

Ad-hoc work lives here, one folder per experiment: `YYYY-MM-DD-short-slug/`.

- `NOTES.md`: the question, what you did, and what you found, including dead ends.
- Scripts are committed. Outputs go in `out/`, which is git-ignored. Git also ignores images and binary files in the
  other folders, and `tools/ci.sh` refuses a new one. A small text result that `NOTES.md` cites can be committed.
- When something proves out, promote it: code to `tools/`, mods to `data/specs/`, facts to `docs/`.
- Commit with `exp(<slug>): ...`.
- A draft patch spec stays in the experiment's `specs/` folder. When a build is offered for a
  camera test, the spec is copied to `data/specs/` and gets a build description in `data/builds/`.
