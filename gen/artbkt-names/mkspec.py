"""Write data/specs/artbkt-names.json, its log dictionary data/logdict/events-BUILDID.json and the build description
data/builds/artbkt-names.json: with ART BKT while shooting, each JPEG records the name of the film simulation it is
developed with in EXIF ImageDescription, as a single photo and RAW Data Edit do.

    uv run python gen/artbkt-names/mkspec.py WORKDIR

Cause (experiments/2026-12-07-artbkt-capture-names/NOTES.md): the take copies the EXIF template once per shutter press,
with the selected Picture Mode's name, and the bracket frame copy 0x7E71099C (segment 1) changes only the take's
Picture Mode value (+0x405F) for each frame. bktname.s runs FILMNAME's lookup on that value and writes the frame's
name, or Olympus's text, into the take's ImageDescription (+0x5A8). Ops:
  1. the code, in segment 1 (the hooked function is early-loaded: docs/dev/load-order.md), in place of the exp shell's
     help printer 0x7E69E299;
  2. the printer's one call, from the exp shell 0x7E69C4A7, made 5 nops;
  3. 0x7E710A13 in 0x7E71099C, the frame's last field: `jmp BKNAME` and 4 nops;
  4. the build id of the dictionary in the log's block header.
The base is data/builds/iso-low-4.json (the pinned build). FILMNAME's slot table, store and store flag are read from
its code in the base, because they move with the loader's versions.
"""

import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

