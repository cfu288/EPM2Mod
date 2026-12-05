"""Write the second Myset button candidate (experiments/2026-12-05-myset-button-2/NOTES.md): one spec and the build
description.

    uv run python experiments/2026-12-05-myset-button-2/scripts/mkspec_button2.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. data/specs/myset-button-2.json goes after the specs of data/builds/snap-focus.json (the pinned build)
and takes the place of data/specs/myset-latch.json (the first candidate). It holds:
  1. the first candidate's code and data ops, byte for byte, without its twelve help-id ops;
  2. button2.s: GMD2 for the mode screen and FIX for the mode-change handler, with their two in-place call sites;
  3. the help text, written into every language blob of block 1 over the stock help texts it replaces.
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
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from blob import RUNTIME, Blob  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE_BUILD, FIRST, NAME = "snap-focus", "myset-latch", "myset-button-2"
LABEL = "2026.12.14"                             # this build's date on the Firmware screen
HELP = "Press to switch to this Myset.\r\nPress again to return."
HELP_IDS = (1104, 1105, 1113, 1114, 511, 512, 513, 514, 1437, 1438, 1439, 1440)   # Fn, ◉, L-Fn: Myset1-4 each
# free runs of segment 2, area 0x7EBF1090-0x7EBF3BAD (scripts/freeruns.py on the first candidate); code of the pinned
# build and of the first candidate runs in this area on the camera
RUNS = {".ga": (0x7EBF1F04, 0x7EBF1F28), ".ge": (0x7EBF34F2, 0x7EBF3500), ".fa": (0x7EBF2F3C, 0x7EBF2F6C),
        ".fb": (0x7EBF280A, 0x7EBF2814), ".fc": (0x7EBF28D6, 0x7EBF28E0), ".fd": (0x7EBF25F5, 0x7EBF2600)}
WHAT = {".ga": "GMD2 and PREV (the mode dial state for the mode screen: with a Myset on, the shooting mode from before)",
        ".ge": "FIX (entry: a Myset is on and no button is set to it -> leave it)", ".fa": "FIXA (the test of the ten button settings 47-56)",
        ".fb": "FIXB (the GUI's flag)", ".fc": "FIXC (CameraCommon)", ".fd": "FIXD (setModeDialState)"}
# in-place call sites in segment 3: address, the stock bytes, what
SITES = {".s1": (0x7EDFDA52, "f004fcded0e0007ff82544f0f1", "the mode screen's open routine 0x7EDFDA2A: `mov (a0),a1; mov "
                 "0x7F00E0D0,a2; mov (68,a1),a1; calls (a1)` (getModeDialState) -> `mov 0x7F00E0D0,a2; call GMD2`"),
         ".s2": (0x7ECD5334, "ddea0f0100300c", "the mode-change handler 0x7ECD5270: the log call `call 0x7ECE631E` "
                 "('isEndingServiceSubAppMdlEndService == false') before the read of the mode-dial flag -> `call FIX`")}
SYMBOLS = ("GMD2", "PREV", "FIX", "FIXA", "FIXB", "FIXC", "FIXD")


def base_blocks(specs):
    """Return blocks 0 and 1 of the stock firmware with the BytesOps of `specs` applied, and stock block 0."""
    blocks = [bytearray(b.payload) for b in parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[:2]]
    stock0 = bytes(blocks[0])
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block < 2:
                assert bytes(blocks[op.block][op.offset:op.offset + len(op.expect)]) == op.expect, s
                blocks[op.block][op.offset:op.offset + len(op.new)] = op.new
    return bytes(blocks[0]), bytes(blocks[1]), stock0


def help_ops(b1):
    """The help text in every language blob: written over a run of the stock help texts, and the twelve ids point at it."""
    ops, new = [], HELP.encode("utf-16-le") + b"\0\0"
    for entry in range(1, 35):
        blob = Blob(b1, entry)
        slots = sorted((blob.offset(t), 2 * len(blob.text(t)) + 2) for t in HELP_IDS)
        lo, hi = slots[0][0], slots[0][0] + slots[0][1]          # the first run of adjacent texts that is long enough
        for off, n in slots[1:]:
            if hi - lo >= len(new):
                break
            lo, hi = (lo, off + n) if off == hi else (off, off + n)
        assert hi - lo >= len(new), blob.code
        at = RUNTIME + lo - blob.head
        for t, p in enumerate(blob.pointers):                    # no other id reads the bytes that change
            assert t in HELP_IDS or not at <= p < at + len(new), (blob.code, t)
        ops.append({"type": "bytes", "block": 1, "offset": "0x%X" % lo, "expect": b1[lo:lo + len(new)].hex(), "new": new.hex(),
                    "_note": "language %s: the help text %r over the stock help texts at this place" % (blob.code, HELP)})
        ids = sorted(HELP_IDS)
        while ids:                                               # one op per run of neighbouring ids
            n = 1
            while n < len(ids) and ids[n] == ids[0] + n:
                n += 1
            off = blob.array + 4 * ids[0]
            ops.append({"type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off:off + 4 * n].hex(),
                        "new": (struct.pack("<I", at) * n).hex(),
                        "_note": "language %s: the pointers of the help ids %d-%d -> the text above" % (blob.code, ids[0], ids[n - 1])})
            ids = ids[n:]
    return ops


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, b1, stock = base_blocks(build["specs"])
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731

    # 1. the first candidate, without the help ids (its help was the entry's name; the stock ids come back)
    first = json.load(open(os.path.join(ROOT, "data", "specs", FIRST + ".json")))
    ops = [o for o in first["ops"] if "help text" not in o["_note"]]
    assert len(first["ops"]) - len(ops) == 12
    taken = set()
    for o in ops:
        a, n = int(o["_addr"], 16), len(o["new"]) // 2
        assert get(a, n).hex() == o["expect"], o["_addr"]
        taken.update(range(a, a + n))
        o["_note"] = "first candidate (%s): %s" % (FIRST, o["_note"])
    first_code = sum(len(o["new"]) // 2 for o in ops if "code:" in o["_note"])

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new and not taken & set(range(addr, addr + len(new))), note
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    # 2. the added code
    asm = open(os.path.join(HERE, "button2.s")).read()
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    args += ["--section-start=%s=%#x" % (k, v[0]) for k, v in list(RUNS.items()) + list(SITES.items())]
    s, o, e, sb = (os.path.join(work, "button2." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % RUNS[".ge"][0], "-o", e, o)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    total = 0
    for nm, (lo, hi) in RUNS.items():
        b = section(nm)
        assert lo + len(b) <= hi, "%s: %d B, %d free" % (nm, len(b), hi - lo)
        assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "%s is in use" % nm   # no spec of the build writes there
        op(lo, b, "code: %s (%d B at 0x%08X, %d B free after)" % (WHAT[nm], len(b), lo, hi - lo - len(b)))
        total += len(b)
        print("%s: %d B, %d free" % (nm, len(b), hi - lo - len(b)))
    for nm, (at, was, what) in SITES.items():
        b = section(nm)
        assert len(b) == len(was) // 2, (nm, len(b))
        op(at, b, "%s (%d B in place)" % (what, len(b)), bytes.fromhex(was))
    hits = L.branch_targets_inside([(at, len(was) // 2) for at, was, _ in SITES.values()], blk, work)
    assert not hits, hits

    # 3. the help text
    texts = help_ops(b1)
    ops += texts

    out = os.path.join(ROOT, "data", "specs", NAME + ".json")
    json.dump({
        "name": NAME,
        "description": "Myset button, second candidate (experiments/2026-12-05-myset-button-2/NOTES.md). It takes the "
        "place of data/specs/%s.json and holds that spec's code and data byte for byte (a button set to Myset1-4 "
        "switches to the Myset with one press and back with the next; %d B in nine free runs of segment 2), without its "
        "help-id ops. Added: (1) the mode screen that MENU opens asks GMD2 for the mode dial state, which with a Myset on "
        "is the shooting mode from before, so the screen has its entries and OK leaves the Myset by stock code; (2) FIX, "
        "called from the mode-change handler of the shooting state (at the start, at each return to live view and at a "
        "function-key press) in place of a log call: when a Myset is on and none of the ten button settings 47-56 holds "
        "its function, it sets the mode dial state to the shooting mode from before and the GUI's flag, and the stock "
        "handler leaves the Myset; (3) the help text %r in every language blob of block 1, over the stock help texts of "
        "the twelve entries, whose ids all point at it. %d B of new code in six free runs of segment 2, 20 B in place "
        "in segment 3. No hook in segment 1 or the kernel range. Needs the specs of data/builds/%s.json before it."
        % (FIRST, first_code, HELP, total, BASE_BUILD),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_symbols": {**first["_symbols"], **{k: "0x%08X" % v for k, v in sorted(syms.items()) if k in SYMBOLS}},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops:", first_code, "+", total, "B of code,", len(texts), "text ops")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["what"] = build["what"].replace(build["label"], LABEL) + (
        "; CANDIDATE, not camera-tested: Myset button: a button set to Myset1 to Myset4 switches to that Myset with one "
        "press and back with the next, instead of working only while it is held; the screen that MENU opens can leave a "
        "Myset, and a Myset is left when no button is set to it")
    build["label"] = LABEL
    build["specs"] = build["specs"] + ["data/specs/%s.json" % NAME]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
