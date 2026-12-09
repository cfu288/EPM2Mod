# Conventions

See also: [feasibility.md](feasibility.md) (what is possible, the emulator), [todo.md](../../TODO.md) (open
work), [camera log](../camera-log/README.md) (every update done on a camera),
[../builds/README.md](../../data/builds/README.md) (the tested builds), [../AGENTS.md](../../AGENTS.md) (rules for AI
agents), [../NOTICE.md](../../NOTICE.md) (licences and credits).

## Commit messages

`<type>(<scope>)?: <subject>`, with `!` before the colon for a breaking change. The `.githooks/commit-msg` hook
enforces it. `uv run epm2mod repo init` enables the hooks. To enable them by hand:

```bash
git config core.hooksPath .githooks
```

| Type | Use for |
|---|---|
| `feat` | new tool capability or new patch spec |
| `fix` | bug fix in tools or a patch spec |
| `docs` | docs, camera log entries |
| `test` | tests |
| `refactor`, `chore`, `build`, `ci`, `perf`, `style`, `revert` | as usual |
| `exp` | ad-hoc work in `experiments/` |

Suggested scopes: `card-looks`, `web`, `peaking`, `looks`, `camera-log`, and for `exp` the experiment's slug (`exp(cli-redesign)`).

Examples: `feat(cli)!: rename the make command`, `docs(camera-log): record the flash of peaking-mf`.

The rules are in `.githooks/writing.py`:

- **Subject and pull request title (refused when wrong).** Start the subject with a verb in the imperative, in
  lower case: `add`, not `adds`, `added`, `adding` or `the ...`. Leave out the full stop at its end. A merge commit
  passes. A `fixup!`, `squash!` or `amend!` commit is refused: squash it first with `git rebase --autosquash`.
  `revert: <the reverted subject>` passes. The verbs are a fixed list: when a real verb is refused, add it to
  `VERBS` in `.githooks/writing.py`.
- **Commit bodies and new code comments (warnings only).** When a sentence has a condition, put the
  condition first and the action after it in the imperative: "When developing an image with RAW Data Edit, record
  the film simulation's name in the metadata." A sentence that says what something does ("RAW Data Edit records
  the film simulation it develops with.") gets a warning. The commit-msg hook warns on the body. The pre-commit
  hook warns on the comments that the staged `.py`, `.sh`, `.ts`, `.tsx`, `.mjs` and `.js` lines add.

Write the title and the body of a pull request for a reader who has never seen the work: what it lets them do and
why, in plain words. The body has a fixed form, which `.github/pull_request_template.md` gives to each new pull
request. Its first paragraph is four sentences, in this order. Do not explain what the project is.

```text
This PR <introduces|changes|fixes|removes> _. This was an issue because _. These changes enable a <user|developer>
to _. We were able to do this by _.
```

There are three optional sections below it: `## Things to know` (limits, what is not tested, what else changes),
`## Implementation details` (what a reader needs to judge the change) and `## Instructions` (the steps for the user
or the developer who uses the change). Before `gh pr create` or `gh pr edit`, check the title and the body:

```bash
uv run python tools/check_pr_text.py --title "feat(web): add the LUT tool" --body-file body.md
```

The command exits with status 1, as CI's PR title check does, when the title breaks the subject rule or when the
title or the body has one of these (the rules are in `.githooks/plain_words.py`):

- more than one file or folder name in the body, or one in the title. Link the file with plain words as the link
  text: the target of a link is not checked.
- a command flag (`--check`), an id or a checksum, or a section number of a note.
- more than three code spans in the body, or one in the title.
- a first paragraph without the four sentences of the form, or a heading that is not one of its three sections.
- a project word of `.githooks/plain_words.txt` (spec, generator, allow-list, ...) that the text does not explain.
  "spec (a patch file)" and "spec, which is a patch file" explain it. When a pull request passes and a stranger
  cannot read it, add the word to that file.

