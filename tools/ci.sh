#!/usr/bin/env bash
# tools/ci.sh [python|web|docs]: the hard checks, the same in CI and locally; `uv run epm2mod repo check [python|web]` runs
# it. Run it before a pull request. CI runs the python part as `firmware`: python without the release test's emulator
# checks (LAB below), which the Firmware checks workflow runs with pytest in jobs side by side.
#
# Needs jq and a clone that is set up: uv run epm2mod repo init.
# A check that cannot run is a failure, not a skip. The python part makes and checks the pinned build, the one that
# ships; a candidate is checked by `tools/ci.sh quick NAME` before its flash. The base commit is CI_BASE (default:
# origin's main). Nothing here warns:
# the soft report of a build is `uv run epm2mod build lint NAME`. Steps that do not read what another step writes run at
# the same time; the output of a step that fails is shown whole.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
part=${1:-all}
case "$part " in
  "all "|"python "|"web "|"docs "|"cli "|"firmware ") ;;
  *) echo "usage: tools/ci.sh [python|web|docs|cli|firmware]; before a flash: uv run epm2mod build check NAME" >&2; exit 2 ;;
esac
export UV_LOCKED=1  # an out-of-date uv.lock is an error here, as in CI
export CI=1  # the unit tests then fail where they would skip (cli/tests/support.py, needs)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
step() { echo; echo "== $*"; }
quiet() { "$@" > "$tmp/log" 2>&1 || { cat "$tmp/log"; exit 1; }; }  # the output of a step that passes is not shown
# bg COMMAND...: start a step beside the others, with its own $tmp. join: wait for them all, show each that failed,
# then stop if one did.
started=()
bg() { ( tmp=$(mktemp -d -p "$tmp"); started=(); "$@" ) > "$tmp/job${#started[@]}" 2>&1 & started+=("$! $tmp/job${#started[@]} $*"); }
join() {
  local job pid log what failed=0
  for job in "${started[@]}"; do
    read -r pid log what <<< "$job"
    wait "$pid" || { echo "FAILED: $what"; cat "$log"; failed=1; }
  done
  started=()
  [ "$failed" = 0 ] || exit 1
}


if [ "$part" = all ] || [ "$part" = web ]; then
  step "web: npm ci, check, e2e"
  cd web
  quiet ../tools/node.sh npm ci --ignore-scripts
  quiet env SLOW_TESTS=1 ../tools/node.sh npm run check  # SLOW_TESTS: also the LUT fit tests
  # shellcheck disable=SC2086
  quiet ../tools/node.sh npx playwright install ${PLAYWRIGHT_INSTALL:-} chromium
  ../tools/node.sh npm run e2e  # shown: which tests ran and which were skipped
  cd ..
fi
[ "$part" = web ] && exit 0

# docs and cli: checks that need no firmware, emulator or assembler
if [ "$part" != docs ] && [ "$part" != cli ]; then
  step "the set-up is the pinned one"
  quiet uv run epm2mod repo init --check
fi


if [ -z "${CI_BASE:-}" ]; then
  git fetch --quiet origin main || { echo "tools/ci.sh: origin's main cannot be fetched, so the base commit is not known. Set CI_BASE to the commit your work starts from" >&2; exit 1; }
  CI_BASE=FETCH_HEAD
fi
base=$(git merge-base "$CI_BASE" HEAD) || { echo "tools/ci.sh: the base $CI_BASE is not a commit of this clone" >&2; exit 1; }

step "experiments/ gets only scripts and notes (experiments/README.md: outputs go in out/)"
added=$(git diff --name-only --no-renames --diff-filter=A "$base" HEAD -- experiments | grep -vE '\.(md|py|sh|mjs|js|s|cam|html|gitignore)$' || true)
[ -z "$added" ] || { echo "$added"; exit 1; }

step "the writing rules on the documents this change adds or edits (.githooks/doclint.py, as the pre-commit hook runs it)"
docs=$(git diff --name-only --no-renames --diff-filter=AM "$base" HEAD -- '*.md')
[ -z "$docs" ] || python3 .githooks/doclint.py $docs

step "nothing outside experiments/ reads a file of experiments/ (docs/dev/conventions.md)"
# A hit is a path of experiments/ that names a data file, or that starts a string and is not a note. The camera log,
# the review ledger and the texts of specs and event dictionaries are records and may cite one;
# out/ is not in git.
reads=$(git grep -noE "[\"']?experiments/[A-Za-z0-9_./*-]+" -- cli gen tools emulator web docs data \
    ':!docs/camera-log' ':!data/specs' ':!data/logdict' ':!tools/ci.sh' ':!tools/quality/ledger.jsonl' |
  sed -E 's/[.,)]+$//' | grep -v '/out/' |
  grep -E "\.(json|jsonl|tsv|csv|txt|lst|log|npz|png|jpe?g|orf|bin)$|:[\"']experiments/.*[^d]$" || true)
[ -z "$reads" ] || { echo "$reads"; exit 1; }
if [ "$part" = docs ]; then
  step "generated documents, and the links of every document"
  quiet uv run epm2mod repo generate --check
  quiet uv run --directory cli pytest -q -p no:cacheprovider tests/lint/test_doc_links.py
  exit 0
fi

