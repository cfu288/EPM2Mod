#!/usr/bin/env bash
# checklab.sh BIN WORKDIR OUT.tsv: CHECK of the build on every line of allow.py's corpus in the lab, against the model.
# WORKDIR holds runner.elf of gen/card-runner/mkspec.py for the same build. Research code.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
bin=$1 work=$2 out=$3 H=experiments/2026-12-07-card-runner/scripts
BIN=$(dirname "$(find "$ROOT/build/toolchain/" -name mn10300-elf-as | head -1)")
check=$("$BIN/mn10300-elf-nm" "$work/runner.elf" | awk '$3=="CHECK"{print $1}')
"$BIN/mn10300-elf-as" -o "$work/tramp.o" $H/tramp.s
"$BIN/mn10300-elf-ld" -Ttext=0x00014000 --defsym check=0x$check -o "$work/tramp.elf" "$work/tramp.o"
"$BIN/mn10300-elf-objcopy" -O binary -j .text "$work/tramp.elf" "$work/tramp.bin"
done=$("$BIN/mn10300-elf-nm" "$work/tramp.elf" | awk '$3=="done"{print $1}')
uv run python -c "
import sys; sys.path.insert(0,'gen/card-runner'); import allow as A
open('$work/corpus.txt','w').write('\n'.join(A.corpus(A.load()) + ['send app key m','wait 1.5','wait 60','wait 60.001','wait 0.25','wait 1.','wait 1.2345','wait x','expect /x/','until 3 /x/ help','save a /b/','  ','# c']))"
OM_EMU_MODEL=E101 TRAMP=$(xxd -p "$work/tramp.bin" | tr -d '\n') DONE=0x$done "$ROOT/tools/node.sh" node $H/checklab.mjs "$bin" x "$work/corpus.txt" > "$out" || { cat "$out"; exit 1; }
uv run python - "$work/corpus.txt" "$out" <<'PY'
import sys; sys.path.insert(0, 'gen/card-runner'); import allow as A
tab, _ = A.compile_allow(A.load()); never = A.never_prefixes()
bad = n = 0
for row in open(sys.argv[2]).read().splitlines():
    code, off, ms, line = row.split('\t', 3)
    m = A.check(tab, never, line)
    if not line.strip():
        continue
    n += 1
    want_off = 5 if line.startswith('send ') and len(line) <= 127 and m[0] not in (4, 5) else 0
    got = (int(code), int(ms) if int(code) == 0x100 else 0)
    if got != (m[0], m[2]) or (m[0] == 0 and int(off) != want_off):
        bad += 1
        print('DIFF', repr(line), 'firmware', got, off, 'model', m)
print(f'{n} lines, {bad} differ')
sys.exit(1 if bad else 0)
PY