A body over 500 words gets a warning. The sentence rule of commit bodies does not run on a pull request body: on
ten bodies it warned on 47% of the sentences of the good ones and 60% of the bad ones. The rules find words only.
After they pass, read the text once as a stranger, or give it to a reader with no context.

Commit messages, pull request titles and bodies, added code comments and the documents that users read also get
warnings for five kinds of roundabout phrase. The warnings do not refuse anything. The rules, each with an example
of the fault and of the plain form, are in `.githooks/plain_style.py`:

| Kind | The fault | Write |
|---|---|---|
| Circumlocution: several words where one says it | "Three sections may follow, each only when it has something to say." | "There are three optional sections below." |
| Personification: a thing with a mind | "The script knows the path." | "The script has the path." |
| Hedge: a verb that does not commit | "It could potentially fail." | "It fails when the card is full." |
| Possessive stack | "Record each picture's own film simulation name." | "Record the right film simulation name in each picture." |
| Coined compound: a hyphenated word that `.githooks/plain_style_compounds.txt` does not list | "one-press Mysets" | "switch to a Myset with one button press" |

A pull request title or body also gets a warning for each colon inside a sentence, which asks whether two
sentences, or "because" or "so", would say it better. A colon at the end of a line before a list passes.

The rules find fixed phrases. A roundabout sentence in other words passes, and so does a title with the wrong verb
("install the firmware" for a change that lets the photographer do something). When one gets through, add its
phrase and an example to the rules. When a compound is a standard word, add it to the list.

## Where things go

