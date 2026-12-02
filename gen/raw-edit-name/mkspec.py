"""Write data/specs/raw-edit-film-name.json: a JPEG made with RAW Data Edit records the name of the film simulation it
is developed with in EXIF ImageDescription, as a photo taken with it does.

    uv run python gen/raw-edit-name/mkspec.py WORKDIR

rawname.s is assembled into the free run of reclaim-space row 2 after ART BKT's code. Ops:
  1. the code (RAWNAME, RN_FILL);
  2. 0x7E9420CD in play_exif_get_default_raw 0x7E941BC6: `call 0x7E941B1A,[d2,d3,a2,a3],20` -> `jmp RAWNAME`.
FILMNAME and its point after the setting read (FN_PM) are card-looks' code; they are found by their bytes in the
specs of its base, because their address moves with the loader's versions (a fixed address crashed ART BKT,
camera log 2026-11-21-films-start-texts-artbkt). Design: experiments/2026-12-01-raw-edit-film-name/design.md.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import disasm, oetool  # noqa: E402,E401

SPEC = "raw-edit-film-name"
BASE = 0x7E421020
STOCK = "firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN"
AREA, AREA_END = 0x7EBB2F00, 0x7EBB2FEC    # the end of reclaim-space row 2's free run; raw-edit-art-bkt-3's code
# ends at 0x7EBB2D18, and main() checks that no other spec of the build changes these bytes
HOOK, HOOK_STOCK = 0x7E9420CD, "cd4dfaf014"   # call 0x7E941B1A,[d2,d3,a2,a3],20
BACK_STOCK = "244610f17c"                     # 0x7E9420D2: mov 4166,a0; add a3,a0
EXIF_DESC = 0x605BAEC0                        # the EXIF template's ImageDescription (template 0x605BA918 + 0x5A8)
PRM_GET = 0x7E457C75
EXIF_PRM = 0x7E941B1A                         # play_exif_get_exif_prm: the source RAW's tags by the table 0x7EBB8FCC
FILMNAME_HEAD = bytes.fromhex("cff0f8fef4fccc81940000")  # movm [d2,d3,a2,a3],(sp); add -12,sp; mov 0x9481,d0


def base_specs():
    """The other spec files of data/builds/raw-edit-film-name-2.json (its base, the camera-tested light-box-dial)."""
    specs = json.load(open(os.path.join(ROOT, "data", "builds", "raw-edit-film-name-2.json")))["specs"]
    return [s for s in specs if s != "data/specs/%s.json" % SPEC]


def find_filmname():
    """(FILMNAME, FN_PM, the op's bytes): FILMNAME is the one place in the base specs' block-0 ops that starts with
    FILMNAME_HEAD; FN_PM is the instruction after its call of prm_get."""
    hits = []
    for path in base_specs():
        for op in json.load(open(os.path.join(ROOT, path)))["ops"]:
            new = bytes.fromhex(op["new"])
            i = new.find(FILMNAME_HEAD)
            if op.get("block", 0) == 0 and i >= 0:
                hits.append((BASE + int(op["offset"], 16) + i, new[i:i + 64]))
    assert len(hits) == 1, "FILMNAME found %d times" % len(hits)
    addr, code = hits[0]
    lst = objdump(code, addr)
    rows = [(int(a, 16), t) for a, t in re.findall(r"^\s*([0-9a-f]+):\t(?:[0-9a-f]{2} )+\s*\t(.*)$", lst, re.M)]
    k = next(i for i, (_, t) in enumerate(rows) if t.startswith("call") and "0x%08x" % PRM_GET in t)
    return addr, rows[k + 1][0]


def objdump(code, addr):
    """objdump's listing of code at addr."""
    path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "rawname-%d.bin" % os.getpid())
    open(path, "wb").write(code)
    try:
        return subprocess.check_output([disasm.objdump_path(), "-D", "-b", "binary", "-m", "am33-2", "-EL",
                                        "--adjust-vma=%#x" % addr, path], text=True)
    finally:
        os.unlink(path)


