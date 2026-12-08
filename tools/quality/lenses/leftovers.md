# Leftovers

## Question

What is tracked in git that nothing uses and no rule keeps?

## Paths

- `experiments/`, `cli/`, `gen/`, `tools/`, `web/`, `data/`, `docs/`, `emulator/`, `.githooks/`

## Evidence a finding needs

For a file or a group of files, the count and the total size from `git ls-tree -r -l HEAD -- FOLDER`, by file
type, and the rule it breaks. For dead code, the definition and the `git grep` that shows no reader.

Measure `experiments/` first, by file type and by folder. `experiments/README.md` says what may be committed
there. Scripts and notes stay. Outputs go in an `out/` folder that git ignores. Then look for unused exports in
`web/packages/ui/src/index.ts`, unused functions in `cli/src/epm2mod/`, files that are the same blob twice, and
text kept as a file that lives elsewhere (a pull request body, a copied log).

Before you call a file unused, search the whole repository for its name, its folder and a pattern that covers
it, `experiments/` included. A note that cites a folder cites the files in it.

The owner's rule for what to do with a leftover. What is used again moves to its proper home. What was made for
one occasion is deleted.

## Do not report

- Superseded specs in `data/specs/` and old dictionaries a camera-tested build names. The conventions keep them.
- Dated notes, design notes and `docs/camera-log/` (AGENTS.md rule 20).
- Experiment scripts as such. They are research code and may be rough.

## Examples of a true finding

- `web/packages/ui/src/index.ts` exports three names that no app imports.
- `gen/README.md` lists the same generator in two rows that differ in one clause.
