# Conventions

These are the working rules for the EPM2Mod repository: commits and pull requests, file locations, build and release names, code style, tests, checks, and releases. Mistakes here can end up on people's cameras, and several people and AI agents work in the repository at the same time. Programs enforce the checkable rules through git hooks before a commit and CI on GitHub after a push. The rules about the camera exist because a released firmware image must be byte-for-byte identical to the image tested on a camera.

If you are making your first contribution, start with these four habits:

- Run `uv run epm2mod repo init` to set up git hooks and local build tools.
- Write commit subjects as `type(scope): subject`.
- Never edit generated blocks by hand.
- Run `uv run epm2mod repo check` before you push.

Other pages cover related parts of the workflow:

- [CONTRIBUTING.md](../../CONTRIBUTING.md) for the steps from an idea to a merged change
- [Testing flow](testing.md) for what each test protects
- [cli.md](../reference/cli.md) and the `commands-*.md` pages for CLI commands
- [AGENTS.md](../../AGENTS.md) for rules for AI agents
- [feasibility.md](feasibility.md) for camera limits and emulator capabilities
- [TODO.md](../../TODO.md) for open work
- [camera log](../camera-log/README.md) for every camera flash
- [tested builds](../../data/builds/README.md) for camera-tested builds
- [NOTICE.md](../../NOTICE.md) for licenses and credits

## Commit messages

This section covers the format of commits and pull requests and the plain-language rules that git hooks and CI enforce.

Use Conventional Commits: `<type>(<scope>)?: <subject>` with `!` before the colon for a breaking change. `.githooks/commit-msg` enforces this format. `uv run epm2mod repo init` enables the hooks. To enable them manually, run:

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

Suggested scopes include `card-looks`, `web`, `peaking`, `looks`, and `camera-log`. For `exp`, use the experiment slug, such as `exp(cli-redesign)`.

Examples: `feat(cli)!: rename the make command` and `docs(camera-log): record the flash of peaking-mf`.

The rules live in `.githooks/writing.py`:

- **Subject and pull request title (hard check).** Start the subject with a lowercase imperative verb (`add` instead of `adds`, `added`, or `adding`). Omit the trailing period. Merge commits and `revert: <subject>` pass. `fixup!`, `squash!`, and `amend!` commits are refused (squash them first with `git rebase --autosquash`). If a valid imperative verb is rejected, add it to `VERBS` in `.githooks/writing.py`.
- **Commit bodies and new code comments (warnings only).** When a sentence has a condition, put the condition first and follow with an imperative action ("When developing an image with RAW Data Edit, record the film simulation name in metadata."). Declarative descriptions trigger a warning. `commit-msg` checks commit bodies, and `pre-commit` checks newly added comments in `.py`, `.sh`, `.ts`, `.tsx`, `.mjs`, and `.js` files.

Write pull request titles and bodies for a reader who has never seen the codebase. Explain what the change lets them do and why in plain words. Pull request bodies follow `.github/pull_request_template.md`. Open with these four sentences in order without explaining what the project is:

```text
This PR <introduces|changes|fixes|removes> _. This was an issue because _. These changes enable a <user|developer>
to _. We were able to do this by _.
```

Four optional sections may follow:

- `## Things to know` (only facts that change what the reader does)
- `## Implementation details` (design choices reviewers need)
- `## Instructions` (steps for users or developers)
- `## Demo` (optional, but preferred: photos, screenshots, or short videos of each change a user sees. Write "Photos and videos to come: not implemented yet." when the feature is not implemented yet. Delete the section when users see no change)

Before running `gh pr create` or `gh pr edit`, check your title and body:

```bash
uv run python tools/check_pr_text.py --title "feat(web): add the LUT tool" --body-file body.md
```

