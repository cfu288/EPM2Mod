"""Write data/specs/myset-panel.json and its log dictionary: the list of saved Mysets on the mode screen (GitHub issue
#40; experiments/2026-12-08-myset-panel/NOTES.md).

    uv run python gen/myset/mkspec_panel.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The code is panel.s. It goes into `sdk api` handlers from p29 on (a printing group the owner released on 2026-12-08;
gen/card-runner/mkspec.py has p13-p28), as many as it needs. Its base is iso-low-4 with artbkt-names, myset-button-2,
myset-coverage, myset-log-2 and myset-modescreen-2, which it leaves as they are. The spec holds:
  1. panel.s in the handlers' bytes (segment 2), whose table words point at a stock `clr d0` / `retf`, and two call
     sites in the mode screen's view (segment 3);
  2. the records and rectangles of seven of the view's nine text labels that the stock code never shows (widgets 8,
     9, 10 and 12-15): where they are, their frame and their background;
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

BASE_BUILD, SPEC = "iso-low-4", "myset-panel"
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
# The geometry is the stock P/A/S/M column's, moved to the iAUTO position's column: the stock labels of P, A, S, M
# are at x 429, y 140, 211, 282, 353, 100 x 68; iAUTO's is at x 108, y 200.
X, W = 108, 100
ROW_Y, ROW_H, ROW_PITCH, ONE_Y = 140, 68, 71, 200
CUE_H, PAD = 26, 4
BACK_Y = ROW_Y - CUE_H - PAD
ST_ROW, ST_CUR = 22, 16                          # text colours (palette numbers, each the first of three shades): white, black
BG, BG_ROW, BG_CUR = 12, 11, 19                  # palette numbers: the list's background, a row, the row in use
KNOBS = ("ROW_Y", "ROW_H", "ONE_Y", "CUE_H", "PAD", "BACK_Y", "ST_ROW", "ST_CUR", "BG_ROW", "BG_CUR")
EVENT = {"id": 2830, "name": "myset_panel", "level": "info",
         "doc": "The list of saved Mysets on the mode screen's iAUTO position (row Mysets for iAUTO On), written each "
         "time the screen draws it, and when it removes it. list.shown: 1 the list is drawn, 0 it was removed (the "
         "cursor left the position). list.mysets: the Mysets listed, bit 0 = Myset1 ... bit 3 = Myset4 (the saved "
         "ones, top to bottom). list.current: the Myset in the highlighted row, 1-4. list.rows: how many rows; the "
         "cues above and below the list are drawn when it is 2 or more. screen.entry: the entry under the cursor "
         "(3 = the iAUTO position); screen.help_shown: 1 when the text line shows",
         "args": [{"name": "list", "format": "hex", "fields": [
             {"name": "mysets", "shift": 0, "bits": 8, "format": "hex"},
             {"name": "current", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "rows", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "shown", "shift": 24, "bits": 8, "format": "dec"}]},
             {"name": "screen", "format": "hex", "fields": [
                 {"name": "entry", "shift": 0, "bits": 8, "format": "dec"},
                 {"name": "help_shown", "shift": 16, "bits": 8, "format": "dec"}]}]}


def widgets():
    """Return {widget: (rectangle, frame kind, background palette number)} of the seven labels."""
    out = {8: ((X - PAD, BACK_Y, W + 2 * PAD, 4 * ROW_PITCH + 2 * CUE_H + 2 * PAD), 2, BG),
           9: ((X, BACK_Y + PAD // 2, W, CUE_H), 0, BG), 10: ((X, ROW_Y + 4 * ROW_PITCH - 1, W, CUE_H), 0, BG)}
    for r in range(4):
        out[12 + r] = ((X, ROW_Y + r * ROW_PITCH, W, ROW_H), 2, BG_ROW)
    return out


def dictionary(prev):
    """Write the dictionary: the events of the spec `prev` and this spec's. Return the two build ids."""
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    d = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    assert L.build_id(d["events"]).hex() == old
    events = d["events"] + [dict(copy.deepcopy(EVENT), spec=SPEC, feature="myset")]
    assert len({e["id"] for e in events}) == len(events)
    bid = L.build_id(events)
    d["note"] = ("The events of data/logdict/events-%s.json (%s) and myset_panel of data/specs/%s.json (%s). Written "
                 "by gen/myset/mkspec_panel.py." % (old, prev, SPEC, NOTES))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    specs = build["specs"] + EXTRA
    blk, _ = CR.image(specs)
    stock = CR.image([])[0]
    hs = CR.handlers(stock)
    o = CR.Ops(blk, b"")
    old_id, bid = dictionary(EXTRA[-1])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = open(os.path.join(HERE, "panel.s")).read()
    targets = sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))
    asm = ".equ EV_PANEL, %d\n" % EVENT["id"] + "".join(".equ %s, %d\n" % (k, globals()[k]) for k in KNOBS) + asm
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
    o.add(lo, code, "PANEL and ROW: the list of saved Mysets on the mode screen's iAUTO position; in segment 2 in the "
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
              "update, then a routine that only returns) -> `call PANEL,[d2,d3,a2,a3],32` and four `nop` (PANEL "
              "calls 0x7ED55B3D, then shows or hides the list)" % where)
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

    CR.spec(SPEC, "The list of saved Mysets on the mode screen (GitHub issue #40; %s). With the row Mysets for iAUTO "
            "On, a Myset saved and the cursor on the iAUTO position, the mode screen's view shows the saved Mysets as "
            "a column of rows over that position's picture (stock texts Myset1-Myset4, the saved ones in order), the "
            "row of the Myset that OK loads highlighted, and with two or more a cue above and below the column (stock "
            "glyphs of the camera's font). On another position, with the row Off or with no Myset saved the view is the stock "
            "view. The rows are seven of the view's nine text labels that the stock code builds, hides and never "
            "shows; PANEL runs after the help line's update in the view's first refresh and update. The Debug Log "
            "writes myset_panel (%d) each time the list is drawn or removed. %d B of code in segment 2 in the bytes of "
            "the `sdk api` handlers %s-%s (from 0x%08X), whose table words point at a stock stub; two call sites; the "
            "seven labels' records and rectangles; the build id %s of data/logdict/events-%s.json in the log's block "
            "header. Needs the specs of data/builds/%s.json and %s before it."
            % (NOTES, EVENT["id"], len(code), names[0], names[-1], lo, bid.hex(), bid.hex(), BASE_BUILD,
               ", ".join(EXTRA)), o.ops, _build_id=bid.hex(),
            _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k in ("PANEL", "ROW")})


if __name__ == "__main__":
    main()
