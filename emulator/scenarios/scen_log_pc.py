"""The Debug Log's flush after a USB session, run by hand for a build that changes T_GUI. A few seconds.

    uv run python emulator/scenarios/scen_log_pc.py REFERENCE CANDIDATE
    REFERENCE, CANDIDATE: names of build descriptions (myset-panel-9 myset-panel-10)

Each case calls log-menu-4's T_GUI (the GUI state setter's hook) once per GUI state of a session, with Debug Log On,
and notes each state at which T_GUI starts the flush task (the call of OlyTaSt with the task id 0x91). The rig has
no card and no GUI: the session is the list of states. The candidate must start the flush in a session without USB
and never after a USB state (0x6xxx). The reference must flush at power-off after USB (the card damage of
2026-12-09/10), or the case no longer finds the fault. Exit status 1 when either fails.
"""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import patchblock  # noqa: E402
from scenario import Scenario  # noqa: E402

T_GUI, CL_GUI, OLYTAST, MEDIA = 0x7EBF265B, 0x7E8131F4, 0x7E449541, 0x7ECD360A
PST, LOGON = 0xBE4FD040, 0xBE4FD042
RINGS = (0xBE4F9000, 0xBE4FB020)
ROW = 0xD791                       # setting 447, the row Debug Log
BOOT, LIVE, MENU, PLAY, OFF, PC, PC_ON = 0x1004, 0x5100, 0x5701, 0x3000, 0x2000, 0x6000, 0x6004
# name: (the session's states, the states at which the candidate flushes, at which the reference flushes)
CASES = {
    "no USB: live view, menu, playback, power off": ([BOOT, LIVE, MENU, LIVE, PLAY, OFF], [MENU, PLAY, OFF],
                                                     [MENU, PLAY, OFF]),
    "USB from the start, then power off": ([BOOT, PC, PC_ON, OFF], [], [OFF]),
    "live view, menu, then USB, then power off": ([BOOT, LIVE, MENU, LIVE, PC, PC_ON, OFF], [MENU], [MENU, OFF]),
    "USB, then menu and playback (no new read of the row, no flush)": ([BOOT, PC, MENU, PLAY, OFF], [],
                                                                       [MENU, PLAY, OFF]),
}


def run(name):
    """The flush states of each case on one build, and what went wrong."""
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, s) for s in build["specs"]])[1])
    got, bad = {}, []
    try:
        with Scenario(tmp, name=name) as sc:
            sc.settings[(ROW, 0)] = 1                  # Debug Log On
            sc.stub(MEDIA, lambda sc, g: {"d0": 0}, "isMediaWriting")
            for case, (states, _, _) in CASES.items():
                sc.write(PST, bytes(128))              # a new session: LOGON 0, nothing busy
                for ring in RINGS:
                    sc.write(ring, bytes(32))
                flushes = []
                for st in states:
                    r = sc.piece(T_GUI, [CL_GUI, OLYTAST], {"d0": st}, trace=False, mmio_trace=False)
                    if r.fault:
                        bad.append("%s, state %#06x: %s" % (case, st, r.fault))
                        break
                    if r.regs["pc"] == OLYTAST:
                        if r.regs["d0"] != 0x91:
                            bad.append("%s: OlyTaSt with task %#x" % (case, r.regs["d0"]))
                        flushes.append(st)
                        sc.w8(PST, 0)                  # the flush task ends: BUSY 0
                got[case] = (flushes, sc.r8(LOGON))
    finally:
        os.unlink(tmp)
    return got, bad


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    (old, old_bad), (new, new_bad) = run(argv[0]), run(argv[1])
    ok = not old_bad and not new_bad
    fmt = lambda fl: ",".join("%#06x" % s for s in fl[0]) or "-"
    for case, (_, want_new, want_old) in CASES.items():
        right = new[case][0] == want_new and old[case][0] == want_old
        ok = ok and right
        print("%-66s ref %-22s cand %-15s LOGON %d%s" % (case, fmt(old[case]), fmt(new[case]), new[case][1],
                                                          "" if right else "  FAIL"))
    for line in old_bad + new_bad:
        print("FAIL: " + line)
    print("RESULT %s: %s" % (argv[1], "PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