| Path | What |
|---|---|
| `cli/src/epm2mod/` | The production package. It makes the firmware: container format, patch specs, stock download, build descriptions, build steps, film-spec generator, the look-file packer (`data/films/`), card writing (`cards.py`, `cardio.py`), the installer server (`serve.py`), release code (`release.py`, `releasing.py`), the log decoder (`eventlog.py`, `logsummary.py`). Command: `uv run epm2mod --help`, all commands in [cli.md](../reference/cli.md). See *Production code and research code*. |
| `tools/oetool.py` | The older command-line form of the container tool (unpack, pack, patch). It calls the package; `tools/_package.py` lets it import the package without an install. `gen/` and older scripts in `experiments/` import it. Do not use it to make firmware for a camera: use `uv run epm2mod build make`. |
| `tools/freespace.py`, `tools/fwmap.py`, `tools/disasm.py`, `tools/memmap_svg.py`, `emulator/` | Analysis tools: the free-space check, the function database of block 0, MN103 disassembly (GNU objdump from `uv run epm2mod repo init`, which builds it from the submodule `third_party/binutils-gdb` into `build/toolchain/`), the memory map figure, the emulator harness. |
| `tools/ci.sh`, `tools/buildlint.py`, `tools/node.sh`, `tools/check_pr_text.py` | The hard checks, the soft report of a build (`epm2mod build lint`), the command that runs a program with the Node of `.nvmrc`, and the check of a pull request's title and body. See *Checks* and *Commit messages*. |
| `.githooks/doclint.py`, `.githooks/writing.py`, `.claude/hooks/doc_links.py`, `docs/links.json`, `tools/toolchain.py` | `doclint.py` checks the documents that users read. The pre-commit hook runs it on staged files. `writing.py` holds the rules of commit messages, pull request titles and code comments, and `plain_words.py` the words that a pull request must not use. `doc_links.py` tells the agent which other files repeat a fact when it edits one of them (the groups are in `docs/links.json`). `toolchain.py` says where the MN103 binutils are. |
| `emulator/om-emu` | The emulator: our om-emu fork (branch `e101`, with the E-PM2's boot lab) as a git submodule; `uv run epm2mod repo init` initialises it. Emulator code goes into the fork, not into this repository. `emulator/boot-test` and `emulator/update-path-test` are the start-up checks of a build. |
| `data/builds/`, `data/pinned-build.json` | One description per firmware build, and the pointer to the last camera-tested build. See *Making firmware*. |
| `data/specs/` | One JSON spec per mod. Each operation states the bytes that it replaces. Specs never move: superseded and failed ones stay as a record, and `tools/space-ledger/superseded.tsv` marks them (`history` for those of earlier builds; their story is in `data/specs/HISTORY.md`). |
| `gen/` | The generators whose specs ship, each with its sources. `gen/run.sh --check` (CI) fails when a committed spec is not what its generator makes. See [../gen/README.md](../../gen/README.md). |
| `web/` | Two apps (React, Vite): `apps/site`, the public site (GitHub Pages, `.github/workflows/site.yml`), and `apps/local`, the installer page, served by `cli/src/epm2mod/serve.py`. `packages/ui` holds what they share. See [../web/README.md](../../web/README.md). |
| `data/films/` | `catalogue.json` (the film simulations), `card-looks.json` (a developer look list of fit files, the input of `epm2mod look pack`), `fits/` (the fitted values) and the generated `film-records.json`. |
| `data/cam/` | `allow.json`, the shell lines that `epm2mod camera` may send to a camera over USB, with the setting values and names it knows. `family.tsv`, every sub-command of the camera's shell with its class and evidence. `sdk-api.tsv`, the 636 `sdk api` commands. The lines that are never sent are in `cli/src/epm2mod/camshell.py`. The guide is [camera-shell.md](camera-shell.md). |
| `gen/card-runner/`, `data/cam/script*.json` | The card runner, a developer tool in the firmware that runs a compiled test script from the card: its code (`runner.s`, `mkspec.py`), the generator of the destructive-screen list (`screens.py`) and the test sources (`tests/`). `data/cam/script.json` holds the compiled form and the emulator set-up, `script-deny.json` the camera's deny-list, `script-screens.json` the destructive screens. The command `epm2mod script` (`camscript.py`, `scriptlab.py` in the package) compiles, checks, stages and reads a script; its emulator helper is `emulator/script-replay.mjs`. The guide is [camera-scripts.md](camera-scripts.md). |
| `data/logdict/` | The event dictionary of the Debug Log. The log's patch specs and the decoder (`epm2mod log decode`) read it. See [logging.md](../reference/logging.md). |
| `docs/` | Knowledge that lasts. Each fact there must have a source or must be reproducible. |
| `experiments/YYYY-MM-DD-slug/` | Ad-hoc scripts and `NOTES.md`. Put large files in the `out/` subfolder, which git ignores. When a result is reliable, move it into `docs/`, `tools/`, `gen/` or the package. |
| `cli/` | The Python project of the `epm2mod` release package: `cli/pyproject.toml`, the package in `cli/src/epm2mod/`, the unittest suite in `cli/tests/` (see *Tests*). The root `pyproject.toml` is the uv workspace: one environment for the package and the research scripts. |
| `firmware/`, `build/` | Firmware files and build outputs. Git ignores them. `firmware/SHA256SUMS` is in git. |
| `.local/` | Files of this computer only, never committed: reference manuals, raw photos, drafts. |

## The project manifest

`epm2mod.json` at the top of a project names every file and folder that the `epm2mod` release package reads or writes. The
package holds no other name of the project; a test scans the package for one. The commands use the nearest folder at
or above the current folder that holds `epm2mod.json`, or the folder that `--project DIR` names. A checkout and the
release folder each have one.

The manifest is one flat JSON object: a key for each location, and as its value a path relative to the manifest's
folder (a list of paths for `documents`, `emulator_checks` and `release_files`). The release folder's
manifest also has `release`, its version, and names only what the commands for camera owners use. Paths in build
descriptions, patch specs and film lists are data: they are also relative to the manifest's folder.

| Key | Location |
|---|---|
| `pinned`, `builds` | The pointer to the pinned build, and the build descriptions |
| `specs`, `label_spec` | The patch specs (every spec that a build or a film list names is in this folder), and the spec of the build label |
| `card_looks`, `catalogue`, `film_records` | The film data: the developer look list, the catalogue, the film records |
| `events`, `event_definitions` | The event dictionary of the Debug Log. The other JSON files in its folder are the dictionaries of older builds, and the events and tables that the compact ones name by key ([logging.md](../reference/logging.md)) |
| `cam_allow` | The allow-list of `epm2mod camera`: the shell lines it may send to a camera over USB |
| `cam_families`, `cam_sdk_api`, `cam_guide` | The shell's sub-commands and the `sdk api` commands, which the guide's tables are generated from, and the guide that the CLI reference links |
| `readme`, `documents`, `cli_reference`, `guides`, `site_features`, `camera_log` | The documents with generated parts, the CLI reference, the feature guides and the site's feature list, the camera log |
| `free_space_tool`, `emulator_checks`, `firmware_map` | The checks of a candidate build |
| `lint_tool` | The soft report of a build (`epm2mod build lint`) |
| `toolchain`, `binutils_source`, `emulator`, `node_tool`, `firmware_map_tool`, `hooks`, `web` | What `epm2mod repo init` sets up or reports |
| `output` | The output folder (`make --out-dir DIR` replaces it) |
| `cache` | The folder that keeps Olympus's firmware (`--cache DIR` replaces it; `--stock FILE` uses a copy) |
| `app`, `package`, `release_files` | The installer page, the package, and the files at the top of the release zip |
| `release_notes` | The install steps at the end of the notes of every release (`epm2mod release check`) |

## Production code and research code

- **`cli/src/epm2mod/` is production code.** It makes the firmware that goes on a camera. Rules:
  formatted with black (line length 88), type-checked with `mypy --strict`, a docstring on every
  module, class and function of the package (a test checks this; the test files need docstrings
  on helpers only where the name does not say enough), and a test for each behaviour (see *Tests*). The pre-commit hook
  formats the staged files that `cli/pyproject.toml` names and runs mypy. It also refuses machine paths and hosts
  in the staged changes, runs `.githooks/doclint.py` on the staged `.md` files and prettier on staged files of
  `web/`, and warns on new code comments. `.githooks/commit-msg` checks the subject (see *Commit messages*), warns
  on the body and removes AI attribution lines.

  The hook has one limit. `git commit PATH` and `git commit -a` do not commit the result of black.
  Run `git add` first, then `git commit` without paths.
- **`experiments/` is research code.** It may be rough. It may import the package; the package never
  imports from `experiments/`, and a build description may only name patch specs in `data/specs/`.
  When a result becomes part of how firmware is made, move the code into the package, the data into
  a folder of `data/` (as `data/films/` was) and the spec into `data/specs/`.
- **`tools/`** holds stand-alone scripts. `oetool.py` is a thin command over the package. The others
  (`freespace.py`, `fwmap.py`, `disasm.py`, `memmap_svg.py`) are analysis tools. `toolchain.py` finds the MN103 binutils. The emulator harness is in `emulator/`.
- **Generated, not written by hand:** the parts of the documents between `GENERATED` markers and
  the CLI reference [cli.md](../reference/cli.md): `uv run epm2mod repo generate` writes them. `data/films/film-records.json`
  comes from `data/films/catalogue.json` and the fits: `uv run python web/scripts/export_films.py` writes it. A build's
  name is the file name of its description. Tests
  fail if a generated part is out of date.
- **One environment:** `uv sync` makes `.venv` with the package and the development tools (`pyproject.toml`,
  group `dev`). The scripts in `experiments/` need more packages: `uv sync --group research` adds them, and a
  later `uv sync` without the option removes them.

## Making firmware

**All firmware that goes on a camera is made by `epm2mod build make` or `epm2mod install` from a build
description.** Both run the same steps (`pipeline.firmware`). Do not apply specs by hand for a flash.
Write a candidate to the card with `install`, the command that the README gives to users, so every
flash also tests the install path.

A build description is a file in `data/builds/`: what the build is, and the patch specs in order. The
build's name is the file name. `data/pinned-build.json` names the description of the last camera-tested
build.

1. **New build:** write `data/builds/NAME.json` with `what` and `specs` (files in `data/specs/`). Leave out
   `sha256` and `camera_tested`. Copy the pinned build's description and change it: the free-space check
   knows the specs of the pinned build, and it refuses most older builds.
2. **Make it:** `uv run epm2mod build make NAME`. For a build without a recorded
   sha256 the script runs `tools/freespace.py check` first, then prints the sha256 and says that the
   build is a candidate. The check needs the firmware map in `build/map/`, which a fresh clone
   does not have. `uv run epm2mod repo init` makes the map. To make it by hand: `uv run python tools/fwmap.py build` (about 1 minute, 470 MB). This needs GNU objdump for the
   MN103 processor (`uv run epm2mod repo init`, which builds it from the submodule `third_party/binutils-gdb` into `build/toolchain/`).

   The command then starts the result in the emulator (`emulator/boot-test`, `emulator/update-path-test`). When
   a start-up check fails or cannot run (the emulator is not set up: `uv run epm2mod repo init`), the build is not made
   (exit status 6 for "cannot run"). No flag overrides this.

   A tested build does not need the map or the emulator: its result is compared with the recorded sha256.

   The check also refuses new code in an area where no camera-tested build runs code yet, because
   only a flash can show that code runs there. When a build is meant to be that test, add
   `"first_code": true` to its description. The script then accepts the area if it passes every
   static check, and prints a FIRST CODE line. Say in the camera log which area is new.
3. **Log it** in the [camera log](../camera-log/README.md) with that sha256. Write it to the card with
   `uv run epm2mod install --card DIR --build NAME --allow-untested`, then flash it.
4. **If the camera test passes:**
   `uv run epm2mod build pin NAME --date YYYY-MM-DD --sha256 THE_SHA256_FROM_THE_LOG`.
   The command makes the build again in memory and records the test only if the result has that
   sha256, so a spec that changed after the flash cannot be recorded as tested. It writes the sha256
   and the date into the description and makes it the pinned build. Then:
   - run `uv run epm2mod repo generate`. It refreshes the generated parts of the documents
     (`README.md`, `docs/user/install.md`, `docs/guide/film-looks.md`, `data/builds/README.md`, `docs/dev/camera-shell.md`, `docs/reference/cli.md`).
   - update what is written by hand: the feature list in `README.md` (one line and a link per
     feature), the feature's guide in `docs/guide/` (how to switch it on and use it, with
     screenshots from the emulator, and its limits).
   - write the result in the camera log, and commit.
