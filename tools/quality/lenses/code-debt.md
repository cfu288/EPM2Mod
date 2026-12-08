# Code debt

## Question

Which assumptions in the host code and the web code no longer hold, or hold by luck?

## Paths

- `cli/src/epm2mod/`, `tools/`, `.githooks/`, `.claude/hooks/`
- `web/packages/ui/src/`, `web/apps/site/src/`, `web/apps/local/src/`

## Evidence a finding needs

The line that holds the assumption and the fact that contradicts it. Say what breaks and when. A bug found by
reading is labelled inferred until it is reproduced.

The project's own patterns are the yardstick. A screen with steps keeps its state in one tested reducer
(`web/apps/local/src/flow.ts`). A command with actions sends each to its own handler (`_films` in `cli.py`).
Loaders of a data file check its fields and raise `BuildError`.

## Do not report

- Formatting and naming. black, mypy and prettier own those.
- Code under `experiments/`.
- Firmware assembly and specs. The firmware debt lens owns those.

## Examples of a true finding

- One function in `cli.py` handles three actions with four levels of `try`, and its sibling splits them.
- A data file's fields are checked by the document generator and not by the loader that the command uses.
