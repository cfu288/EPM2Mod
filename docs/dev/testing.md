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
  allowlist before sending anything ([camera shell safety](../reference/camera-shell.md#safety)).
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
   the camera: `scen_guard.py`, `filmcheck.py`, `artbkt-test` or the tests in `cli/tests/integration`. Before you flash a
   build, also run the [feature tests in the emulator](#in-the-emulator).
7. **Camera log before the flash.** A person adds a log entry with the sha256 and the status
   **Candidate, not flashed.** so the record exists even if the flash fails. See
   [camera testing rule](conventions.md#camera-testing-rule).
8. **Camera test.** A person flashes the build. The camera cases then run over the USB cable with
   `uv run pytest --on camera --when release --due --build NAME --sha256 HEX`; see [On the camera](#on-the-camera). Each
   case computes pass or fail from what it measures, so no person judges the result. The few cases that need the cable
   out run as a card script; see [A case that a card script runs](#a-case-that-a-card-script-runs).
9. **Camera log after the flash.** A person updates the same entry with the result. `tools/camera_evidence.py` later
   rejects any tested build that lacks a passing row. See [camera log](../camera-log/README.md).
10. **Pin.** `epm2mod build pin NAME --date DATE --sha256 HEX` records the camera test and marks the build as the one
    to ship. Without `--no-pin`, it refuses a build with no passing sealed camera run record (see
    [Camera runs](#camera-runs)). Add `--no-pin` for a test build. See [build pin](commands-build.md#build-pin).

The release test plan for a firmware change is handled during the release process. See [Release](#release).

## The test suite

All Python tests are one pytest suite in `cli/tests`. The tests of `web/` (Vitest and Playwright) and of the macOS app
(Swift) keep their own tools.

A test that says nothing about itself needs only a computer. The decorator `@case` marks a test as a **case**: a test that
checks one behavior of one feature, as in "Fn loads the Myset I chose, and Fn again brings my settings back". A case has
one reason to fail, so its name tells you what broke. The decorator also says where the test can run and when:

```python
from fanout import Profile
from featurecases import CameraCase, case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR, SOAK


@case("mysets", on=(EMULATOR, CAMERA))
def test_fn(lab: Lab, p: Profile) -> None:
    """Fn loads the Myset I chose, and Fn again brings my settings back."""


@case("webcam", on=CAMERA, when=SOAK)
def test_soak(c: CameraCase) -> None:
    """The webcam streams for an hour and more, until the camera's heat stays level."""
```

| `on` | What runs |
|---|---|
| `COMPUTER` (without `on`) | Our code with a made-up camera: a pulled cable, a full card, a low battery, another camera |
| `EMULATOR` | The firmware, from several start settings |
| `CAMERA` | A real camera over the cable: a photo's film simulation and exposure, the lens, live view, video |
| `(EMULATOR, CAMERA)` | The same test in each |

Use `(EMULATOR, CAMERA)` for each test that a camera can run. The emulator gives a quick answer while you work, and a pass
there does not replace a run on the camera. A test that runs only in the emulator gives the reason in `not_on_camera`, for
example `not_on_camera="it needs the camera switched off and on"`.

| `when` | Meaning |
|---|---|
| (without `when`) | It runs whenever you choose its place, and it must pass there before a release |
| `CARD` | It must pass before a release too, but the cable changes what it looks at. [A card script](#a-case-that-a-card-script-runs) runs it |
| `SOAK` | It takes hours on the camera or checks how well a computer keeps up with the webcam stream. Run it manually after you change the streaming code. Releases don't need it |
| `SLOW` | It takes long in the emulator, or it converts a LUT on the computer. The release workflow runs the LUT tests. Run them with `uv run pytest --when slow -n auto tests/component` after you change the LUT converter |
| `PERSON` | It needs a person at the camera |

For what each feature does in every state, and at every event such as a mode change or a pulled cable, see its [state
chart](../../cli/tests/features/states). To name the transitions that a case checks, list their IDs from the chart, as in
`covers=["snap_focus/fn-back"]`. A case without `covers` is allowed, and so is a transition that no case checks, except in the chart `camera_api.md`.

Every public `Camera` method needs a test case. Add a `camera_api/METHOD` row (using hyphens instead of underscores) to `cli/tests/features/states/camera_api.md`, and list that row in the `covers` field of the verifying case, even if the case belongs to another feature. `cli/tests/unit/test_camera_api_covered.py` fails if any public method lacks coverage.

To choose tests, use these options from `cli/`. They work together, and with a file name:

| Command | What runs |
|---|---|
| `uv run pytest` | Everything that needs only this computer |
| `uv run pytest --on emulator -n auto` | Every emulator test, except those with `SLOW` |
| `uv run pytest --on camera` | Every camera test, except those with `CARD`, `SOAK` or `PERSON` |
| `uv run pytest --on camera --when release` | The camera tests that a release needs |
| `uv run pytest --on camera --when soak` | Only the tests with `SOAK`. The same works for `slow` and `person` |
| `uv run pytest --on emulator --feature mysets` | One feature |

Only `--on camera` opens the camera's USB link. In any other run, a test that tries to open it fails. A run with
`--on camera` also needs `--build` and `--sha256`, which name the firmware [on the camera](#on-the-camera).

### When to run what

Choose which tests to run based on where you are in a change:

| When | Run |
|---|---|
| While you work on a change | The emulator cases for the feature: `uv run pytest --on emulator -n auto --build NAME --feature mysets` |
| Before you install a build | The start-up checks (hookcheck, boot-test, and update-path-test). `epm2mod camera flash` runs them and refuses a build that fails |
| After you install it | The camera cases for the feature: `uv run pytest --on camera --build NAME --sha256 HEX --feature mysets` |
| When the feature is nearly complete, or the change is risky | The full emulator set: [In the emulator](#in-the-emulator) |
| Before a release | The full emulator set and the camera regression tests: [On the camera](#on-the-camera) |

A change is risky when it touches start-up code, a hook shared by several features, the kernel, or the code for the card or USB.

Omitting `--when release` lets you run camera cases on a build that has no full emulator run on record, and the test report notes this in one line. Even then, the computer connected to the camera must have the passing start-up checks for `HEX` in `build/emu/out/flash-checks`, which `epm2mod camera flash` puts there.

## Results before a release

The cases answer one question before a release: does everything that worked in the last release still work? A result belongs
to the place where the case ran, so a pass in the emulator never counts for the camera.

To see each feature with its cases and what they last measured, run:

```sh
uv run epm2mod release status NAME
```

Each case has one of these states:

| State | Meaning |
|---|---|
| passed | It counts for this build |
| due | It never ran, or the firmware or the code it uses changed since |
| failed | Its last run failed. The line below it has the measured value |
| flaky | It failed once and passed later, and nobody wrote down the cause and the fix. It does not count |
| in CI | It runs on a computer, and this command did not look at its result. CI runs it on every change |

`build pin` and `release check` refuse a build until every case counts, and until every feature has a case on the
camera and a case below it. When a feature goes without one, `cli/tests/settings/features.json` gives the reason in `accepted`.

A case has two results. The first is its behavior. The second is whether something else changed, such as a setting that
the case did not touch. When the set-up of a case breaks, the case reports `not run`, because it then says nothing about
the feature.

### In the emulator

To check a build before a release, run this command from `cli/`. It takes less than 10 minutes on a computer with 24 cores:

```sh
uv run pytest --on emulator --when release -n auto --build NAME --record-cases
```

`--starts` chooses the camera settings that each case starts from. A feature can fail because of one setting, and other
people's cameras have other settings than the test camera.

| `--starts` | Start settings | When |
|---|---|---|
| `one` | One real camera's | CI, on each firmware change |
| `few` | Stock defaults, two real cameras' and one combination | While you work |
| `all` | Combinations in which every pair of values that the feature depends on occurs. It takes about 20 minutes | For a risky change |

`--when release` runs as `few`, and as `all` for each feature whose firmware changed since the last release.

`--record-cases` keeps each case that passed from every start of a release, with the names of the starts, in
`docs/release-tests/NAME.json`. A later failure takes the case out again. The file also keeps the sha256 of the build's two
images, which the camera results need, and the minutes that the run took. A run of every case from every start sets the
minutes. A shorter run can only raise them. Commit that file.

To find out what else changed, each case compares the camera's state at its end with
`docs/release-tests/baseline.json`, which holds what the last release did. When a change is intended, add it to
`case_differs` in `docs/release-tests/NAME.json` with the spec that makes it. After a release, write the new baseline:

```sh
uv run pytest --on emulator -n auto --build RELEASED_BUILD --write-baseline
```

When a case fails, set `FANOUT_SHRINK=1` to get the fewest settings with which it still fails. The Disable IBIS image runs
unless you set `FANOUT_IMAGE=standard`. With `--record-cases` too, the standard image's passes go into the test report.

### On the camera

A release needs every camera case, except those with `SOAK` or `PERSON`. The cases need nobody at the camera. To run the
ones that are due, run this command on the computer that the camera is plugged into:

```sh
uv run pytest --on camera --when release --due --build NAME --sha256 HEX
```

`HEX` is the sha256 of the image that you flashed. When it belongs to neither image of the build (standard or Disable IBIS),
the run stops before it opens the camera. The camera itself reports only the build's label, so check `HEX` against the camera
log.

A small computer, such as the Raspberry Pi of the [test rig](../../experiments/2026-12-29-test-rig/RIG.md), can drive the camera for a release. The release cases still check that the webcam starts, stops, and recovers from common problems. The `SOAK` cases check Full HD, delay, and lost frames. Run them on a desktop or laptop computer, because a small computer can lose frames that those computers do not.

You can stop the run at any time with Ctrl-C: the cases that already ran keep their result. Each case does this:

1. It checks what it needs, such as the battery's level, the clock, light or a lens. When something is missing, it
   reports `not run` with what it found.
2. It sets its own start state, so the cases run alone and in any order.
3. It does what the photographer does, and measures a setting, a Debug Log record, a photo's EXIF or a file.
4. It puts the camera back, also when a step fails, and measures that no other setting or file changed.

Cases that look at the same photos or the same stream share them, so the camera takes them once.

Each case then adds a sealed attempt to its file in `docs/camera-runs/cases`. Commit that file, whether the case passed or
not. The attempt names the image's sha256, the specs of the build, and a hash of the code and data that the case uses
(`epm2mod.codedeps`). It stays valid while those are unchanged. A change of what `@case` says about the test makes no result
due. The result of the soak stays valid until the code of the webcam or its own test changes. Other changes of the test suite
do not make it due. A change of what runs only at the end of a session makes one result due, that of the case for it
(`cli/tests/features/test_put_back.py`). On another build a result counts only when every spec that differs belongs to a
feature that the case does not use.

When a case leaves the camera changed, it has failed, whatever it measured. The suite then restarts the camera over USB, puts
everything back, and goes on with the next case. When that does not work either, no other case runs. The run ends with a list
of what is left and exits with a failure, and the passes of that run do not count.

Don't take photos or change the card while the cases run. A new photo on the card counts as a test's only when there are
exactly as many as the test makes. When there is one more, the suite removes none of them, goes on, and names them at the end.
The run then exits with a failure, but its passes count.

When a camera test case fails, the suite saves a picture of the camera screen to `build/test-reports/camera/cases/screen-DATE-TIME.png` before restoring the camera, and names that file under `the screen when it failed` in the case notes. Because the photo can show your room, never commit it (`build/` is ignored by Git). No picture is taken during a firmware update.

When a case fails, find the cause before you run it again. Add it to `fixes` in the case's file, under the `sha256` of the
failed attempt:

```json
"fixes": {
 "SHA256 OF THE FAILED ATTEMPT": {"cause": "It waited a fixed 3 s for the menu", "commit": "COMMIT OF THE FIX"}
}
```

When the camera or the room was wrong and not the code, give `"precondition"` in place of `"commit"`, with the name of the
precondition that the case checks now.

When nobody can find the cause, the owner decides whether a release can go out with that failure. Write what happened in
`"cause"`, and give the day of the owner's decision in `"accepted"` in place of `"commit"`. This covers that one attempt: a
new failure makes the case flaky again. The test report lists the failure.

### A case that a card script runs

Use a card script for a case that needs the cable out. No case does today. The
source of the [card script](camera-scripts.md) is beside the test, as `cli/tests/features/FEATURE_CASE.src`. It names one
build, so it needs a new `build` line before it can run on another one. `release status` names the cases that are due.

1. Save the camera's settings with `uv run epm2mod camera snapshot BEFORE.json`.
2. Run the script from the card, with the cable out.
3. Copy the card's `EPM2LOG.BIN` and `EPM2S*.BIN` files to a folder. To judge them, run this command from `cli/`. It adds a
   sealed attempt to the case's file, which says that a card script ran it. When the files are of another build, image or
   script, it adds nothing.

   ```sh
   uv run python tests/cardcase.py judge "FEATURE.CASE" FOLDER BEFORE.json --build NAME --sha256 HEX
   ```

4. Put the settings back with `uv run epm2mod camera restore BEFORE.json`, and save them again as `AFTER.json`. The attempt
   counts only after this command finds no difference:

   ```sh
   uv run python tests/cardcase.py confirm "FEATURE.CASE" BEFORE.json AFTER.json
   ```

### Before a case runs on a camera

A new or changed camera case first passes without one:

- `uv run pytest --on emulator --starts all tests/integration/test_camera_cases.py -n 8 --build NAME` runs the cases that need
  no USB feature on the firmware in the emulator. They start from both cameras' settings, with slow answers and late keys,
  and stop halfway, and each time the camera must be put back. The emulator takes no photos, so this run makes them up.
- `cli/tests/component/test_usb_cases.py` runs the webcam, tethering, screen and card cases on a made-up camera.
- `cli/tests/component/test_put_back_faults.py` stops a session at every step, pulls the cable, connects another camera, and
  makes a copy or a setting fail. Each time the camera must be as before, or the session must say what is left.

### Adding a case

1. For a new feature, add its specs and what it depends on to `cli/tests/settings/features.json`. A spec that no feature
   lists shows as `NOT COVERED`.
2. List what the photographer does with it, and what can go wrong: a refusal, a pulled cable, a full card. Write one case
   for each, at the cheapest place that shows it: the computer, then the emulator, then the camera. Use
   `on=(EMULATOR, CAMERA)` only when the set-up works on a camera without writing its memory.
3. Put the set-up in `given` (`cli/tests/featurecases.py`), and judge one behavior in the test. The docstring is one
   sentence from the photographer's seat.
4. Wait for a state, never for a fixed time. In the emulator, `lab.press` presses a key and waits until the camera's screens
   have handled it. When the key opens a menu page, give the page in `opens`. To check that a key does nothing, use `lab.key`,
   which waits the full time. Find menu rows by their text.
5. Put the fault back that the case is for, and see that this case fails and no other.

To add feature tests, put the cases for a feature in `cli/tests/features/test_FEATURE.py`. This sample sets Debug Log on
(setting number 447), opens and closes the menu, and checks that the setting is still on:

```python
from fanout import Profile
from feature_checks import ready
from featurecases import case
from featurelab import Lab

from epm2mod.testcases import CAMERA, EMULATOR


def log_on(lab: Lab, p: Profile) -> None:
    """The Debug Log is on, in P, A, S, or M."""
    ready(lab, p)
    lab.ask("put", values={447: 1})  # 447 is Debug Log


@case("Debug Log", on=(EMULATOR, CAMERA), given=log_on)
def test_stays_on(lab: Lab, p: Profile) -> None:
    """The Debug Log stays on when I open and close the menu."""
    lab.press("MENU")
    lab.live_view()
    assert lab.ask("get", id=447) == 1, "the Debug Log is off"
```

Pass a feature from `cli/tests/settings/features.json` as the first argument to `case`, and pass a `given` setup
function that prepares the camera. `lab` is the camera that the case runs on: a `Lab` (`cli/tests/featurelab.py`) in the
emulator and a `CameraLab` (`cli/tests/cameralab.py`) on a camera. Both implement these methods, so one test runs in
both places. On a camera, they call the methods of `Camera` ([Use Python](camera-automation.md#use-python)), whose
docstrings state what each method waits for:

| Call | What it does |
| --- | --- |
| `lab.press("MENU RIGHT")` | Presses the keys and waits after each one until the camera handles it. |
| `lab.key("CUSTOM2", 1500)` | Presses the key and waits at least that many milliseconds. Use this to check that a key does nothing. |
| `lab.live_view()` | Returns to live view. |
| `lab.menu("Custom Menu", "Button/Dial", "Button Function", "@A01E@Function", choose="Myset1")` | Opens a menu row by its English texts and sets a value. `@A01E@` is the Fn icon. |
| `lab.mode("A")` | Chooses a shooting mode. |
| `lab.save_myset(1, {2: 170})`, `lab.myset(1)` | Saves a Myset with these settings and loads it on the mode screen. |
| `lab.dial()` | Returns the state of the mode dial. |
| `lab.until(lambda: lab.dial() == 53)` | Waits until the function returns true, and returns `False` if it never does. |
| `lab.ask("get", id=447)`, `lab.ask("put", values={447: 1})` | Reads and writes settings directly, without the menu. |
| `lab.peek(address, 4)` | Reads the camera's memory. |

On a camera, `lab.menu` knows only the rows in `TEXT_IDS` of `cli/src/epm2mod/cammenu.py`. Add any new row there; the
emulator test `test_the_text_ids` checks it against the firmware.

A case that needs a photo, a file, or a restart takes a `CameraCase` (`cli/tests/featurecases.py`) instead of `lab` and
`p`, with `on=CAMERA`: `def test_name(c: CameraCase)`. `c.start({...})` sets the start state, `c.photo(...)` takes a
photo and compares its values, `c.measure(...)` records a measured value beside the expected one, and `c.lab` is the
camera.

To run only this case in the emulator, run `uv run pytest --on emulator -k test_stays_on` from the `cli` folder. Until
`docs/release-tests/baseline.json` has its result, a new case fails with `the last release has no result for this start`.
When no other message appears, the check passes; update the baseline after a release as
[In the emulator](#in-the-emulator) describes.

### The first camera record of a new case

A new case with `CAMERA` has no camera result, so `uv run epm2mod release status NAME` lists it as due and a release
waits for it.

1. Rehearse the case in the emulator first; see [Before a case runs on a camera](#before-a-case-runs-on-a-camera).
2. Plug in the camera with build `NAME` in USB mode MTP, and run
   `uv run pytest --on camera -k test_stays_on --build NAME --sha256 HEX` from `cli/`. `HEX` is the sha256 of the image
   on the camera.
3. The run creates `docs/camera-runs/cases/FEATURE.CASE.json` with spaces in the feature name replaced by hyphens (for
   this case, `Debug-Log.stays_on.json`). You do not need any other command.
4. Commit that file with the case, even if the case fails. `release status` then shows the result.

### Putting the camera back

These emulator tests use the camera from both cameras' settings, stop halfway, run `camera restore`, and compare
everything, also after a power-off. Without `--starts all` a quick part of them runs, as in CI. See [camera restore](commands-camera.md#camera-restore).

```sh
uv run pytest --on emulator --starts all tests/integration/test_camera_restore.py -n 8 --build NAME
```

If a camera test session stops before cleaning up, its `camera-state-*.json` file stays in `build/test-reports/camera/`. To restore the camera, pass that file to [`epm2mod camera restore`](commands-camera.md#camera-restore). Two environment variables change what the suite sends to the camera:

- `EPM2_RESTORE=all`: put everything back as `camera restore` does. Without it the suite writes only with `app Set_CameraInfo` and `app Set_CameraUserInfo`, and chooses the shooting mode with keys, because the camera records do not show that all the other lines have run on a camera. Every value in use goes back. A line that starts with `held, would send` names a copy for another shooting mode, or a value inside a Myset, that needs one of the other lines.
- `EPM2_GRABS=ram`: read the screen copies from the camera's memory only. Without it each copy also writes a file in the card's root, which the computer cannot delete.

## Command-line tool

The command-line tool is the Python package in `cli/src/epm2mod/`. Because it writes to the user's SD card and
communicates with the camera, its tests protect against writing bad files or sending wrong commands.

1. **Tests on the computer.** Run `uv run pytest` in `cli/` ([test folders](conventions.md#tests)). Missing prerequisites skip their tests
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

Every camera run—whether a card script or a cabled session—adds wear to the camera and takes a person's time. The
[camera cases](#on-the-camera) hold the runs before a release. For any other run, such as a probe of a new feature,
write a plan first. It states:

- **Requirements as first-person user stories,** such as "I use the camera as a webcam for an hour". Each story has
  criteria that a program evaluates from the run's data.
- **Benefit versus wear.** What the run proves, and what it costs the camera:
  - USB replugs: the micro-USB connector is rated for 10,000 cycles.
  - Shutter presses: the E-PM2's shutter life is not published.
  - Flashes, and minutes of live view and heat.

  It also states whether a shorter run would prove the same thing. If one would, run that instead.
- **Run length.** The rule that ends the run.

While a cable session of the test suite is open, a flight recorder (`envs.FlightRecorder`) writes one line per second to
`build/test-reports/camera/flight-DATE-TIME.jsonl` and flushes each line to disk at once. This keeps the camera's last state on
the computer if the camera leaves the USB bus. Each line has the GUI state; the power, sleep-timer, battery and
shooting-task words; the new Debug Log records; and the last cable command. The recorder only peeks, and while the camera
writes a photo it reads only the GUI state and the write flag.

Before the suite changes anything on the camera, it saves the settings, the shooting mode, the USB mode and the menu's place
in `camera-state-TIME-SERIAL-ID.json` in the same folder, where `SERIAL` is the end of the camera's serial number. Before each
case it adds the list of the card's files. That file stays the truth until the camera is put back:

- At the end, the suite puts back every setting that differs, compares the camera with the file once more, and lists what it
  did in `restore.txt`. It also removes the files that a stopped test left, each photo after a copy to the computer, and
  names them. SIGINT and SIGTERM stop a session the way Ctrl-C does, so this runs then too.
- When the cable link is lost, the suite waits for the same camera and puts it back from that file before the next case.
  When a camera with another serial number comes back, or one that doesn't say its number, it writes nothing on it.
- When a file from before the case is missing on the card, the suite takes the card for another one and removes nothing.
- When a session was killed, the file is still there. The next session on that camera doesn't start while a setting differs
  or a test's script is on the card. It says what to do: run `epm2mod camera restore FILE`, and delete the script from the
  card. When only the menu opens at another place, delete the file. New photos don't stop it, because they may be yours. It
  names them.
- The webcam leaves empty movies on the card. The camera lists them only after the next plug-in, and the webcam's next start
  deletes them. At its end, the session names each one that is still there.

The suite has these limits:

- When a photo of a test fails and exactly one other photo is new, the suite takes that one for the test's. It keeps a copy
  and names the photo.
- When the first card was empty, or the new card has all of its file names, the suite does not see that the card changed.
- The webcam cases start a command of their own. The suite doesn't check which camera that command opens.
- Two sessions at the same time can remove each other's saved state. Run one session at a time.
- A build's label doesn't identify its image. A result counts for the sha256 that you give with `--sha256`, so check it
  against the camera log.

The cable runner (`camrun`) runs a [camera script](camera-scripts.md) over USB and keeps the card runner's conditions. It
starts and ends in still live view and presses MENU from any other screen. The playback key opens playback over the cable.
On a build without `playback-cable`, the camera's print screen covers playback there, and INFO does nothing. When the script presses the playback key in playback, the cable runner sends `live 1` instead, which leaves
playback. When the session drops to the USB screen (0x6005), it sends `live 1` too. After each shutter release, it waits
until the shot is recorded, for at most 150 s, enough for a 60" exposure and its noise reduction.

The sealed records of whole sessions in `docs/camera-runs/*.json` are from before the cases. `epm2mod.camruns` checks their
seal, verdicts and wear, and CI checks each record that a change adds or edits.

## Release

Releases are triggered manually through `.github/workflows/release.yml`; merging to `main` publishes nothing. These
steps ensure that what ships to users matches what was tested.

1. **Menus** (firmware). `tools/menu-check.sh release NAME` compares every menu screen in the emulator against the last
   final release. A passing result is recorded in `docs/release-tests/NAME.json`, which `release check` requires. On a
   pull request, the Menu comparison workflow runs it again. It skips the run when `main` records the pass for the
   same images and screens, and the emulator and the scripts have not changed since.
2. **Cases** (firmware). Every [case](#results-before-a-release) of every feature counts for the build, in the emulator
   and on the camera. `epm2mod release status` lists what is left.
3. **Readiness** (firmware and command-line tool). `epm2mod release check --summary TEXT` verifies the camera-tested
   pinned build, a clean `origin/main`, up-to-date generated documents, the menu comparison and every case. A
   release of a named build (`--build`) does not check the cases. See
   [release check](commands-release.md#release-check).
4. **Release candidate,** or rc (all three). Running the release workflow with `kind=rc` requires that the firmware
   checks passed on the push to `main`. It executes `release check`, the website's checks and the installer builds. It also runs `boot-test`, `update-path-test`, and a check that only the
   date label differs from the tested firmware. See [Releases](conventions.md#releases).
5. **Final release** (all three). `epm2mod release check --final --from TAG` checks the cases again.
   Running the workflow with `kind=final` confirms the firmware is byte-identical to the release candidate, ensuring
   the final release ships the exact build tested on the camera. See [Releases](conventions.md#releases).
