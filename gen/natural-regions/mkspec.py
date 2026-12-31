"""Write the spec natural-regions, its log dictionary and the build natural-regions-1: next-release-3 with natural-regions last.

    uv run python gen/natural-regions/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Byte 161 of a record of a look pack was unused and 0. Load Looks now copies it with the chroma curves that stand before it, to the
gap after them in the entry's RAM block. The case that turns Natural's 12-region table off for film simulations (OFFCASE of
gen/stock-films/structure.py) reads it: not 0 keeps the table. Design and evidence: experiments/2026-12-30-lut-natural-table/NOTES.md.
"""

import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

_spec = importlib.util.spec_from_file_location("runner", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)  # the handlers of `sdk api`

NAME, BASE_BUILD, BUILD, LABEL = "natural-regions", "next-release-3", "natural-regions-1", "2027.04.02"
SITE, SITE_OLD = 0x7ECB0B78, "fcdc2807e47edef014"  # mov OFFDESC,a0; retf [d2,d3,a2,a3],20
# Two handlers of the PENPAL accessory, in segment 2, 58 B each: their bytes hold the code. No other spec of the next release, and none
# of raw-edit-saturation or raw-edit-colors, uses them
HOMES = {".has": "p02", ".case": "p12"}
# the loader's list of what it copies from a record: {offset in the record, bytes, offset in the RAM block, 0}
CHROMA_OP, CHROMA_OLD = 0x7EE40BC8, struct.pack("<HHII", 64, 97, 0x3030, 0)
FILM_RAM, BLOCK, FLAG = 0x7E4D1000, 0x3200, 0x3030 + 97
CODES = (79, 75, 71, 72, 94, 92, 125, 85, 98, 144, 156, 159)  # the art codes of ART 1 to ART 12
HASH, DEFAULT, OFFDESC = 0x7E78C6E4, 0x7E56E5DC, 0x7EE40728
SAT_JUMP, SAT_FIRST = 0x7E78C514, 69  # the saturation handlers by art code; the loader switches them with the entry
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENT = {
    "id": 3878,
    "name": "film_regions",
    "level": "info",
    "doc": "The camera chose the 12-region color table for a film simulation. code = its art code. natural = 1: Natural's table, "
    "0: no table",
    "args": [{"name": "code", "format": "dec"}, {"name": "natural", "format": "dec"}],
}


def main():
    """Write the spec, its log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk = C.image(desc["specs"])[0]
    stock = C.image([])[0]
    o = C.Ops(blk)
    assert o.get(SITE, 9).hex() == SITE_OLD and o.get(CHROMA_OP, 12) == CHROMA_OLD
    # each code's case is OFFCASE, or the default case that the loader switches to OFFCASE while the entry has a film simulation
    cases = dict(struct.iter_unpack("<II", o.get(HASH, 512)))
    assert all(cases[c - 8] in (SITE, DEFAULT) for c in CODES)
    sat = lambda image, code: struct.unpack_from("<I", image, SAT_JUMP - C.BASE + 4 * (code - SAT_FIRST))[0]  # noqa: E731
    # HAS_TABLE's test: Olympus's handlers are below 0x7E600000, those of film simulations (0x7EBFxxxx, 0x7ECBxxxx) above it
    assert all((sat(blk, c) >= 0x7E600000) == (cases[c - 8] == SITE) and sat(stock, c) < 0x7E600000 for c in CODES)
    handlers = runner.handlers(stock)
    at = {sec: handlers[h][0] for sec, h in HOMES.items()}
    old_id, bid = C.extend_dictionary(
        desc["specs"],
        [EVENT],
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
        "film_regions of data/specs/%s.json. Written by gen/natural-regions/mkspec.py." % (BUILD, old, prev, NAME),
        NAME,
        "looks",
    )
    with open(os.path.join(HERE, "regions.s")) as fh:
        asm = fh.read() % {"event": EVENT["id"], "block": BLOCK, "codes": ", ".join(map(str, CODES))}
    names = {"log_put": C.find_log_put(o), "DEFAULT": DEFAULT, "OFFDESC": OFFDESC, "SAT_HIGH": SAT_JUMP - 4 * SAT_FIRST + 2, "FLAGS": FILM_RAM + FLAG}
    syms, section = C.link_asm(
        work, "regions", asm, [*at.items(), (".site", SITE)], at[".case"], names.items(), ["--relax"]
    )
    hook, size = section(".site"), 0
    assert len(hook) <= 9, hook.hex()
    for sec, h in HOMES.items():
        code, (lo, end, word) = section(sec), handlers[h]
        assert lo + len(code) <= end and o.get(lo, end - lo) == stock[lo - C.BASE : end - C.BASE]
        assert o.get(word, 4) == struct.pack("<I", lo)
        o.add(lo, code, "%s, %d B in the bytes of the `sdk api` handler %s" % (sec, len(code), h))
        o.add(
            word,
            struct.pack("<I", runner.STUB),
            "`sdk api` table, %s's handler word -> 0x%08X, a stock `clr d0; retf`: the command does nothing" % (h, runner.STUB),
        )
        size += len(code)
    o.add(SITE, hook, "the 12-region case of every film simulation: `mov OFFDESC,a0` -> `jmp CASE`")
    o.add(CHROMA_OP + 2, b"\x62", "Load Looks copies 98 bytes from byte 64 of a record, not 97: byte 161 too")
    C.patch_build_id(o, blk, old_id, bid, FLUSH)
    C.spec(
        NAME,
        "A film simulation of a look pack keeps Natural's 12-region color table when byte 161 of its record is not 0. In every pack "
        "made before, the byte is 0, and the picture stays as it was. The byte goes to 0x%08X + 0x%X x (ART number - 1) with the "
        "chroma curves. CASE at 0x%08X (segment 2; %d B with HAS_TABLE) reads it when the camera chooses the table. HAS_TABLE at 0x%08X tells other "
        "features the same: art code in d0, not 0 or 0 back in d0 (gen/natural-regions/regions.s). film_regions (%d) is in the log. "
        "Needs the specs of data/builds/%s.json before it."
        % (FILM_RAM + FLAG, BLOCK, syms["CASE"], size, syms["HAS_TABLE"], EVENT["id"], BASE_BUILD),
        o.ops,
        _build_id=bid.hex(),
        _symbols={"HAS_TABLE": "0x%08X" % syms["HAS_TABLE"]},
    )
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; a film simulation made from a LUT keeps Natural's 12-region color table (data/specs/%s.json)" % NAME
    )
    desc["specs"].append("data/specs/%s.json" % NAME)
    desc["label"] = LABEL
    C.write_build(BUILD, desc)
    print("code %d B, CASE %#x, HAS_TABLE %#x" % (size, syms["CASE"], syms["HAS_TABLE"]))


if __name__ == "__main__":
    main()
