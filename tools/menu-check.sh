#!/usr/bin/env bash
# tools/menu-check.sh: the menu comparison of the build that ships. When the pinned build (data/pinned-build.json)
# differs from the base commit's (CI_BASE; default: origin's main, as tools/ci.sh), or its description changed, crawl
# every menu screen of it and of its base build in the emulator, and fail when a screen differs, is lost or is added
# outside the build's "menu_differs". The base build is the "base" of "menu_differs", or else the build that the base
# commit pins. Otherwise only the base commit's pinned build is crawled, which shows that every crawl unit still runs.
# A candidate that is not pinned is not crawled, so the time does not grow with the number of candidates. To compare
# a candidate NAME by hand: emulator/boot/crawl-all.sh p-nocard-full data/builds/{BASE,NAME}.json, menucheck.py hashes
# for each of the two output folders, then menucheck.py compare BASE.tsv NAME.tsv --description data/builds/NAME.json.
# The rule:
# uv run python emulator/menucheck.py --rule
#
#   tools/menu-check.sh               everything on this computer: about 3 minutes for each build on 24 processors
#   tools/menu-check.sh crawl I/N     part I of N of the crawl; writes the hash lists (CI: one job for each part)
#   tools/menu-check.sh compare N     compare the hash lists of the N parts (CI: the last job)
#   tools/menu-check.sh release NAME  the build NAME against the build of the last final release, with the screens that
#                                     docs/release-tests/NAME.json declares; on a pass, it records the pass there
#                                     ("passed"), which epm2mod release check requires. With CI_BASE set, it skips
#                                     the crawl when the base commit records that pass and nothing it read has changed
#   tools/menu-check.sh flash NAME    the candidate NAME against its base build, with the screens that its description
#                                     declares (epm2mod camera flash runs it on a build that changes menus)
#
# Needs jq, zsh and a clone that is set up: uv run epm2mod repo init. Exit status: 0 pass, 1 fail, 2 wrong arguments.
# The hash lists are build/emu/out/menu-check/BUILD/IofN.tsv: a name and a sha256 for each screen, no picture. To see
# the screens that differ: uv run python emulator/boot/crawldiff.py build/emu/out/crawl/p-nocard-full/{BASE,BUILD} OUT
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
config=p-nocard-full
out=${EMU_OUT:-build/emu/out}
lists=$out/menu-check
case "${1:-all} ${2:-}" in
  "all ") part=1; parts=1 ;;
  crawl\ [1-9]*/[1-9]*) shard=$2; part=${2%/*}; parts=${2#*/} ;;
  compare\ [1-9]*) parts=$2 ;;
  release\ ?*|flash\ ?*) part=1; parts=1 ;;
  *) sed -n '13,21p' "$0" >&2; exit 2 ;;
esac
export UV_LOCKED=1

