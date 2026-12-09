# The build commands

`uv run epm2mod build ACTION` makes a firmware build from its description in `data/builds/`, checks it and records
its camera test. [CONTRIBUTING.md](../../CONTRIBUTING.md) says how to write a build description. Every option is in
the [command-line reference](../reference/cli.md#epm2mod-build). The commands need a set-up clone
(`uv run epm2mod repo init`, see [the repository commands](commands-repo.md)).

Words on this page:

- A **build** is one firmware file, made from Olympus's firmware and a list of patch specs (changes to its bytes).
- The **pinned** build is the one that `install` writes. A **candidate** has no camera test yet.
- **Flash** means to install a firmware file on the camera. The [camera log](../camera-log/README.md) records each flash and its result.
- The **sha256** is a checksum of the file. Two files with the same sha256 are the same.
- The **emulator** starts the firmware on this computer. `boot-test` checks the normal start. `update-path-test`
  checks that the camera can still read a new firmware file, which is the way back from a bad flash.

This example makes the pinned build `runner-2` in its version for a camera with a broken image stabilizer
(`--disable-ibis`). That version is a candidate, so `build make` runs all the checks on it.

## build list

```sh
uv run epm2mod build list
```

```text
...
runner-2 (pinned): The twelve Olympus art filters unchanged; ... [tested 2026-12-08, 37 specs]
...
```

Each line is a build. It gives the name and what the build holds, then `tested DATE` or `candidate`. The pinned build is the one that
`install` writes.

## build make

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

A candidate gets the free-space check and the two emulator starts before it is written. A camera-tested build is
compared with its recorded sha256 only. A build that fails a check is not written. The last line is printed by the
tool as it is: run it with `uv run` in front.

## build check

Run the hard checks on a build that `build make` wrote, also a camera-tested one:

```sh
uv run epm2mod build check runner-2 --disable-ibis
```

```text
check: PASS (0 FAIL)
boot-test: PASS: .../build/runner-2-no-stabilizer.BIN boots as stock does ...
update-path-test: PASS: .../build/runner-2-no-stabilizer.BIN finds the update file as stock does ...
```

Exit status 1 means a check failed: do not flash the build. Exit status 3 means the build is not made yet.
`--json` gives `passed`, `checks` and `problem`.

## build lint

```sh
uv run epm2mod build lint runner-2
```

```text
WARN  first code: the description has first_code. ...
lint runner-2: 1 warning. A warning does not fail a check; read each one before a flash.
```

A warning names something that may be harmful and is not proven safe. Read each one before a flash. Warnings do
not change the exit status.

## build pin

After a passed camera test, record the test and make the build the pinned one. Give the sha256 of the build
without `--disable-ibis`, which `build make runner-2` prints. Here it is the record that `runner-2` has:

```sh
uv run epm2mod build pin runner-2 --date 2026-12-08 --sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc --dry-run
```

```text
would pin: runner-2, camera-tested 2026-12-08, sha256 57248eeb205963b02e3fa92908f09ac9c01ce7ec266697816ccae748bc3917cc
```

Leave out `--dry-run` to write it. `--no-pin` records the test and keeps the pinned build, for a test build that is not for users.

## build apply

Apply patch specs (`data/specs/*.json`) to a firmware file without a build description, for an experiment. Olympus's
firmware is in the folder below after `uv run epm2mod repo init`:

```sh
uv run epm2mod build apply data/specs/build-label.json --from firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN -o /path/to/test.BIN
```

```text
wrote /path/to/test.BIN (129 bytes differ from stock)
sha256 37f1e3843f8316e61062a7d393ee01857c6407a8131a27be88c95ce853836952
```

It runs no check: make a build description for anything you flash.
