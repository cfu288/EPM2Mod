"""Write data/specs/myset-panel-2.json, data/specs/myset-panel-4.json and their log dictionary: the Myset place of the mode screen, version 2 (GitHub
issue #40; experiments/2026-12-08-myset-panel/NOTES.md section 9). It takes the place of myset-panel (the build
myset-panel-1, camera-tested 2026-12-09), which gen/myset/mkspec_panel.py still makes.

    uv run python gen/myset/mkspec_panel2.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The code is panel2.s. It goes into `sdk api` handlers from p29 on (a printing group the owner released on 2026-12-08;
gen/card-runner/mkspec.py has p13-p28), as many as it needs. Its base is iso-low-4 with artbkt-names, myset-button-2,
myset-coverage, myset-log-2 and myset-modescreen-2, which it leaves as they are. The spec holds:
  1. panel2.s in the handlers' bytes (segment 2), whose table words point at a stock `clr d0` / `retf`, and two call
     sites in the mode screen's view (segment 3);
  2. the records and rectangles of the view's nine text labels that the stock code never shows (widgets 8-16): where
     they are, their frame and their background;
  3. the build id of the dictionary in the log's block header.
"""

import copy
import importlib.util
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import mkspec_log as L  # noqa: E402

_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)
BASE = CR.BASE

BASE_BUILD = "iso-low-4"
# myset-panel-2 (the builds myset-panel-2 and myset-panel-3, camera-tested 2026-12-09) has the half-clear faded label,
# through which the picture's iAUTO showed; myset-panel-4 has an opaque one. Each: (BG_BOXF, ST_BOXF).
SPECS = {"myset-panel-2": (23, 10), "myset-panel-4": (19, 20)}
EXTRA = ["data/specs/%s.json" % s for s in ("artbkt-names", "myset-button-2", "myset-coverage", "myset-log-2",
                                             "myset-modescreen-2")]
