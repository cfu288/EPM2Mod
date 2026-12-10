"""The Debug Log after a USB session and a new start, run by hand for a build that changes T_GUI. A few seconds.

    uv run python emulator/scenarios/scen_log_restart.py BUILD [BUILD ...]
    BUILD: names of build descriptions (myset-panel-9 myset-panel-10)

Each case is a USB session with Debug Log On (log-menu-4's T_GUI per GUI state), then a new session: live view, the
card runner's start (it writes LOGON 1, runner.s), one menu state, then the log flush task (USRTEST_B's entry, the
flush with the runner not armed). The flush must reach fileif_fopen with the mode "a". Case `boot` clears the state
block as log-menu's T_BOOT does at every start; case `no clear` keeps it (the worst case: LOGON 3 survives).
The rig has no card: fileif_filesize_get is stubbed to a 35,840-byte file. Exit status 1 when a case fails.
"""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import patchblock  # noqa: E402
from scenario import Scenario  # noqa: E402

T_GUI, CL_GUI, OLYTAST, MEDIA = 0x7EBF265B, 0x7E8131F4, 0x7E449541, 0x7ECD360A
FLUSH, FOPEN, FSIZE = 0x7EBF2BE4, 0x7E5C52DC, 0x7E5C54FD
PST, LOGON, ARMED = 0xBE4FD040, 0xBE4FD042, 0xBE4FD040 + 84
RINGS = (0xBE4F9000, 0xBE4FB020)
ROW = 0xD791
BOOT, LIVE, MENU, OFF, PC, PC_ON = 0x1004, 0x5100, 0x5701, 0x2000, 0x6000, 0x6004


def gui(sc, states):
    for st in states:
        r = sc.piece(T_GUI, [CL_GUI, OLYTAST], {"d0": st}, trace=False, mmio_trace=False)
        assert not r.fault, (hex(st), r.fault)
        sc.w8(PST, 0)                                  # a started flush task ends at once: BUSY 0


def run(name):
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, s) for s in build["specs"]])[1])
    out = {}
    try:
        with Scenario(tmp, name=name) as sc:
            sc.settings[(ROW, 0)] = 1
            sc.stub(MEDIA, lambda sc, g: {"d0": 0}, "isMediaWriting")

            def fsize(sc, g):
                sc.w32(g["d0"], 0)
                sc.w32(g["a1"], 35840)
                return {"d0": 0}
            sc.stub(FSIZE, fsize, "fileif_filesize_get")
            for case in ("boot", "no clear"):
                sc.write(PST, bytes(128))
                for ring in RINGS:
                    sc.write(ring, bytes(32))
                gui(sc, [BOOT, PC, PC_ON, OFF])        # the arm session over the cable
                after_usb = sc.r8(LOGON)
                if case == "boot":
                    sc.write(PST, bytes(128))          # T_BOOT clears 32 words at PST at every start
                gui(sc, [BOOT, LIVE])
                sc.w8(LOGON, 1)                        # the runner: Debug Log On for the run (runner.s, R_RUN)
                gui(sc, [MENU, LIVE])
                sc.w8(ARMED, 0)
                r = sc.piece(FLUSH, [FOPEN], trace=False, mmio_trace=False)
                mode = bytes(sc.read(r.regs["a1"], 2)) if not r.fault else b""
                ok = not r.fault and mode == b"a\x00"
                out[case] = (after_usb, ok, r.fault or "fopen(%r)" % mode[:1].decode())
    finally:
        os.unlink(tmp)
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    ok = True
    for name in argv:
        for case, (after_usb, good, what) in run(name).items():
            ok = ok and good
            print("%-16s %-9s LOGON after USB %d, flush: %s%s" % (name, case, after_usb, what, "" if good else "  FAIL"))
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
