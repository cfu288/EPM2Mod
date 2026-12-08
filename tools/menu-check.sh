#!/usr/bin/env bash
# tools/menu-check.sh: the menu comparison. For each build description that differs from the base commit (CI_BASE;
# default: origin's main, as tools/ci.sh), crawl every menu screen of the build and of its base build in the
# emulator, and fail when a screen differs, is lost or is added outside the build's "menu_differs". The base build
# is the "base" of "menu_differs", or else the build that the base commit pins. With no changed description, only
# the pinned build is crawled, which shows that every crawl unit still runs. The rule:
# uv run python emulator/menucheck.py --rule
#
#   tools/menu-check.sh               everything on this computer: about 3 minutes for each build on 24 processors
#   tools/menu-check.sh crawl I/N     part I of N of the crawl; writes the hash lists (CI: one job for each part)
#   tools/menu-check.sh compare N     compare the hash lists of the N parts (CI: the last job)
#
# Needs jq, zsh and a clone that is set up: uv run epm2mod init. Exit status: 0 pass, 1 fail, 2 wrong arguments.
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
  *) sed -n '9,11p' "$0" >&2; exit 2 ;;
esac
export UV_LOCKED=1

if [ -z "${CI_BASE:-}" ]; then
  git fetch --quiet origin main || { echo "tools/menu-check.sh: origin's main cannot be fetched, so the base commit is not known. Set CI_BASE to the commit your work starts from" >&2; exit 1; }
  CI_BASE=FETCH_HEAD
fi
base=$(git merge-base "$CI_BASE" HEAD) || { echo "tools/menu-check.sh: the base $CI_BASE is not a commit of this clone" >&2; exit 1; }
pinned=$(git show "$base:data/pinned-build.json" | jq -r .build | xargs basename -s .json)
# as tools/ci.sh: the descriptions git holds, against the working tree
changed=$(git diff --name-only --no-renames --diff-filter=AM "$base" -- 'data/builds/*.json' | xargs -r -n1 basename -s .json)
base_of() { jq -r --arg pinned "$pinned" '.menu_differs.base // $pinned' "data/builds/$1.json"; }
# shellcheck disable=SC2086
builds=$({ echo "$pinned"; for name in $changed; do echo "$name"; base_of "$name"; done; } | sort -u)

if [ "${1:-all}" != compare ]; then
  images=()
  for name in $builds; do
    # one after the other: each make writes the card folder build/DCOLYMP
    log=$(uv run epm2mod make "$name" 2>&1) || { echo "$log"; exit 1; }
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
[ -n "$changed" ] || { echo; echo "tools/menu-check.sh: no build description differs from the base commit; every unit of $pinned ran"; }
exit $failed
