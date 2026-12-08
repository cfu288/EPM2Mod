# Dependencies

## Question

What does a script, a generator or a check rely on without declaring it, and should it rely on that?

## Paths

- `gen/`, `tools/`, `emulator/`, `cli/src/`, `cli/tests/`, `web/scripts/`, `.githooks/`, `.github/`
- `epm2mod.json`, `cli/pyproject.toml`

## Evidence a finding needs

The line that reaches for the thing and the place where it should be declared. Kinds to look for. An import
through `sys.path` or `importlib` from a sibling folder. A firmware address, an event id or a build name written
as a constant in a tool. A camera setting number or a log state byte claimed by hand with no register. A data
file read by a fixed path outside `epm2mod.json`, which names every path the package reads. A generator that
needs the output of another generator in an order only `gen/run.sh` knows.

## Do not report

- Packages in `uv.lock` or `web/package-lock.json`.
- `gen/` importing the package. The conventions allow it.

## Examples of a true finding

- One generator puts two other generators' folders on `sys.path` and imports their modules by file name.
- Camera settings and log state bytes are claimed by constants in five files, and no file lists which are taken.