def asm(work, name, src, addr, ext):
    """Assemble src at addr with the symbols ext (name -> address): (bytes, symbols). Jump and call targets must be
    symbols: the assembler leaves a numeric target's displacement unrelocated."""
    bindir = os.path.dirname(disasm.objdump_path())
    s, o, elf, out = (os.path.join(work, name + x) for x in (".s", ".o", ".elf", ".bin"))
    open(s, "w").write(src)
    subprocess.check_call([bindir + "/mn10300-elf-as", "-o", o, s])
    subprocess.check_call([bindir + "/mn10300-elf-ld", "-Ttext=%#x" % addr, *("--defsym=%s=%#x" % kv for kv in ext.items()),
                           "-o", elf, o])
    subprocess.check_call([bindir + "/mn10300-elf-objcopy", "-O", "binary", elf, out])
    syms = {}
    for line in subprocess.check_output([bindir + "/mn10300-elf-nm", elf], text=True).splitlines():
        v, kind, n = line.split()
        if kind != "A":
            syms[n] = int(v, 16)
    return open(out, "rb").read(), syms


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    raw = open(os.path.join(ROOT, STOCK), "rb").read()
    b0 = oetool.parse(raw)[0][0]["payload"]

    def stock(addr, n):
        return b0[addr - BASE:addr - BASE + n]

    filmname, fn_pm = find_filmname()
    src = open(os.path.join(HERE, "rawname.s")).read() % {"desc": EXIF_DESC}
    ext = {"EXIF_PRM": EXIF_PRM, "BACK": HOOK + 5, "FILMNAME": filmname, "FN_PM": fn_pm}
    code, syms = asm(work, "rawname", src, AREA, ext)
    assert AREA + len(code) <= AREA_END, "%d bytes do not fit in %d" % (len(code), AREA_END - AREA)
    hook, _ = asm(work, "hook", ".text\n.global _start\n_start:\n    jmp RAWNAME\n", HOOK, {"RAWNAME": syms["RAWNAME"]})

    assert stock(HOOK, 5).hex() == HOOK_STOCK and stock(HOOK + 5, 5).hex() == BACK_STOCK
    assert len(hook) == 5 and hook[0] == 0xDC, hook.hex()
    # every transfer lands where it should (a numeric target would have been assembled unrelocated)
    targets = {int(t, 16) for t in re.findall(r"\t(?:call|calls|jmp)\t0x([0-9a-f]+)", objdump(code, AREA))}
    assert targets == {EXIF_PRM, syms["RN_FILL"], filmname, HOOK + 5, fn_pm}, sorted(map(hex, targets))
    assert re.search(r"\tjmp\t0x%08x" % syms["RAWNAME"], objdump(hook, HOOK)), objdump(hook, HOOK)
    for path in base_specs():                 # no other spec of the build changes these bytes
        for op in json.load(open(os.path.join(ROOT, path)))["ops"]:
            a, n = BASE + int(op["offset"], 16), len(bytes.fromhex(op["new"]))
            if op.get("block", 0) == 0:
                for lo, hi in ((AREA, AREA + len(code)), (HOOK, HOOK + 5)):
                    assert not (a < hi and a + n > lo), (path, hex(a))

    def op(addr, new, note):
        return {"type": "bytes", "block": 0, "offset": "%#x" % (addr - BASE), "expect": stock(addr, len(new)).hex(),
                "new": new.hex(), "_addr": "%#X" % addr, "_note": note}

    spec = {
        "name": SPEC,
        "description": "RAW Data Edit records the film simulation it develops with: after the edit copies the source "
                       "RAW's tags (ImageDescription too), RAWNAME writes the name for the work area's Picture Mode value "
                       "(+0x405F) with card-looks' FILMNAME lookup, then puts the template back to the selected Picture "
                       "Mode's name. See experiments/2026-12-01-raw-edit-film-name/design.md.",
        "base": STOCK, "base_sha256": hashlib.sha256(raw).hexdigest(),
        "_symbols": {"RAWNAME": "%#X" % syms["RAWNAME"], "RN_FILL": "%#X" % syms["RN_FILL"],
                     "FILMNAME": "%#X" % filmname, "FN_PM": "%#X" % fn_pm},
        "ops": [
            op(AREA, code, "new code, %d B of %d (reclaim-space row 2, segment 2, after ART BKT's free run start)"
               % (len(code), AREA_END - AREA)),
            op(HOOK, hook, "play_exif_get_default_raw 0x7E941BC6: the call of play_exif_get_exif_prm 0x7E941B1A (the "
               "source RAW's tags) -> jmp RAWNAME, which makes that call and comes back at 0x7E9420D2"),
        ],
    }
    p = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    with open(p, "w") as f:
        json.dump(spec, f, indent=1)
        f.write("\n")
    print("wrote %s: %d B at %#x; FILMNAME %#x, FN_PM %#x" % (os.path.relpath(p, ROOT), len(code), AREA, filmname, fn_pm))


if __name__ == "__main__":
    main()
