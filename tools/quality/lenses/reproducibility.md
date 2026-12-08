# Reproducibility

## Question

Which shipped things can the repository not rebuild, and what would a release made today contain?

## Paths

- `gen/`, `data/specs/`, `data/builds/`, `data/pinned-build.json`, `data/films/`, `data/logdict/`
- `cli/src/epm2mod/release.py`, `cli/src/epm2mod/releasing.py`, `release/`, `.github/workflows/`
- `web/scripts/`, `web/apps/site/public/`

## Evidence a finding needs

Start from `data/pinned-build.json`. Read the build description it names and list its specs. For each spec, find
the script under `gen/` that writes it (`gen/README.md` has the table, `gen/run.sh` the order). A spec written
only by a script under `experiments/` is not reproducible, because `gen/run.sh --check` does not cover it. The
same question for `data/films/` and the site's generated files.

Then trace a release in the code. Which build does it take by default, what marks a build as fit for release,
and when did the release workflow last change against its inputs. Do not call GitHub.

## Do not report

- Superseded specs that `gen/README.md` says a generator made at an earlier commit.
- Olympus's firmware. It is downloaded and never committed.

## Examples of a true finding

- A generator writes a build description with a checksum and a test date typed into the script.
- The site's 22 screenshots are hand copies of the guide's, and no script names the folder.
