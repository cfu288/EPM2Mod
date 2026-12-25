# Release commands

A release goes into other people's cameras, so every firmware change since the last release must be tested on a real camera, and the shipped image must match the tested one. Use `uv run epm2mod release ACTION` on your computer to write a camera test plan, record its results, check that everything needed is ready, and preview the release zip. These commands run locally and publish nothing. Only the GitHub Actions release workflow publishes a public release. It runs `release check` and `release package`, tests the zip, tags the commit, and publishes the release page.

See [conventions.md](conventions.md#releases) for the full release process and versions, [testing.md](testing.md) for all test steps, [camera-scripts.md](camera-scripts.md) to write a camera script, and the [command-line reference](../reference/cli.md#epm2mod-release) for every option.

## Order of a release

Before any release, you need a test plan for a camera run on the release candidate (rc), a test release that becomes the final one unchanged. That plan must cover every firmware change since the last final release. `release check` refuses a release without a complete plan and refuses a final release until the run passes.

1. Run `epm2mod release plan` to generate the test plan with one row per firmware change.
2. Fill in each row with the acceptance criterion IDs (short names in brackets on an `expect` line, such as `[TCH]`, that identify named checks) from your camera script. Describe what the automated check verifies and whether the check is deterministic.
3. Write the camera script covering every criterion and verify it in the emulator (the program that runs the camera's firmware on a computer) with `epm2mod script check`.
4. Declare any intentional menu screen changes in `docs/release-tests/NAME.json`.
5. Run `tools/menu-check.sh release NAME` to run a menu comparison, which checks every menu screen against the last final release in the emulator. When it passes, it records the pass in that JSON file.
6. Merge the test plan to `main`. Then run the GitHub release workflow with `kind=rc` to publish the release candidate.
7. Flash (write the firmware image into the camera) the release candidate Disable IBIS variant, the build for cameras with a broken image stabilizer, and run the camera scripts.
8. Decode the logs with `epm2mod script read` and record the results in the plan with `epm2mod release record`. Merge the updated plan to `main`.
9. Run `epm2mod release check --final --from TAG` to verify the final release.
10. Run the GitHub release workflow with `kind=final` to publish the final release.

`release check` fails if the test plan misses any change or if the menu comparison has not passed for the declared screens. The Menu comparison workflow re-runs the comparison on any pull request that edits `docs/release-tests/` and fails if the recorded pass disagrees. Menu screenshots and camera screen dumps stay on your computer because they show Olympus UI graphics. Only screen names, pass status, and script capture points go into git.

The workflow reads the test plan from `main` even when promoting a final release from an earlier release candidate commit. CI (continuous integration, the automated checks on GitHub) checks the test plan only during releases. Ordinary pull requests do not need one.

## release plan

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

Use `release check` to verify that the repository is ready for a release candidate or final release and to preview the release notes. It checks the test plan, git state, and build configuration before you trigger the GitHub workflow.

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
