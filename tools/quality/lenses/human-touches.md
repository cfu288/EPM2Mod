# Human touches

## Question

Which steps does a person still perform by hand that a script could perform?

## Paths

- `CONTRIBUTING.md`, `AGENTS.md`, `docs/dev/`, `docs/camera-log/README.md`, `release/`, `gen/README.md`
- `tools/`, `web/scripts/`, `.github/workflows/`

## Evidence a finding needs

The instruction with its file and line, and why a script could do it. The inputs are in the repository and the
result is the same on each run.

## Do not report

- Anything on the camera. The owner flashes and tests by hand (AGENTS.md rules 5 to 9).
- The start of a release. It is manual by decision.
- A camera log entry. It is a record a person signs.

## Examples of a true finding

- A build description is written by three generators and by hand for the other builds, with no single command.
- The release workflow is checked only when someone remembers to start a dry run after its inputs change.
