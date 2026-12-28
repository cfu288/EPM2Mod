"""Write data/specs/snap-focus-2.json, its log dictionary and the build fix-preset-mf-1: Preset MF survives a power-off, a
Myset and SCN, and Fn does nothing while interval shooting waits (keep.s).

    uv run python gen/snap-focus/mkspec_keep.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The base is webcam-17, with snap-focus in it. Five places of snap-focus's own code and its word in the Fn dispatcher's
table go to keep.s. The code is in segment 2, in the free stock bytes of three `sdk api` handlers of CustomPrint
(printing): n26 after the Custom Menu's item table, and n04 and n05 after usb-screen-7's code. The table words of the
three go to a stock `clr d0; retf`. No early-loaded code changes.

The mark is setting 542 (prm tag 0x81F1, u8, default 0). No stock code names it, and myset-coverage took it out of the
lists that a Myset and a change of the shooting mode copy (experiments/2026-12-06-myset-coverage/NOTES.md sections 3
and 4). Reset Basic and Reset Full both write 0 to it, so Preset MF is off after them.
"""

import copy
import importlib.util
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import common as C  # noqa: E402

_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(C.ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)  # its ALIASES and transfers

NAME, BASE_BUILD, BUILD, LABEL = "snap-focus-2", "webcam-17", "fix-preset-mf-1", "2027.03.07"
MARK = 542
RUNS = {".ka": (0x7E9B9AD6, 0x7E9B9BF4), ".kb": (0x7E9B8E07, 0x7E9B8F2F)}
TABLE, STUB = 0x7EBF8180, 0x7E611AE7         # the `sdk api` table (636 x 12 B, handler at +8); stock `clr d0; retf`
HANDLERS = {"n04": 0x7E9B8E20, "n05": 0x7E9B8E64, "n26": 0x7E9B9ABD}
# the end of one instruction and `mov 64,d1`, which read like a word into 0x7E9B8E07-0x7E9B8F2F through the flash alias
NOISE = {0x7E594073, 0x7E594084, 0x7E594093, 0x7E6D1BAE, 0x7E8F796A, 0x7F09D13A, 0x7F09D15F}
PRM = 0x7EBB2D18                             # snap-focus's first routine, at the start of its section .sn
START_MF = 0x7EED5614                        # the text "startMFsetting", the name the GUI gives with that call
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENTS = [
    {"id": 2319, "name": "snap_keep", "level": "info",
     "doc": "Preset MF's mark (setting 542). what.what: 1 = a press of Fn refused, because interval shooting waits; 2 = off "
     "in SCN or in a Myset, and the mark stays; 3 = off, and the mark is 0; 4 = on again (after a start, a Myset or SCN; "
     "snap_drive follows); 5 = a press of Fn set the mark. mark: 0 = off, else the mode dial's state where Preset MF "
     "went on, + 0x80 when the camera was in MF before, + 0x40 while it is away in SCN or a Myset; dial: the mode dial's state now; mf: 1 = in MF; button: 1 = a "
     "button switched the focus mode (setting 667)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "what", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "mark", "shift": 8, "bits": 8, "format": "hex"},
         {"name": "dial", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "mf", "shift": 24, "bits": 1, "format": "dec"},
         {"name": "button", "shift": 25, "bits": 1, "format": "dec"}]}]},
]


