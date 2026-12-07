"""Write the fourth ISO LOW candidate (experiments/2026-12-04-iso-low/NOTES.md section 12): the spec
data/specs/iso-low-play.json, its log dictionary data/logdict/events-BUILDID.json and the build description
data/builds/iso-low-4.json.

    uv run python experiments/2026-12-04-iso-low/scripts/mkspec_iso_play.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. The spec goes after the specs of data/builds/iso-low.json, in place of data/specs/iso-low-log.json
(the spec of iso-low-2): a later spec cannot change the build id after it, because one byte of that id is the same
in iso-low-log's id and in the id before it, and the CLI refuses a change to a byte that an earlier spec keeps. It
holds:
  0. the five code and site ops of iso-low-log.json, copied byte for byte (the Debug Log's ISO events);
and of isoplay.s:
  1. PLAYISO in the bytes of the `sdk api` handler n27 (segment 2), and that handler's table word pointed at a
     stock `clr d0` / `retf`;
  2. the jump to it in the playback viewer (segment 3);
  3. the build id of the dictionary in the log's block header.
"""

import copy
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mkspec_iso_log as M  # noqa: E402

L, ROOT = M.L, M.ROOT
BASE_BUILD, NAME, SPEC, LABEL = "iso-low", "iso-low-4", "iso-low-play", "2026.12.21"
LOG_SPEC, LOG_BUILD = "iso-low-log", "iso-low-2"   # the spec whose ops are kept, and its build
BASE_DICT = "events-b4fbb8bacc5e9fcb.json"       # the dictionary of iso-low-2
NOTES = "experiments/2026-12-04-iso-low/NOTES.md"
TABLE, ENTRY = 0x7EBF8180, 501                   # the `sdk api` table (636 x 12 B) and n27's entry
AREA = (0x7E9B9BF4, 0x7E9B9C88)                  # n27 changeSize: one function, up to the next function's start
STUB = 0x7E611AE7                                # stock `clr d0; retf` (segment 1), as the space proof used for M06
SITE = (0x7ED0C5A4, "fabc0801a000c90500ca048002")
ALIASES = (0, 0x40000000, (0x402C0020 - L.BASE) & 0xFFFFFFFF, (0x402C0020 - L.BASE + 0x40000000) & 0xFFFFFFFF)
EVENT = {
    "id": 3077, "name": "iso_playback", "level": "info",
    "doc": "Playback information shows LOW in place of the ISO number: CPlaySingleFrame::showDispDetail_Entry "
    "0x7ED0C0FD chose the display state 3 for a photo with the camera's own details and the ISO number 100 (a LOW "
    "photo has 100). One record each time the viewer reads the photo's data. iso = the ISO number "
    "read; viewer = 1, playback information",
    "args": [{"name": "iso", "format": "dec"}, {"name": "viewer", "format": "dec"}]}
