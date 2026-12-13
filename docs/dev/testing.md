# Testing flow

This page outlines the steps a change takes from your computer to a final release. Each change follows one of three tracks: the firmware, the command-line tool, or the website and installer app. Every step lists its gate: either the program that determines pass or fail, or the point where a person decides. See the linked sections for full details.

## Test plans, regression, and safety

| Requirement | How it is verified | Details |
|---|---|---|
| Every release has a camera test plan with a pass criterion for each changed feature | `epm2mod release check` rejects any plan missing a change and blocks a final release until every criterion passes | [Order of a release](commands-release.md#order-of-a-release) |
| Menus match the previous final release | `tools/menu-check.sh release NAME` records a passing result in `docs/release-tests/NAME.json`, which `release check` requires | [Order of a release](commands-release.md#order-of-a-release) |
| Every camera-tested build still produces its recorded sha256 | Unit tests, run with the stock firmware present | [Tests](conventions.md#tests) |
| Previously shipped features still work on the camera | The regression plan `docs/release-tests/regression-shipped.md` and its camera script | [regression plan](../release-tests/regression-shipped.md) |
| Builds that fail to start or cannot locate the update file are never flashed | `boot-test` and `update-path-test` inside `epm2mod build make` | [start-up checks](../../emulator/boot/README.md#start-up-checks) |
| Every flash is logged before and after, with the stock firmware kept on hand | A person, following the camera testing rule | [Camera testing rule](conventions.md#camera-testing-rule) |
| A bad flash can be undone | Measured: every bad flash so far has been recovered with a normal card update | [Feasibility](feasibility.md) |
| Only known commands are sent over the USB cable | `epm2mod camera` checks every line against its denylist and allowlist before sending anything | [Safety](camera-shell.md#safety) |
| Every camera claim has a record | `tools/camera_evidence.py` in CI | [Records that CI checks](../camera-log/README.md#records-that-ci-checks) |

## Firmware

A firmware change consists of a patch spec in `data/specs/` and a build description in `data/builds/`.

| Step | Gate | Where | Details |
|---|---|---|---|
| 1. Edit a spec or build | Commit hooks run `doclint.py`, black, mypy, and a commit subject check; `build lint` only warns | Local hook (`.githooks/`) | [Checks](conventions.md#checks) |
| 2. Check the load order of a new or moved hook | `emulator/hookcheck.py data/builds/NAME.json` must return exit status 0 | Local, manual | [The emulator](feasibility.md#the-emulator) |
| 3. Build the candidate | `epm2mod build make NAME --disable-ibis` runs the free-space check, `boot-test`, and `update-path-test`, and writes no file if any check fails | Local, emulator | [build make](commands-build.md#build-make), [start-up checks](../../emulator/boot/README.md#start-up-checks) |
| 4. Verify the build before flashing | `epm2mod build check NAME --disable-ibis` must return exit status 0 | Local, emulator | [build check](commands-build.md#build-check) |
| 5. Compare menus after a menu change | The menu crawl and `emulator/menucheck.py`: fails if any screen differs outside the build's `menu_differs` | Local (`tools/menu-check.sh`), and the Menu comparison workflow for the pinned build | [Checks](conventions.md#checks) |
| 6. Run the feature's emulator tests | The relevant scenario or lab test: `scen_guard.py`, `filmcheck.py`, `artbkt-test`, or `tools/release-test/lab/run.sh` | Local, emulator | [Checks](conventions.md#checks), [release test files](../../tools/release-test/README.md) |
| 7. Log the flash beforehand | A person adds a camera log entry with the sha256 and the result **Candidate, not flashed.** | `docs/camera-log/` | [Camera testing rule](conventions.md#camera-testing-rule) |
| 8. Flash and test on the camera | A person runs the test. A camera script produces machine-readable verdicts: `epm2mod script read` prints `PASS ID` or `FAIL ID` | Camera | [script read](../reference/cli.md#epm2mod-script-read) |
| 9. Log the result afterward | A person records the result in the same entry. `tools/camera_evidence.py` later rejects any tested build without a passing row | `docs/camera-log/` | [Camera log](../camera-log/README.md) |
| 10. Pin the build | `epm2mod build pin NAME --date DATE --sha256 HEX` records the test. Pass `--no-pin` for a test build | Local | [build pin](commands-build.md#build-pin) |

Writing the release test plan for a firmware change is part of the release process. See [Release](#release).

## Command-line tool

The command-line tool is the Python package in `cli/src/epm2mod/`.

| Step | Gate | Where | Details |
|---|---|---|---|
| 1. Write the code and tests | `uv run python -m unittest discover -s cli/tests`. Tests with missing prerequisites are skipped locally but fail in CI | Local | [Tests](conventions.md#tests) |
| 2. Test cable commands without a camera | The fake camera in `cli/tests/test_camshell.py`, run as part of the same unit tests | Local | [Tests](conventions.md#tests) |
| 3. Format and type-check | black and `mypy --strict` | Local hook and `tools/ci.sh` | [Checks](conventions.md#checks) |
| 4. Regenerate generated documents | `tools/ci.sh` fails if any generated document or spec is out of date | Local (`epm2mod repo generate`) and CI | [repo generate](commands-repo.md#repo-generate) |
| 5. Run a camera script or cable script on the camera | A person connects the camera and runs cable scripts with `epm2mod camera run SCRIPT`. Each added or edited camera script or cable script is recorded with a `Tested: PATH SHA256 PASS` line | Camera, then `docs/camera-log/` | [camera run](../reference/cli.md#epm2mod-camera-run), [Records that CI checks](../camera-log/README.md#records-that-ci-checks) |

## Website and installer app

The website and installer app live in `web/`. The command-line tool serves the installer app via `epm2mod serve`.

| Step | Gate | Where | Details |
|---|---|---|---|
| 1. Format, lint, type-check, run unit tests, and build | `npm run check` runs prettier, linting, type checking, vitest, and both the site and app builds | Local and the Website workflow (`tools/ci.sh web`) | [Development commands](../../web/README.md#development-commands) |
| 2. Run browser tests | `npm run e2e` runs Playwright tests against both apps with stubbed backend calls; `cli/tests/test_serve.py` tests the real server | Local and the Website workflow | [Development commands](../../web/README.md#development-commands) |
| 3. Review the screens | A person reviews the user experience, as no automated tool in the repository checks it | Local | |
| 4. Build and launch the installer zip and macOS `.dmg` | The Installer workflow builds both packages and launches the installer on Linux, macOS, and Windows | Installer workflow, on every pull request (version `DATE-dev`) | [Releases](conventions.md#releases) |
| 5. Sign and notarize the `.dmg` | Apple notarization using the secrets from the `release` environment | Installer workflow, during a release | [Releases](conventions.md#releases) |

## Pull request and merge

All three tracks converge here.

| Step | Gate | Where | Details |
|---|---|---|---|
| 1. Run the required checks before opening a pull request | `tools/ci.sh` (or `epm2mod repo check`) must pass with no warnings | Local | [repo check](commands-repo.md#repo-check) |
| 2. Check the pull request text | `tools/check_pr_text.py --title TITLE --body-file FILE` | Local and the PR title workflow | [Checks](conventions.md#checks) |
| 3. Verify camera evidence | `tools/camera_evidence.py` checks that every tested build has a passing camera log row and every camera script or plan has a `Tested:` line | Local and the Firmware checks workflow | [Records that CI checks](../camera-log/README.md#records-that-ci-checks) |
| 4. Run CI checks | Firmware checks, Menu comparison, Website, and Installer. Changes touching only Markdown and images run `tools/ci.sh docs` | CI workflows | [Checks](conventions.md#checks) |
| 5. Merge | A person merges only after every check passes (none failed, none pending) and the work is proven. Any camera feature or camera test plan must have its camera run logged first | GitHub | |

## Release

Releases are triggered manually through `.github/workflows/release.yml`. Merging to `main` does not publish anything.

| Step | Gate | Track | Details |
|---|---|---|---|
| 1. Write the release test plan | `epm2mod release plan` adds one row per firmware change since the last final release and rejects any row without a criterion | Firmware | [Order of a release](commands-release.md#order-of-a-release) |
| 2. Check release scripts in the emulator | `epm2mod script check`, plus `tools/menu-check.sh release NAME` for menu screens | Firmware | [Order of a release](commands-release.md#order-of-a-release) |
| 3. Check release readiness locally | `epm2mod release check --summary TEXT` verifies the camera-tested pinned build, a clean `origin/main`, up-to-date generated documents, and a complete plan | Firmware and command-line tool | [release check](commands-release.md#release-check) |
| 4. Publish the release candidate | The release workflow with `kind=rc` runs `tools/ci.sh`, `release check`, the label-only check, `boot-test`, `update-path-test`, and the installer builds | All three | [Releases](conventions.md#releases) |
| 5. Run the release test on the camera | A person flashes the release candidate (Disable IBIS variant) and runs the scripts. `epm2mod release record` writes the `PASS` and `FAIL` lines into the plan | Firmware | [release record](commands-release.md#release-record) |
| 6. Promote to the final release | `epm2mod release check --final --from TAG` rejects any result that is not all PASS. The workflow with `kind=final` verifies that the firmware is byte-identical to the release candidate | All three | [Releases](conventions.md#releases) |