FIRST = "p29"                                    # gen/card-runner/mkspec.py takes p13-p28
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
NOTES = "experiments/2026-12-08-myset-panel/NOTES.md"
SITES = {   # section -> (address, the base build's bytes, where)
    ".sfirst": (0x7ED55963, "cdda01b0109ccdae020000", "the view's first refresh 0x7ED558BB"),
    ".supd": (0x7ED559DF, "cd5e01b0109ccd32020000", "the view's update 0x7ED559B3"),
}
# The view's widget n has a 92-byte record and two rectangles {x, y, w, h}, n = 8..16. x is 40 less than on the
# 720-pixel screen. Record +36, +37: the text is centred; +50: the frame (0 none, 1 a double line, 2 one light line);
# +52: 0xFFFF = no background; +56: the background's palette number (lab runs of NOTES section 2).
REC8, RECT8 = 0x7EF5232C, 0x7EF5203A
# The geometry is the picture's, measured on the owner's photos of 2026-12-09 and tied to the view's six touch columns
# (widgets 1-6: x 0, 105, 212, 319, 426, 533 of 640). The picture is 640 wide and fills the screen; a label's x is in
# the 720-wide plane less 40. So the place of iAUTO is plane x 118 to 240, and the P/A/S/M column's four cells are the
# 394 lines under the text line (86 to 480) in four parts, with lines 87 wide between them.
X, W = 118 - 40, 122                             # the strip of the place of iAUTO
TOP, BOTTOM = 86, 480
CELLS = [(BOTTOM - TOP) // k for k in (1, 2, 3, 4)]   # a cell's height for 1 to 4 saved Mysets
LINE_X, LINE_W, LINE_H = X + 20, W - 38, 2
HINT = (250 - 40, 436, 110, 34)                  # right of the strip, at the height of the picture's "P/A/S/M" hint
BOX = (128 - 40, 209, 98, 50)                    # over the picture's "iAUTO" (plane x 131 to 223, y 212 to 256)
ST_ROW, ST_CUR = 20, 30                          # text colours (palette numbers, each the first of three shades):
                                                 # gray blue 0x808BA7 for the Mysets not chosen (the photo's faded
                                                 # letters: about 0xA2AEBD), blue 0x1374F7 for the chosen one (the
                                                 # photo's: about 0x1846AB; the palette has no darker blue)
BG_CELL, BG_LINE = 4, 5                          # the strip: white 0xFEFEFE (the photo's strip: about 0xE0E5E7 beside
                                                 # white text at 0xFFFFFF; the palette's other pale colours are blue
                                                 # 0xDAE4FD or half clear); a line: 0xAAAAAA
BG_BOX, ST_BOX = 22, 16                          # the label: white with black text. Faded (on movie's and SETUP's
                                                 # picture), myset-panel-4: pale blue white 0xDAE4FD with gray blue
                                                 # 0x808BA7 text, both opaque; myset-panel-2: half-clear white, gray
KNOBS = ("BOTTOM", "ST_ROW", "ST_CUR", "BG_BOX", "ST_BOX")
EVENT = {"id": 2830, "name": "myset_panel", "level": "info",
         "doc": "What the mode screen draws for the Myset place (the place of iAUTO with the row Mysets for iAUTO On "
         "and a Myset saved). place.shown: list = the cursor is on the place and the saved Mysets stand on its strip "
         "(written at each draw); label = the cursor went to another place and the place carries its label; none = "
         "both were removed. place.mysets: the Mysets listed, bit 0 = Myset1 ... bit 3 = Myset4 (top to bottom). "
         "place.current: the Myset in the chosen colour, or on the label, 1-4. place.rows: how many cells; the hint is "
         "drawn when it is 2 or more. screen.entry: the entry under the cursor (3 = the place of iAUTO); "
         "screen.help_shown: 1 when the text line shows",
         "args": [{"name": "place", "format": "hex", "fields": [
             {"name": "mysets", "shift": 0, "bits": 8, "format": "hex"},
             {"name": "current", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "rows", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "shown", "shift": 24, "bits": 8, "enum": {"0": "none", "1": "list", "2": "label"}}]},
             {"name": "screen", "format": "hex", "fields": [
                 {"name": "entry", "shift": 0, "bits": 8, "format": "dec"},
                 {"name": "help_shown", "shift": 16, "bits": 8, "format": "dec"}]}]}


def widgets():
    """Return {widget: (rectangle, frame kind, background palette number or None)} of the nine labels."""
    out = {15: (HINT, 0, None), 16: (BOX, 0, BG_BOX)}
    for r in range(4):
        out[8 + r] = ((X, BOTTOM - (4 - r) * CELLS[3], W, CELLS[3]), 0, BG_CELL)
    for r in range(3):
        out[12 + r] = ((LINE_X, BOTTOM - (3 - r) * CELLS[3] - 1, LINE_W, LINE_H), 0, BG_LINE)
    return out


def dictionary(prev, SPEC):
    """Write the dictionary: the events of the spec `prev` and this spec's. Return the two build ids."""
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    d = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    assert L.build_id(d["events"]).hex() == old
    events = d["events"] + [dict(copy.deepcopy(EVENT), spec=SPEC, feature="myset")]
    assert len({e["id"] for e in events}) == len(events)
    bid = L.build_id(events)
    d["note"] = ("The events of data/logdict/events-%s.json (%s) and myset_panel of data/specs/%s.json (%s). Written "
                 "by gen/myset/mkspec_panel2.py." % (old, prev, SPEC, NOTES))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def main():
    for spec, boxf in SPECS.items():
        one(os.path.join(sys.argv[1], spec), spec, boxf)


def one(work, SPEC, boxf):
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    specs = build["specs"] + EXTRA
    blk, _ = CR.image(specs)
    stock = CR.image([])[0]
    hs = CR.handlers(stock)
    o = CR.Ops(blk, b"")
    old_id, bid = dictionary(EXTRA[-1], SPEC)

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = open(os.path.join(HERE, "panel2.s")).read()
    targets = sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))
    asm = ".equ EV_PANEL, %d\n.equ BG_BOXF, %d\n.equ ST_BOXF, %d\n" % (EVENT["id"], *boxf) + "".join(".equ %s, %d\n" % (k, globals()[k]) for k in KNOBS) + "".join(
        ".equ CELL%d, %d\n" % (k + 1, h) for k, h in enumerate(CELLS)) + asm
    lo = hs[FIRST][0]
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets] + ["--defsym=log_put=%#x" % at[2]]
    args += ["--section-start=.x=%#x" % lo] + ["--section-start=%s=%#x" % (k, v[0]) for k, v in SITES.items()]
    s, ob, e, sb = (os.path.join(work, "panel." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % lo, "-o", e, ob)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code = section(".x")
    names = CR.run_of(hs, FIRST, need=len(code))
    lo2, hi = CR.strict(blk, hs, names, work)    # the strict single-reference test, as for the runner's runs
    assert lo2 == lo and o.get(lo, hi - lo) == stock[lo - BASE:hi - BASE], "the handlers' bytes are in use"
    print(".x: %d B of %d (%s-%s), %d left" % (len(code), hi - lo, names[0], names[-1], hi - lo - len(code)))
    o.add(lo, code, "PANEL and its routines: the Myset place of the mode screen; in segment 2 in the "
          "bytes of the `sdk api` handlers %s-%s (0x%08X-0x%08X, %d B, %d B left)"
          % (names[0], names[-1], lo, hi, hi - lo, hi - lo - len(code)))
    for n in names:
        o.add(hs[n][2], struct.pack("<I", CR.STUB), "`sdk api` table 0x%08X, %s's handler word: 0x%08X -> 0x%08X, a "
              "stock `clr d0` / `retf`: the shell command cannot enter the bytes above"
              % (CR.SDK_TABLE, n, hs[n][0], CR.STUB))
    for nm, (addr, was, where) in SITES.items():
        b = section(nm)
        assert len(b) == len(was) // 2 and o.get(addr, len(b)) == bytes.fromhex(was), nm
        o.add(addr, b, "%s: `call 0x7ED55B3D,[d2,a2,a3],16; mov a3,a0; call 0x7ED55C17,[],0` (the help line's "
              "update, then a routine that only returns) -> `call PANEL,[d2,d3,a2,a3],44` and four `nop` (PANEL "
              "calls 0x7ED55B3D, then shows or hides the Mysets' cells, lines, hint and label)" % where)
    hits = L.branch_targets_inside([(a, len(w) // 2) for a, w, _ in SITES.values()], blk, work)
    assert not hits, hits

    # The labels. No stock code shows widgets 8-16 (the builder hides them; 0x7ED55C17, which the two sites called
    # after the help line's update, is a lone `retf`), so their records and rectangles change no stock screen.
    for n, (rect, frame, bg) in sorted(widgets().items()):
        rec, ra = REC8 + 92 * (n - 8), RECT8 + 16 * (n - 8)
        t, wid, rp = struct.unpack("<HHI", o.get(rec, 8))
        assert (t, wid, rp) == (0x8010, 364 + n, ra) and stock[rec - BASE:rec - BASE + 92] == o.get(rec, 92), n
        o.add(ra, struct.pack("<8h", *rect, *rect), "the view's widget %d (text label %d, never shown by the stock "
              "code), its two rectangles: %r -> %r" % (n, wid, struct.unpack("<4h", o.get(ra, 8)), rect))
        assert o.get(rec + 50, 2) == b"\x01\0" and o.get(rec + 52, 8) == b"\xff\xff\0\0\x07\0\0\0"
        o.add(rec + 50, bytes([frame]), "widget %d's record +50, the frame: 1 (a double line) -> %s"
              % (n, {0: "0, none", 2: "2, one light line"}[frame]))
        if bg is not None:
            o.add(rec + 52, struct.pack("<HHI", 0, 0, bg), "widget %d's record +52: no background (0xFFFF), palette "
                  "number 7 -> a background, palette number %d" % (n, bg))

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):                       # changed bytes only: a byte both ids share is not kept by this spec
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    CR.spec(SPEC, "The Myset place of the mode screen, version 2 (GitHub issue #40; %s). With the row Mysets for "
            "iAUTO On and a Myset saved: with the cursor on the place of iAUTO the view covers that place's pale strip "
            "under the text line with one cell per saved Myset (My1 to My4, in order), as the picture shows P, A, S and M "
            "on theirs: the Myset that OK loads in blue, the others in gray blue, a thin line between cells, and for "
            "two or more a hint (My and the font's up/down glyph) beside the strip; with the cursor on another place "
            "a white label with that Myset's name covers the picture's iAUTO. With the row Off or no Myset saved the "
            "view is the stock view. The nine labels are the view's own, which the stock code builds, hides and never "
            "shows; PANEL runs after the help line's update in the view's first refresh and update. The Debug Log "
            "writes myset_panel (%d). %d B of code in segment 2 in the bytes of "
            "the `sdk api` handlers %s-%s (from 0x%08X), whose table words point at a stock stub; two call sites; the "
            "nine labels' records and rectangles; the build id %s of data/logdict/events-%s.json in the log's block "
            "header. Needs the specs of data/builds/%s.json and %s before it."
            % (NOTES, EVENT["id"], len(code), names[0], names[-1], lo, bid.hex(), bid.hex(), BASE_BUILD,
               ", ".join(EXTRA)), o.ops, _build_id=bid.hex(),
            _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k in ("PANEL", "BOX", "MY")})


if __name__ == "__main__":
    main()