if [ "${1:-all}" = release ]; then
  name=$2; declared=docs/release-tests/$name.json
  [ -f "$declared" ] || { echo "tools/menu-check.sh: no $declared: declare the screens that differ since the last release" >&2; exit 1; }
  tag=$(git describe --tags --abbrev=0 --match 'v????.??.??' --match 'v????.??.??.*' HEAD) || { echo "tools/menu-check.sh: no final release before HEAD" >&2; exit 1; }
  base=$(git show "$tag:data/pinned-build.json" | jq -r .build | xargs basename -s .json)
  # the build of the last release was compared for that release; until a new build is pinned there is nothing new
  [ "$base" = "$name" ] && { echo "$name is the build of $tag: its menus were compared for that release"; exit 0; }
  for b in "$base" "$name"; do
    log=$(uv run epm2mod build make "$b" 2>&1) || { echo "$log"; exit 1; }
    rm -f "${EMU_STATE:-build/emu/state}/$b-p.json"
  done
  # When the build is a candidate with no sha256 yet, record the image that is made here.
  sha() { sha256sum "build/$1.BIN" | cut -c1-64; }
  screens=$(jq -cS '.menu_differs.screens' "$declared" | sha256sum | cut -c1-64)
  passed=$(jq -nc --arg tag "$tag" --arg base "$base" --arg bsha "$(sha "$base")" --arg sha "$(sha "$name")" --arg screens "$screens" \
    '{since: $tag, base: $base, base_sha256: $bsha, sha256: $sha, screens_sha256: $screens}')
  # Whether the base commit records this same pass, and no file that the crawl runs has changed since that record. A
  # record that only this change holds does not count: it is what the run must prove.
  proven() {
    local commit recorded
    [ -n "${CI_BASE:-}" ] || return 1
    commit=$(git merge-base "$CI_BASE" HEAD) || return 1
    [ "$(git show "$commit:$declared" 2> /dev/null | jq -cS .passed)" = "$(jq -cS . <<< "$passed")" ] || return 1
    recorded=$(git log -1 --format=%H "$commit" -- "$declared")
    [ -n "$recorded" ] || return 1
    # emulator/ has the crawl scripts and pins om-emu; the last two choose the Node that runs them
    git diff --quiet "$recorded" -- emulator tools/menu-check.sh tools/node.sh .nvmrc
  }
  if proven; then
    echo "tools/menu-check.sh: not compared again: the base commit records this pass for the same images, screens and emulator"
    exit 0
  fi
  emulator/boot/crawl-all.sh $config "data/builds/$base.json" "data/builds/$name.json"
  for b in "$base" "$name"; do
    mkdir -p "$lists/$b"; rm -f "$lists/$b"/*.tsv
    uv run python emulator/menucheck.py hashes "$out/crawl/$config/$b" "$lists/$b/1of1.tsv"
  done
  echo; echo "== $name against $base, the build of $tag"
  uv run python emulator/menucheck.py compare "$lists/$base" "$lists/$name" --description "$declared" | tee "$out/release-compare.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || exit 1
  jq --argjson passed "$passed" '.passed = $passed' "$declared" > "$declared.new" && mv "$declared.new" "$declared"
  echo "tools/menu-check.sh: passed; recorded in $declared"
  exit 0
fi

if [ "${1:-all}" = flash ]; then
  name=$2
  pinned=$(jq -r .build data/pinned-build.json | xargs basename -s .json)
  base=$(jq -r --arg pinned "$pinned" '.menu_differs.base // $pinned' "data/builds/$name.json")
  for b in "$base" "$name"; do
    log=$(uv run epm2mod build make "$b" 2>&1) || { echo "$log"; exit 1; }
    rm -f "${EMU_STATE:-build/emu/state}/$b-p.json"
  done
  emulator/boot/crawl-all.sh $config "data/builds/$base.json" "data/builds/$name.json"
  for b in "$base" "$name"; do
    mkdir -p "$lists/$b"; rm -f "$lists/$b"/*.tsv
    uv run python emulator/menucheck.py hashes "$out/crawl/$config/$b" "$lists/$b/1of1.tsv"
  done
  echo; echo "== $name against $base"
  uv run python emulator/menucheck.py compare "$lists/$base" "$lists/$name" --description "data/builds/$name.json" || exit 1
  echo "tools/menu-check.sh: passed"
  exit 0
fi

if [ -z "${CI_BASE:-}" ]; then
  git fetch --quiet origin main || { echo "tools/menu-check.sh: origin's main cannot be fetched, so the base commit is not known. Set CI_BASE to the commit your work starts from" >&2; exit 1; }
  CI_BASE=FETCH_HEAD
fi
base=$(git merge-base "$CI_BASE" HEAD) || { echo "tools/menu-check.sh: the base $CI_BASE is not a commit of this clone" >&2; exit 1; }
pinned=$(git show "$base:data/pinned-build.json" | jq -r .build | xargs basename -s .json)
shipped=$(jq -r .build data/pinned-build.json | xargs basename -s .json)
# as tools/ci.sh: the descriptions git holds, against the working tree
edited=$(git diff --name-only --no-renames --diff-filter=AM "$base" -- 'data/builds/*.json' | xargs -r -n1 basename -s .json)
changed=
if [ "$shipped" != "$pinned" ] || grep -qx "$shipped" <<< "$edited"; then changed=$shipped; fi
base_of() { jq -r --arg pinned "$pinned" '.menu_differs.base // $pinned' "data/builds/$1.json"; }
# shellcheck disable=SC2086
builds=$({ [ -n "$changed" ] || echo "$pinned"; for name in $changed; do echo "$name"; base_of "$name"; done; } | sort -u)

if [ "${1:-all}" != compare ]; then
  images=()
  for name in $builds; do
    # one after the other: each make writes the card folder build/DCOLYMP
    log=$(uv run epm2mod build make "$name" 2>&1) || { echo "$log"; exit 1; }
    images+=("data/builds/$name.json")
    rm -f "${EMU_STATE:-build/emu/state}/$name-p.json"  # the settings state is made from this image, not an earlier one
  done
  SHARD=${shard:-} emulator/boot/crawl-all.sh $config "${images[@]}"
  for name in $builds; do
    mkdir -p "$lists/$name"
    [ -n "${shard:-}" ] || rm -f "$lists/$name"/*.tsv  # a whole crawl replaces the parts of an earlier one
    uv run python emulator/menucheck.py hashes "$out/crawl/$config/$name" "$lists/$name/${part}of$parts.tsv"
  done
fi
[ "${1:-all}" = crawl ] && exit 0

failed=0
for name in $builds; do
  found=$(find "$lists/$name" -name '*.tsv' 2> /dev/null | wc -l)
  [ "$found" = "$parts" ] || { echo "tools/menu-check.sh: $lists/$name has $found hash lists, not the $parts of a whole crawl" >&2; exit 1; }
done
for name in $changed; do
  echo; echo "== $name against $(base_of "$name")"
  uv run python emulator/menucheck.py compare "$lists/$(base_of "$name")" "$lists/$name" --description "data/builds/$name.json" || failed=1
done
[ -n "$changed" ] || { echo; echo "tools/menu-check.sh: the pinned build $pinned is the base commit's and its description is the same; every unit of it ran"; }
exit $failed