5. **If it fails:** write the result in the camera log. Keep or delete the description; never pin it.

The pinned build has a version for a camera whose image stabilizer is broken: its `"no_stabilizer"` key lists the
specs that it adds (`data/specs/no-ibis.json`, `data/specs/no-ibis-menu.json`) and the boot-test lines that they
change on purpose, `"boot_differs": [{"reference": STOCK_LINE, "image": VARIANT_LINE, "why": ONE_LINE}]`. Copy
the key into the description of each new build that is to be pinned. `uv run epm2mod build make NAME --disable-ibis` makes
that version as a candidate, with the three checks; only its `boot-test` gets those lines. `tools/ci.sh` also runs
the build's own `boot-test` with them, which must fail, so the build itself still starts its stabilizer. A release
checks both versions. The no-stabilizer version is camera-tested on a body whose stabilizer is broken when its specs
change, and written in the camera log with its sha256.

A test record is never changed. A build that changes after its test gets a description with a new
name.

## Releases

A release is made on GitHub by the workflow `.github/workflows/release.yml`, which a person starts by hand. A merge
to main does not release. Nobody pushes a tag: the workflow creates it, and a tag pushed by hand starts nothing.

```sh
# The local preview: ready or not, the version and the notes.
uv run epm2mod release check --summary "TEXT"
# A dry run does everything except create the tag and publish the release.
gh workflow run release.yml -f kind=rc -f summary="TEXT"
# The release.
gh workflow run release.yml -f kind=rc -f summary="TEXT" -f dry_run=false
# The final release of a tested rc: the preview runs on the rc's commit.
git checkout v2026.11.29-rc.1 && uv run epm2mod release check --final --from v2026.11.29-rc.1 --summary "TEXT"
gh workflow run release.yml -f kind=final -f from=v2026.11.29-rc.1 -f summary="TEXT" -f dry_run=false
```

