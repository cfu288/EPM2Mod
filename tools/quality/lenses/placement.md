# Placement

## Question

Is each file and function where `docs/dev/conventions.md` ("Where things go", "Production code and research
code") says that kind of thing belongs?

## Paths

- `cli/`, `gen/`, `tools/`, `emulator/`, `web/`, `data/`, `experiments/`, `.githooks/`, `.claude/hooks/`

## Evidence a finding needs

The rule, quoted with its line in `docs/dev/conventions.md`, `AGENTS.md` or `experiments/README.md`, and the file
and line that break it.

The rules that matter most. The package `cli/src/epm2mod/` never imports from `experiments/` or `gen/`.
Production tools and checks do not import or run anything under `experiments/`. `gen/` holds the generators
whose specs ship (a spec is a JSON patch file in `data/specs/`). Emulator code goes into the om-emu fork, not
into this repository. A result that became part of how firmware is made moves out of `experiments/`.

## Do not report

- Superseded specs in `data/specs/`. The conventions keep them as records.
- Dated notes and the camera log (AGENTS.md rule 20).
- A folder layout you would prefer where no rule exists.

## Examples of a true finding

- A unit test in `cli/tests/` loads a script from an `experiments/` folder, and `tools/ci.sh` runs that test as a
  hard check.
- A folder under `gen/` holds a developer command that writes no spec.
