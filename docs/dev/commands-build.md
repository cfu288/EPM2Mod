# Build commands

Use `uv run epm2mod build ACTION` to build firmware from a description in `data/builds/` and run automated checks and record camera tests. See [CONTRIBUTING.md](../../CONTRIBUTING.md) for how to write a build description. For every option, see the [command-line reference](../reference/cli.md#epm2mod-build). These commands require an initialized clone (`uv run epm2mod repo init`, see [repository commands](commands-repo.md)).

Key terms on this page:

- **Build.** One firmware image built from stock Olympus firmware and a list of patch specs (byte-level changes).
- **Pinned build.** The camera-tested build that `epm2mod install` writes by default.
- **Candidate (untested build).** A build that has not passed a camera test yet.
- **Flash.** Install a firmware image on the camera. The [camera log](../camera-log/README.md) records every flash and its result.
- **sha256.** A cryptographic checksum of a file. Identical files have the same sha256.
- **Emulator.** Runs E-PM2 firmware on your computer. `boot-test` verifies normal start-up. `update-path-test` verifies that the camera can still read an update file from the SD card.

The examples below use the build `runner-2` with `--disable-ibis` (the Disable IBIS variant for cameras with a broken image stabilizer). Because that variant is an untested candidate, `build make` runs all checks on it.

## build list

List every build description in `data/builds/`:

```sh
uv run epm2mod build list
```

```text
...
myset-panel-14 (pinned): The twelve Olympus art filters unchanged; ... [tested 2026-12-11, 46 specs]
...
```

Each line shows the build name and summary followed by `tested DATE` or `candidate`.

## build make

Build a firmware image from its description:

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

For an untested candidate, `build make` runs the free-space check and `boot-test` and `update-path-test` before writing the file. For a camera-tested build, it verifies only the recorded sha256. If any check fails, `build make` does not write the output file. To write the image to an SD card, run the command printed on the `To write a card` line.

## build check

To run the hard checks on any build that `build make` wrote (including camera-tested builds), run:

```sh
uv run epm2mod build check runner-2 --disable-ibis
```

```text
check: PASS (0 FAIL)
boot-test: PASS: .../build/runner-2-no-stabilizer.BIN boots as stock does ...
update-path-test: PASS: .../build/runner-2-no-stabilizer.BIN finds the update file as stock does ...
```

Exit status 1 means a check failed. Do not flash a failed build. Exit status 3 means the build file does not exist yet. Add `--json` to output `passed` and `checks` and `problem`.

## build lint

Print advisory warnings for a build:

```sh
uv run epm2mod build lint runner-2
```

```text
WARN  first code: the description has first_code. ...
lint runner-2: 1 warning. A warning does not fail a check; read each one before a flash.
```

Warnings flag unproven or potentially risky changes. Read each warning before flashing. Warnings do not cause a non-zero exit status.

## build pin

After a build passes its camera test, record the test and make it the pinned build. Pass the sha256 of the standard build (without `--disable-ibis`) printed by `build make`:

```sh
uv run epm2mod build pin runner-2 --date 2026-12-08 --sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc --dry-run
```

```text
would pin: runner-2, camera-tested 2026-12-08, sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc
```

Omit `--dry-run` to update the repository files. For a test build that is not meant for users, add `--no-pin` to record the test while keeping the current pinned build.

## build apply

To apply patch specs (`data/specs/*.json`) directly to a firmware file for an experiment without a build description, run:

```sh
uv run epm2mod build apply data/specs/build-label.json --from firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN -o /path/to/test.BIN
```

```text
wrote /path/to/test.BIN (129 bytes differ from stock)
sha256 37f1e3843f8316e61062a7d393ee01857c6407a8131a27be88c95ce853836952
```

`build apply` runs no safety checks. Always create a build description for any firmware you plan to flash.
