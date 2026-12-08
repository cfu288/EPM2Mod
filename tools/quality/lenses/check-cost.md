# Check cost

## Question

Which checks take longer than the project allows where they run, or run where they are not needed?

## Paths

- `tools/ci.sh`, `.githooks/`, `.claude/hooks/`, `.github/workflows/`, `cli/tests/`, `gen/run.sh`, `emulator/`

## Evidence a finding needs

The check, where it runs, its time with the source of that time, and the limit. Times are in
`tools/quality/budgets.json` with their sources. Do not run a check to time it. The local limit is about one
minute for the full checks. A check before a flash takes about 20 seconds.

Read `docs/dev/conventions.md` ("Checks") for the layers. A hard check belongs in `tools/ci.sh`. A hook warns or
refuses on staged files only. Look for a deterministic check that runs only in a hook, a warning that fires so
often it carries no signal, and work in a test that grows with each pinned build.

## Do not report

- A check you would add.
- The emulator checks of a candidate build. Rule 7 of AGENTS.md requires them.

## Examples of a true finding

- One unit test makes every camera-tested build again, takes 30 of the suite's 82 seconds and gains 0.9 seconds
  with each pinned build.
- The check for machine paths is one `grep`, and it runs only in the pre-commit hook.