WHAT = ("; playback information shows ISO LOW for a photo taken at LOW, and with Debug Log On the log records "
        "each time it does")


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, stock = M.base_block(build["specs"])
    log_build = json.load(open(os.path.join(ROOT, "data", "builds", LOG_BUILD + ".json")))
    assert log_build["specs"] == build["specs"] + ["data/specs/%s.json" % LOG_SPEC]
    log_ops = json.load(open(os.path.join(ROOT, "data", "specs", LOG_SPEC + ".json")))["ops"]
    log_symbols = json.load(open(os.path.join(ROOT, "data", "specs", LOG_SPEC + ".json")))["_symbols"]
    kept, ids = log_ops[:-2], log_ops[-2:]
    assert all("build id" in o["_note"] for o in ids) and not any("build id" in o["_note"] for o in kept)
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731

    d = json.load(open(os.path.join(ROOT, "data", "logdict", BASE_DICT)))
    assert L.build_id(d["events"]).hex() == BASE_DICT[7:23]
    old_id = bytes.fromhex(ids[0]["expect"] + ids[1]["expect"])   # the id of the build before iso-low-log
    events = d["events"] + [dict(copy.deepcopy(EVENT), spec=SPEC, feature="iso")]
    assert len({e["id"] for e in events}) == len(events)
    bid = L.build_id(events)
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    d["note"] = ("The dictionary of data/builds/%s.json: the events of %s and iso_playback of data/specs/%s.json "
                 "(%s section 12). Written by scripts/mkspec_iso_play.py there." % (NAME, BASE_DICT, SPEC, NOTES))
    d["events"] = events
    json.dump(d, open(out, "w"), indent=1, ensure_ascii=False)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT))

    # The handler: stock bytes in the base build, and its table word is the one window into it (block 0, every byte
    # offset, the four aliases of tools/freespace.py).
    lo, hi = AREA
    word = TABLE + 12 * ENTRY + 8
    assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "the handler's bytes are in use"
    assert get(word, 4) == struct.pack("<I", lo) and get(STUB, 3) == bytes.fromhex("00de00")
    wins = []
    for a in range(lo, hi):
        for al in ALIASES:
            w, i = struct.pack("<I", (a + al) & 0xFFFFFFFF), -1
            while (i := blk.find(w, i + 1)) >= 0:
                wins.append((L.BASE + i, a, al))
    assert wins == [(word, lo, 0)], wins
    hits = L.branch_targets_inside([(lo, hi - lo), (SITE[0], len(SITE[1]) // 2)], blk, work)
    assert not hits, hits

    ops, log_put = [dict(o, _note="as data/specs/%s.json: %s" % (LOG_SPEC, o["_note"])) for o in kept], 0x7E4C9514
    for o in kept:                               # each kept op fits the base, and no new op touches its bytes
        a = L.BASE + int(o["offset"], 16)
        assert get(a, len(o["expect"]) // 2).hex() == o["expect"], o["_addr"]
        assert not (a < hi and lo < a + len(o["new"]) // 2) and not (a < SITE[0] + 13 and SITE[0] < a + len(o["new"]) // 2)
    at = [log_put + i for i in range(0x40) if get(log_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == log_put, at

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s" % (addr, old.hex())
        assert old != new, note
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    asm = ".equ EV_PLAY, %d\n" % EVENT["id"] + open(os.path.join(HERE, "isoplay.s")).read()
    s, o, e, sb = (os.path.join(work, "isoplay." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", "--defsym=log_put=%#x" % at[2], "--defsym=s_7ed0c5b1=0x7ed0c5b1",
          "--section-start=.pb=%#x" % lo, "--section-start=.site=%#x" % SITE[0], "-e", "%#x" % lo, "-o", e, o)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code, site = section(".pb"), section(".site")
    assert len(code) <= hi - lo and len(site) == len(SITE[1]) // 2, (len(code), len(site))
    print(".pb: %d B of %d, %d left" % (len(code), hi - lo, hi - lo - len(code)))
    op(lo, code, "code: PLAYISO, the ISO display state of playback information (0 Auto, 2 a number, 3 LOW for a "
       "photo with the camera's own details and the ISO number 100; the E-PL6 1.4 at 0x7ED0CA38 takes every number under 200) "
       "and the event iso_playback; in segment 2 in the bytes of the `sdk api` handler n27 changeSize "
       "(0x%08X-0x%08X, %d B, %d B left)" % (lo, hi, hi - lo, hi - lo - len(code)))
    op(word, struct.pack("<I", STUB), "`sdk api` table 0x7EBF8180, entry %d (n27 changeSize), handler word: "
       "0x%08X -> 0x%08X, a stock `clr d0` / `retf`: the shell command cannot enter the bytes above" % (ENTRY, lo, STUB),
       struct.pack("<I", lo))
    op(SITE[0], site, "CPlaySingleFrame::showDispDetail_Entry 0x7ED0C0FD (segment 3): `movhu (264,sp),d0; cmp 0,d0; "
       "bne +5; clr d0; bra +4; mov 2,d0` -> `jmp PLAYISO` and 8 nop; PLAYISO returns to 0x7ED0C5B1 (13 B in place)",
       bytes.fromhex(SITE[1]))
    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and M.FLUSH[0] <= L.BASE + i < M.FLUSH[1], half
        op(L.BASE + i + 2, bid[half:half + 4], "flush task, block header: build id bytes %d-%d %s -> %s "
           "(data/logdict/events-%s.json)" % (half, half + 3, old_id[half:half + 4].hex(), bid[half:half + 4].hex(), bid.hex()))

    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    json.dump({
        "name": SPEC,
        "description": "ISO LOW, fourth candidate (%s section 12). The Debug Log's ISO events of data/specs/"
        "iso-low-log.json, its five code and site ops byte for byte (section 9), and playback: playback information shows ISO LOW for a photo "
        "taken at LOW, where it showed ISO 100. The viewer CPlaySingleFrame::showDispDetail_Entry 0x7ED0C0FD "
        "(segment 3) gives the display state 3, which the overall panel already draws as ISO LOW, for a photo with "
        "the camera's own details and the ISO number 100 (the E-PL6 1.4 takes every number under 200); %d B of code in segment 2 in "
        "the bytes of the `sdk api` handler n27 (0x%08X), whose table word points at a stock stub. Event "
        "iso_playback; the build id %s of data/logdict/events-%s.json in the log's block header. The Rec View "
        "viewer 0x7ED9DF71 is not changed. Needs the specs of data/builds/%s.json before it."
        % (NOTES, len(code), lo, bid.hex(), bid.hex(), BASE_BUILD),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_symbols": dict(log_symbols, PLAYISO="0x%08X" % lo),
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["label"] = LABEL
    gain = ("the same sensor gain as ISO 200 with one stop more exposure", "one stop more exposure and a third of a "
            "stop more sensor gain than ISO 200 (as the E-P5 and E-PL6; camera-measured on iso-low-2)")
    assert log_build["what"].count(gain[0]) == 1
    build["what"] = log_build["what"].replace(log_build["label"], LABEL).replace(*gain) + WHAT
    build["specs"] = build["specs"] + ["data/specs/%s.json" % SPEC]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
