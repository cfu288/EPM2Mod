# Repository commands

`uv run epm2mod repo` sets up a fresh clone, downloads Olympus's stock firmware, refreshes generated documents, and runs CI checks on your machine. Git alone does not deliver everything EPM2Mod needs. Building and testing require an assembler for the camera's processor, an emulator that runs the firmware on your computer, and Olympus's own firmware, which the repository may not contain.

Run these commands in a standard order. Run `repo init` once to set up your clone, run `repo generate` whenever you change something that documents are generated from, and run `repo check` before you push. CI rejects pull requests with stale generated files or failing checks, so running them locally catches problems early.

Use `uv run epm2mod repo ACTION` for these tasks, and check the [command-line reference](../reference/cli.md#epm2mod-repo) for every option. For related topics, see [conventions](conventions.md) for the rules the checks enforce, [testing](testing.md) for what each check protects, and [build commands](commands-build.md) to make firmware.

## repo init

`repo init` prepares a fresh clone by fetching or building the tools and files that git does not include. Initialization takes about 3 minutes and sets up:

- MN103 binutils (the assembler for the camera processor) and Node
- The emulator submodule and stock Olympus firmware
- The firmware map (disassembly database) and git commit hooks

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

`repo fetch-stock` downloads the stock Olympus firmware that the pinned build (the build that releases ship) starts from and verifies its checksum. `repo init` already runs this step, so you only need `repo fetch-stock` if you want to fetch or verify the file on its own.

```sh
uv run epm2mod repo fetch-stock
```

```text
kept at /path/to/clone/firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN
```

The file stays on your computer and is ignored by git.

## repo generate

`repo generate` refreshes generated sections of repository documents, such as the film table and the [command-line reference](../reference/cli.md). Run it after you change a build, film simulation, or CLI command so CI does not reject your pull request for stale docs.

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

`repo check` runs the CI checks on your machine so you can catch failures before opening a pull request. The checks cover:

- Code formatting, type checking, and unit tests
- Generated documents and patch specs (individual patch definitions)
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

Before flashing a build onto a camera, check that specific build with `uv run epm2mod build check NAME` ([build commands](commands-build.md#build-check)).

## Second worktree for checks

To run CI or a menu crawl in another git worktree, such as on a faster machine, use the setup of a clone where `repo init` already ran. A new worktree does not include the emulator, firmware map, or toolchain, so `repo check` reports them as missing. The following script links the map and the toolchain, and checks out the emulator commit that your branch pins. If the emulator is at another commit, the emulator tools and tests stop and name both commits.

```sh
git worktree add ../epm2-check feat/my-branch
cd ../epm2-check
tools/worktree-links.sh /path/to/checkout
```

The script finishes with `tools/worktree-links.sh: ready`. Over SSH, run the script and checks inside a login shell (`bash -lc '...'`) so `uv` and `node` are on `PATH`.
