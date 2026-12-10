"""Give the console commands back: the spec console-restore and the test build myset-panel-8.

    uv run python gen/console-restore/mkspec.py

myset-panel-7 keeps code and data in console code: the exposure debug code of segment 1 (`exp movie aeprm`'s help,
the `exp still on` capture and its printer, the `exp still info` printers and their format strings), 38 `sdk api`
handlers (m01-m04, n13-n27, p13-p32, with the table words of m01-m08, n13-n27 and p13-p32 pointing at a stub) and the
first string of the `sdk` help list. This spec moves each of those pieces, unchanged, into string pools of segment 1
that nothing reads (tools/space-ledger/candidates.tsv, experiments/2026-12-09-exp-restore/NOTES.md section 3), fixes
every reference to them, and writes Olympus's bytes back where they were.

How a piece moves: the bytes of it that the build's specs cover are copied as built. A piece keeps its layout, so a jump inside it stays right. Each
constant transfer out of a piece (`call` and `jmp` with a 32-bit displacement: the generators use no shorter form
to leave a piece) and each transfer or 32-bit pointer from the build's other changed bytes into a piece is
recomputed. The built code is decoded from the start of each op of the build, as emulator/hookcheck.py does; a
decoded transfer counts only when its target is a function start of the firmware map (or, for a `jmp`, inside a
function: the way back from a hook), our own changed bytes, or a
piece. Every change is printed and checked again by decoding the result.

The capture `exp still on` arms is the function 0x7E69E86F, which exp_cal_still calls at 0x7E693E2E; the ISO LOW
log's ISOEXP sat at its entry. The call now goes to a short routine W that saves the argument registers, calls
ISOEXP at its new place, restores them and jumps to the capture.
"""

import bisect
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import BASE, image, spec  # noqa: E402  (gen/lss-menu)
import hookcheck  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "console-restore", "myset-panel-7", "myset-panel-8", "2027.01.11"

#: (first, end, new first, what): each piece moves as one block; the stock bytes between its parts stay out. The new first address keeps the old one's value mod 4.
PIECES = [
    (0x7E69E299, 0x7E69EEAF, 0x7E799451, "exp debug code: BKNAME, the ISO LOW log, lss-core, peaking-mf-2, "
     "stock-films' 16 B, snap-focus TXT and its text, myset-log-2, spot-core-2, myset-coverage"),
    (0x7E7DF7EC, 0x7E7DFAB4, 0x7E7D7350, "iso-low: the ISO menu numbers and picker items"),
    (0x7E9BA8A2, 0x7E9BB480, 0x7E813172, "card-runner-10, myset-panel-4's PANEL, card-looks-10's data"),
    (0x7E9B9BF4, 0x7E9B9C34, 0x7E813D50, "iso-low-play's PLAYISO"),
    (0x7E9B9564, 0x7E9B9AD6, 0x7E7CCD44, "custom-menu-rows-9's Custom Menu item table"),
    (0x7E9B845A, 0x7E9B86EC, 0x7E793D4E, "myset-modescreen-3's code and lists"),
    (0x7EBF1090, 0x7EBF109E, 0x7E813DB0, "stock-films-structure-4's BK21"),
    (0x7ECE627C, 0x7ECE6315, 0x7E7D8BF0, "myset-log-2's M_PRESS and M_FIX"),
    (0x7ECE6355, 0x7ECE6365, 0x7E7D8C8D, "myset-log-2's GETDIAL branch"),
    (0x7ECE638F, 0x7ECE63F2, 0x7E7D8CA3, "myset-log-2's M_CHANGED, M_FIXACT, M_RECALL, M_SAVE"),
    (0x7ECE64B3, 0x7ECE6567, 0x7E7D8D0B, "myset-log-2's MLOG, ROWS, GETDIAL"),
]
#: The bytes left in the exp area that are not pieces: in-place edits of stock code, given back as they are.
GIVE_BACK = [
    (0x7E69E299, 0x7E69EEAF, "the exposure module's debug code"),
    (0x7E7DF7EA, 0x7E7DFD18, "the format strings of `exp still info`"),
    (0x7E9A171D, 0x7E9BFA7E, "the `sdk api` handlers"),
    (0x7EBF8180, 0x7EBF8180 + 636 * 12, "the `sdk api` table"),
    (0x7EBF1090, 0x7EBF10A2, "the first string of the `sdk` help list (`sdk 1 dispHistory`)"),
    (0x7E69C4A7, 0x7E69C4AC, "the exp shell's call of the `exp movie aeprm` help (artbkt-names made it 5 nops)"),
    (0x7ECE627C, 0x7ECE6567, "the GUI's debug print code (myset-log-2 had turned its four prints off)"),
]
CAPTURE_SITE, CAPTURE, ISOEXP = 0x7E693E2E, 0x7E69E86F, 0x7E69E86F
W = 0x7E79A070                                    # in the file-callback pool, after the exp piece
POOLS = [(0x7E79944E, 0x7E79A16B), (0x7E7D734E, 0x7E7D7755), (0x7E813170, 0x7E813ED0), (0x7E7CCD44, 0x7E7CD2B8),
         (0x7E793D4B, 0x7E7940AC), (0x7E7D8BED, 0x7E7D8E54)]
