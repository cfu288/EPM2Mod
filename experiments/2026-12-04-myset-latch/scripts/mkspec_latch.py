"""Write the Myset latch candidate (experiments/2026-12-04-myset-latch/NOTES.md): one spec and the build description.

    uv run python experiments/2026-12-04-myset-latch/scripts/mkspec_latch.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. data/specs/myset-latch.json goes after the specs of data/builds/snap-focus.json (the pinned build);
data/builds/myset-latch.json is that build description with the spec added and no camera-test fields.
"""

import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE_BUILD, NAME = "snap-focus", "myset-latch"
CODES = (2263, 2264, 2265, 2266)                 # the button functions Myset1-4
FN_TABLE, FN_SLOTS, STUB = 0x7EED5254, 32, 0x7ECD7AFC   # the Fn dispatcher's table {code - 21, target}; the stock stub
JUDGES, MY_MODE, AF_JUDGE = 0x7EED0EE4, 12, 11   # start checks per function {code, list, count}; MODE_MY_MODE; a check each list has
LISTS = ((0x7F0053FC, "Fn Function", (1104, 1105, 1113, 1114)),    # the Myset records of the three button lists
         (0x7F0055AC, "◉ Function", (511, 512, 513, 514)),         # (16 B later than stock: snap-menu)
         (0x7F0057DC, "L-Fn Function", (1437, 1438, 1439, 1440)))
LABELS = (357, 358, 359, 360)                    # the records' labels, 'Myset1' .. 'Myset4'
NAMES = (604, 605, 606, 607)                     # the same four texts under other ids (panel 651's rows): the new help.
# 604-607 and not 357-360: snap-menu moved the ◉ list one record and keeps the high byte 0x02 of two help words; a later
# spec cannot change a kept byte (epm2mod.spec), and 605 and 606 have that high byte
# free runs of segment 2, area 0x7EBF1090-0x7EBF3BAD (tools/freespace.py map, 2026-12-03)
RUNS = {".la": (0x7EBF25D8, 0x7EBF2600), ".lb": (0x7EBF3B94, 0x7EBF3BAD), ".lc": (0x7EBF2F2C, 0x7EBF2F40),
        ".ld": (0x7EBF2FED, 0x7EBF3000), ".le": (0x7EBF29EF, 0x7EBF2A00), ".lg": (0x7EBF3B00, 0x7EBF3B10),
        ".lf": (0x7EBF10EC, 0x7EBF10FC), ".lh": (0x7EBF2F12, 0x7EBF2F20), ".lk": (0x7EBF2954, 0x7EBF2960)}
WHAT = {".la": "LATCH (entry: the key is down and this press is not handled yet)", ".lb": "CUR (the mode dial state now)",
        ".ld": "LEAVE (the shooting mode of the settings from before)", ".lc": "ENTER (only from P, A, S, M)",
        ".le": "EN2 (the guard: the Myset holds settings)", ".lk": "SET (the GUI's flag)", ".lg": "SETB (setModeDialState, first part)",
        ".lh": "SETC (setModeDialState's call and the mode-dial-change handling)", ".lf": "MARK (the function is active until the release)"}
SYMBOLS = ("LATCH", "CUR", "LEAVE", "ENTER", "EN2", "SET", "SETB", "SETC", "MARK")


