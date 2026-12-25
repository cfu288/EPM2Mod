# Release test

These files contain the release test camera scripts and the emulator probes run by the test suite. The release plan in `docs/release-tests/NAME.md` defines the uppercase criterion IDs used by the scripts. The suite in `cli/tests` runs and evaluates every script ([testing flow](../../docs/dev/testing.md)).

| File | Purpose |
|---|---|
| `release-1.src` to `release-3.src` | Release camera scripts |
| `regression-shipped.src`, `regression-lss.src` | Regression runs for features shipped before the Myset release. The plan is in `docs/release-tests/regression-shipped.md` |
| `stress-1.src`, `stress-2.src` | Stress scripts |
| `guide-shots.src`, `guide-lightbox.src` | Scripts that capture camera screenshots for the guides |
| `console_run.mjs`, `console-lines.txt` | `CON`: the 1,546 console commands that `cli/tests/integration/test_console.py` types in the emulator on stock and on the build |
| `lab/touch-probe.mjs` | Boot lab with a touch on the mode screen. `cli/tests/integration/test_myset_lab.py` runs it for each touch, label, and list case |

To check every script's criteria in the emulator, run from `cli/`:

```sh
uv run pytest tests/integration/test_emulator_scripts.py -n auto --dist loadgroup
```

To run the scripts on the camera over the cable, first build the app page once in the checkout that runs the suite (`test_crash_restore[app]` needs it):

```sh
cd web && npm ci && npm run build:app
```

Then connect the camera and run from `cli/`:

```sh
uv run pytest tests/e2e --build NAME --html ../build/test-reports/e2e.html
```

You can leave after you start this run: it needs nobody at the camera. It leaves out the tests marked `slow` (the hour-long webcam soak) and `person` (the touches on the camera and the firmware update). To run the soak on its own, add `-m slow`:

```sh
uv run pytest tests/e2e --build NAME -m slow
```

At the end of a run, the suite prints how many minutes each script took. It warns you when the run takes longer than its 45-minute budget, which does not count those tests. For the details, see [Camera runs](../../docs/dev/testing.md#camera-runs).

The suite saves the raw record for each run in `build/test-reports/e2e/` and calculates every verdict from it. What each run is allowed to change is listed in `cli/tests/e2e/expected.json`.

For background notes, see `experiments/2026-12-09-release-test/NOTES.md`.