ALIASES = (0, 0x40000000, (0x402C0020 - BASE) & 0xFFFFFFFF, (0x402C0020 - BASE + 0x40000000) & 0xFFFFFFFF)
LO, HI = BASE, 0x7F1A0FE0


def moved(a):
    """The address of a after the move."""
    for lo, hi, new, _ in PIECES:
        if lo <= a < hi:
            return a - lo + new
    return a


def piece_of(a):
    for i, (lo, hi, _, _) in enumerate(PIECES):
        if lo <= a < hi:
            return i
    return None


#: Pieces or parts of pieces that are data: nothing in them is decoded as code.
DATA = [(0x7E7DF7EC, 0x7E7DFAB4), (0x7E9B9564, 0x7E9B9AD6), (0x7E9BB3FF, 0x7E9BB480)]


def function_ranges():
    """(sorted starts, ends) of the functions of the firmware map: a transfer into one is code, not data."""
    rows = []
    with open(os.path.join(ROOT, "build", "map", "functions.tsv")) as fh:
        next(fh)
        for line in fh:
            f = line.split("\t")
            rows.append((int(f[0], 16), int(f[0], 16) + int(f[2])))
    rows.sort()
    return [r[0] for r in rows], [r[1] for r in rows]


def in_function(ranges, a):
    starts, ends = ranges
    i = bisect.bisect_right(starts, a) - 1
    return i >= 0 and a < ends[i]


def is_start(ranges, a):
    starts, _ = ranges
    i = bisect.bisect_left(starts, a)
    return i < len(starts) and starts[i] == a


def displacement(buf, at, insn, target):
    """Write the displacement of the transfer at insn (bytes at buf offset `at`) so that it reaches target."""
    op = buf[at]
    if op in (0xDD, 0xDC):
        buf[at + 1:at + 5] = struct.pack("<i", target - insn)
    elif op in (0xCD, 0xCC):
        d = target - insn
        assert -0x8000 <= d < 0x8000, "a 16-bit transfer at %#x cannot reach %#x" % (insn, target)
        buf[at + 1:at + 3] = struct.pack("<h", d)
    elif op == 0xFC and buf[at + 1] == 0xFF:
        buf[at + 2:at + 6] = struct.pack("<i", target - insn)
    else:
        raise AssertionError("a transfer at %#x has a form this tool does not move (%s)" % (insn, bytes(buf[at:at + 3]).hex()))


