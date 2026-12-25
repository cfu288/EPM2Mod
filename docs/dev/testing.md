# Testing flow

This page explains how changes are tested on their way to a final release and why each step exists. Most of these
steps exist because of the camera. A firmware build that crashes at start-up is the only failure with no known way
back ([feasibility](feasibility.md#the-emulator)), and testing on the camera takes a person's time. For both reasons,
the project tests everything it can on a computer first and uses the camera only for what a computer cannot verify.

Every change follows one of three tracks: firmware, the command-line tool, or the website and installer app. All
three come together at the pull request and the release. Each step below explains what it protects against and what
decides pass or fail (a program or a person). It also links to the details.

## What keeps the camera safe

These safeguards apply to every build that reaches a camera.

- **No unbootable build is flashed.** `epm2mod build make` runs each candidate in the emulator (a program that
  runs the camera's firmware on a computer) with `boot-test` and
  `update-path-test`, and refuses to write a firmware file if either fails. The second test confirms that the camera
  can still load a firmware update, which is the recovery path from a bad flash
  ([start-up checks](../../emulator/boot/README.md#start-up-checks)).
- **Every bad flash has been recoverable.** Five builds failed on the camera. A normal card update recovered each
  one ([feasibility](feasibility.md)).
- **Every flash is logged before and after,** with the stock firmware ready at hand, so the log records the exact
  bytes that ran on the camera and the outcome ([camera testing rule](conventions.md#camera-testing-rule)).
- **Only approved commands go over the USB cable.** `epm2mod camera` checks every line against its denylist and
  allowlist before sending anything ([camera shell safety](camera-shell.md#safety)).
- **Every camera claim requires a record.** `tools/camera_evidence.py` rejects any tested build, camera script, or
  test plan that lacks a matching camera record
  ([records that CI checks](../camera-log/README.md#records-that-ci-checks)).

## Firmware

A firmware change consists of a patch spec in `data/specs/` and a build description in `data/builds/`. Testing moves
from fast checks on a computer to the one expensive step: running on the camera.

1. **Commit hooks.** These catch formatting and writing issues early, when they are cheap to fix: `doclint.py`, black,
   mypy, and the commit subject. `epm2mod build lint` only warns. See [Checks](conventions.md#checks).
2. **Load order.** Code that runs early in start-up must not jump to code the camera loads later, or the camera will
   crash before it is ready. This has happened twice. Run `emulator/hookcheck.py data/builds/NAME.json` whenever a
   hook is added or moved; exit status 0 means pass. See [the emulator](feasibility.md#the-emulator).
3. **Candidate build.** `epm2mod build make NAME --disable-ibis` runs the free-space check, `boot-test`, and
   `update-path-test`. If any check fails, it writes no file, keeping unbootable builds off the card. See
   [build make](commands-build.md#build-make).
4. **Check before a flash.** `epm2mod build check NAME --disable-ibis` runs those same hard checks against the file
   about to be flashed; exit status 0 means pass. See [build check](commands-build.md#build-check).
5. **Menu comparison.** Menu changes can accidentally shift or break unrelated rows. The emulator's menu crawl
   compares every screen against the base build, and `emulator/menucheck.py` fails on any difference not listed in
   the build's `menu_differs`. Run `tools/menu-check.sh` locally; the Menu comparison workflow runs it for the pinned
   build. See [Checks](conventions.md#checks).
6. **Feature tests in the emulator.** Area-specific scenario and lab tests confirm the feature works before involving
   the camera: `scen_guard.py`, `filmcheck.py`, `artbkt-test` or the tests in `cli/tests/integration`. See
   [release test files](../../tools/release-test/README.md). Before you flash a build, also run its features from
   [different start settings](#start-settings).
7. **Camera log before the flash.** A person adds a log entry with the sha256 and the status
   **Candidate, not flashed.** so the record exists even if the flash fails. See
   [camera testing rule](conventions.md#camera-testing-rule).
8. **Camera test.** A person flashes the build. A camera script runs the test automatically on the camera.
   `epm2mod script read` converts its Debug Log into a `PASS ID` or `FAIL ID` line for each criterion. This removes human
   judgment from the result. See [script read](../reference/cli.md#epm2mod-script-read).
9. **Camera log after the flash.** A person updates the same entry with the result. `tools/camera_evidence.py` later
   rejects any tested build that lacks a passing row. See [camera log](../camera-log/README.md).
10. **Pin.** `epm2mod build pin NAME --date DATE --sha256 HEX` records the camera test and marks the build as the one
    to ship. Without `--no-pin`, it refuses a build with no passing sealed camera run record (see
    [Camera runs](#camera-runs)). Add `--no-pin` for a test build. See [build pin](commands-build.md#build-pin).

The release test plan for a firmware change is handled during the release process. See [Release](#release).

### Start settings

A photographer's camera has other settings than the test camera, and a feature can fail because of one of them. The
settings fan-out starts the emulator from many settings tables and checks that each shipped feature still does what its
guide says. Each check finds menu rows by their text, so another menu language or a hidden row does not matter.

To run all of it before a flash, run this command from `cli/` on a computer with many cores (610 checks, about 19 minutes on 22):

```sh
uv run pytest tests/integration/test_settings_fanout.py -m "" -n 22 --build NAME
```

These commands test the Disable IBIS image. To test the standard image, set `FANOUT_IMAGE=standard`.

A failure names the feature, the start settings and the smallest set of settings that still fails. When many checks
fail at once, set `FANOUT_SHRINK=0` to see their messages first. CI runs a quick part on the pinned build: every check
from the second camera's settings.

These files in `cli/tests` decide what runs:

| File | Content |
|---|---|
| `settings/features.json` | What each feature depends on, what happens at each value, and its known faults |
| `settings/factors.json` | The values of each of those settings that the tests use |
| `settings/test-camera.json`, `settings/second-camera.json` | The settings tables of two real cameras |
| `fanout.py` | The combinations: every pair of values that a feature depends on occurs at least once |
| `feature_checks.py` | What each feature must do |

When you add a feature or a setting that a hook reads, add it to `features.json` and write its check. The emulator
cannot test everything. This table shows what covers the rest:

| Not in the emulator | Covered by |
|---|---|
| Real photos, measured light and film colors | The camera scripts, from the test camera's settings only |
| Real focusing and the lenses | The camera script for Preset MF; the checks here use a stand-in lens |
| The peaking lines on the picture | The camera scripts `release-1` and `regression-shipped`; the checks here test only when the lines are asked for |
| The frames of an interval sequence | Nothing at present; the checks here end at the wait for the shutter button |
| Pictures in playback and in the Light Box | Nothing for Light Box; `release-3` for playback. The checks here draw empty pictures |
| Developing a RAW with the Debug Log on | The camera script `regression-shipped`; the emulator develops only with the log off |
| Tilting the camera for the Level Gauge | Nothing at present; the checks here test only when the gauge screen shows |
| Fingers on the touch screen | The taps of the camera suite (`-m person`); the checks here start after the touch panel |
| Recording and streaming over USB | The webcam checks of the camera suite |

### Putting the camera back

After a test, the camera must have its owner's settings again. These emulator tests run each release script from both
cameras' settings, whole and stopped halfway, then `camera restore`, and compare everything, also after a power-off:

```sh
uv run pytest tests/integration/test_camera_restore.py -m "" -n 8 --build NAME
```

When the battery is below 25 %, the camera suite skips the checks that are left and puts the camera back.

CI runs a quick part of them. See [camera restore](camera-shell.md#camera-restore).

## Command-line tool

The command-line tool is the Python package in `cli/src/epm2mod/`. Because it writes to the user's SD card and
communicates with the camera, its tests protect against writing bad files or sending wrong commands.

1. **Unit and component tests.** Run `uv run pytest` in `cli/` ([test levels](conventions.md#tests)). Missing prerequisites skip their tests
   locally but fail them in CI, so CI cannot pass by skipping. When the stock firmware is available, the suite also
   rebuilds every camera-tested build and verifies its recorded sha256, proving the shipped bytes match the tested
   bytes. See [Tests](conventions.md#tests).
2. **Fake camera.** As part of the component tests, `cli/tests/component/test_camshell.py` exercises the cable commands against a
   fake camera. This verifies most of the USB code without real hardware.
3. **Format and types.** black and `mypy --strict` run in both the commit hook and `tools/ci.sh`. See
   [Checks](conventions.md#checks).
4. **Generated documents.** `tools/ci.sh` fails if any generated document or spec is out of date. This keeps the
   reference pages in sync with the code. Run `epm2mod repo generate` to refresh them. See
   [repo generate](commands-repo.md#repo-generate).
5. **Camera runs over the cable.** When a change controls the camera, a person connects it and runs cable scripts with
   `epm2mod camera run SCRIPT`. Every camera or cable script added or edited by the change needs a
   `Tested: PATH SHA256 PASS` line so CI can confirm that the exact file ran on the camera. See
   [camera run](../reference/cli.md#epm2mod-camera-run) and
   [records that CI checks](../camera-log/README.md#records-that-ci-checks).

## Website and installer app

The website and installer app live in `web/`, and the command-line tool serves the installer app via `epm2mod serve`.
These checks guard against broken browser pages and an installer that fails to launch on a user's machine.

1. **Checks and builds.** `npm run check` runs prettier, lint, the type check, the vitest unit tests, and both
   builds. It runs locally and in the Website workflow (`tools/ci.sh web`). See
   [development commands](../../web/README.md#development-commands).
2. **Browser tests.** `npm run e2e` runs Playwright tests against both apps with stubbed backend calls, while
   `cli/tests/integration/test_serve.py` tests the real server.
3. **Screen review.** A person reviews the screens; no automated tool in the repository evaluates the user experience.
4. **Installer on each system.** On every pull request, the Installer workflow builds the release zip and macOS `.dmg`
   (version `DATE-dev`) and starts the installer on Linux, macOS, and Windows. See [Releases](conventions.md#releases).
5. **Signing.** During a release, the Installer workflow signs the `.dmg` and submits it to Apple for notarization
   using secrets from the `release` environment. See [Releases](conventions.md#releases).

## Pull request and merge

All three tracks meet here. Merging marks work as "finished" on `main`, so it waits for proof that every check
passed.

1. **Hard checks before the pull request.** `tools/ci.sh` (or `epm2mod repo check`) runs the same checks as CI with no
   warnings, catching failures locally first. See [repo check](commands-repo.md#repo-check).
2. **Pull request text.** `tools/check_pr_text.py --title TITLE --body-file FILE` verifies that a reader with no prior
   context can understand the title and body. The PR title workflow runs this check as well. See
   [Checks](conventions.md#checks).
3. **Camera evidence.** `tools/camera_evidence.py` runs both locally and in the Firmware checks workflow. See
   [records that CI checks](../camera-log/README.md#records-that-ci-checks).
4. **CI.** Firmware checks, Menu comparison, Website, and Installer all run on the pull request. Changes limited to
   Markdown and images run only `tools/ci.sh docs`. See [Checks](conventions.md#checks).
5. **Merge.** A person merges only after every check passes (none failed and none pending) and the work is verified.
   Any camera feature or camera test plan must have its camera run logged first.

## Camera runs

Every camera run—whether a card script or a cabled session—adds wear to the camera and takes a person's time. These rules ensure each run justifies its cost and produces data a program can evaluate automatically.

The release regression run and its sealed record need nobody at the camera. After a person has plugged the camera in and it runs the build under test, a program presses the keys, reads the results and decides every check.

Before a run, its plan states:

- **Requirements as first-person user stories,** such as "I use the camera as a webcam for an hour". Each story has criteria that a program evaluates from the run's data.
- **Benefit versus wear.** Each run explains what it proves and what it costs the camera:
  - USB replugs: the micro-USB connector is rated for 10,000 cycles.
  - Shutter presses: the E-PM2's shutter life is not published.
  - Flashes, and minutes of live view and heat.

  It also states whether a shorter run would prove the same thing. If one would, run that instead.
- **Run length.** The plan states the run's stop rule. For the webcam soak, the stop rule (`camwebcam.stop_rule`) passes after at least 2 video table wraps (muxer table resets) and the body thermistor flat over the last 15 minutes; it fails at the 2-hour cap.
- **Time.** The release regression run (`uv run pytest tests/e2e`) has a budget of 45 minutes, `RUN_MINUTES` in `cli/tests/envs.py`. Long tests such as the soak are marked `slow`, and tests that need a person are marked `person`. Both kinds run separately and get their own record.
- **Budget.** The run's entry in `cli/tests/e2e/expected.json` ("live") declares what the run may change and cost:
  - the shutter count increase;
  - the settings and card files the run may change;
  - the Debug Log sessions and error codes;
  - the maximum number of USB attaches, shutter presses, and flashes.

During a run, the test records both its results and its side effects in a single raw run file. By default, it takes a snapshot of them every 60 s. It also takes a snapshot at each key moment of the run:

- the start and the end;
- a muxer table reset;
- a photo;
- a restart or reconnect;
- a temperature state change;
- the midpoint;
- just before a stop rule ends the run.

Because heat, battery, and heap change most under load, snapshots are taken where the load is. A plan declares its heavy phases. The test takes a snapshot at the start and end of each one and every 30 s while it lasts:

- focus peaking;
- an ART BKT or RAW Data Edit develop, with a snapshot before it and after each develop;
- a long movie recording, interval shooting, the Level Gauge, or the webcam stream itself.

Each snapshot is tagged with its trigger, and any snapshot taken during a heavy phase is also tagged with the phase's name. The default interval, triggers, and phases are defined in `cli/tests/e2e/expected.json` "live" "snapshots", and each plan can override them. A card-script run follows the same rule. Its Debug Log events mark its heavy phases: `pk_stats` for focus peaking, `iso_frame_tone` for a develop and the interval events.

The start and end snapshots hold every item below. The snapshots between them hold the temperature and the battery, and for a stream its frame rate:

- temperature: the raw body thermistor and the image sensor's reading;
- the camera's temperature state (SAFE, WARNING or LOCK);
- battery level and voltage;
- shutter count;
- USB attach and detach events;
- flashes;
- card free space and changed files;
- settings;
- minutes of live view;
- the computer;
- the port (direct or through a dock) and the cable.

It also saves raw result measurements, such as each frame's time or the movie's bytes. The file holds the build's sha256, and a hash seals it. The suite saves each run's raw record in `build/test-reports/e2e/` and computes every verdict from it. The camera runs live in `cli/tests/e2e`.

While a cable session is open, a flight recorder (`envs.FlightRecorder`) also writes one line per second to `build/test-reports/e2e/flight-DATE-TIME.jsonl` and flushes each line to disk immediately. This preserves the camera's last state on this computer if the camera leaves the USB bus, when neither the card nor the camera's RAM keeps the Debug Log. Each line contains the GUI state; the power, sleep-timer, battery, and shooting-task words; the new Debug Log records; and the last cable command. The recorder only peeks, and while the camera writes a photo it reads only the GUI state and the write flag.

After the run, the test suite decides it from the saved run file. The suite is one pytest suite in `cli/tests`, split into five level folders:

- `unit`: one function, no camera.
- `component`: one part with test doubles, such as the fake camera or a single hook in the emulator lab.
- `integration`: the whole firmware in the emulator, or the app with the command-line tool and the packaging.
- `e2e`: the real camera, in these files:
  - `test_webcam.py`: a normal 20 s movie, the restore after a killed webcam session, and the long webcam soak. The soak (`test_soak`, marked `slow`) streams until `camwebcam.stop_rule` decides. `test_tether` takes 2 photos from the computer during a 120 s session. `test_photo_pause` then checks W13 on that session; it is marked `xfail`, because the owner accepted its 5 s limit as a known issue. In the same way, `release-2:FN` is judged without the Myset leave's `myset_press` record, a known firmware defect (`envs.KNOWN_RECORDS`). That record alone is then measured as `FN record`, and its failure is reported as `xfail`. `test_screen` checks the camera's own screen with no session, in tethered shooting and in a webcam session. It presses the shutter button halfway over the cable and reads the Debug Log and the state of the backlight. `test_usb_update` (marked `person`) writes the firmware over USB. The webcam checks write their `PASS` and `FAIL` lines for `epm2mod release record --read` to `build/test-reports/e2e/soak.read` and `tether.read`.
  - `test_cable.py`: the cable checks.
  - `test_camera_scripts.py`: the camera scripts, and `test_taps` (marked `person`), which checks five touches with the cable out.
- `lint`: the document and writing checks that CI's lint step runs.

From `cli/`:

- `uv run pytest` runs `unit` and `component` (CI runs both on every pull request).
- `uv run pytest tests/integration` runs the emulator level (CI runs it on firmware pull requests).
- `uv run pytest tests/e2e` runs the camera level on the build the camera reports (`--build NAME` names it when two build descriptions share its label; an unknown label stops the run). It leaves out the tests marked `slow` or `person`. The `e2e` level never runs in CI.
- `--env fake|emulator|camera` overrides the environment fixture that the level picks. The defaults are `fake` for `component`, `emulator` for `integration` and `camera` for `e2e`.
- To run the `slow` tests of `tests/e2e`, add `-m slow` or name the test, as in `uv run pytest tests/e2e/test_webcam.py::test_soak`. Any `-m` you give replaces the default.
- To run the tests that need a person, stay at the camera and add `-m person` or name the test. The taps also need the Mysets that `release-1` saves: `uv run pytest tests/e2e -m "person or not slow" -k "taps or release-1"`.
- To install a build and record the update in one flash, run the update test alone with `--install`, while the camera still runs the older build: `uv run pytest tests/e2e/test_webcam.py::test_usb_update --install --build NAME --sha256 HEX --record NAME-update`. On a computer without the emulator, set `EPM2_E2E_IMAGE` to the image file, which must have passed the start-up checks.
- `--checks-json FILE` and `--junitxml` write each check's result and side effects.
- `--restore-from build/test-reports/e2e/NAME.json` writes back the settings table from before that saved run, prints one line per setting, and stops.

Each criterion of the camera scripts in `tools/release-test` (`cli/tests/scenarios.json`) is a pytest check, including the stress scripts `stress-1.src` and `stress-2.src`. In the emulator, run `uv run pytest tests/integration/test_emulator_scripts.py -n auto --dist loadgroup`. On the camera over the cable, `cli/tests/e2e/test_camera_scripts.py` runs them.

The suite's helpers check the invariance and the wear budget of every run. A run file of a run over USB adds the assert helpers in `cli/src/epm2mod/runchecks.py`, which a test at any level imports. They check the seal, the heat, the snapshots and the stream or movie. Every helper recomputes its verdict from saved data and never reads the PASS lines that a run prints. For a run longer than 10 minutes, `tools/webcam-report/graph.py` draws the trend graph of temperature, battery and frame rate from the same samples. When a check fails, investigate the cause and never rerun automatically. A rerun adds wear and can hide an intermittent fault.

At the end of a run, the suite prints the minutes that each camera script and each other test took. Beside them it prints the time declared in `MINUTES` (`cli/tests/envs.py`). The last line is the total without the `slow` and `person` tests. When that total is over the 45-minute budget, the suite prints a `WARNING` line and still writes the record.

When you add an e2e test, declare its measured time in `MINUTES`. `cli/tests/component/test_e2e_time.py` fails when a test of the regression run has no declared time or when the declared times add up to more than the budget. In that case, shorten a test or mark the new one `slow`. `cli/tests/component/test_e2e_unattended.py` fails when a test of the regression run can ask a person or wait for one. In that case, let a program decide the check, or mark the test `person`.

Card script runs over the cable check `SHUT`, `SETS`, `CARD`, and `LOG` from snapshots taken before and after each script (`cli/tests/envs.py`, invariance). The camera snapshots hold temperature (raw, sensor level, state), battery, heap, shutter count, card free space, GUI state, and live view. A changed cable script needs a camera run to record its `Tested:` line.

After each check, each script run and the session, the suite writes back every setting that changed since the settings table it read before. It lists each setting in `restore.txt` in `build/test-reports/e2e/`, and names the ones no cable line writes with their menu path. SIGINT and SIGTERM stop a session the way Ctrl-C does, so the restore runs then too.

The cable runner (`camrun`) keeps the card runner's conditions. It starts and ends in still live view and presses MENU from any other screen. It writes `set` in the card runner's order. Over MTP the cable runner sends the screen grabs as the card runner does, and the suite reads their files back with their sha256. The playback key opens playback over the cable. When the script presses it in playback, the cable runner sends `live 1` instead, which leaves playback (a half press after INFO there did not). When the session drops to the USB screen (0x6005), the cable runner sends `live 1` too. After each shutter release, the cable runner waits until the shot is recorded: the GUI leaves capture (0x51xx other than 0x5100) and the card write ends, for at most 150 s, enough for a 60" exposure and its noise reduction.

The camera run checks that it read the screen copies back. The comparison with the emulator's replay is a separate step on any machine with the emulator: copy `build/test-reports/e2e/release-1.json` and its folder there, then run `uv run pytest tests/integration/test_screen_copies.py`. The camera run lists the comparison as pending.

Running the e2e suite on the camera with `--record NAME` (from `cli/`: `uv run pytest tests/e2e --build NAME --record NAME`) writes one sealed camera run record to `docs/camera-runs/YYYY-MM-DD-NAME.json`, which is committed. `--sha256 HEX` gives the sha256 of the flashed file, as the camera log names it. Without `--sha256`, the record takes the build's sha256 and its Disable IBIS sha256; a candidate build with no sha256 yet needs `--sha256`. A record is required for the runs before a release (the release test plan's e2e pass, stress, regression, and the soak) on the build to pin or release. Development runs write one only when `--record` is passed.

The suite writes no record when the session was interrupted (Ctrl-C, exit status 2) or ended with a failure. It also writes none when the session left out an e2e test that the build's plan does not cover elsewhere. A `slow` or `person` test is left out unless you ask for it. Any test is left out when `-m`, `-k` or `--deselect` removes it, when it skips, or when the run names one file or one test. The plan (`docs/release-tests/BUILD.md`) covers such a test in its section `## Covered elsewhere`. Each row there names a test, the record or evidence that covers it, and its criteria. The record lists each test it left out with what covers it. A release run leaves out the soak, the taps and the firmware update, so the plan lists them there. The soak runs at pin time with `-m slow --record NAME-soak`, the name in its row, and the update that installs the build writes `NAME-update`. Such a record needs only its own tests to pass.

The sealed record holds:

- the build name, label, and sha256;
- the setup (the computer, and the camera's USB bus and port);
- for each check, its id, scenario, outcome, verdict and reason;
- for each check, its measures, each with its field, the measured value and the expected value;
- the side effects of each check: its before and after snapshots, its changed keys and its samples;
- in each sample, only the time, event, temperature, battery, heap, shutter count, USB connects and live-view minutes;
- the session's first and last snapshot;
- the wear used and the budget that the checks' scripts declare (`cli/tests/envs.py` `BUDGETS`), each for the shutter, flashes, replugs and live-view minutes;
- a seal: the sha256 of the record without the seal (`runchecks.digest`).

Raw frame lists stay in `build/test-reports/e2e/`, not in the record.

`epm2mod.camruns` checks three things in a record:

- the seal. An edited record fails it.
- each verdict, recomputed from the stored measures. A check passes when every measure equals its expected value and it has no reason. Otherwise it fails, and a skipped check stays skipped.
- the wear, recomputed from the first and last snapshot. It must stay within the budget.

A passing record must name the build and one of its sha256, have run on the camera, pass the `epm2mod.camruns` checks, and have no failed check. In CI, `tools/camera_evidence.py` (rule 4) checks every record that a change adds or edits, and a change of `data/pinned-build.json` needs a passing record of the build it pins.

## Release

Releases are triggered manually through `.github/workflows/release.yml`; merging to `main` publishes nothing. These
steps ensure that what ships to users matches what was tested.

1. **Test plan** (firmware). `epm2mod release plan` creates one row for every firmware change since the last final
   release and rejects any row without a criterion, ensuring nothing ships untested. See
   [order of a release](commands-release.md#order-of-a-release).
2. **Scripts and menus in the emulator** (firmware). `epm2mod script check` runs the release scripts, and
   `tools/menu-check.sh release NAME` compares every menu screen against the last final release. A passing result is
   recorded in `docs/release-tests/NAME.json`, which `release check` requires.
3. **Regression on the camera** (firmware). Features from earlier releases are covered by their own plan
   [regression-shipped.md](../release-tests/regression-shipped.md) and its camera script.
4. **Readiness** (firmware and command-line tool). `epm2mod release check --summary TEXT` verifies the camera-tested
   pinned build, a clean `origin/main`, up-to-date generated documents, and a complete plan. For the pinned build, it
   refuses a build with no passing sealed camera run record (see [Camera runs](#camera-runs)). A final release
   (`--final`) needs the same record of the build or of its rc's firmware. It needs no new camera run. A release of a
   named build (`--build`) does not check it. See
   [release check](commands-release.md#release-check).
5. **Release candidate,** or rc (all three). Running the release workflow with `kind=rc` executes `tools/ci.sh`,
   `release check`, and the installer builds. It also runs `boot-test`, `update-path-test`, and a check that only the
   date label differs from the tested firmware. See [Releases](conventions.md#releases).
6. **Release test on the camera** (firmware). A person flashes the release candidate (the Disable IBIS variant) and
   runs the scripts. `epm2mod release record` writes the `PASS` and `FAIL` lines into the plan. See
   [release record](commands-release.md#release-record).
7. **Final release** (all three). `epm2mod release check --final --from TAG` rejects any result that is not all PASS.
   Running the workflow with `kind=final` confirms the firmware is byte-identical to the release candidate, ensuring
   the final release ships the exact build tested on the camera. See [Releases](conventions.md#releases).
