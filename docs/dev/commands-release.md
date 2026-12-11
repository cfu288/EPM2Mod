# The release commands

`uv run epm2mod release ACTION` plans the camera test of a release and checks that the release can be made. It
also makes its zip. You run them on your computer to
see the result in advance. Only the release workflow on GitHub makes a public release. It runs both
commands and tests the zip. Then it tags the commit and publishes the release page. How releases are made is in
[conventions.md](conventions.md#releases). Every option is in the
[command-line reference](../reference/cli.md#epm2mod-release).

## The order of a release

Before any release, a test plan for one camera run on the release candidate covers every firmware change since the
last release. `release check` refuses a release without it, and refuses a final release until the run has passed.

1. `release plan` writes the plan with one row per change. In each row, fill in the criterion ids of the
   camera script that check it. Add what a program decides and whether that is deterministic.
2. Write the camera script that checks every criterion, and check it in the emulator (`script check`).
3. Compare the menus with the build of the last final release: declare the screens that change in
   `docs/release-tests/NAME.json`, and run `tools/menu-check.sh release NAME`. It crawls every menu screen of
   both builds in the emulator, and on a pass it records the pass in that file.
4. Merge the plan to `main`, then make the release candidate with the release workflow (kind rc).
5. Flash the release candidate's Disable IBIS firmware, and run the script on the camera.
6. Read the log with `script read`, and record the result with `release record`. Merge it to `main`.
7. `release check --final --from TAG` passes, and the release workflow publishes the final release.

`release check` refuses a release while the plan does not cover every change, or while the menu comparison has not
passed for the build and the screens that its file declares. The menu comparison workflow runs the comparison again on
each pull request that changes `docs/release-tests/`, and fails when it does not pass or records something else. The
screens and the camera's screen dumps stay on the computer that made them: they show Olympus's menus. Only the
names of the screens, their pass or failure and the list of camera stops go into the repository.

The workflow reads the plan from `main`. A final release is made from the commit of its release candidate, which comes
before the run. Only `release check` needs a plan. So CI refuses a release without one, and never an ordinary pull
request.

## release plan

Write the test plan of the pinned build, or of the build that NAME gives:

```sh
uv run epm2mod release plan
```

```text
wrote docs/release-tests/runner-2.md: 12 changes since v2026.11.30; fill in every row
not covered: the row custom-menu-rows-7 does not say what it does for the photographer
not covered: the row custom-menu-rows-7 names no criterion and no other evidence
```

A change is a spec of the build that the last final release did not have, or whose bytes differ from that release.
A new description is not a change. When the plan exists, the command checks it and writes nothing. Each line that
starts with `not covered` is a row to fill in, and the exit status is 1. `--check` never writes: a missing plan is
then a problem. [myset-panel-7.md](../release-tests/myset-panel-7.md) is a plan that is filled in.

When the build is the one that the last final release shipped, `--check` reports that and exits with status 0:
its plan was checked for that release.

## release record

Record the result of the camera run:

```sh
uv run epm2mod release record --read read.log --firmware /path/to/card/DCOLYMP/E1019999.BIN
```

```text
wrote the result into docs/release-tests/runner-2.md: firmware sha256 c544b5915c1073d89f1345effe8c6ea785c22bd3031b80469596f1a6d771ba98
not passed: the row custom-menu-rows-7 does not say what it does for the photographer
```

`--read` takes the output of `script read`, or of a check of the pictures that prints the same `PASS ID` and
`FAIL ID` lines. Give it once per file. `--firmware` is the firmware file that the camera ran: its sha256 must be
the release candidate's, or that of its Disable IBIS variant. Each line that starts with `not passed` is a reason, and
the exit status is 1. Recording again replaces the result.

## release check

Check the repository and see the notes of the next test release (an rc, a release candidate):

```sh
uv run epm2mod release check
```

```text
not ready: the pinned build runner-2 holds a developer tool and is not for a release; to release it this once, give --developer-tool
```

Each line that starts with `not ready` is a reason, and the exit status is 1. When the repository is ready, the
command prints the title and the notes of the release. It also prints the `gh workflow run release` command that
makes it.
That command publishes a release for everyone to download: run it only when you mean to.

- `--build NAME` makes a test release of another camera-tested build.
- `--final --from TAG` promotes a tested rc to a release for everyone.
- `--developer-tool` allows a build that holds a developer tool (such as the card script runner), for this release only.
- `--summary TEXT` adds what is new, in plain sentences for users.

The commit must be the newest commit of `main` on GitHub. Run `git checkout main && git pull` first:

```sh
uv run epm2mod release check --build runner-2 --developer-tool
```

```text
not ready: HEAD is not origin/main: push, or check out main
```

## release package

Make the release zip locally, without a release. It needs the installer page, which `repo init` does not make. Make it
once in the clone with `cd web && npm ci && npm run build:app`.

```sh
uv run epm2mod release package --release-version 2026.12.09-rc.1 --dry-run
```

```text
would write /path/to/clone/build/EPM2Mod-2026.12.09-rc.1.zip: 139 files
```

Leave out `--dry-run` to write the zip. The version `2026.12.09-NAME.1` holds the build NAME in place of the pinned
one.
