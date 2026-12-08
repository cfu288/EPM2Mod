#!/usr/bin/env bash
# probes.sh [PROBE...]: run probes.mjs on build/combined-2.BIN with the lab state build/emu/state/combined-2-log.json
# and write results/probe-NAME.json. Research code. Screenshots go to build/emu/out/r2probe/.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
here=experiments/2026-12-08-runner-2
export OM_EMU_DIR=${OM_EMU_DIR:-$ROOT/emulator/om-emu} OM_EMU_MODEL=E101
export SDK_METHODS=build/emu/out/r2probe/sdk-methods.json
mkdir -p build/emu/out/r2probe $here/results
# the API methods behind the handlers F07, F10, G01, l10, l11 (data/cam/sdk-api.tsv, column api_function)
uv run python - > $SDK_METHODS <<'P'
import csv, json, re
rows = {r["name"]: r for r in csv.DictReader(open("data/cam/sdk-api.tsv"), delimiter="\t")}
out = {}
for n in ("F07", "F10", "G01", "l10", "l11"):
    m = re.search(r"0x7e[0-9a-f]{6}", rows[n]["api_function"] or "") or re.search(r"0x7e[0-9a-f]{6}", rows[n]["camera_uses_it"] or "")
    if m:
        out["%s %s" % (n, rows[n]["method"])] = m[0]
print(json.dumps(out))
P
for p in "${@:-direct olytast badvalue ramword api}"; do
  tools/node.sh node $here/scripts/probes.mjs build/combined-2.BIN build/emu/state/combined-2-log.json "$p" build/emu/out/r2probe > $here/results/probe-$p.json || echo "probe $p failed"
  echo "== $p: $(wc -c < $here/results/probe-$p.json) B"
done