1. **The version is the day the rc is cut** (UTC): `vYYYY.MM.DD-rc.N`. N is 1 for the first release of a day and
   one more than the highest existing tag of that day after that. A test release of a camera-tested build that
   is not pinned (`-f build=NAME`, `epm2mod release check --build NAME`) is `vYYYY.MM.DD-NAME.N`; record its test first
   with `uv run epm2mod build pin NAME --no-pin --date YYYY-MM-DD --sha256 HEX`.
   **A final release promotes a tested rc** (`-f kind=final -f from=TAG`, `epm2mod release check --final --from TAG`). It
   keeps the rc's version without the suffix, `vYYYY.MM.DD`, on whatever day it is published. The workflow checks out
   the rc's commit, plans and builds from it, and stamps the rc's date, so the firmware is byte-identical to the rc's.
   The command refuses an rc that is not `vYYYY.MM.DD-rc.N`, is not tagged, or whose GitHub release is not a published
   pre-release, and a final release that is already tagged. It reads the rc's firmware sha256 from the rc's notes
   (the firmware line) and refuses other firmware; `release/publish.sh` compares the zip's firmware with it again. Its
   notes are the summary, the firmware line and the install steps, with no list of changes. An rc cut before
   `--from` existed has no such command on its commit, so it cannot be promoted: cut a new rc.
