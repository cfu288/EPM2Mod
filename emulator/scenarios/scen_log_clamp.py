"""The Debug Log flush of a ring whose flushed count is above its written count, run by hand for a build that changes
the flush. A few seconds.

    uv run python emulator/scenarios/scen_log_clamp.py BUILD [BUILD ...]
    BUILD: names of build descriptions (myset-panel-10 myset-panel-11)

A session with Debug Log On (log-menu-4's T_GUI for a start and live view) fills CPU 0's ring. Then the ring's
flushed count (header +8) is set to its written count (+4) + 0x400000, as a RAM bit that changed while the camera was
off; the check word (+24) covers only the written count and stays valid. Then the flush task (USRTEST_B's entry) runs
to fileif_fclose. The rig has no card: fileif_filesize_get answers a 35,840-byte file, fileif_fopen a handle, and
fileif_fwrite keeps each 512-byte block. Case `session` keeps the session's records; case `wrapped` sets the written
count to 2000 first (the ring went round). A case passes when the flush writes the ring's records (at most 512) in
CPU 0 blocks, counts the older ones as dropped and leaves the flushed count at the written count. Exit status 1 when a build fails.
"""
import json, os, struct, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import patchblock  # noqa: E402
from scenario import Scenario  # noqa: E402

T_GUI, CL_GUI, OLYTAST, MEDIA = 0x7EBF265B, 0x7E8131F4, 0x7E449541, 0x7ECD360A
FLUSH, FOPEN, FWRITE, FCLOSE, FSIZE = 0x7EBF2BE4, 0x7E5C52DC, 0x7E5C5339, 0x7E5C5308, 0x7E5C54FD
PST = 0xBE4FD040
RING0, RING1 = 0xBE4F9000, 0xBE4FB020
ROW = 0xD791
BOOT, LIVE, MENU = 0x1004, 0x5100, 0x5701
FLIP = 0x400000


def gui(sc, states):
    for st in states:
        r = sc.piece(T_GUI, [CL_GUI, OLYTAST], {"d0": st}, trace=False, mmio_trace=False)
        assert not r.fault, (hex(st), r.fault)
        sc.w8(PST, 0)                                  # a started flush task ends at once: BUSY 0


def run(name):
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, s) for s in build["specs"]])[1])
    blocks = []
    try:
        with Scenario(tmp, name=name) as sc:
            sc.settings[(ROW, 0)] = 1
            sc.stub(MEDIA, lambda sc, g: {"d0": 0}, "isMediaWriting")

            def fsize(sc, g):
                sc.w32(g["d0"], 0)
                sc.w32(g["a1"], 35840)
                return {"d0": 0}

            def fwrite(sc, g):
                blocks.append(bytes(sc.read(g["a0"], g["d1"])))
                return {"d0": g["d1"]}
            sc.stub(FSIZE, fsize, "fileif_filesize_get")
            sc.stub(FOPEN, lambda sc, g: {"a0": 0x1234, "d0": 0}, "fileif_fopen")
            sc.stub(FWRITE, fwrite, "fileif_fwrite")
            sc.write(PST, bytes(128))
            for ring in (RING0, RING1):
                sc.write(ring, bytes(32))
            gui(sc, [BOOT, LIVE, MENU, LIVE])
            out = {}
            for case, w in (("session", None), ("wrapped", 2000)):
                if w is None:
                    w = sc.r32(RING0 + 4)
                else:                                  # a ring that went round: 2000 records written
                    sc.w32(RING0 + 4, w)
                    sc.w32(RING0 + 24, ~w & 0xFFFFFFFF)
                assert w and (w + sc.r32(RING0 + 24) + 1) & 0xFFFFFFFF == 0, "CPU 0's ring is not valid: w %d" % w
                sc.w32(RING0 + 8, w + FLIP)
                drops = sc.r32(RING0 + 12)
                sc.w32(PST + 84, 0)                    # the runner is not armed
                del blocks[:]
                r = sc.piece(FLUSH, [FCLOSE], trace=False, mmio_trace=False)
                f, w = sc.r32(RING0 + 8), sc.r32(RING0 + 4)    # the flush logs its start: w grows by one
                cpu0 = [b for b in blocks if b[:4] == b"EPLG" and b[6] == 0]
                records = sum(struct.unpack_from("<I", b, 20)[0] for b in cpu0)
                drops = sc.r32(RING0 + 12) - drops
                ok = not r.fault and bool(cpu0) and f == w and records == min(w, 512) and drops == max(w - 512, 0)
                out[case] = (ok, "w %d, f after %#x, %d CPU 0 blocks with %d records, %d dropped%s" % (
                    w, f, len(cpu0), records, drops, ", " + r.fault if r.fault else ""))
    finally:
        os.unlink(tmp)
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    ok = True
    for name in argv:
        for case, (good, what) in run(name).items():
            ok = ok and good
            print("%-16s %-8s %s%s" % (name, case, what, "" if good else "  FAIL"))
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