# always: git ignores the page, so one that an earlier run built can be stale
app_page() { cd web; quiet ../tools/node.sh npm ci --ignore-scripts; quiet ../tools/node.sh npm run build:app; }
format_and_types() { quiet uv run --directory cli black --check .; quiet uv run --directory cli mypy; }
# the lint step: the doc and writing checks of cli/tests/lint, beside black and mypy
lint() { quiet uv run --directory cli pytest -q -p no:cacheprovider -n auto tests/lint; }
# The pin moves together with requires-python in cli/pyproject.toml.
# uv warns when UV_LOCKED is set with --no-project, so the variable is removed for this step only.
oldest_python() {
  quiet env -u UV_LOCKED PYTHONPYCACHEPREFIX="$tmp/pycache" \
    uv run --no-project --python 3.10.22 python -m compileall -q cli/src/epm2mod
}
generated() {
  quiet uv run epm2mod repo generate --check
  quiet uv run python web/scripts/make_lut_fixtures.py --check
  [ "$part" = cli ] && return 0
  quiet gen/run.sh --check
  quiet uv run python tools/freespace.py live
}
step "the installer page, built from this tree (the release tests read it)"
step "black, mypy (the files that cli/pyproject.toml names), the doc and writing checks (cli/tests/lint)"
step "the package compiles under Python 3.10, the oldest that cli/pyproject.toml allows"
step "generated documents and generated specs; no build writes into a live \`sdk api\` handler (tools/freespace.py live)"
bg app_page; bg format_and_types; bg lint; bg oldest_python; bg generated
join  # before the next steps: the generators write every spec again, and the tests and the builds read the specs

if [ "$part" = cli ]; then
  step "stock firmware for integration tests, then unit, component and non-emulator integration tests (cli/tests)"
  quiet uv run epm2mod repo fetch-stock
  mkdir -p build/test-reports
  tier() { quiet uv run --directory cli pytest -q -p no:cacheprovider -n auto --junitxml="../build/test-reports/$1.xml" "${@:2}"; }
  bg tier unit-component tests/unit tests/component
  LAB=(tests/integration/test_firmware_gate.py tests/integration/test_myset_lab.py tests/integration/test_settings_fanout.py tests/integration/test_camera_restore.py tests/integration/test_emulator_scripts.py tests/integration/test_hookcheck.py)
  bg tier integration -m "not slow" tests/integration "${LAB[@]/#/--ignore=}"
  join
  echo
  echo "tools/ci.sh: every check of cli passed"
  exit 0
fi

# only the build that ships, so the time does not grow with the number of candidates
pinned=$(uv run epm2mod build list --json | jq -r .pinned)
builds=$pinned
# the variant's declared lines are only the variant's: the build itself starts its stabilizer, so its boot check
# with those lines fails (exit 1: a declared difference did not happen)
not_the_variant() {
  jq '.no_stabilizer.boot_differs' "data/builds/$1.json" > "$tmp/declared.json"
  status=0
  uv run python emulator/boot-test "build/$1.BIN" --declared "$tmp/declared.json" > "$tmp/log" 2>&1 || status=$?
  if [ "$status" != 1 ] || ! grep -q "a declared difference did not happen" "$tmp/log"; then
    cat "$tmp/log"; echo "tools/ci.sh: $1's boot check with its variant's lines did not fail as it must" >&2; exit 1
  fi
}
# One build after the other, and the variant after its build: each make writes the card folder build/DCOLYMP.
all_builds() {
  for name in $builds; do
    quiet uv run epm2mod build make "$name"  # a candidate: with the three checks
    # make compares a camera-tested build with its sha256 only, so the checks run here.
    if jq -e '.camera_tested != null' "data/builds/$name.json" > /dev/null; then
      bg quiet uv run epm2mod build check "$name"
    fi
    if jq -e '.no_stabilizer != null' "data/builds/$name.json" > /dev/null; then
      bg not_the_variant "$name"
      quiet uv run epm2mod build make "$name" --disable-ibis  # a candidate: its checks get the variant's boot_differs
    fi
    join
  done
}
# A release refuses a build without a test plan (epm2mod release check). A pull request needs none; once the pinned
# build has one, a change that it does not cover is found here, before the release.
if [ -f "docs/release-tests/$pinned.md" ]; then
  step "the release test plan of $pinned covers every firmware change since the last release"
  bg quiet uv run epm2mod release plan "$pinned" --check
fi
step "unit, component and integration tests (cli/tests; they also run pyflakes on the scripts, and hold the feature lists)"
# shellcheck disable=SC2086
step "each of the builds" $builds: "make, free-space check, load-order check, start in the emulator;" \
  "the same for its variant for a broken image stabilizer"
# For each tier, run one pytest with pytest-xdist, so each tier writes one report.
mkdir -p build/test-reports
tier() { quiet uv run --directory cli pytest -q -p no:cacheprovider -n auto --junitxml="../build/test-reports/$1.xml" "${@:2}"; }
bg tier unit-component tests/unit tests/component
# The release test's emulator checks of the pinned build: they make its Disable IBIS image, and a make writes the
# card folder build/DCOLYMP, so they run after the builds.
LAB=(tests/integration/test_firmware_gate.py tests/integration/test_myset_lab.py tests/integration/test_settings_fanout.py tests/integration/test_camera_restore.py tests/integration/test_emulator_scripts.py)
bg tier integration -m "not slow" tests/integration "${LAB[@]/#/--ignore=}"
bg all_builds
join
[ "$part" = firmware ] || { step "the release test's emulator checks (${LAB[*]})"; tier release-lab -m "not slow" --dist loadgroup "${LAB[@]}"; }
echo
# shellcheck disable=SC2086
echo "tools/ci.sh: every check passed. Builds made and checked:" $builds
