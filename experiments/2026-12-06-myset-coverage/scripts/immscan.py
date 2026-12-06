"""immscan.py ID_OR_0xTAG...: places in stock block 0 where a value is loaded as an immediate just before a call.

    uv run python experiments/2026-12-06-myset-coverage/scripts/immscan.py 402 0x6281

Research code. For each value: every `mov imm16,dN` (2C-2F lo hi) and `mov imm32,dN` (FC CC-CF) whose next 24 bytes
hold a call (CD d16, DD d32, FAFF, FCFF calls) to a settings accessor (ACCESSORS) or, with --any, to anything.
experiments/2026-11-18-look-editor's scan did not look at the mode controller's simple set (0x7E6FCC72), which is how
it missed the write of setting 660.
"""

import struct
import sys

from lists import BASE, block0

ACCESSORS = {0x7E67F822: "GetInfo", 0x7E67F882: "SetInfo", 0x7E67FC52: "GetUser", 0x7E67FC78: "SetUser", 0x7E67FBFD: "GetBank",
             0x7E67FC26: "SetBank", 0x7E67FCB8: "GetW", 0x7E67FD72: "SetW", 0x7E6FEA5F: "mcon_get", 0x7E6FEAE0: "mcon_set",
             0x7EE01D38: "gui_get", 0x7EE01D4E: "gui_set", 0x7E6FF3ED: "mcon_wr", 0x7E6FF46F: "mcon_wr2", 0x7E6FF4C7: "mcon_wr3",
             0x7E6FF507: "mcon_wr4", 0x7E6FF56D: "mcon_wr5", 0x7E6FCC72: "set_simple", 0x7E6FCC91: "get_simple",
             0x7E457C75: "prm_get", 0x7E457CED: "prm_set", 0x7E6803BC: "prm_get2", 0x7ECD3975: "gui_getter2"}


def calls(b, i, n=24):
    """Yield the targets of the call instructions in b[i:i+n]."""
    for k in range(i, i + n):
        a = BASE + k
        if b[k] == 0xCD:
            yield (a + struct.unpack_from("<h", b, k + 1)[0]) & 0xFFFFFFFF
        if b[k] == 0xDD:
            yield (a + struct.unpack_from("<i", b, k + 1)[0]) & 0xFFFFFFFF
        if b[k:k + 2] == b"\xfa\xff":
            yield (a + struct.unpack_from("<h", b, k + 2)[0]) & 0xFFFFFFFF
        if b[k:k + 2] == b"\xfc\xff":
            yield (a + struct.unpack_from("<i", b, k + 2)[0]) & 0xFFFFFFFF


def main():
    args = [a for a in sys.argv[1:] if a != "--any"]
    b = block0()
    for arg in args:
        v = int(arg, 0)
        pats = [bytes([op]) + struct.pack("<H", v) for op in (0x2C, 0x2D, 0x2E, 0x2F)]
        pats += [bytes([0xFC, op]) + struct.pack("<I", v) for op in (0xCC, 0xCD, 0xCE, 0xCF)]
        hits = []
        for p in pats:
            i = b.find(p)
            while i >= 0:
                t = [ACCESSORS.get(c, "0x%08X" % c if "--any" in sys.argv else None) for c in calls(b, i + len(p))]
                t = [x for x in t if x]
                if t:
                    hits.append("0x%08X %s -> %s" % (BASE + i, p.hex(), t[0]))
                i = b.find(p, i + 1)
        print("%s: %d" % (arg, len(hits)), "; ".join(hits[:8]))


if __name__ == "__main__":
    main()
