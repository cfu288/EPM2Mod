# Budgets

## Question

Which sizes, counts, rates and times are over the limit in `tools/quality/budgets.json`, or have grown since the
value recorded there?

## Paths

- `experiments/`, `data/`, `web/`, `docs/`, `cli/`, `gen/`, `tools/quality/budgets.json`

## Evidence a finding needs

The number, the exact command, the limit and the rule that sets it. For growth, the recorded value and the new
one.

Run each `command` in `budgets.json` and compare. Then measure what the file does not list yet. The tracked size
of each top folder, the file count by type in the three largest folders, and the ten largest files, all from
`git ls-tree -r -l HEAD`. Firmware byte counts, log rates and check times are not measured here. They need a
build, a camera log or a test run. Read them from the file and say they were not measured again.

## Do not report

- A number with no limit that did not move.
- A limit you chose yourself. Propose it as a decision.

## Examples of a true finding

- `data/logdict/` keeps a full copy of the event dictionary for each build id and grew from 204 KiB to 469 KiB
  between two releases.
- New camera log files run to 13 kB where the median was 0.9 kB.
