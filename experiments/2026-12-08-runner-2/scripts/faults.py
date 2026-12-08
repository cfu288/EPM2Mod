"""faults.py SOURCE WORKDIR [--disable-ibis]: what runner 2 does with files it must not run, and with a run that is cut short.

Research code (experiments/2026-12-08-runner-2/NOTES.md section 3). Each case runs in the emulator on the build of the
source; one line per case. Exit status 0 when every case gave the result it names.

  stamp      one byte of the staged file changed: status 9, nothing runs
  build      the file stamped for another build (another start value): status 9
  variant    the file stamped for the build's other variant (standard or Disable IBIS): status 9
  deny       a file with a right stamp and the shell line `sdk api F07 2` (format the card): status 2, nothing runs
  malformed  a file with a right stamp and an operation byte that is none: status 8
  cut        the lab stopped 60 s into the run: the Debug Log on the card has the records up to a flush inside the
             run, and the reader gives the verdicts of what it has
"""

import importlib.util
import os
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
spec = importlib.util.spec_from_file_location("script", os.path.join(ROOT, "gen", "card-runner", "script.py"))
X = importlib.util.module_from_spec(spec)
sys.modules["script"] = X
spec.loader.exec_module(X)
S = X.S


def stamped(ops: bytes, seed: int) -> bytes:
    body = struct.pack("<HH", len(ops), 1) + ops
    return X.MAGIC + struct.pack("<I", X.stamp(body, seed)) + body


def main() -> int:
    src, work, *variant = sys.argv[1:]
    X.BUILD, X.VARIANT = "", "-no-stabilizer" if variant == ["--disable-ibis"] else ""
    t, data, at = X.load(src)
    seed = X.stamp_seed()
    line = b"sdk api F07 2"
    key_menu = bytes([5])
    cases = {
        "stamp": (data[:20] + bytes([data[20] ^ 1]) + data[21:], 9),
        "build": (stamped(data[12:], seed ^ 0x1234), 9),
        "variant": (stamped(data[12:], seed + (0x54 - 0x3E if variant else 0x3E - 0x54)), 9),
        "deny": (stamped(key_menu + bytes([0x80 | len(line)]) + line, seed), 2),
        "malformed": (stamped(key_menu + bytes([0x40]), seed), 8),
    }
    procs = {n: (X.replay(d, None, X.ARM, os.path.join(work, n), wait=False), want) for n, (d, want) in cases.items()}
    cut = X.replay(data, None, X.ARM, os.path.join(work, "cut"), wait=False, limit_ms=60000)
    bad = 0
    for n, (p, want) in procs.items():
        rec = X.finish(p, os.path.join(work, n))
        end = rec["end"] or {}
        files = sorted(rec["card"]["after"])
        ok = end.get("status") == want and not rec["ops"] and not rec["stop"] and not rec["run_byte"] and "/EPM2CMD.BIN" in files
        bad += not ok
        print("%-9s %s: status %s (%s), %d operations ran, card files %s, lab stop %s" % (
            n, "ok" if ok else "NOT AS NAMED", end.get("status"), X.STATUS.get(end.get("status")), len(rec["ops"]), files, rec["stop"]))
    rec = X.finish(cut, os.path.join(work, "cut"))
    log = os.path.join(work, "cut", "cardout", "EPM2LOG.BIN")
    run = X.run_of(t, X.log_events(log), at)
    text, status = S.report(t, run)
    with open(os.path.join(work, "cut-transcript.txt"), "w") as fh:
        fh.write(text + "\n")
    rows, crit = S.verdicts(t, run)
    last = max(run.results)
    ok = rec["end"] is None and run.status is None and status == 1 and 0 < last < len(rec["ops"]) + 40 and len(run.results) >= 20
    bad += not ok
    print("cut       %s: the lab ran %d operations; EPM2LOG.BIN (%d B) has %d of them, the last is operation %d (%s); "
          "verdicts %s" % ("ok" if ok else "NOT AS NAMED", len(rec["ops"]), os.path.getsize(log), len(run.results), last,
                           S.op_text(t.ops[last]), " ".join("%s=%s" % (c, v) for c, v in crit.items())))
    print(text.splitlines()[-len(crit) - 1])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
