#!/usr/bin/env bash
# gen/run.sh [--check]: run every generator of gen/, in order. They write their patch specs into data/specs/.
# --check: then fail if a committed spec differs from what its generator makes (CI runs this).
# Needs: the MN103 binutils (uv run epm2mod init) and Olympus's firmware (uv run epm2mod fetch-stock).
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
uv run python gen/lss-core/mkspec.py "$work/lss-core"
uv run python gen/build-label/mkspec.py
uv run python gen/stock-films/structure.py "$work/structure"
uv run python gen/stock-films/loader.py "$work/loader"
uv run python gen/interval/mkspec_v2.py
uv run python gen/interval/mkspec_frames240.py
uv run python gen/level-gauge/mkspec_step_a.py
uv run python gen/level-gauge/mkspec_step_b.py
uv run python gen/peaking/mkspec_direct4.py "$work/peaking-direct4"
uv run python gen/lss-menu/mkspec.py
uv run python gen/peaking/mkspec_colours.py "$work/peaking-colours"
uv run python gen/peaking/mkspec_fast.py "$work/peaking-fast"
uv run python gen/peaking/mkspec_guard.py "$work/peaking-guard"
uv run python gen/peaking/mkspec_mf.py "$work/peaking-mf"
uv run python gen/gauge-info/mkspec_gauge_info.py
uv run python gen/gauge-info/mkspec_gauge_bar_left.py
uv run python gen/spot-core/mkspec.py "$work/spot-core"
uv run python gen/spot-menu/mkspec.py
# then log-menu: it reads the film loader's labels from the loader's spec, and the bytes it hooks from the build's other specs
uv run python gen/log-menu/mkspec.py "$work/log-menu"
# after log-menu and spot-menu: it reads the bytes of every spec before its own in data/builds/light-box-2.json
uv run python gen/light-box/mkspec.py
# then raw-edit-art-bkt: its base is the other specs of data/builds/artbkt.json (FILMNAME's address, the bytes it must find stock)
uv run python gen/raw-edit-art-bkt/mkspec.py "$work/raw-edit-art-bkt"
# then raw-edit-name: its base is the other specs of data/builds/raw-edit-film-name-2.json (FILMNAME, the bytes it must find stock)
uv run python gen/raw-edit-name/mkspec.py "$work/raw-edit-name"
# then snap-focus: its base is data/builds/raw-edit-film-name-2.json; it writes data/builds/snap-focus.json
uv run python gen/snap-focus/mkspec.py "$work/snap-focus"
# then artbkt-names: its base is data/builds/iso-low-4.json (FILMNAME's table and store, the build id); it writes data/builds/artbkt-names.json
uv run python gen/artbkt-names/mkspec.py "$work/artbkt-names"
# then myset (the Myset place of the mode screen, versions 1 and 2): its base is data/builds/iso-low-4.json with artbkt-names and
# the Myset specs before its own; it writes a log dictionary
uv run python gen/myset/mkspec_modescreen3.py
uv run python gen/myset/mkspec_panel.py "$work/myset-panel"
uv run python gen/myset/mkspec_panel2.py "$work/myset-panel-2"
# then card-runner (a developer test build: its description says "developer_tool"): its base is
# data/builds/iso-low-4.json with the specs of EXTRA in mkspec.py (artbkt-names, the Myset specs); it writes
# data/builds/myset-panel-6.json; its deny-list comes from gen/card-runner/deny.json
uv run python gen/card-runner/mkspec.py "$work/card-runner"
# then lv-closeup-texts: its base is data/builds/myset-panel-6.json; it moves the texts Hyperfocal and the card
# runner's help off the stock row LV Close Up Mode and writes data/builds/myset-panel-7.json
uv run python gen/lv-closeup-texts/mkspec.py
if [ "${1:-}" = "--check" ]; then
  git diff --exit-code --stat -- data/specs/ || { echo "gen/run.sh: a committed spec differs from its generator's output" >&2; exit 1; }
  # the card runner also writes its build description and a log dictionary named by its build id (a new file when the
  # events change): neither may differ from the committed files or be new
  changed=$(git status --porcelain -- data/builds/myset-panel-6.json data/builds/myset-panel-7.json 'data/logdict/events-*.json')
  [ -z "$changed" ] || { echo "gen/run.sh: a generated build description or log dictionary differs or is new:" >&2; echo "$changed" >&2; exit 1; }
  echo "gen/run.sh: every generated spec is as committed"
fi