def base_image(specs):
    blk = bytearray(parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload)
    stock = bytes(blk)
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            if isinstance(op, BytesOp) and op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    return bytes(blk), stock


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, stock = base_image(build["specs"])
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731
    ops = []

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new, note
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    asm = open(os.path.join(HERE, "latch.s")).read()
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    args += ["--section-start=%s=%#x" % (k, v[0]) for k, v in RUNS.items()]
    s, o, e, sb = (os.path.join(work, "latch." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % RUNS[".la"][0], "-o", e, o)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    total = 0
    for nm, (lo, hi) in RUNS.items():
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        b = open(sb, "rb").read()
        assert lo + len(b) <= hi, "%s: %d B, %d free" % (nm, len(b), hi - lo)
        assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "%s is in use" % nm   # no spec of the build writes there
        op(lo, b, "code: %s (%d B at 0x%08X, %d B free after)" % (WHAT[nm], len(b), lo, hi - lo - len(b)))
        total += len(b)
        print("%s: %d B, %d free" % (nm, len(b), hi - lo - len(b)))

    # the Fn dispatcher's table: the four Myset codes go to LATCH
    for c in CODES:
        hit = [FN_TABLE + 8 * i for i in range(FN_SLOTS) if struct.unpack("<I", get(FN_TABLE + 8 * i, 4))[0] == c - 21]
        assert len(hit) == 1, c
        op(hit[0] + 4, struct.pack("<I", syms["LATCH"]), "Fn dispatcher table 0x%08X, code %d (Myset%d): the stock stub "
           "0x%08X (while the key is down: load, and restore at the release) -> LATCH 0x%08X (a press latches, the next "
           "press goes back)" % (FN_TABLE, c, c - 2262, STUB, syms["LATCH"]), struct.pack("<I", STUB))
    # the start checks: MODE_MY_MODE refuses the function while the mode dial state is a Myset, so the second press
    # would never arrive. Its place in the four lists takes a check the list already has.
    for i in range(25):
        code, lst, n = struct.unpack("<IIB", get(JUDGES + 12 * i, 9))
        if code in CODES:
            j = list(get(lst, n))
            assert j.count(MY_MODE) == 1 and AF_JUDGE in j, j
            op(lst + j.index(MY_MODE), bytes([AF_JUDGE]), "start checks of code %d, list 0x%08X %s: check %d "
               "(MODE_MY_MODE_JUDGE 0x7ECD1BE9: not while the mode dial state is a Myset) -> %d, which the list "
               "already has" % (code, lst, j, MY_MODE, AF_JUDGE), bytes([MY_MODE]))
    # the help of the twelve list records: the stock texts say 'Shooting with My1 while pushing Fn button'
    for first, name, helps in LISTS:
        for k in range(4):
            rec = first + 16 * k
            assert struct.unpack("<8H", get(rec, 16)) == (helps[k], 513, LABELS[k], 0, 0, 50 + k, CODES[k], 0), hex(rec)
            op(rec, struct.pack("<H", NAMES[k]), "%s, record of Myset%d: help text %d ('Shooting with ... while pushing "
               "... button') -> %d, the entry's name" % (name, k + 1, helps[k], NAMES[k]), struct.pack("<H", helps[k]))

    out = os.path.join(ROOT, "data", "specs", NAME + ".json")
    json.dump({
        "name": NAME,
        "description": "Myset latch, a candidate (experiments/2026-12-04-myset-latch/NOTES.md). The button functions "
        "Myset1-4 (codes 2263-2266; Fn Function, ◉ Function and L-Fn Function) change from 'while the button is down' "
        "to a latch: in P, A, S or M a press sets the mode dial state to that Myset (API 16-19), which the stock "
        "firmware handles as the E-P5's Mode Dial Function does (badge My1, the Myset's shooting mode and settings, "
        "kept at power-off); a press in that state sets the shooting mode of the settings from before (setting 43 of "
        "bank 0). A Myset without settings (flag setting 1004-1007 not 1) and a press in another mode do nothing. "
        "%d B of code in nine free runs of segment 2; the rest is data in place. Needs the specs of "
        "data/builds/%s.json before it." % (total, BASE_BUILD),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items()) if k in SYMBOLS},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops,", total, "B of code")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    build["what"] += ("; CANDIDATE, not camera-tested: the button functions Myset1 to Myset4 latch (a press loads the "
                      "Myset and it stays, the next press goes back) instead of working only while the button is held")
    build["specs"] = build["specs"] + ["data/specs/%s.json" % NAME]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