SPEC, NAME, BASE_BUILD, LABEL = "artbkt-names", "artbkt-names", "iso-low-4", "2026.12.25"
NOTES = "experiments/2026-12-07-artbkt-capture-names/NOTES.md"
BASE_DICT = "events-3ad11fb97713be8b.json"           # the dictionary of iso-low-4
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)                     # log-menu's flush task: the block header's build id is in its code
AREA = (0x7E69E299, 0x7E69E386)                      # the exp shell's help printer for `exp movie aeprm` (237 B)
CALLER = (0x7E69C4A7, "cdf21d0004")                  # its one call: `call 0x7E69E299,[],4` in the exp shell 0x7E69C056
HOOK = (0x7E710A13, "f84111fa50f842ca11")            # movbu (17,a1),d0; movbu d0,(17144,a0); bra 0x7E710A2B
FILL = 0x7E70B0F6                                    # the text copy FILMNAME and the boot use (dst, src, length, pad)
OLYTEXT = 0x7E8517C2                                 # "OLYMPUS DIGITAL CAMERA", NUL
LP = (0x7E69ED17, "dc1aa8e2ff")                      # `jmp log_put` (iso-low-play's 5 bytes in segment 1)
FILMNAME_HEAD = bytes.fromhex("cff0f8fef4fccc81940000")  # movm [d2,d3,a2,a3],(sp); add -12,sp; mov 0x9481,d0
EVENTS = [
    {"id": 1283, "name": "bkt_name", "level": "info",
     "doc": "ART BKT while shooting: the bracket frame copy 0x7E71099C gave a frame its Picture Mode, and the take's "
     "ImageDescription was written for it. frame.index = the frame's place in the bracket's list (0 = the current "
     "Picture Mode, then the entries that are On, in menu order); frame.value = its Picture Mode value (100-118 ART "
     "values); frame.entry = its ART entry 0-11 (ART 1 to ART 12), 255 = none; frame.named = 1 when a film "
     "simulation's name was written, 0 for Olympus's text. text = bytes 0-3 of the ImageDescription written (ASCII, "
     "little endian); bkt_name_text follows",
     "args": [{"name": "frame", "format": "hex", "fields": [
         {"name": "index", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "value", "shift": 8, "bits": 8, "format": "dec"},
         {"name": "entry", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "named", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "text", "format": "hex"}]},
    {"id": 1284, "name": "bkt_name_text", "level": "info",
     "doc": "The second record of bkt_name: bytes 4-7 and 8-11 of the ImageDescription written (ASCII, little endian)",
     "args": [{"name": "text4", "format": "hex"}, {"name": "text8", "format": "hex"}]},
]
WHAT = ("; with ART BKT while shooting, each JPEG records the name of the film simulation it is developed with, and "
        "with Debug Log On the log records each frame's entry and the name written")


def base_block(specs):
    """Block 0 of the stock firmware with the ops of `specs` applied, and stock block 0."""
    blk = bytearray(parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload)
    stock = bytes(blk)
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    return bytes(blk), stock


def filmname(blk):
    """(slot table, store flag address, store address) from FILMNAME's code: the one place that starts with
    FILMNAME_HEAD."""
    i = blk.find(FILMNAME_HEAD)
    assert i >= 0 and blk.find(FILMNAME_HEAD, i + 1) < 0
    path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "bktname-%d.bin" % os.getpid())
    open(path, "wb").write(blk[i:i + 140])
    try:
        lst = L.run(L.BIN + "/mn10300-elf-objdump", "-D", "-b", "binary", "-m", "am33-2", "-EL",
                    "--adjust-vma=%#x" % (L.BASE + i), path)
    finally:
        os.unlink(path)
    imm = [v for v in (int(x) & 0xFFFFFFFF for x in re.findall(r"\tmov\t(-?\d+),a[02]", lst)) if v > 0xFFFF]
    flag = re.findall(r"\tmovbu\t\(0x([0-9a-f]{8})\),d0", lst)
    assert len(imm) >= 2 and len(flag) == 1, lst
    slots, store = imm[0], imm[1]
    table = blk[slots - L.BASE:slots - L.BASE + 19]
    assert table[0] == 0 and table[4] == 0xFF and store == 0x603F8000, (table.hex(), hex(store))
    return table, int(flag[0], 16), store


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, stock = base_block(build["specs"])

    def get(a, n):
        return blk[a - L.BASE:a - L.BASE + n]

    lo, hi = AREA
    assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "the printer's bytes are in use"
    assert get(hi - 3, 3).hex() == "df0004", "the printer ends with ret [],4"
    for a, b in (CALLER, HOOK, LP):
        assert get(a, len(b) // 2).hex() == b, hex(a)
    assert get(OLYTEXT, 23) == b"OLYMPUS DIGITAL CAMERA\0"
    hits = L.branch_targets_inside([(lo, hi - lo), (HOOK[0], len(HOOK[1]) // 2)], blk, work)
    assert not hits, hits
    slots, storeok, store = filmname(blk)

    d = json.load(open(os.path.join(ROOT, "data", "logdict", BASE_DICT)))
    assert L.build_id(d["events"]).hex() == BASE_DICT[7:23]
    events = d["events"] + [dict(copy.deepcopy(e), spec=SPEC, feature="films") for e in EVENTS]
    assert len({e["id"] for e in events}) == len(events)
    bid = L.build_id(events)
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    d["note"] = ("The dictionary of data/builds/%s.json: the events of %s and bkt_name, bkt_name_text of "
                 "data/specs/%s.json (%s). Written by gen/artbkt-names/mkspec.py." % (NAME, BASE_DICT, SPEC, NOTES))
    d["events"] = events
    with open(out, "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
        f.write("\n")

    src = open(os.path.join(HERE, "bktname.s")).read() % {
        "storeok": storeok, "store": store, "ev_frame": EVENTS[0]["id"], "ev_text": EVENTS[1]["id"],
        "slots": ",".join("%#x" % b for b in slots)}
    s, o, e, b = (os.path.join(work, "bktname." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(src)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    ext = {"FILL": FILL, "OLYTEXT": OLYTEXT, "EMPTY": OLYTEXT + 22, "LP": LP[0]}
    L.run(L.BIN + "/mn10300-elf-ld", "-Ttext=%#x" % lo, *("--defsym=%s=%#x" % kv for kv in ext.items()), "-o", e, o)
    L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", ".text", e, b)
    code = open(b, "rb").read()
    assert len(code) <= hi - lo, "%d B do not fit in %d" % (len(code), hi - lo)
    lst = L.run(L.BIN + "/mn10300-elf-objdump", "-d", e)
    targets = {int(t, 16) for t in re.findall(r"\t(?:call|calls|jmp)\s+(?:0x)?([0-9a-f]{8})\b", lst)}
    assert targets == {FILL, LP[0]}, sorted(map(hex, targets))
    # the hook: jmp BKNAME (5 B, pc-relative) and 4 nops
    rel = (lo - HOOK[0]) & 0xFFFFFFFF
    hook = b"\xdc" + rel.to_bytes(4, "little") + b"\xcb" * 4

    ops = []

    def op(addr, new, note):
        old = get(addr, len(new))
        assert old != new, note
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    op(lo, code, "code: BKNAME (events bkt_name, bkt_name_text), %d B of %d in segment 1, in place of the exp shell's "
       "help printer 0x7E69E299 (`exp movie aeprm` with no argument; its one call is made nops below)"
       % (len(code), hi - lo))
    op(CALLER[0], b"\xcb" * 5, "the exp shell 0x7E69C056: `call 0x7E69E299,[],4` -> 5 nops (the help text of a "
       "debug shell command; the printer's bytes hold BKNAME now)")
    op(HOOK[0], hook, "the bracket frame copy 0x7E71099C, its frame's last field: `movbu (17,a1),d0; movbu "
       "d0,(17144,a0); bra 0x7E710A2B` -> `jmp BKNAME` and 4 nops; BKNAME makes the two moves, writes the frame's "
       "ImageDescription and returns for the function")
    old_id = bytes.fromhex(BASE_DICT[7:23])
    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= L.BASE + i < FLUSH[1], half
        op(L.BASE + i + 2, bid[half:half + 4], "flush task, block header: build id bytes %d-%d %s -> %s "
           "(data/logdict/events-%s.json)" % (half, half + 3, old_id[half:half + 4].hex(), bid[half:half + 4].hex(),
                                              bid.hex()))
    p = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    with open(p, "w") as f:
        json.dump({
            "name": SPEC,
            "description": "ART BKT while shooting: each JPEG records the name of the film simulation it is developed "
            "with (EXIF ImageDescription), and an Olympus art filter frame Olympus's text, as a single photo does. "
            "The bracket frame copy 0x7E71099C (segment 1) gives each frame its Picture Mode value (+0x405F) but left "
            "the take's ImageDescription (+0x5A8) at the selected Picture Mode's name; BKNAME (segment 1, %d B) runs "
            "card-looks' FILMNAME lookup on the frame's value and writes the name there. Events bkt_name, "
            "bkt_name_text; the build id %s of data/logdict/events-%s.json in the log's block header. See %s. Needs "
            "the specs of data/builds/%s.json before it." % (len(code), bid.hex(), bid.hex(), NOTES, BASE_BUILD),
            "base": L.STOCK,
            "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
            "_build_id": bid.hex(),
            "_symbols": {"BKNAME": "0x%08X" % lo, "SLOTS": "0x%08X" % (lo + len(code) - 19),
                         "STOREOK": "0x%08X" % storeok, "STORE": "0x%08X" % store},
            "ops": ops}, f, indent=1)
        f.write("\n")

    for key in ("sha256", "camera_tested", "first_code"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["what"] = build["what"].replace(build["label"], LABEL) + WHAT
    build["label"] = LABEL
    build["specs"] = build["specs"] + ["data/specs/%s.json" % SPEC]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    with open(bout, "w") as f:
        json.dump(build, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("wrote %s (%d B of code at %#x), %s, %s" % (os.path.relpath(p, ROOT), len(code), lo,
                                                      os.path.relpath(out, ROOT), os.path.relpath(bout, ROOT)))


if __name__ == "__main__":
    main()
