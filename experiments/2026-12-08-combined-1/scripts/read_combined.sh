#!/usr/bin/env bash
# read_combined.sh FOLDER: read the camera run of combined-1 (experiments/2026-12-08-combined-1/NOTES.md). Research code.
# FOLDER holds what the card held after the run: EPM2CMD.TXT, EPM2CMD.LOG, EPM2LOG.BIN, EPM2LOOK.BIN and DCIM/.
# 1. the runner: EPM2CMD.LOG against what EPM2CMD.TXT asks (read_run.py of the card-runner experiment);
# 2. the ART BKT name fix: each JPEG's ImageDescription against its film simulation, the ORF's, and the bkt_name
#    records (check_names.py of the artbkt-capture-names experiment);
# 3. the Myset mode screen: the Myset loads and leaves (read_myset_log.py of the myset-issue40 experiment);
# 4. every feature's events in the Debug Log (epm2mod log), and the shutter count before and after.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd); cd "$ROOT"
d=$1 rc=0
echo "== 1. the runner"
RUNNER_BUILD=combined-1 uv run python experiments/2026-12-07-card-runner/scripts/read_run.py "$d" || rc=1
grep -A2 "sdk api l06" "$d/EPM2CMD.LOG" | grep RELEASE | sed 's/^/shutter count: /'
echo "== 2. ART BKT names"
uv run python experiments/2026-12-07-artbkt-capture-names/scripts/check_names.py "$d" || rc=1
echo "== 3. Myset mode screen"
uv run epm2mod log "$d/EPM2LOG.BIN" --json > "$d/log.json" || rc=1
uv run python experiments/2026-12-07-myset-issue40/scripts/read_myset_log.py "$d/log.json" --looks "$d/EPM2LOOK.BIN" || rc=1
echo "== 4. the Debug Log"
uv run epm2mod log "$d/EPM2LOG.BIN" | head -20
uv run python - "$d/log.json" <<'PY'
import collections, json, sys
ev = json.load(open(sys.argv[1]))["events"]
groups = {"runner": ("cmd_",), "ART BKT names": ("bkt_name",), "Myset": ("myset_", "set_write"), "ISO LOW": ("iso_",),
          "looks": ("card_task", "film_applied")}
for g, pre in groups.items():
    n = collections.Counter(e["event"] for e in ev if e.get("event", "").startswith(pre))
    print("%-14s %s" % (g, dict(n) or "none"))
PY
exit $rc
