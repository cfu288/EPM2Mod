# Duplicated logic

## Question

Which logic exists in more than one place, so that a change to one copy must be repeated by hand?

## Paths

- `cli/src/`, `cli/tests/`, `gen/`, `tools/`, `emulator/`, `.githooks/`, `.claude/hooks/`
- `web/packages/`, `web/apps/`, `web/scripts/`
- `experiments/*/scripts/*`

## Evidence a finding needs

Each copy with its file and line range, what ties them, and what keeps them equal today. Search for comments
that admit a copy ("keep in sync", "same as", "port of", "copy of", "mirror"). Then list the largest modules by
subject and look for a second implementation of each in another language or another folder.

Rank by what a drift between the copies costs. A second copy of a safety rule comes first. For each module of
`cli/src/epm2mod/` that holds a table of what is allowed or refused, search `experiments/*/scripts/`, `gen/` and
`tools/` for a second table of the same rules. A copy of a numeric algorithm that makes shipped data comes next.
Repeated helpers in generators come last, and several of them make one finding.

A copy in `experiments/` counts when production code, a test or a document still names it. Search `cli/tests/`
and `docs/` for the file names of experiment scripts.

## Do not report

- Snippets under about ten lines.
- A second copy that a check in `tools/ci.sh` compares with the first.
- Superseded specs and test fixtures.

## Examples of a true finding

- One check of pull request text has three entry points, and one of them captures the standard error of another.
- Menu row texts reach the firmware in three ways across three features.
