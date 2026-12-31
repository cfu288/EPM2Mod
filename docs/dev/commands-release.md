# Release commands

A release goes into other people's cameras, so every firmware change since the last release must be tested on a real camera, and the shipped image must match the tested one. Use `uv run epm2mod release ACTION` on your computer to see which test cases are left, check that everything needed is ready, and preview the release zip. These commands run locally and publish nothing. Only the GitHub Actions release workflow publishes a public release. It runs `release check` and `release package`, tests the zip, tags the commit, and publishes the release page.

See [conventions.md](conventions.md#releases) for the full release process and versions, [testing.md](testing.md) for all test steps, [camera-scripts.md](camera-scripts.md) to write a camera script, and the [command-line reference](../reference/cli.md#epm2mod-release) for every option.

## Order of a release

Before any release, every [test case](testing.md#results-before-a-release) must count for the build. A case checks one behavior of one feature.

1. Run the cases in the emulator, compared with the last release. See [In the emulator](testing.md#in-the-emulator).
2. Declare any intentional menu screen changes in `docs/release-tests/NAME.json`.
3. Run `tools/menu-check.sh release NAME` to compare every menu screen with the last final release in the emulator. When it passes, it records the pass in that JSON file.
4. Flash (write the firmware image into the camera) the build's Disable IBIS variant, the build for cameras with a broken image stabilizer. Then run the camera cases that are due. See [On the camera](testing.md#on-the-camera).
5. Run `epm2mod release status NAME` until every case has the state `passed`. Then pin the build with `epm2mod build pin` and merge the change to `main`.
6. Run `epm2mod release check`. Then run the GitHub release workflow with `kind=rc` to publish the release candidate (rc), a test release that becomes the final one unchanged.
7. Run `epm2mod release check --final --from TAG` to verify the final release.
8. Run the GitHub release workflow with `kind=final` to publish the final release. It then publishes the website again, which adds the release to the firmware versions that a user can select.
9. Run `git fetch --tags` and `uv run python web/scripts/export_films.py --firmware`, and commit `data/films/film-records.json`. A test fails until the file lists the new release.

`release check` fails when a case does not count or the menu comparison has not passed for the declared screens. The Menu comparison workflow re-runs the comparison on any pull request that edits `docs/release-tests/` and fails if the recorded pass disagrees. Menu screenshots and camera screen dumps stay on your computer because they show Olympus UI graphics. Only screen names, pass status, and script capture points go into git.

The release candidate differs from the tested build only in its date label, so it needs no new camera run.

## release status

Use `release status` to see each feature with its test cases, and which of them count for the pinned build or a named build.

```sh
uv run epm2mod release status webcam-17
```

```text
MYSETS
  passed  emulator fn: Fn loads the Myset I chose, and Fn again brings my settings back.
  due     camera   photo_in_a_myset: A photo that I take with a Myset on has the film simulation and the exposure that I saved in it.
                   it never ran
```

The last line gives the camera minutes that are left. The command exits with status 1 while a case does not count or a feature has no case. For the meaning of each state, see [Results before a release](testing.md#results-before-a-release).

## release report

Use `release report` to write a page about the tests of a build. For each feature, it shows how many tests passed in the emulator and on a camera, how hot the camera got, and how much its memory use changed. It names each test that failed, with the reason. The command prints Markdown and publishes nothing.

```sh
uv run epm2mod release report webcam-17 > docs/test-reports/webcam-17.md
```

```text
# Test report: EPM2Mod 2027.03.06 (webcam-17)
```

The page says that something passed only when `release status` counts it. Before a release, save the page in `docs/test-reports/`, commit it, and link it in the release notes. This is a recommended step: `release check` does not look for the page.

## release plan

`release check` does not read a test plan any more. These two commands still work on the plans in `docs/release-tests/`.

Use `release plan` to generate a test plan for the pinned build (the build that releases ship) or a named build, or to check that an existing plan covers every change. A change is any spec (one firmware patch) added since the last final release or whose bytes differ from that release.

```sh
uv run epm2mod release plan
```

```text
wrote docs/release-tests/runner-2.md: 12 changes since v2026.11.30; fill in every row
not covered: the row custom-menu-rows-7 does not say what it does for the photographer
not covered: the row custom-menu-rows-7 names no criterion and no other evidence
```

Updating a description alone is not a change. If the plan already exists, `release plan` checks coverage without modifying it. Any line starting with `not covered` identifies a row you must complete, and the command exits with status 1. Pass `--check` to verify without creating a file. See [myset-panel-14.md](../release-tests/myset-panel-14.md) for a completed plan.

When the build is the one that the last final release shipped, `--check` reports that and exits with status 0 because its plan was checked for that release.

## release record

Use `release record` to write decoded camera test results into the test plan and bind them to the exact firmware image you flashed. It verifies that the flashed image matches the release candidate or its Disable IBIS variant.

```sh
uv run epm2mod release record --read read.log --firmware /path/to/card/DCOLYMP/E1019999.BIN
```

```text
wrote the result into docs/release-tests/runner-2.md: firmware sha256 c544b5915c1073d89f1345effe8c6ea785c22bd3031b80469596f1a6d771ba98
not passed: the row custom-menu-rows-7 does not say what it does for the photographer
```

Pass `--read` once for each `epm2mod script read` output file, or any script check output that prints `PASS ID` and `FAIL ID` lines. Pass `--firmware` with the firmware file flashed to the camera. Its sha256 must match the release candidate or its Disable IBIS variant. To reuse results from an earlier tested build listed under `Carry-over`, the section of the plan that lists results taken over from an earlier build, pass `--carried RUN:FILE` and `--base-firmware BUILD=FILE`. Any line starting with `not passed` explains why the result is incomplete and exits with status 1. Running `release record` again overwrites the previous result.

When the owner accepts a failing criterion as a known issue, add a row for it to the plan's `## Known issues` section. The columns are Criterion, Accepted (who and the day), and Measured: `| W13 | owner, 2026-12-15 | 5.07-5.50 s against 5 s |`. Its `FAIL` line then does not refuse the release, though the run must still print a `PASS` or `FAIL` line for it. An invariance criterion cannot be a known issue.

## release check

Use `release check` to verify that the repository is ready for a release candidate or final release and to preview the release notes. It checks the test cases, the menu comparison, git state, and build configuration before you trigger the GitHub workflow.

```sh
uv run epm2mod release check
```

```text
not ready: the pinned build runner-2 holds a developer tool and is not for a release; to release it this once, give --developer-tool
```

Each line starting with `not ready` lists a blocker and exits with status 1. When everything passes, `release check` prints the release title, release notes, and the `gh workflow run release` command. Run that workflow command only when you are ready to publish a public release.

Common options:

- `--build NAME` prepares a test release for another camera-tested build.
- `--final --from TAG` promotes a tested release candidate to a final release.
- `--developer-tool` allows releasing a build that includes a developer tool (such as the card runner) for this release only.
- `--summary TEXT` adds a plain-language summary of what is new for users.

`HEAD` must match `origin/main` on GitHub. Run `git checkout main && git pull` first:

```sh
uv run epm2mod release check --build runner-2 --developer-tool
```

```text
not ready: HEAD is not origin/main: push, or check out main
```

## release package

Use `release package` to build the release zip archive locally without publishing it. Before running it, you must build the installer page and the macOS camera helper once in your clone.

Build the installer page with `cd web && npm ci && npm run build:app`, because `repo init` does not build it. The zip also needs the macOS camera helper, which only a Mac builds: run `release/mac/build-helper.sh` there once (the Installer workflow's helper job does it in CI). Without it, `release package` refuses to run.

```sh
uv run epm2mod release package --release-version 2026.12.09-rc.1 --dry-run
```

```text
would write /path/to/clone/build/EPM2Mod-2026.12.09-rc.1.zip: 139 files
```

Omit `--dry-run` to write the zip file. A version formatted as `2026.12.09-NAME.1` packages build `NAME` instead of the pinned build.
