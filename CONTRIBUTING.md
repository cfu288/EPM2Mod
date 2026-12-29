# Contributing

This guide explains how to go from a fresh clone to a firmware build that passes every check. Project rules are in [docs/dev/conventions.md](docs/dev/conventions.md). Camera hardware and firmware limits are in [docs/dev/feasibility.md](docs/dev/feasibility.md).

## Set up

Work on Linux or macOS with at least 3 GB of free disk space. Install these prerequisites:

- [uv](https://docs.astral.sh/uv/getting-started/installation/) and git
- gcc, make, m4, bison, and flex
- [nvm](https://github.com/nvm-sh/nvm) or Node at the version in `.nvmrc`

Clone the repository and initialize the toolchain and submodules:

```sh
git clone https://github.com/cfu288/EPM2Mod.git && cd EPM2Mod
uv run epm2mod repo init           # sets up the MN103 assembler, Node, the emulator, Olympus firmware, the firmware map and commit hooks
uv run epm2mod repo init --check   # reports what is present and what is missing without making changes
```

`uv run epm2mod repo init` takes about 3 minutes. It installs everything inside the repository except Node (which nvm manages). On Debian and Ubuntu, it installs bison or flex automatically if either is missing.

## Check your clone

Run these commands from the repository root:

```sh
uv run epm2mod repo check python   # what CI runs: format, types, tests, generators, the pinned build and each build you changed
uv run epm2mod repo check web      # only for a change in web/
uv run epm2mod build make NAME --disable-ibis && uv run epm2mod build check NAME --disable-ibis   # before a flash: that build with its checks, started on the update path
tools/menu-check.sh  # menu comparison of each changed build; CI runs it on pull requests
```

A fresh clone passes every check. If a check cannot run, it fails and prints the command needed to build its prerequisite.

## Decide whether a feature fits

A feature fits when it makes the camera easier to use or updates an outdated feature. It must not make the camera less reliable. Leave other features out, even when the camera can support them.

## Add a patch

A feature consists of one or more patch specs in `data/specs/` and a build description in `data/builds/` that lists them.

1. **Find the code.** Run `uv run python tools/disasm.py ADDRESS` to disassemble firmware bytes. See [docs/reference/firmware-map.md](docs/reference/firmware-map.md) for subsystem addresses. A spec `offset` is the runtime address minus `0x7E421020`.
2. **Write the spec.** Follow the format at the top of [cli/src/epm2mod/spec.py](cli/src/epm2mod/spec.py). Each operation specifies the expected bytes and the replacement bytes. For new code, check [docs/reference/code-space-map.md](docs/reference/code-space-map.md) for free space. Any spec with more than a few bytes needs a generator in [gen/](gen/README.md).
3. **Write the build description.** Run `uv run epm2mod build list` to find the pinned build. Copy its JSON file to `data/builds/NAME.json`. Remove `sha256` and `camera_tested` and append your spec to `specs`.
4. **Build and lint it.** Run:

   ```sh
   uv run epm2mod build make NAME
   uv run epm2mod build lint NAME
   ```

   `build make` runs the free-space and load-order checks and boots the image in the emulator. If any check fails or the emulator cannot start, `build make` does not write the output file. `build lint` prints warnings for unproven or risky changes without failing. Read each warning. For load-order rules, see [docs/dev/load-order.md](docs/dev/load-order.md).
5. **Declare expected menu changes.** Pull requests crawl every menu screen of your build and compare them with the pinned build in the emulator. Any undeclared difference or missing screen or added screen fails CI. The failed check prints the changed screen names. Add their prefixes to your build description under `"menu_differs"`:

   ```json
   "menu_differs": {"screens": [{"prefix": "custrows10.04", "why": "Custom Menu J has one more row"}]}
   ```

   If your build starts from a build other than the pinned one, add `"base": "NAME"`. To read the full comparison rule, run `uv run python emulator/menucheck.py --rule`.

The free-space check keeps a ledger of bytes used by every spec in `data/specs/`. Two specs that modify the same byte fail with `overlaps ledgered spec` unless `tools/space-ledger/superseded.tsv` marks one as replacing the other.

## Camera test

The emulator has no sensor and no live view. A build that passes all automated checks is an untested candidate. It becomes the pinned build only after a camera test on an E-PM2 recorded in [docs/camera-log/](docs/camera-log/README.md). See steps 3 to 5 of [Making firmware](docs/dev/conventions.md#making-firmware). State in your pull request if a change has not been camera-tested.

## Web installer

For the public site and local installer app, see [web/README.md](web/README.md).
