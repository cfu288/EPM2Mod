# The release commands

`uv run epm2mod release ACTION` checks that a release can be made and makes its zip. You run them on your computer to
see the result in advance. A public release is made only by the release workflow on GitHub, which runs both
commands, tests the zip, tags the commit and publishes the release page. How releases are made is in
[conventions.md](conventions.md#releases). Every option is in the
[command-line reference](../reference/cli.md#epm2mod-release).

## release check

Check the repository and see the notes of the next test release (an rc, a release candidate):

```sh
uv run epm2mod release check
```

```text
not ready: the pinned build runner-2 holds a developer tool and is not for a release; to release it this once, give --developer-tool
```

Each line that starts with `not ready` is a reason, and the exit status is 1. When the repository is ready, the
command prints the title and the notes of the release, and the `gh workflow run release` command that makes it.
That command publishes a release for everyone to download: run it only when you mean to.

- `--build NAME` makes a test release of another camera-tested build.
- `--final --from TAG` promotes a tested rc to a release for everyone.
- `--developer-tool` allows a build that holds a developer tool (such as the card script runner), for this release only.
- `--summary TEXT` adds what is new, in plain sentences for users.

The commit must be the newest commit of `main` on GitHub. Run `git checkout main && git pull` first:

```sh
uv run epm2mod release check --build runner-2 --developer-tool
```

```text
not ready: HEAD is not origin/main: push, or check out main
```

## release package

Make the release zip locally, without a release. It needs the installer page, which `repo init` does not make. Make it
once in the clone with `cd web && npm ci && npm run build:app`.

```sh
uv run epm2mod release package --release-version 2026.12.09-rc.1 --dry-run
```

```text
would write /path/to/clone/build/EPM2Mod-2026.12.09-rc.1.zip: 139 files
```

Leave out `--dry-run` to write the zip. The version `2026.12.09-NAME.1` holds the build NAME in place of the pinned
one.
