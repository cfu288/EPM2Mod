# Interfaces

## Question

For each command, option, file format and data schema, who is it for, and does it match its siblings?

## Paths

- `cli/src/epm2mod/cli.py`, `cli/src/epm2mod/errors.py`, `cli/src/epm2mod/camshell.py`
- `docs/reference/cli.md`, `epm2mod.json`
- `data/builds/`, `data/specs/`, `data/cam/`, `data/films/`, `data/logdict/`
- `web/packages/ui/src/index.ts`

## Evidence a finding needs

Two siblings side by side with file and line and the difference. Or one interface, and the search that shows no
guide or reference names its user.

AGENTS.md rule 17 asks that each interface is compared with mainstream tools and that a default has an owner.
Rule 19 asks that a renamed command or flag changes everywhere with no alias. Rule 14 asks that wording follows
the tool the reader uses.

## Do not report

- Private functions.
- A difference that `docs/reference/cli.md` explains.

## Examples of a true finding

- `cam run` takes `--out FILE` with no short form, `cam snapshot` takes the output as a positional argument, and
  `films set` takes `-o`.
- Two modules define the names FAILED and REFUSED with different numbers.
