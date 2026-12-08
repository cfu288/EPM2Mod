# Quality sweep

A quality sweep is a review of the whole repository through a fixed set of questions. Each question is a
**lens**, one file in `lenses/`. An agent reads one lens, looks at the paths the lens names and reports findings
with evidence. This folder holds everything a sweep needs, as plain files that any agent tool can read.

| File | What |
|---|---|
| `lenses/NAME.md` | One brief per lens. It gives the question, the paths, the evidence a finding needs, what not to report and two examples |
| `budgets.json` | Sizes, counts, rates and times, each with its last value and, where a rule sets one, its limit |
| `ledger.jsonl` | One line per finding, with its status (`open`, `fixed`, `wontfix`, `refuted`), and one line per sweep |
| `reports/` | The report of each sweep. Git ignores it |

## Lenses

| Lens | Question |
|---|---|
| `placement` | Is each file where the conventions say it belongs? |
| `leftovers` | What is tracked that nothing uses and no rule keeps? |
| `interfaces` | Who is each command, option, file format and schema for, and does it match its siblings? |
| `dependencies` | What does a script or generator rely on without declaring it? |
| `code-debt` | Which assumptions in the host code and the web code no longer hold? |
| `firmware-debt` | Where do the specs and generators carry debt: stacked patches, code space, hooks, missing generators? |
| `claims` | Which statements to users does no measurement support? |
| `tests` | Which tests and checks prove less than they claim? |
| `duplicates` | Which logic exists in more than one place? |
| `budgets` | Which numbers are over their limit or growing? |
| `reproducibility` | What ships that the repository cannot rebuild, and what would a release hold today? |
| `check-cost` | Which checks are slower than allowed where they run? |
| `human-touches` | Which manual steps could a script perform? |

## Run a sweep

With Claude Code and the `quality-sweep` skill:

```
/quality-sweep            the lenses whose paths changed since the last sweep
/quality-sweep full       every lens
/quality-sweep lens NAME  one lens
/quality-sweep budgets    measure the budgets only
```

With another agent tool, give the agent this README and one lens brief for each reviewer, and follow "Method".

## Method

1. **Blind.** A reviewer gets the code, `AGENTS.md`, `docs/dev/conventions.md` and one lens brief. It does not
   get the ledger, an earlier report or anyone's opinion.
2. **Evidence.** A finding has a file and line, or a number with the command that measured it. Each claim is
   labelled verified, inferred or unknown (AGENTS.md rule 2).
3. **Refutation.** A second agent tries to disprove each finding from the code. A refuted finding goes into the
   ledger as `refuted` and is not reported.
4. **Ten at most.** Each lens reports at most ten findings, ranked, each with its smallest fix, and a list of
   what to delete or merge.
5. **Ledger.** A finding that the ledger already holds is not reported again. A report shows what is new, what
   got worse and what came back after a fix.
6. **Sorting.** A move, a deletion or a rename with no change in behaviour may be applied on a branch. What is
   used again moves to its proper home, and what was made for one occasion is deleted. Everything else is a
   decision for the owner.

## Rules for a sweep in this repository

- A sweep does not run the unit tests, `tools/ci.sh`, `gen/run.sh`, a firmware build, the emulator or `npm`. The
  computer that runs sweeps is shared with other work. Times and firmware byte counts come from CI, from a pull
  request or from a review, and their budget entries name that source and its date.
- The local limit for the full checks is about one minute. A sweep does not propose a slower check for a hook or
  for the local loop.
- A sweep works in its own worktree and does not touch other worktrees or uncommitted files.
- A sweep makes at most one GitHub call per round.
- `experiments/` may hold scripts and notes. A sweep does not repair experiment scripts.
- A pull request from a sweep passes `tools/check_pr_text.py`, and a reader with no context can say back what it
  does.

## The ledger

Each finding line has an `id` (the lens name and eight hex digits), `lens`, `path`, `statement`, `label`,
`severity` (`blocks`, `should`, `minor`), `status`, `first_seen`, `last_seen`, `seen_at` (the commit where it
was last seen) and `commit` (the commit of the fix). `where` names the branch a finding is on, and `source` the
review it came from. A sweep line has `sweep` (the date), `commit`, `mode` and `lenses`.

To close a finding, set its `status` to `fixed` and its `commit` to the fix. To decline one, set `wontfix` and
add a `note` with the reason. The share of a lens's findings that reach `fixed` is the lens's score. A lens that
raises nothing new in three sweeps is a candidate for removal.

## Budgets

An entry with a `command` is measured by a sweep. The command runs from the top of the repository and prints one
number. An entry without one keeps its value until someone reads a new one from its `source`. A `limit` is a
maximum and `limit_source` names the rule that sets it. An entry with no limit still shows growth.