The script exits with status 1 (matching CI's PR title workflow) when the title breaks the subject rule or when the title or body contains any of these violations (`.githooks/plain_words.py`):

- More than one bare file or folder path in the body (or any in the title). Link files using plain link text instead because link targets are not checked.
- Command flags (`--check`), hex IDs, checksums, or section numbers.
- More than three code spans in the body (or any in the title).
- A first paragraph missing the four template sentences or any heading outside the four allowed sections.
- Any unexplained project word from `.githooks/plain_words.txt` (such as `spec` or `generator`). Explain it once in parentheses or a `which` clause where it first appears.

Bodies over 500 words trigger a warning. After the automated check passes, read the text once as a stranger with no project context.

Commit messages, PR text, added comments, and documents also check for five roundabout style patterns (`.githooks/plain_style.py`, warnings only):

| Kind | Fault | Write |
|---|---|---|
| Circumlocution | "Three sections may follow, each only when it has something to say." | "There are three optional sections below." |
| Personification | "The script knows the path." | "The script has the path." |
| Hedge | "It could potentially fail." | "It fails when the card is full." |
| Possessive stack | "Record each picture's own film simulation name." | "Record the right film simulation name in each picture." |
| Coined compound (not in `.githooks/plain_style_compounds.txt`) | "one-press Mysets" | "switch to a Myset with one button press" |

The sentence check in `.githooks/plain_style.py` warns on sentences over 35 words and refuses sentences over 45 words. Lists with commas are fine. Colons inside a sentence trigger a warning only in PR titles and bodies, suggesting two sentences, `because`, or `so`. A colon at the end of a line before a list passes.

## Where things go

Use this table to find a file or to decide where a new one belongs.

| Path | Purpose |
|---|---|
| `cli/src/epm2mod/` | Production Python package (`uv run epm2mod --help`, [cli.md](../reference/cli.md)). Builds firmware, packs look files, writes SD cards, serves the installer, runs releases, decodes logs. |
| `tools/oetool.py` | Older container CLI (`unpack`, `pack`, `patch`) used by `gen/` and experiment scripts. Never use it to build camera firmware; use `uv run epm2mod build make`. |
| `tools/freespace.py`, `tools/fwmap.py`, `tools/disasm.py`, `emulator/` | Analysis tools: free-space check, block-0 function database, MN103 disassembly (`build/toolchain/`), emulator harness. |
| `tools/ci.sh`, `tools/buildlint.py`, `tools/node.sh`, `tools/check_pr_text.py`, `tools/camera_evidence.py` | Hard CI check script, advisory build linter (`epm2mod build lint`), pinned Node runner, PR text checker, camera record check ([camera log](../camera-log/README.md)). |
| `tools/rig.py`, `tools/rig/` | Commands and status page of the camera test rig, for developers with a rig ([RIG.md](../../experiments/2026-12-29-test-rig/RIG.md#run-camera-tests)). Not part of the package. |
| `.githooks/doclint.py`, `.githooks/writing.py`, `.claude/hooks/doc_links.py`, `docs/links.json`, `tools/toolchain.py` | Document linter, commit/PR/comment writing rules, cross-file fact link map, MN103 toolchain locator. |
| `emulator/om-emu` | Git submodule pointing to our om-emu fork (branch `e101`). Emulator changes belong in the fork. `emulator/boot-test` and `emulator/update-path-test` verify firmware start-up. |
| `data/builds/`, `data/pinned-build.json` | Build descriptions and the pointer to the pinned camera-tested build. |
| `data/specs/` | JSON patch specs stating expected and replacement bytes. Superseded specs stay as records and are marked in `tools/space-ledger/superseded.tsv` (`data/specs/HISTORY.md`). |
| `gen/` | Spec generators for shipping features. `gen/run.sh --check` fails in CI if any committed spec differs from its generator output ([gen/README.md](../../gen/README.md)). |
| `web/` | React and Vite workspace: `apps/site` (GitHub Pages), `apps/local` (served by `epm2mod serve`), `packages/ui` (shared components). See [web/README.md](../../web/README.md). |
| `data/films/` | `catalogue.json` (film simulations), `card-looks.json` (developer look list), `fits/` (fitted `.npz` files), generated `film-records.json`. |
| `data/cam/` | `allow.json` (USB shell allowlist), `family.tsv` (shell sub-commands), `sdk-api.tsv` (636 `sdk api` commands). See [Camera shell reference](../reference/camera-shell.md). |
| `gen/card-runner/`, `data/cam/script*.json` | On-camera card runner firmware tool, destructive-screen hashes, denylist, and `epm2mod script` tests. See [camera-scripts.md](camera-scripts.md). |
| `data/logdict/` | Debug Log event dictionaries read by generators and `epm2mod log decode`. See [logging.md](../reference/logging.md). |
| `docs/` | Durable user and developer documentation. Every claim must have a source or be reproducible. |
| `experiments/YYYY-MM-DD-slug/` | Research scripts and `NOTES.md`. Large outputs go in git-ignored `out/`. Promote reliable results into `docs/`, `tools/`, `gen/`, or `cli/`. |
| `cli/` | Python project (`cli/pyproject.toml`, `cli/src/epm2mod/`, `cli/tests/`). Root `pyproject.toml` is the uv workspace. |
| `firmware/`, `build/` | Git-ignored firmware images and build artifacts. `firmware/SHA256SUMS` is tracked. |
| `.local/` | Machine-local untracked files (reference manuals, raw photos, drafts). |

## Project manifest

`epm2mod.json` at the repository root lists every path that the `epm2mod` package reads or writes so the code never hardcodes repository paths. Unit tests enforce this rule. Commands locate the nearest parent directory containing `epm2mod.json` unless you pass `--project DIR`. Both a git clone and an unpacked release zip include an `epm2mod.json` manifest.

The manifest is a flat JSON object mapping keys to paths relative to the manifest directory (or lists of paths for `documents`, `emulator_checks`, and `release_files`). Release manifests include a `release` version key and omit developer-only paths.

| Key | Location |
|---|---|
| `pinned`, `builds` | Pointer to the pinned build and folder of build descriptions |
| `specs`, `label_spec` | Patch specs folder and build-label spec |
| `card_looks`, `catalogue`, `film_records` | Developer look list, film catalog, generated film records |
| `events`, `event_definitions` | Active Debug Log dictionary and shared definitions for compacted dictionaries ([logging.md](../reference/logging.md)) |
| `cam_allow` | Allowlist for `epm2mod camera` USB shell commands |
| `cam_families`, `cam_sdk_api`, `cam_guide` | Shell command tables and the guide of the camera commands |
| `readme`, `documents`, `cli_reference`, `guides`, `site_features`, `camera_log` | Generated documents, CLI reference, feature guides, site feature list, camera log |
| `free_space_tool`, `emulator_checks`, `firmware_map` | Candidate build verification tools and firmware map |
| `lint_tool` | Advisory build linter (`epm2mod build lint`) |
| `toolchain`, `binutils_source`, `emulator`, `node_tool`, `firmware_map_tool`, `hooks`, `web` | Components managed by `epm2mod repo init` |
| `output` | Build output folder (overridden by `--out-dir DIR`) |
| `cache` | Stock firmware cache folder (overridden by `--cache DIR` or `--stock FILE`) |
| `app`, `package`, `release_files` | Built local installer app, Python package, top-level release files |
| `release_notes` | Install instructions appended to release notes (`epm2mod release check`) |

## Production code and research code

Production code ships to users and runs against real cameras, so it follows strict formatting, typing, and testing rules that experiment scripts do not need.

- **`cli/src/epm2mod/` is production code.** Format with black (line length 88) and type-check with `mypy --strict`. Every module, class, and function requires a docstring (checked by tests) and unit test coverage. The pre-commit hook runs black and mypy on staged production files. It also blocks machine-specific paths and runs `.githooks/doclint.py` on staged Markdown files and prettier on staged `web/` files. `.githooks/commit-msg` checks the subject, warns on the body, and removes AI attribution lines. Always run `git add` first and commit without file arguments so black reformats are staged properly.
- **`experiments/` is research code.** It may import `epm2mod`, but production code and build descriptions never import or reference `experiments/`. Promote proven specs to `data/specs/` and code to `cli/`, `tools/`, or `gen/`.
- **`tools/`** holds standalone analysis and CI scripts (`freespace.py`, `fwmap.py`, `disasm.py`, `toolchain.py`, and `oetool.py`). The emulator harness lives in `emulator/`.
- **Generated files.** Never hand-edit blocks between `GENERATED` markers or [cli.md](../reference/cli.md). Run `uv run epm2mod repo generate` to update them. Run `uv run python web/scripts/export_films.py` to update `data/films/film-records.json`. Tests fail if any generated file is stale.
- **Single uv environment.** `uv sync` creates `.venv` with the package and `dev` tools. Run `uv sync --group research` when running experiment scripts.

## Making firmware

Firmware flashed to a camera must be built reproducibly from a build description (a JSON file listing the patches to apply) and verified in the emulator first.

**Build all camera firmware with `epm2mod build make` or `epm2mod install` from a build description.** Never apply specs manually for a camera flash. Write candidates to the SD card with `install` so every flash exercises the user install path.

1. **Create a build description.** Copy the pinned build description to `data/builds/NAME.json` and update `what` and `specs`. Omit `sha256` and `camera_tested`.
2. **Build and check.** Run `uv run epm2mod build make NAME`. For an untested candidate, it runs `tools/freespace.py check` (which requires `build/map/` from `uv run epm2mod repo init`) followed by `emulator/boot-test` and `emulator/update-path-test`. If any check fails or cannot run, no image is written (exit status 6 if prerequisites are missing). Tested builds skip the map and emulator and verify the recorded sha256 only. If a build introduces code into a statically checked area where no camera-tested build has run yet, add `"first_code": true` to its description and note the new area in the camera log.
3. **Log and flash.** Record the candidate sha256 in the [camera log](../camera-log/README.md). Write it to the SD card with `uv run epm2mod install --card DIR --build NAME --allow-untested` and flash it.
4. **If the camera test passes.** Run the unit, component, and integration tests (`uv run --directory cli pytest tests/unit tests/component tests/integration`) before pinning. Then run `uv run epm2mod build pin NAME --date YYYY-MM-DD --sha256 HEX`. It rebuilds in memory, verifies the sha256 matches, and updates `data/pinned-build.json`. Then:
   - Run `uv run epm2mod repo generate` to refresh generated documents.
   - Update the feature table in `README.md` and write or update the feature guide in `docs/guide/` with emulator screenshots and limits.
   - Update the camera log and commit.
5. **If the camera test fails.** Record the failure in the camera log. Never pin a failed build.

To support cameras with a broken image stabilizer, copy the `"no_stabilizer"` key into every build description you plan to pin. It lists the Disable IBIS specs (`data/specs/no-ibis.json` and `data/specs/no-ibis-menu.json`) and their expected `"boot_differs"` lines. Leave out its `"sha256"`: `uv run epm2mod build pin` records the variant's sha256 there, and `install --disable-ibis` then compares the image with it. `uv run epm2mod build make NAME --disable-ibis` builds and checks that variant. `tools/ci.sh` also verifies that the standard build fails `boot-test` when given those variant `boot_differs` lines (proving the standard build still initializes IBIS). Camera-test the Disable IBIS variant on a body with a broken stabilizer whenever its specs change and record its sha256 in the camera log.

Never modify an existing camera test record. Any changed build gets a new description filename.

## Releases

The release process ensures that the firmware image users download is byte-for-byte identical to the camera-tested build, with only the release date label changed. Start releases manually through `.github/workflows/release.yml` on GitHub. Merging to `main` does not publish a release, and manually pushed tags trigger nothing.

```sh
# Local preview: readiness check, version and notes.
uv run epm2mod release check --summary "TEXT"
# Dry run: runs the workflow and builds artifacts without tagging or publishing.
gh workflow run release.yml -f kind=rc -f summary="TEXT"
# Publish a release candidate.
gh workflow run release.yml -f kind=rc -f summary="TEXT" -f dry_run=false
# Promote a tested release candidate to final (preview runs on the rc commit).
git checkout v2026.11.29-rc.1 && uv run epm2mod release check --final --from v2026.11.29-rc.1 --summary "TEXT"
gh workflow run release.yml -f kind=final -f from=v2026.11.29-rc.1 -f summary="TEXT" -f dry_run=false
```

1. **Versioning.** Release candidates use UTC date tags `vYYYY.MM.DD-rc.N`. Named test releases (`-f build=NAME`) use `vYYYY.MM.DD-NAME.N` (record their camera test first with `uv run epm2mod build pin NAME --no-pin --date YYYY-MM-DD --sha256 HEX`). Final releases (`-f kind=final -f from=TAG`) promote a published rc commit to `vYYYY.MM.DD`, keeping the rc's date on whatever day it is published, with byte-identical firmware verified against the rc's sha256.
2. **Firmware label.** Each release stamps its UTC date onto the Firmware screen (`Body : 1.6  EPM2Mod YYYY.MM.DD`) via `release.stamp`.
3. **Label-only verification.** Before publishing a stamped image, `release.check_only_the_label_differs` verifies that only the 20 date bytes and block-0 checksum differ from the camera-tested sha256. The workflow also runs free-space and load-order checks plus `boot-test` and `update-path-test`. Release notes report both the released and tested sha256 values.
4. **Release notes.** `epm2mod release check` verifies the camera test, a clean `origin/main` checkout, and current generated docs and test plan. It builds the release notes from `--summary`, feat/fix commits since the last release, the firmware sha256 line, and `release/NOTES.md`. In the summary, link the saved [test report](commands-release.md#release-report) of the build.
5. **Workflow execution.** Before you start the workflow, wait until the firmware checks pass on the push to `main`. The workflow stops if they did not pass on the release's commit (`release/checked.sh`), and does not run them again. It checks the website and plans the release (`release/plan.sh`). It builds and tests the zip and macOS `.dmg` across Linux, macOS, and Windows (`installer.yml`). When `dry_run` is false, it publishes from a draft release (`release/publish.sh`) in the `release` GitHub environment.

To build a release zip locally without publishing, run `uv run epm2mod release package --release-version V`. Pull requests also run `installer.yml` with version `DATE-dev` using the unstamped tested image.

**macOS signing.** `installer.yml` builds and signs `EPM2Mod-V.dmg` with `release/mac/make-dmg.sh` and Apple notarization using secrets in the `release` environment (`MAC_CERT_P12`, `MAC_CERT_PASSWORD`, `APPLE_ID`, `APPLE_TEAM_ID`, and `APPLE_APP_PASSWORD`). The camera extension also needs two Developer ID provisioning profiles in base64. `MAC_APP_PROFILE` is the profile of App ID `io.github.cfu288.epm2mod` with System Extension. `MAC_CAMERA_EXT_PROFILE` is the profile of App ID `io.github.cfu288.epm2mod.camera.extension`. `make-dmg.sh` refuses to sign without them. `release/mac/keychain.sh` creates a temporary keychain and deletes it before running anything from the zip. Notarization times out after 45 minutes. If credentials expire, update them with `gh secret set NAME --env release`. Locally on macOS, `release/mac/make-dmg.sh ZIP` signs ad hoc unless `EPM2MOD_SIGN_IDENTITY` and `EPM2MOD_NOTARY_PROFILE` are set.

## Checks

Automated checks catch style, link, firmware, and build errors at every stage from local commits to GitHub releases. See [Testing flow](testing.md) for the order of checks from a change to a final release.

Each verification check belongs to one layer:

| Layer | What it checks | Where |
|---|---|---|
| Commit hooks | Staged files: machine paths, `doclint.py`, prettier, black, mypy, names of project files in the package, commit subject. Warnings only for `build lint`, new code comments, and commit bodies | `.githooks/` |
| Hard checks | No warnings: `tools/ci.sh` (`epm2mod repo check`). CI skips draft pull requests and runs when a draft is marked ready | CI (Firmware checks, Website, Release) and locally before a PR |
| Before a flash | `epm2mod build make NAME [--disable-ibis]` and `epm2mod build check NAME [--disable-ibis]` | Manual before offering a build to flash |
| Pull request text | Commit-subject title rule and plain-language body rules (`tools/check_pr_text.py`) | PR title workflow (including drafts) and locally |
| Candidate checks | Free-space, load-order, `boot-test` (`TIMES MOVED` fails), `update-path-test` | `epm2mod build make NAME` |
| Menu comparison | Emulator menu crawl comparing changed pinned build against base build using `menu_differs` | Menu comparison workflow and `tools/menu-check.sh` |
| Advisory report | Unproven load-order transfers and `first_code` warnings (exit 0) | `uv run epm2mod build lint NAME` |
| Targeted checks | `scen_guard.py` (peaking), `filmcheck.py` (film structure/loader), `artbkt-test` (RAW Data Edit ART BKT), `freespace.py map` | Manual when touching those areas |

GitHub Actions workflows in `.github/workflows/`:

| Workflow | File | Purpose |
|---|---|---|
| Firmware checks | `firmware.yml` | Runs the sections of `tools/ci.sh python` on pull requests and `main`, each in a job of its own: `static`, `specs`, `builds`, and `tests` in three shares. A pull request that touches no firmware skips `specs` and `builds`, and one that touches only Markdown and images runs `tools/ci.sh docs`. Its job Check the camera evidence runs `tools/camera_evidence.py` |
| Menu comparison | `menus.yml` | Runs `tools/menu-check.sh` across 10 sharded crawl jobs plus a comparison job |
| Website | `site.yml` | Runs `tools/ci.sh web` and deploys GitHub Pages from `main` |
| Installer | `installer.yml` | Builds and smoke-tests the release zip and macOS `.dmg` on Linux, macOS, and Windows, and checks the camera extension in the `.dmg` with `release/mac/check-dmg.py` |
| Camera extension | `camera-extension.yml` | Compiles EPM2Mod.app's program and its camera extension, and checks the extension's stream reader with no camera |
| PR title | `pr-title.yml` | Runs `tools/check_pr_text.py` on pull request titles and bodies |
| Release | `release.yml` | Requires passed firmware checks on the commit, runs the slow LUT tests, packages artifacts, and publishes a GitHub release manually from `main` |

Tool versions are pinned in `.nvmrc`, `.python-version`, `uv.lock`, and `web/package-lock.json`, plus git submodules and GitHub Actions versions (updated weekly by `.github/dependabot.yml`). `tools/ci.sh` also requires `jq`.

Production tools and CI checks never import or read files under `experiments/`. When a newer check refuses a camera-tested build that a pull request must touch, the pull request notes this and the owner decides.

## Tests

The Python test suite verifies everything from individual functions to real camera behavior over USB. The tests live in `cli/tests`, with a folder for each kind:

| Kind | Folder | What it tests | When CI runs it |
|---|---|---|---|
| Lint | `tests/lint` | The documents' links, the command list, the writing rules | Every pull request, beside black and mypy |
| Unit | `tests/unit` | One function, no I/O | Every pull request |
| Component | `tests/component` | One subsystem, with its dependencies replaced by the fake camera or by files | Every pull request |
| Integration | `tests/integration` | Subsystems together: the firmware image in the emulator, the stock firmware, the app server with the fake camera | Pull requests that touch Python; the emulator tests, pull requests that touch firmware |
| Features | `tests/features` | The [cases of each feature](testing.md#the-test-suite), in the emulator and on the camera | The emulator cases, from one camera's settings, on pull requests that touch firmware; the camera cases never |

`uv run pytest` in `cli/` runs every test that needs only your computer. To run the others, add `--on emulator` or `--on camera`; [the test suite](testing.md#the-test-suite) explains these options. To run the tests in parallel, add `-n auto`, as CI does. With `--on camera`, pytest refuses it, because there is one camera. The camera cases of a release must need nobody at the camera and fit in 20 minutes. `--build NAME` names the build under test (default: the pinned build). Coverage depends on available local artifacts:

| Prerequisite | What tests verify |
|---|---|
| Repository only | Synthetic firmware container, patch specs, build pipeline, card I/O, mocked downloads, CLI commands, generated docs currency, film spec digests |
| `numpy` (installed by `uv run`) | Look packs generated from fit files match committed `film-records.json` (`cli/tests/component/test_lookfile.py`) |
| Stock firmware (`uv run epm2mod repo fetch-stock`) | Every camera-tested build reproduces its recorded sha256; stock file round-trips byte-identically |
| Built installer app (`cd web && npm ci && npm run build:app`) | Release zip bundles the installer app and installs from it |

Locally, missing prerequisites skip their tests and print the command to create them (`cli/tests/support.py`). When `CI` is set, missing prerequisites fail instead of skipping.

## Camera testing rule

Every flash to real hardware must be traceable so you can recover or investigate if a build misbehaves. Never flash any build that is not logged in the [camera log](../camera-log/README.md) before and after flashing (filename, sha256, lamp timings, and result). Always keep the stock BIN file ready for recovery.
