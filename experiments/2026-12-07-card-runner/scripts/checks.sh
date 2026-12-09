#!/usr/bin/env bash
# checks.sh: the AGENTS.md rule 7 checks of card-runner, both variants, one line per check ("exit | check | last line").
# Research code; after space-proof's session helper. Needs OM_EMU_DIR when the submodule is not set up.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
B=data/builds/card-runner.json; o=build/emu/chk.out
run() { local name=$1; shift; "$@" > $o 2>&1; local s=$?; echo "$s | $name | $(grep -v '^$' $o | tail -1 | cut -c1-150)"; }
uv run python -c "import json;b=json.load(open('$B'));json.dump(b['no_stabilizer']['boot_differs'],open('build/emu/declared.json','w'));print(' '.join(b['specs']+b['no_stabilizer']['specs']))" > build/emu/ns-specs.txt
run "make" uv run epm2mod make card-runner
run "make --disable-ibis" uv run epm2mod make card-runner --disable-ibis
run "freespace check" uv run python tools/freespace.py check --build $B
run "freespace check --no-stabilizer" uv run python tools/freespace.py check --build $B --no-stabilizer
run "hookcheck" uv run python emulator/hookcheck.py $B
run "hookcheck no-stabilizer specs" uv run python emulator/hookcheck.py $(cat build/emu/ns-specs.txt)
run "boot-test" emulator/boot-test $B
run "boot-test no-stabilizer" emulator/boot-test build/card-runner-no-stabilizer.BIN --declared build/emu/declared.json
run "update-path-test" emulator/update-path-test $B
run "update-path-test no-stabilizer" emulator/update-path-test build/card-runner-no-stabilizer.BIN
run "unit tests" uv run python -m unittest discover -s cli/tests
run "generate --check" uv run epm2mod generate --check
run "gen/run.sh --check" gen/run.sh --check
sha256sum build/card-runner.BIN build/card-runner-no-stabilizer.BIN
