# Claims against measurements

## Question

Which statements made to users does no test, measurement or code support?

## Paths

- `README.md`, `docs/guide/`, `docs/user/`, `release/`
- `web/apps/site/src/`, `web/apps/local/src/`, `web/packages/ui/src/components/`

## Evidence a finding needs

The sentence with its file and line. Then where you looked for support and did not find it, or the record that
contradicts it.

AGENTS.md rule 3 says users are told only what is measured. For each feature the user text names, list every
benefit it promises and every number it gives. The measurements are in three places. `docs/camera-log/` has the
camera runs. `experiments/DATE-FEATURE/NOTES.md` has the notes. `docs/dev/feasibility.md` lists what each camera
run measured. Search every note and every camera log entry for the feature's name before you say no record
exists. A later experiment often holds the run for an earlier feature. A benefit that follows from theory, or
that was measured only on another camera body, is a finding. Then check each statement about what an install
gives against what the install route installs.

## Do not report

- Style and wording. `.githooks/doclint.py` owns those.
- Developer notes that label a statement inferred or unknown.
- A generated block that is merely out of date. The tests catch that.

## Examples of a true finding

- The site's feature list shows two features. The install route the site opens first is the latest release, and
  the release has neither.
- A page says a step "takes one to two minutes". The comment in the worker beside it says tens of seconds.
