"""The change gate of the Debug Log event film_stage, run by hand for a build that changes it. A few seconds.

    uv run python emulator/scenarios/scen_log_gate.py REFERENCE CANDIDATE
    REFERENCE, CANDIDATE: names of build descriptions (myset-panel-2 myset-panel-4)

Each case runs the hook of the colour-matrix stage (the jump at 0x7E56C68B, the routine T_STAGE, the replaced
instructions, back at 0x7E56C692) once per call, as CPU 0 or as CPU 1, with an art code in the job parameters, and
counts the film_stage records in the two rings. The rig has no image pipeline and one CPU: the CPU number is the
word that the case writes at the CPU number register 0x8050 (memory in the rig). The candidate must write one record per change of the
art code on each CPU, and one more per gate after a shooting callback. The reference must show the fault in the
case `flood` (one record per call), or the case no longer finds it. Exit status 1 when either fails.
"""
import json, os, struct, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import patchblock  # noqa: E402
from scenario import SP0, Scenario  # noqa: E402

SITE, BACK = 0x7E56C68B, 0x7E56C692              # the hook STAGE and the stock instruction after it
CBS_SITE, CBS_BACK = 0x7E995A0B, 0x7E995A13      # the hook CBS (shooting callback)
CPUNO = 0x8050
RINGS = (0xBE4F9000, 0xBE4FB020)
PST, LOGON = 0xBE4FD040, 0xBE4FD042
FILM_STAGE = 0x500
JOB, FLAGS = 0x7D200000, 0x00000001              # job parameters: the art code at +79, the word at +20
PEAK, FILM = 3, 163                              # the art codes of CPU 0 and CPU 1 in the camera logs with peaking
CBS = "cbs"
# name: (calls (cpu, art code) or CBS, records of the candidate)
CASES = {
    "flood: the peaking lines show, 100 frames": ([(0, PEAK), (1, FILM)] * 100, 2),
    "one CPU, the same code 10 times": ([(1, FILM)] * 10, 1),
    "one CPU, the code changes 4 times": ([(1, c) for c in (FILM, FILM, 4, 4, 6, FILM, FILM)], 4),
    "both CPUs, CPU 1 changes twice more": ([(0, PEAK), (1, FILM), (0, PEAK), (1, 6), (0, PEAK), (1, FILM)], 4),
    "a shooting callback, then both CPUs unchanged": ([(0, PEAK), (1, FILM), CBS, (0, PEAK), (1, FILM), (0, PEAK),
                                                       (1, FILM)], 4),
}


def records(sc):
    """(cpu, art code) of every film_stage record in the rings."""
    out = []
    for cpu, ring in enumerate(RINGS):
        w = sc.r32(ring + 4)
        rows = [struct.unpack("<HHIII", sc.read(ring + 32 + 16 * n, 16)) for n in range(min(w, 512))]
        out += [(cpu, r[3]) for r in rows if r[0] == FILM_STAGE]
    return out


def run(name):
    """The records of each case on one build, and what went wrong outside the counts."""
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, s) for s in build["specs"]])[1])
    got, bad = {}, []
    try:
        with Scenario(tmp, name=name) as sc:
            for case, (calls, _) in CASES.items():
                sc.write(PST, bytes(128))              # as T_BOOT leaves the state
                sc.w8(LOGON, 1)                        # Debug Log is On
                for ring in RINGS:
                    sc.write(ring, bytes(32))          # an empty ring: log_put starts it
                for call in calls:
                    if call == CBS:
                        sc.w32(CPUNO, 0)
                        r = sc.piece(CBS_SITE, [CBS_BACK], {"d0": 5, "d1": 0, "a0": JOB}, trace=False, mmio_trace=False)
                    else:
                        cpu, art = call
                        sc.w32(CPUNO, cpu)
                        sc.write(JOB, bytes(96))
                        sc.w8(JOB + 79, art)
                        sc.w32(JOB + 20, FLAGS)
                        r = sc.piece(SITE, [BACK], {"a3": JOB, "d2": 0x22222222, "d3": 0x33333333, "a2": 0xA2A2A2A2},
                                     trace=False, mmio_trace=False)
                        g = r.regs
                        # the replaced instructions ran, and the routine kept what the stock code uses after it
                        if not r.fault and (g["a0"], g["d1"], g["d0"], g["a3"], g["d2"], g["d3"], g["a2"], g["sp"]) != (
                                JOB + 20, FLAGS, 3, JOB, 0x22222222, 0x33333333, 0xA2A2A2A2, SP0 - 0x400):
                            bad.append("%s: registers at 0x%08X are not as stock leaves them" % (case, BACK))
                    if r.fault:
                        bad.append("%s: %s" % (case, r.fault))
                        break
                got[case] = records(sc)
    finally:
        os.unlink(tmp)
    return got, bad


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    (old, old_bad), (new, new_bad) = run(argv[0]), run(argv[1])
    ok = not old_bad and not new_bad
    print("%-50s %5s | %-9s | %-9s | expected" % ("case", "calls", argv[0][:9], argv[1][:9]))
    for case, (calls, want) in CASES.items():
        n = sum(1 for c in calls if c != CBS)
        right = len(new[case]) == want
        ok = ok and right
        print("%-50s %5d | %9d | %9d | %d%s" % (case, n, len(old[case]), len(new[case]), want, "" if right else "  FAIL"))
    flood = next(iter(CASES))
    if len(old[flood]) != 200:
        ok = False
        print("FAIL: the reference does not show the fault (one record per call) in the case `flood`")
    for line in old_bad + new_bad:
        print("FAIL: " + line)
    print("RESULT %s: %s" % (argv[1], "PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
