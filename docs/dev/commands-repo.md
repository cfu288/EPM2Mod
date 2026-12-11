# Repository commands

Use `uv run epm2mod repo ACTION` to initialize a clone and regenerate generated documentation and run the CI check suite. For every option, see the [command-line reference](../reference/cli.md#epm2mod-repo).

## repo init

Initialize a fresh clone. This command installs and sets up:

- MN103 binutils (the assembler for the camera processor) and Node
- The emulator submodule and stock Olympus firmware
- The firmware map (disassembly database) and git commit hooks

Initialization takes about 3 minutes.

```sh
uv run epm2mod repo init
```

To inspect your clone setup without changing anything, run:

```sh
uv run epm2mod repo init --check
```

```text
MN103 binutils: present (GNU objdump (GNU Binutils) 2.43.1, source beb2cdbcda91)
Node: present (/path/to/node)
the emulator: present (291b4ab96180655dbcd89f1fb5f1491a1bc18c8e)
Olympus's firmware: present (its sha256 is right)
the firmware map: present (build/map)
the commit hooks: present (on)
```

Any missing component prints `MISSING` with a reason and exits with status 1. Run `uv run epm2mod repo init` to install it.

## repo fetch-stock

Download the stock Olympus firmware that the pinned build starts from and verify its checksum (`repo init` also runs this step):

```sh
uv run epm2mod repo fetch-stock
```

```text
kept at /path/to/clone/firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN
```

The file stays on your computer and is ignored by git.

## repo generate

Regenerate generated sections of repository documents (such as the film table and the [command-line reference](../reference/cli.md)). Run this after changing a build or film simulation or CLI command:

```sh
uv run epm2mod repo generate
```

```text
wrote /path/to/clone/docs/reference/cli.md
```

To verify that generated docs are current without modifying files, add `--check`. It exits with status 1 if any file is out of date:

```sh
uv run epm2mod repo generate --check
```

```text
the generated parts of the documents are up to date
```

## repo check

Run the CI checks locally before opening a pull request. The checks cover:

- Code formatting and type checking and unit tests
- Generated documents and patch specs
- The pinned build and any build changed on your branch
- The website and installer app

```sh
uv run epm2mod repo check python
```

```text
== the set-up is the pinned one
...
tools/ci.sh: every check passed. Builds made and checked: runner-2
```

To run only the Python checks, pass `python`. To run only the website checks, pass `web`. With no argument, `repo check` runs both. If any check fails, it prints the full failing output and exits with status 1.

Before flashing a build, check that specific build with `uv run epm2mod build check NAME` ([build commands](commands-build.md#build-check)).

## Second worktree for checks

To run CI or a menu crawl in another git worktree (for example on a faster machine), link it to a clone where `repo init` already ran. A new worktree does not include the emulator or firmware map or toolchain so `repo check` reports them as missing without the links.

```sh
git worktree add ../epm2-check feat/my-branch
cd ../epm2-check
tools/worktree-links.sh /path/to/checkout
```

The script finishes with `tools/worktree-links.sh: ready`. Over SSH, run the script and checks inside a login shell (`bash -lc '...'`) so `uv` and `node` are on `PATH`.