def main():
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    stock, _ = image([])
    p7, _ = image(desc["specs"])
    new = bytearray(p7)
    off = lambda a: a - BASE  # noqa: E731
    for lo, hi, n, what in PIECES:
        assert any(plo <= n and n + hi - lo <= phi for plo, phi in POOLS), "%s does not fit a pool" % what
        assert n % 4 == lo % 4, what
        assert stock[off(n):off(n + hi - lo)] == p7[off(n):off(n + hi - lo)], "the pool under %s is not stock" % what
    changed = [i for i in range(len(stock)) if stock[i] != p7[i]]
    changed_set = set(changed)
    in_give_back = lambda a: any(lo <= a < hi for lo, hi, _ in GIVE_BACK)  # noqa: E731
    # 1. the changed bytes of a given-back area that are not in a piece: in-place edits that go back
    edits = [BASE + i for i in changed if in_give_back(BASE + i) and piece_of(BASE + i) is None]
    for a in edits:
        if a - 1 not in edits:
            print("  in-place edit given back at %#x" % a)
    ops = []
    for p in desc["specs"]:
        for op in json.load(open(os.path.join(ROOT, p)))["ops"]:
            if op.get("block", 0) == 0 and op.get("type") == "bytes":
                lo = BASE + int(op["offset"], 16)
                ops.append((lo, lo + len(op["new"]) // 2))
    covered = set()                                        # every byte a spec of the build covers
    for lo, hi in ops:
        covered.update(range(lo, hi))
    # 2. copy the bytes of the pieces that the build covers (stock bytes between them stay out), then give the
    #    areas back
    for lo, hi, n, _ in PIECES:
        for a in range(lo, hi):
            if a in covered:
                new[off(a - lo + n)] = p7[off(a)]
    for lo, hi, _ in GIVE_BACK:
        new[off(lo):off(hi)] = stock[off(lo):off(hi)]
    # 3. transfers: decode the build's ops
    funcs = function_ranges()
    ours = lambda a: (a - BASE) in changed_set  # noqa: E731
    fixed = {}
    for lo, hi in sorted(set(ops)):
        for ia, mn, tgt in hookcheck.transfers(lo, bytes(p7[off(lo):off(hi)])):
            if not lo <= ia < hi or not LO <= tgt < HI:
                continue
            src, dst = piece_of(ia), piece_of(tgt)
            if src is None and dst is None or src is not None and src == dst:
                continue                                   # nothing moves, or both ends move together
            if any(lo <= ia < hi for lo, hi in DATA):
                continue                                   # data
            if not (is_start(funcs, tgt) or ours(tgt) or dst is not None or mn == "jmp" and in_function(funcs, tgt)):
                continue                                   # data decoded as code
            if src is None and in_give_back(ia):
                continue                                   # given back: stock bytes now
            fixed[moved(ia)] = (ia, mn, tgt, moved(tgt))
    for nia, (ia, mn, tgt, ntgt) in sorted(fixed.items()):
        displacement(new, off(nia), nia, ntgt)
        print("  %s at %#x -> %#x: now at %#x -> %#x" % (mn, ia, tgt, nia, ntgt))
    # 4. 32-bit pointers in our changed bytes and in the pieces
    words = set()
    for i in changed:
        for a in range(BASE + i - 3, BASE + i + 1):
            words.add(a)
    for lo, hi, _, _ in PIECES:
        words.update(a for a in range(lo, hi - 3) if a in covered)
    disp = set()
    for nia in fixed:
        disp.update(range(nia, nia + 7))
    ptrs = 0
    for a in sorted(words):
        if in_give_back(a) and piece_of(a) is None:
            continue
        w = struct.unpack_from("<I", p7, off(a))[0]
        for al in ALIASES:
            t = (w - al) & 0xFFFFFFFF
            if piece_of(t) is not None:
                na = moved(a)
                if na in disp:
                    continue
                struct.pack_into("<I", new, off(na), (moved(t) + al) & 0xFFFFFFFF)
                print("  pointer at %#x (now %#x): %#x -> %#x" % (a, na, t, moved(t)))
                ptrs += 1
    # 5. W and the call of the capture
    w_code = bytes.fromhex("cf08" "f8fefc" "dd00000000" "2008" "f8fe04" "ce08" "dc00000000")
    assert stock[off(W):off(W + len(w_code))] == p7[off(W):off(W + len(w_code))]
    new[off(W):off(W + len(w_code))] = w_code
    displacement(new, off(W + 5), W + 5, moved(ISOEXP))
    displacement(new, off(W + 17), W + 17, CAPTURE)
    assert stock[off(CAPTURE_SITE)] == 0xDD
    displacement(new, off(CAPTURE_SITE), CAPTURE_SITE, W)
    print("  W at %#x: saves d0, d1, a0, a1, calls ISOEXP at %#x, jumps to the capture %#x; exp_cal_still %#x calls W"
          % (W, moved(ISOEXP), CAPTURE, CAPTURE_SITE))
    # 6. check: decode every moved transfer again
    for nia, (ia, mn, tgt, ntgt) in fixed.items():
        got = hookcheck.transfers(nia, bytes(new[off(nia):off(nia) + 8]))
        assert got and got[0][0] == nia and got[0][2] == ntgt, (hex(nia), got)
    for lo, hi, _ in GIVE_BACK:
        for a in range(lo, hi):
            if new[off(a)] != stock[off(a)]:
                raise AssertionError("%#x in a given-back area is not stock" % a)
    # 7. the ops: every run where the result differs from the build
    out, n = [], len(new)
    diff = [j for j in range(n) if new[j] != p7[j]]
    runs = []
    for j in diff:
        if runs and j <= runs[-1][1] + 8:
            runs[-1][1] = j + 1
        else:
            runs.append([j, j + 1])
    for a, b in runs:
        lo = BASE + a
        what = next((w for plo, phi, _ in GIVE_BACK for w in [_] if plo <= lo < phi), None)
        piece = next((w for plo, phi, pn, w in PIECES if pn <= lo < pn + phi - plo), None)
        note = ("given back to Olympus: %s" % what) if what else ("moved here: %s" % piece) if piece else "a reference fixed"
        out.append({"type": "bytes", "block": 0, "offset": "0x%X" % a, "expect": p7[a:b].hex(), "new": bytes(new[a:b]).hex(),
                    "_addr": "0x%08X" % lo, "_note": note})
    spec(NAME, "Give the console commands back: the pieces of code and data that %s keeps in Olympus's console code "
         "(the exposure debug code and its strings, 38 `sdk api` handlers and their table words, the first `sdk` "
         "help string, the GUI's debug print code) move unchanged into string pools of segment 1 that nothing reads, every reference to them is "
         "fixed, and the console code is stock again. exp_cal_still's call of the `exp still on` capture runs the "
         "ISO LOW log first through a 22-byte routine W. Needs the specs of data/builds/%s.json before it. See "
         "gen/console-restore/mkspec.py and experiments/2026-12-09-exp-restore/NOTES.md." % (BASE_BUILD, BASE_BUILD), out)
    print("%d transfers and %d pointers fixed" % (len(fixed), ptrs))
    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; every console and `sdk api` command answers as on the stock camera: the code and data the "
                     "build kept in them moved to string pools of segment 1 that nothing reads (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    desc["first_code"] = True
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    # menu_differs stays the base build's: this spec changes no menu screen
    with open(os.path.join(ROOT, "data", "builds", BUILD + ".json"), "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json" % BUILD)


if __name__ == "__main__":
    main()
