"""Write the third Myset button candidate (experiments/2026-12-06-myset-coverage/NOTES.md): one spec and the build
description.

    uv run python experiments/2026-12-06-myset-coverage/scripts/mkspec_coverage.py

Research code. data/specs/myset-coverage.json goes after the specs of data/builds/myset-button-2.json. Data in place,
no code:
  1. Spot Hilight moves from setting 660 (which a menu recall of a Myset writes) to setting HILIGHT: the tag word of
     spot-core's TAGS table and the five places of spot-menu that name the setting;
  2. each setting of ADDED takes the place of a member id that no stock code names, in list A, list B and every
     per-mode bank list (lists.py), so a Myset stores it.
"""

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from lists import BASE, LIST_A, LIST_B, STOCK, Lists  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE_BUILD, NAME, SPEC = "myset-button-2", "myset-button-3", "myset-coverage"
LABEL = "2026.12.15"
OLD_HI, OLD_HI_TAG, HILIGHT, HILIGHT_TAG = 660, 0x9F91, 402, 0x6281
# (member id that leaves the lists, setting that takes its place, the row)
ADDED = ((542, 458, "Peaking"), (552, 653, "Lowest S/S Setting"), (620, 593, "Spot"), (622, HILIGHT, "Spot Hilight"),
         (571, 621, "Spot Shadow"), (641, 451, "Preset MF distance"))
# the places that name Spot Hilight's setting (gen/spot-core, gen/spot-menu): address, width, what
TAGS = 0x7E69EEA8
PAGE_REC = 0x7EFFD804            # page record of 594 (Spot Metering): +20 = its child list
HI_PLACES = ((0x7EFF0410 + 4, "sub-item row of page 594, Spot Hilight"), (0x7F00BCEC, "list descriptor of 584"),
             (0x7EFF4B60, "On/Off value record, Off"), (0x7EFF4B80, "On/Off value record, On"))


def main():
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    stock = bytes(parse(open(STOCK, "rb").read()).blocks[0].payload)
    blk = bytearray(stock)
    for s in build["specs"]:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    blk = bytes(blk)
    ops = []

    def word(addr, old, new, note):
        assert struct.unpack_from("<H", blk, addr - BASE)[0] == old, "0x%X: not %d" % (addr, old)
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - BASE), "expect": struct.pack("<H", old).hex(),
                    "new": struct.pack("<H", new).hex(), "_addr": "0x%08X" % addr, "_note": note})

    # 1. Spot Hilight: 660 -> HILIGHT
    word(TAGS + 2, OLD_HI_TAG, HILIGHT_TAG, "spot-core's TAGS table, the entry of Spot HI: prm tag 0x%04X (setting %d) -> "
         "0x%04X (setting %d)" % (OLD_HI_TAG, OLD_HI, HILIGHT_TAG, HILIGHT))
    kids = struct.unpack_from("<I", blk, PAGE_REC + 20 - BASE)[0]
    assert struct.unpack_from("<8I", blk, kids - BASE) == (198, 593, 584, 660, 659, 621, 0, 0), "child list of page 594"
    for addr, what in HI_PLACES + ((kids + 12, "child list of page 594, the entry of list 584"),):
        word(addr, OLD_HI, HILIGHT, "%s: setting %d -> %d" % (what, OLD_HI, HILIGHT))
    n_hi = len(ops)

    # 2. the lists
    for image, tag in ((stock, "stock"), (blk, "the base build")):     # no spec of the base build writes the lists
        L = Lists(image)
        assert len(L.bank) == 24 and all(len(v) == 440 for v in L.bank.values()), tag
        for old, new, _ in ADDED:
            a, bl, bank = L.where(old)
            assert (len(a), len(bl), len(bank)) == (1, 1, 24), (tag, old)
            assert L.where(new) == ([], [], []) and new <= 700, (tag, new)
    assert L.where(OLD_HI) == ([], [], [])
    before = (sorted(L.a), sorted(L.bl), {lp: sorted(v) for lp, v in L.bank.items()})
    for old, new, row in ADDED:
        a, bl, bank = L.where(old)
        planes = set(p for v in L.bank.values() for i, p in v if i == old)
        assert planes == {0}, (old, planes)
        for addr, what in [(a[0], "list A (menu Mysets)"), (bl[0], "list B (button, dial, backup)")] + [
                (x, "bank list 0x%08X" % max(lp for lp in L.bank if lp <= x)) for x in bank]:
            word(addr, old, new, "%s: id %d -> %d (%s)" % (what, old, new, row))

    # the full-list comparison: every other member is where it was
    img = bytearray(blk)
    for o in ops:
        off = int(o["offset"], 16)
        img[off:off + 2] = bytes.fromhex(o["new"])
    N = Lists(bytes(img))
    olds, news = set(o for o, _, _ in ADDED), set(n for _, n, _ in ADDED)
    assert set(N.a) == set(before[0]) - olds | news and set(N.bl) == set(before[1]) - olds | news
    for lp, v in N.bank.items():
        assert set(i for i, _ in v) == set(i for i, _ in before[2][lp]) - olds | news
        assert all(p == dict(before[2][lp]).get(i, 0) for i, p in v if i not in news)
    assert len(set(N.a)) == 415 and len(set(N.bl)) == 428
    changed = sum(1 for x, y in zip(blk, img) if x != y)

    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    json.dump({
        "name": SPEC,
        "description": "Myset button, third candidate (experiments/2026-12-06-myset-coverage/NOTES.md): the mod's rows "
        "travel with a Myset. Data in place, no code. (1) Spot Hilight moves from setting %d (prm 0x%04X), which the "
        "stock menu recall of Myset n sets to n, to the dormant setting %d (prm 0x%04X, MODE bank, u8, default 0): the "
        "tag word of spot-core's TAGS table and five words of spot-menu (%d ops). (2) %s take the place of the member "
        "ids %s, which no stock code names, in list A (0x%08X), list B (0x%08X) and each of the 24 per-mode bank lists: "
        "26 words per setting. Every other member of every list is where it was. %d bytes differ from the base. Needs "
        "the specs of data/builds/%s.json before it."
        % (OLD_HI, OLD_HI_TAG, HILIGHT, HILIGHT_TAG, n_hi, ", ".join("%s (%d)" % (r, n) for _, n, r in ADDED),
           ", ".join(str(o) for o, _, _ in ADDED), LIST_A, LIST_B, changed, BASE_BUILD),
        "base": "firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN",
        "base_sha256": hashlib.sha256(open(STOCK, "rb").read()).hexdigest(),
        "_interface": "settings 593 / %d / 621 = prm 0x94D1 / 0x%04X / 0x9821: Spot, Spot Hilight, Spot Shadow" % (HILIGHT, HILIGHT_TAG),
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops,", changed, "bytes differ")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["what"] = build["what"].replace(build["label"], LABEL) + (
        "; a Myset stores Peaking, Lowest S/S Setting, the three Spot Metering rows and Preset MF distance; Spot Hilight "
        "is no longer set to On by Reset/Myset, Myset n, Yes")
    build["label"] = LABEL
    build["specs"] = build["specs"] + ["data/specs/%s.json" % SPEC]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