2. **The Firmware screen shows the same date.** A build's `"label"` (with the spec `data/specs/build-label.json`) is
   the date on its Firmware screen ("Body : 1.6  EPM2Mod 2026.11.19"). The release holds the pinned, camera-tested
   build with the label set to the day of the release (`release.stamp`). So the label of the description does not
   have to be the release's day.
3. **The stamped image is not the image that was on the camera.** The tool releases it only when all of this holds,
   and stops when one does not:
   - it differs from the camera-tested image (the pinned sha256) only in the 20 bytes of the date and in the
     checksum of block 0 (`release.check_only_the_label_differs`; the date has a fixed length, so nothing moves);
   - the free-space check, with the load-order check, passes on the build's specs;
   - `emulator/boot-test` and `emulator/update-path-test` pass on it.
   The release notes give both: "Firmware: EPM2Mod LABEL, sha256 RELEASED. It is the camera-tested build (sha256
   TESTED) with the release's date on the Firmware screen." The zip's manifest records the tested sha256 and label under
   `camera_tested_as`, and the zip's build description holds the released sha256, which the installer checks.
   The description in `data/builds/` is not changed.
4. **`epm2mod release check` checks** that the build has a camera test (`epm2mod build pin` recorded it), the tree is clean and at
   `origin/main` (at the rc's commit for a final release), and the generated documents and the feature lists are
   current. It writes the whole notes. The text of `--summary` comes first. The release workflow passes its `summary` input to `--summary`, and its `developer_tool` input, when true, as `--developer-tool`. Write it in plain sentences
   for users. The feat and fix commits since the last release follow, then the firmware line, and then the install steps
   from `release/NOTES.md`. The command also names the title of the release page, `EPM2Mod VERSION` (`title` in its
   JSON). The release page shows the title above the notes, so the notes do not repeat it. The local preview prints the
   title and then the same notes as the release.
5. **The workflow** runs the hard checks (`tools/ci.sh`) on the commit. Then the job "Plan the release" runs that
   command through `release/plan.sh`, which passes the plan to the later jobs. The workflow makes the zip and the Mac
   disk image and starts them on three systems (`installer.yml`). Unless `dry_run` is true, which is the default, the
   job "Publish the release" runs `release/publish.sh`. The script checks that the zip installs the firmware that the
   plan checked. It then uploads the files to a draft release and publishes the draft. A draft creates no tag, so a
   failed upload leaves only a draft. The next run deletes a draft with the same tag before it uploads again. Publishing
   the draft creates the tag on the checked commit. The job "Publish the release" runs in the environment `release`. The
   job "Plan the release" runs only from main, so a run from another branch stops at once. For a final release the
   workflow file and `release/publish.sh` come from main, and everything else from the rc's commit.

`uv run epm2mod release package --release-version V` makes the same zip locally, without publishing. `installer.yml` also runs
for pull requests and main, as a check, with the version `DATE-dev` (the commit's date): a `-dev` zip holds the tested
image as it is.

A release also publishes `EPM2Mod-V.dmg` for Macs. The job "Make the Mac disk image" of `installer.yml` makes it with
`release/mac/make-dmg.sh`. It holds EPM2Mod.app with the zip's folder in it, signed with the owner's Developer ID
Application certificate and notarized by Apple, so macOS opens it without Open Anyway. The signing secrets are in the
GitHub environment `release`: `MAC_CERT_P12` (the certificate and its key as a base64 `.p12`), `MAC_CERT_PASSWORD`,
`APPLE_ID`, `APPLE_TEAM_ID` and `APPLE_APP_PASSWORD`. `release/mac/keychain.sh` puts them in a keychain for the run and
deletes it before anything from the zip runs. The environment must allow the branch `main`, because the workflow runs
there and not on a tag. It restricts the branches and tags that may use the secrets and publish a release. It asks for
no approval. The disk image step stops after 45 minutes when Apple's notarization does not answer. If the certificate
expires or the Apple Developer membership lapses, the job fails and nothing is published. Renew it, then set the secrets
again with `gh secret set NAME --env release`. On a Mac, `release/mac/make-dmg.sh ZIP` makes the disk image locally,
signed ad hoc unless `EPM2MOD_SIGN_IDENTITY` and `EPM2MOD_NOTARY_PROFILE` are set.

## Checks

Each check is in one layer.

| Layer | What | Where |
|---|---|---|
| Commit hooks | Staged files: machine paths, the document rules, prettier, black, mypy, the commit subject. `epm2mod build lint` of each staged build description and the writing rules on new code comments and on the commit body only warn | `.githooks/` |
| Hard checks | No warnings: `tools/ci.sh` (its first lines say what it makes and checks) | CI runs it (Firmware checks, Website), and Release on the released commit. Run it before a pull request. CI skips draft pull requests and runs when a draft is marked ready |
| Before a flash | `epm2mod build make NAME [--disable-ibis]`, then `epm2mod build check NAME [--disable-ibis]`: that one build, or its no-stabilizer version, with the checks of a candidate, started on the update path | By hand, before a build is offered for a flash |
| Pull request title and body | The title follows the subject rule of the commit-msg hook, because it becomes the commit subject of a squash merge. The title and the body have no text that needs project knowledge (see *Commit messages*). `tools/check_pr_text.py` is the check, and it runs before a pull request is opened too | PR title, on draft pull requests too, and again when the title or the body is edited |
| Checks of a candidate | The free-space check (with the load-order check), `boot-test` and `update-path-test`. A start whose time stamps moved (TIMES MOVED) fails. `boot-test` passes a no-stabilizer version whose report differs from stock's only in the lines of its `boot_differs`, each present | `epm2mod build make NAME`: a candidate is not made without them |
| Menu comparison | Every menu screen of the pinned build, when the change pins another build or changes its description, against the pinned build of the base commit (or the `base` of the build's `menu_differs`), from a crawl in the emulator. A candidate that is not pinned is not crawled. A screen that differs, is lost or is added outside the prefixes of `menu_differs` fails, and so does a prefix that no such screen has, and a crawl unit that fails. Not in `tools/ci.sh` | The pull request (Menu comparison) when it changes `data/specs/`, `data/builds/`, `gen/` or `emulator/`. By hand: `tools/menu-check.sh` |
| Soft report | Load-order transfers that the pinned build does not have, first code. Exit status 0 with any number of warnings | `uv run epm2mod build lint NAME`, by hand and from the commit hook. Never in CI |
| By hand | `emulator/scenarios/scen_guard.py`, before a build that changes peaking is offered for a flash; `emulator/filmcheck.py`, before one that changes the film structure or the loader; `emulator/artbkt-test`, before one with a `raw-edit-art-bkt` spec; `uv run python tools/freespace.py map`, when the code-space map is needed | the script's first lines |

The workflows in `.github/workflows/`, by the name that GitHub shows:

| Workflow | File | What it does |
|---|---|---|
| Firmware checks | `firmware.yml` | It makes sure every change still builds working firmware: `tools/ci.sh python` on each pull request and on main |
| Menu comparison | `menus.yml` | It makes sure a firmware change alters only the menu screens that its build description declares: `tools/menu-check.sh`, the crawl in 10 jobs and one job that compares. The jobs pass hash lists of the screens, no screenshots |
| Website | `site.yml` | It checks the website and the installer page (`tools/ci.sh web`) and publishes the website from main |
| Installer | `installer.yml` | It builds the release zip and the Mac disk image and starts them on Linux, macOS and Windows. Release runs it too |
| PR title | `pr-title.yml` | It checks that the title of a pull request follows the subject rule of the commit-msg hook, and that a reader who has never seen the work can understand the title and the body |
| Release | `release.yml` | It checks, makes and publishes a release when a person starts it from main. See *Releases* |

The load-order check compares a build with the pinned build, by address and target: a transfer from early-loaded to
late-loaded code that the pinned build does not have fails. The rule and the known transfers:
[load-order.md](load-order.md), sections 2 and 5. When a newer check refuses a camera-tested build that a pull request
must touch, the pull request says so and the owner decides.

What decides a check's result is pinned: Node (`.nvmrc`, `tools/node.sh`), Python (`.python-version`), the packages
(`uv.lock`, `web/package-lock.json`), the MN103 objdump and the emulator (submodules; `epm2mod repo init --check` compares
their commits), and uv, the actions and the runner images in CI. Dependabot proposes new versions of the actions
each week (`.github/dependabot.yml`). bison, flex and texinfo, which build the objdump in CI, come from the runner's
Ubuntu release. `tools/ci.sh` also needs `jq`.

Production tools and checks do not import or run anything under `experiments/`. A check script or an input that a
tool needs moves to `emulator/`, `tools/` or `data/`.

## Tests

`uv run python -m unittest discover -s cli/tests` runs all tests. What a test run proves depends on
what is there:

| Needs | What the tests prove |
|---|---|
| Nothing more than the repository | The package works on a small made-up firmware: container, patch specs, build steps, card copy, download (with a stand-in for the network), every command. The README's generated parts are current. The film specs record the digest of the film list and fit files that are in the repository. |
| numpy (`uv run` installs it) | Look packs made from the fit files are the ones the film records hold (`cli/tests/test_lookfile.py`). |
| The maker's firmware file (`uv run epm2mod repo fetch-stock`) | Each build description that has a sha256 gives that sha256. The stock file survives a parse and a write without a change. |
| The built installer page (`cd web && npm ci && npm run build:app`) | The release zip holds the page and installs from it. |

Without one of these files the run skips its tests, and each skip names the command that makes the file
(`cli/tests/support.py`, `needs`). When the environment has `CI`, the same tests fail: CI does not skip. Run the
full set before you pin a build. A test that is skipped because it is a bad test is deleted.

## Camera-testing rule

Never flash a build that hasn't been recorded in the [camera log](../camera-log/README.md) before and after: file, sha256, lamp timings, result. Keep the stock BIN at hand for recovery.
