# Tests that prove less than they claim

## Question

Which tests and checks pass without proving what their name or `docs/dev/conventions.md` says they prove?

## Paths

- `cli/tests/`, `web/apps/site/e2e/`, `web/apps/local/`, `web/packages/ui/src/`
- `tools/ci.sh`, `gen/run.sh`, `.github/workflows/`, `emulator/`

## Evidence a finding needs

The test or check with file and line, what it claims, why it proves less, and what ships unproven because of it.

Trace each kind of test to the place CI runs it. For each skip condition, find out whether CI can meet it. The
conventions ("Tests") say CI does not skip. Check that claim for every test runner, the Python one and the web
ones. For each feature in `README.md`, find a test or an emulator scenario that would fail if the feature broke.
Look for tests with no assertion on the thing the name states, and tests that leave inputs at defaults so the
branch under test never runs.

## Do not report

- Coverage as a number.
- A Python test that skips locally through `cli/tests/support.py` (`needs`). `tools/ci.sh` sets `CI`, and then it
  fails.
- A missing test for an experiment script.

## Examples of a true finding

- A check that generated files are current compares one folder, and a generator also writes a second folder.
- The pinned features have no emulator scenario. Their only harness is an experiment script that CI does not run.