def check_runs(o, blk, stock):
    """The runs hold stock bytes, and only the words of HANDLERS point into the handlers they are in."""
    words = {}
    for k in range(636):
        at = TABLE + 12 * k + 8
        w = struct.unpack("<I", o.get(at, 4))[0]
        if w in HANDLERS.values():
            words[at] = w
    assert sorted(words.values()) == sorted(HANDLERS.values())
    transfers = CR.transfers()
    for lo, hi in RUNS.values():
        assert o.get(lo, hi - lo) == stock[lo - C.BASE : hi - C.BASE], "0x%08X is in use" % lo
        wins = []
        for al in CR.ALIASES:
            a0, a1 = (lo + al) & 0xFFFFFFFF, (hi - 1 + al) & 0xFFFFFFFF
            for top in sorted({a0 >> 16, a1 >> 16}):
                pat, i = struct.pack("<H", top), -1
                while (i := blk.find(pat, i + 1)) >= 0:
                    if i >= 2 and lo <= (struct.unpack_from("<I", blk, i - 2)[0] - al) & 0xFFFFFFFF < hi:
                        wins.append(C.BASE + i - 2)
        assert sorted(w for w in wins if w not in NOISE) == sorted(a for a, w in words.items() if lo <= w < hi), [hex(w) for w in wins]
        # the handler that a run starts in is dead too: n03 (usb-screen-7 took its table word) and n26
        inward = [(hex(s), hex(t)) for s, _, t in transfers if lo <= t < hi and not 0x7E9B8D58 <= s < hi]
        assert not inward, inward
    return words


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(C.ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        base = json.load(fh)
    with open(os.path.join(C.ROOT, "data", "specs", "snap-focus.json")) as fh:
        sym = {k: int(v, 16) for k, v in json.load(fh)["_symbols"].items()}
    blk, _ = C.image(base["specs"])
    stock, _ = C.image([])
    o = C.Ops(blk)
    assert o.get(STUB, 3) == bytes.fromhex("00de00"), "the stub is not stock"
    words = check_runs(o, blk, stock)
    old_id, bid = C.extend_dictionary(
        base["specs"], EVENTS,
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and the "
        "Preset MF event of data/specs/%s.json. Written by gen/snap-focus/mkspec_keep.py." % (BUILD, old, prev, NAME),
        NAME, "lens")

    # the places in snap-focus: each is found by its bytes, once, in the routine named
    sb = struct.pack("<I", 0xBE4FD0A8)

    def site(start, size, pattern):
        code = o.get(start, size)
        assert code.count(pattern) == 1, (hex(start), pattern.hex())
        return start + code.index(pattern)

    init = site(sym["T_INIT"], 0x2F, b"\xfc\xa8" + sb)              # movbu (SB),d0
    state = site(sym["STATE"], 6, b"\xfc\xde" + sb)                 # mov SB,a2
    pmf5 = site(0x7EE46F10, 394, b"\x00\xfc\x82" + sb)              # PMF5: clr d0; movbu d0,(SB)
    pmf3 = pmf5 + 7
    assert o.get(pmf3, 1) == b"\xcd" and o.get(pmf3 + 5, 5) == bytes.fromhex("8288dff018"), o.get(pmf3, 10).hex()
    pmf2 = 0x7EE3CFBC
    end = pmf2 + 33                                                 # PMF2's last instruction: jmp PMF9
    assert o.get(end, 5) == b"\xdc" + struct.pack("<i", pmf3 + 6 - end), o.get(end, 5).hex()
    hooks = {
        ".h1": (init, "    jmp KI\n    nop\n", "T_INIT: `movbu (SB),d0` -> `jmp KI`, which runs KEEP first"),
        ".h2": (state, "    jmp KS\n    nop\n", "STATE: `mov SB,a2` -> `jmp KS`, which runs KEEP first"),
        ".h3": (pmf3 + 5, "    jmp PMFT\n", "PMF3 and PMF9: `mov d0,d2; mov d2,d0; ret` -> `jmp PMFT`, which sets the mark"),
        ".h4": (end, "    jmp PMFE\n", "PMF2: `jmp PMF9` -> `jmp PMFE`, which sets the mark"),
    }
    with open(os.path.join(HERE, "keep.s")) as fh:
        asm = fh.read() % {"mark": MARK, "name": START_MF, "event": EVENTS[0]["id"]}
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    asm = ".equ PST, 0xBE4FD040\n" + asm
    for sec, (_, text, _) in hooks.items():
        asm += '\n.section %s,"ax"\n%s' % (sec, text)
    defs = [("s_" + t, int(t, 16)) for t in targets]
    defs += [("PRM", PRM), ("DRIVE", sym["DRIVE"]), ("T_PMF", sym["T_PMF"]), ("log_put", C.find_log_put(o)),
             ("KI_BACK", init + 6), ("KS_BACK", state + 6)]
    sections = [(sec, lo) for sec, (lo, _) in RUNS.items()] + [(sec, a) for sec, (a, _, _) in hooks.items()]
    syms, section = C.link_asm(work, "keep", asm, sections, RUNS[".ka"][0], defs)

    for at, w in sorted(words.items()):
        name = [n for n, a in HANDLERS.items() if a == w][0]
        o.add(at, struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s (CustomPrint, printing), handler word: 0x%08X -> "
              "0x%08X, a stock `clr d0; retf`: the shell command cannot enter the code below" % (TABLE, name, w, STUB))
    for sec, what in ((".ka", "KEEP, its entry KS, PMFT and PMFE"),
                      (".kb", "BACK2 (Preset MF on again), FOC, SETS, LOGK, T_PMFK and KEEP's entry KI")):
        lo, hi = RUNS[sec]
        code = section(sec)
        print("%s: %d B, %d free" % (sec, len(code), hi - lo - len(code)))
        assert lo + len(code) <= hi, sec
        o.add(lo, code, "%s (%d B in segment 2, in the bytes of `sdk api` handlers of CustomPrint 0x%08X-0x%08X)"
              % (what, len(code), lo, hi))
    for sec, (at, _, note) in hooks.items():
        o.add(at, section(sec), "snap-focus's " + note)
    slot = 0x7EED5254 + 8 * ((621 - 21) & 31) + 4
    assert o.get(slot, 4) == struct.pack("<I", sym["T_PMF"])
    o.add(slot, struct.pack("<I", syms["T_PMFK"]), "Fn dispatcher table, code 621 (Preset MF): T_PMF -> T_PMFK, which does "
          "nothing while interval shooting waits and else goes on to T_PMF")
    C.patch_build_id(o, blk, old_id, bid, FLUSH)
    C.spec(NAME, "Preset MF comes back as it was after a power-off, after a Myset and after SCN, and a press of Fn does "
           "nothing while interval shooting waits (gen/snap-focus/keep.s). Setting %d holds the mark: 0 while Preset MF is "
           "off, else the mode dial's state where it went on, + 0x80 when the camera was in MF before, + 0x40 while it is "
           "away in SCN or a Myset. A camera in MF "
           "without the mark is in the user's own MF, and nothing changes there. At each refresh of the live-view panel: "
           "Preset MF goes off when MF has ended or the mode is another one, and the mark stays only in SCN and in a "
           "Myset; with the mark, back in the mode and with a lens that answers, it goes on again. A refresh in the "
           "middle of a mode change decides nothing. Reset Basic and Reset "
           "Full write 0 to the setting. Event snap_keep. It puts the build id %s of data/logdict/events-%s.json into the "
           "log's block header. Needs the specs of data/builds/%s.json before it."
           % (MARK, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
           _symbols={k: "0x%08X" % syms[k] for k in ("KEEP", "LG2", "BACK2", "FOC", "LOGK", "T_PMFK", "PMFE")})

    d = copy.deepcopy(base)
    d["what"] = d["what"].replace(d["label"], LABEL) + (
        "; Preset MF comes back as it was after the camera is switched off and on, after a Myset and after SCN, and Fn "
        "with Preset MF does nothing while interval shooting waits, as Olympus's MF function; with Debug Log On the log "
        "records each of these (data/specs/%s.json)" % NAME)
    d["specs"] = d["specs"] + ["data/specs/%s.json" % NAME]
    d["label"] = LABEL
    C.write_build(BUILD, d)


if __name__ == "__main__":
    main()
