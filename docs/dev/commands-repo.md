# The repository commands

`uv run epm2mod repo ACTION` sets up your copy of the repository (the clone). It writes the parts of the documents
that are made from the data. It also runs the checks that GitHub runs on each pull request (CI).
Every option is in the [command-line reference](../reference/cli.md#epm2mod-repo).

## repo init

Set up a new clone. The command installs these parts:

- the MN103 binutils (the assembler for the camera's processor) and Node
- the emulator and Olympus's firmware
- the firmware map (a disassembly of the firmware) and the commit hooks
 It takes about 3 minutes.

```sh
uv run epm2mod repo init
```

Check a clone without a change:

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

An item that is missing reads `MISSING` with the reason, and the exit status is 1. Run `uv run epm2mod repo init`
to set it up.

## repo fetch-stock

Download Olympus's firmware that the pinned build (the build that `install` writes) starts from, and check its
checksum. `repo init` does this too.

```sh
uv run epm2mod repo fetch-stock
```

```text
kept at /path/to/clone/firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN
```

The file stays on your computer. It is not in git.

## repo generate

Some documents have generated parts, such as the film table and the [command-line reference](../reference/cli.md).
Write them again after you change a build, a film or a command.

```sh
uv run epm2mod repo generate
```

```text
wrote /path/to/clone/docs/reference/cli.md
```

With `--check`, nothing is written. The exit status is 1 when a document is out of date:

```sh
uv run epm2mod repo generate --check
```

```text
the generated parts of the documents are up to date
```

## repo check

Run the checks of CI before a pull request. They cover these parts:

- format, types and unit tests
- the generated documents
- the pinned build and each build that your branch changes
- the website


```sh
uv run epm2mod repo check python
```

```text
== the set-up is the pinned one
...
tools/ci.sh: every check passed. Builds made and checked: runner-2
```

The first line says that the set-up is the one the repository pins. `python` runs the Python part only and `web` the
website only. With no part, it runs both. The exit status is 1
when a check fails, and the output of that check is shown in full.

Before a flash, check only the build you flash with `uv run epm2mod build check NAME`
([the build commands](commands-build.md#build-check)).

## A second worktree for checks

You can run CI or a menu crawl in another git worktree, for example on a faster computer. Then link the set-up of a
checkout where `repo init` ran. A new worktree has no emulator, firmware map or toolchain. Without them `repo check`
reports the emulator as missing.

```sh
git worktree add ../epm2-check feat/my-branch
cd ../epm2-check
tools/worktree-links.sh /path/to/checkout
```

The script ends with `tools/worktree-links.sh: ready`. Over ssh, run it and the checks in a login shell
(`bash -lc '...'`). There uv and node are on the PATH.
