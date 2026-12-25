# Build commands

The `uv run epm2mod build` commands turn stock Olympus firmware and the project's patch specs (byte-level changes) into a build, which is one firmware image. They check it in the emulator (a program that runs E-PM2 firmware on your computer) and record when it passes on a camera. Because Olympus's firmware cannot be shared, nobody can download a finished image from the repository. Each developer builds the image locally from Olympus's file. A bad image can crash the camera at start-up, so `build make` runs safety checks before writing the output file.

When you change a patch or a build description, follow this order:

1. Run `build make` to create the firmware image and run its initial checks.
2. Run `build check` to run all hard checks on the written image, and run `build lint` if you want advisory warnings.
3. Flash (install) the image to the camera, then test it on the camera and record the result in the [camera log](../camera-log/README.md). `epm2mod camera flash` writes over the USB cable, and `epm2mod install` writes the file to an SD card.
4. Run `build pin` to record the camera test and make that build the pinned build (the camera-tested build that `epm2mod install` writes by default).

For quick experiments without a build description, use `build apply`.

These commands require an initialized clone (`uv run epm2mod repo init`, see [repository commands](commands-repo.md)). If you need another task, use the matching guide:

- To install the release on your own camera, use the [command-line guide](../guide/command-line.md).
- For every command-line option, see the [command-line reference](../reference/cli.md#epm2mod-build).
- To write a build description in `data/builds/`, see [CONTRIBUTING.md](../../CONTRIBUTING.md).
- To see where the checks fit in the test workflow, see [testing.md](testing.md).

The examples below use the `runner-2` build with `--disable-ibis`, the Disable IBIS variant for cameras where IBIS (the camera's image stabilizer) is broken. Because that variant is an untested candidate (a build that has not passed a camera test yet), `build make` runs all checks on it.

## build list

This command lists every build description in `data/builds/` so you can see available builds and their test status. Each line shows the build name and summary followed by `tested DATE` or `candidate`.

```sh
uv run epm2mod build list
```

```text
...
myset-panel-14 (pinned): The twelve Olympus art filters unchanged; ... [tested 2026-12-11, 46 specs]
...
```

## build make

This command builds a firmware image from a description in `data/builds/` and writes it only if its required checks pass.

```sh
uv run epm2mod build make runner-2 --disable-ibis
```

```text
1/5 stock firmware: ok
2/5 free-space check: check: PASS (0 FAIL)
3/5 applied 39 patch specs (38091 bytes changed)
4/5 sha256 c0e7c154ec0fab2b8e77bbfb433837621fa8873ad38ef7105184b1a989993df0
    CANDIDATE: this build is NOT camera-tested. Write the sha256 in the camera log before you flash it.
    boot-test: PASS: ... boots as stock does ...
    update-path-test: PASS: ... finds the update file as stock does ...
5/5 runner-2-no-stabilizer: For a body whose image stabilizer is broken: ...
    firmware: build/runner-2-no-stabilizer.BIN    for the card: build/DCOLYMP
To write a card: 'uv run epm2mod install --card DIR --build runner-2 --disable-ibis'
wrote .../build/runner-2-no-stabilizer.BIN (firmware, sha256 c0e7c154...)
wrote .../build/DCOLYMP/E1019999.BIN (firmware, sha256 c0e7c154...)
```

For an untested candidate, `build make` runs the free-space check, `boot-test` (which verifies normal start-up), and `update-path-test` (which verifies that the camera can still read an update file from the SD card) before writing the file. For a camera-tested build, it verifies only the recorded sha256 (a cryptographic checksum where identical files have the same value). If any check fails, `build make` does not write the output file. To write the image to an SD card, run the command printed on the `To write a card` line.

## build check

This command runs the hard checks on any build that `build make` wrote, including camera-tested builds.

```sh
uv run epm2mod build check runner-2 --disable-ibis
```

```text
check: PASS (0 FAIL)
boot-test: PASS: .../build/runner-2-no-stabilizer.BIN boots as stock does ...
update-path-test: PASS: .../build/runner-2-no-stabilizer.BIN finds the update file as stock does ...
```

Exit status 1 means a check failed. Do not flash a failed build. Exit status 3 means the build file does not exist yet. Add `--json` to output `passed`, `checks`, and `problem`.

## build lint

This command prints advisory warnings for a build so you can review unproven or potentially risky changes before flashing.

```sh
uv run epm2mod build lint runner-2
```

```text
WARN  first code: the description has first_code. ...
lint runner-2: 1 warning. A warning does not fail a check; read each one before a flash.
```

Read each warning before flashing. Warnings do not cause a non-zero exit status.

## build pin

This command records a passing camera test and makes that build the pinned build. Pass the sha256 of the standard build (without `--disable-ibis`) printed by `build make`.

```sh
uv run epm2mod build pin runner-2 --date 2026-12-08 --sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc --dry-run
```

```text
would pin: runner-2, camera-tested 2026-12-08, sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc
```

Omit `--dry-run` to update the repository files. For a test build that is not meant for users, add `--no-pin` to record the test while keeping the current pinned build.

## build apply

This command applies patch specs (`data/specs/*.json`) directly to a firmware file for an experiment without a build description.

```sh
uv run epm2mod build apply data/specs/build-label.json --from firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN -o /path/to/test.BIN
```

```text
wrote /path/to/test.BIN (129 bytes differ from stock)
sha256 37f1e3843f8316e61062a7d393ee01857c6407a8131a27be88c95ce853836952
```

`build apply` runs no safety checks. Always create a build description for any firmware you plan to flash.
