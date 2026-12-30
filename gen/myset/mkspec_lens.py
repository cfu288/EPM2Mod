"""Write data/specs/myset-lens.json, myset-lens-log.json, its log dictionary and data/builds/myset-lens-5.json: a Myset
that a lens switches on (GitHub issue 187; experiments/2026-12-26-lens-myset/NOTES.md).

    uv run python gen/myset/mkspec_lens.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The code is lens.s, in string pools of segment 2 that nothing reads. The page Reset/Myset gets a third entry on the
pages of Myset1-4 (Link Lens or Unlink Lens), the lens in its value texts ("Set 17mm") and a sixth row, Mysets by Lens
(setting 37). The texts are new ones: nine text ids that no menu shows point at them in every language.
The build myset-lens-5 is webcam-19 with this spec and its log spec last. myset-lens holds no build id, so a build can have
another feature's spec beside it.
"""

import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in ("", "log-menu", "lss-menu"):
    sys.path.insert(0, os.path.join(ROOT, "gen", _p))
import common as C  # noqa: E402
import mkspec_log as L  # noqa: E402
from blob import Blob  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "myset-lens", "webcam-19", "myset-lens-5", "2027.03.21"
NOTES = "experiments/2026-12-26-lens-myset/NOTES.md"
# String pools of segment 2: no pointer at any alignment and no read in the emulator (tools/space-ledger)
CODE = (0x7EC1067C, 0x7EC108F0)
MENU = (0x7EC11FFC, 0x7EC121A3)
MORE = (0x7EC12810, 0x7EC129B6)
DATA = (0x7EC39440, 0x7EC396D2)
ROW, PANEL, LIST = 37, 9, 653                    # the row's setting, the page Reset/Myset, the row's Off / On picker
# The Anti-Shock texts for 20 to 28 seconds: the menu offers 1, 2, 4, 8, 15 and 30 seconds only
T_VALUE, T_LABEL, T_LINK, T_UNLINK = 1804, 1808, 1809, 1810
TEXTS = (                                        # ids 1808-1812; 1804-1807 are the four value texts
    "Mysets by Lens",
    "Link Lens",
    "Unlink Lens",
    "Attaching this lens will\r\nswitch to this Myset.",
    "Attaching this lens will no\r\nlonger switch to this Myset.",
)
ITEMS257 = 0x7F008C88                            # the stock Off / On items of list 257
SITES = {   # section -> (address, the base build's bytes; "" = a call or jump whose target is read, what they are)
    ".slens": (0x7ECD5334, "", "the mode handler 0x7ECD5270: the call of the check \"no button holds this Myset\" -> "
               "`call LENS,[d2,d3],12` (the lens rule, then the same check)"),
    ".sfixl": (0x7EBF2F5C, "", "FIXA (myset-button-2), no button holds the Myset that is on: `jmp FIXE` -> `jmp FIXL` "
               "(a Myset that a lens switched on stays; else FIXE)"),
    ".sact": (0x7EDED36D, "a500c808a501c813ca20", "OK on the Set / Reset page of a Myset: `cmp 0,d1; beq Set; cmp 1,d1; "
              "beq Reset; bra end` -> `jmp ACT` and nops"),
    ".svalue": (0x7EDE22AE, "dd8afa0100a00c", "the sub-item page's read of a row's setting: `call 0x7EE01D38,[d2,a2],12` "
                "-> `call VALUE,[d2,d3,a2,a3],24` (writes the texts of the rows Myset1-4, then the same read)"),
    ".sreset": (0x7E9E7CD3, "ddb452d1ff8008", "the app's Reset, Full: `call 0x7E6FCF87,[d2],8` (the settings reset) -> "
                "`call RESET,[d2],8` (the same, then an empty store)"),
    ".sreport": (0x7E96DD79, "9cf1edcdbdfd2008", "the app event task: `mov a3,a0; mov d3,a1; call 0x7E96DB39,[a2],8` (the filter) -> `call REPORT,[a2],8` "
                 "(the same, then the lens event)"),
    ".srowno": (0x7EDE2058, "18a004c32e", "the opening of the page Reset/Myset: `exth d0; cmp 4,d0; ble` -> `jmp ROWNO` "
                "(six rows, not five)"),
}
CASES = {"0": "nothing new", "1": "same lens as at power-off", "2": "no link", "3": "Myset asked for",
         "4": "its Myset is already on", "5": "waits for P, A, S or M, or the end of interval shooting", "7": "no lens now",
         "8": "no lens since the start"}
EVENTS = [
    {"id": 2835, "name": "myset_lens", "level": "info",
     "doc": "The lens rule of Mysets by Lens ran, written at each run of the shooting state's handler with the row On. "
     "Myset asked for: the handler changes the mode next, and myset_mode follows when it is done. lens: the lens model, the first four bytes of its id (0 = none). at.what: what the rule "
     "did; at.mode: the mode before it (9-12 = P, A, S, M; 16-19 = Myset1-4); at.held: the Myset that a lens switched "
     "on and that is still on, 0 = none; at.reason: why the mode handler ran (1 start, 3 the lens event)",
     "names": {"at.mode": "api_mode", "at.held": "api_mode"},
     "args": [{"name": "lens", "format": "hex"},
              {"name": "at", "format": "hex", "fields": [
                  {"name": "what", "shift": 0, "bits": 8, "enum": CASES},
                  {"name": "mode", "shift": 8, "bits": 8, "format": "dec"},
                  {"name": "held", "shift": 16, "bits": 8, "format": "dec"},
                  {"name": "reason", "shift": 24, "bits": 8, "format": "dec"}]}]},
    {"id": 2836, "name": "myset_link", "level": "info",
     "doc": "A change of a link on the page of a Myset. lens: the model of the lens attached; to.myset: 0-3 = Myset1-4",
     "args": [{"name": "lens", "format": "hex"},
              {"name": "to", "format": "hex", "fields": [
                  {"name": "what", "shift": 0, "bits": 8, "enum": {
                      "1": "linked", "2": "unlinked", "3": "removed by Reset", "4": "refused: another lens, or none, "
                      "since the page opened"}},
                  {"name": "myset", "shift": 8, "bits": 8, "format": "dec"}]}]},
    {"id": 2837, "name": "lens_report", "level": "info",
     "doc": "The lens driver said that a lens came or went (app event 0x04060060), in any GUI state, with the row Mysets by "
     "Lens On. lens: the first four bytes of the lens's id, which are its model; state.id4 and state.id5: the last two "
     "bytes of the id; state.attached: 1 when the lens's start is done; state.mounted: the mount's switch, 1 = a lens is in it. The rule takes "
     "a lens only when both are 1",
     "args": [{"name": "lens", "format": "hex"},
              {"name": "state", "format": "hex", "fields": [
                  {"name": "id4", "shift": 0, "bits": 8, "format": "dec"},
                  {"name": "id5", "shift": 8, "bits": 8, "format": "dec"},
                  {"name": "attached", "shift": 16, "bits": 8, "format": "dec"},
                  {"name": "mounted", "shift": 24, "bits": 8, "format": "dec"}]}]},
]


def target(o, a):
    """The address that the call or jump with a 32-bit distance at a goes to."""
    op, distance = struct.unpack("<Bi", o.get(a, 5))
    assert op in (0xDC, 0xDD), hex(a)
    return (a + distance) & 0xFFFFFFFF


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, b1 = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b1)

    # The data pool: the four value texts (written by SETTEXT), the texts, the page's child list, the pages' entries
    data = bytearray(4 * 52)
    for n in range(4):
        data[52 * n:52 * n + 8] = "Set\0".encode("utf-16-le")
    at = [DATA[0] + 52 * n for n in range(4)]
    for t in TEXTS:
        at.append(DATA[0] + len(data))
        data += t.encode("utf-16-le") + b"\0\0"
    data += bytes(-len(data) % 4)
    kids = DATA[0] + len(data)
    kids_word = 0x7EFFA5A0
    kids_old = struct.unpack("<I", o.get(kids_word, 4))[0]
    assert struct.unpack("<5I", o.get(kids_word - 20, 20)) == (PANEL, 2279, 7, 1, 1)
    old = struct.unpack("<20I", o.get(kids_old, 80))
    assert old[::2] == tuple(range(547, 557)) and old[1::2] == (2054, 1000, 1001, 1002, 1003) * 2, old
    data += struct.pack("<26I", *old[:10], LIST, ROW, *old[10:], LIST, ROW, 0, 0)
    items = DATA[0] + len(data)
    entries = o.get(0x7F0058BC, 32)
    assert struct.unpack_from("<HBBH", entries) == (578, 1, 2, 610)
    data += entries + struct.pack("<HBBHHII", T_LINK + 2, 1, 2, T_LINK, 0, 0, 2000)

    asm = open(os.path.join(HERE, "lens.s")).read()
    asm = "".join(".equ %s, %d\n" % v for v in (("EV_LENS", 2835), ("EV_LINK", 2836), ("EV_REPORT", 2837), ("T_LINK", T_LINK),
                                                 ("T_UNLINK", T_UNLINK), ("BUF", DATA[0]), ("ITEM3", items + 32))) + asm
    defsyms = [("s_" + t, int(t, 16)) for t in sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))]
    defsyms += [("log_put", C.find_log_put(o)), ("OLDFIX", target(o, SITES[".slens"][0])),
                ("OLDFIXE", target(o, SITES[".sfixl"][0]))]
    sections = [(".x", CODE[0]), (".y", MENU[0]), (".z", MORE[0])] + [(k, v[0]) for k, v in SITES.items()]
    syms, section = C.link_asm(work, "lens", asm, sections, CODE[0], defsyms)
    code, menu, more = section(".x"), section(".y"), section(".z")
    for (lo, hi), new, what in ((CODE, code, "LENS, TICK, LENSNOW, FIXL, OPEN, WIPE, FORGET, CAME: the lens rule and its store"),
                                (MENU, menu, "ITEMS, VALUE, SETTEXT, NUM, ROWNO: the menu"),
                                (MORE, more, "RESET, REPORT, ACT, LINKS: the links, Reset, Full and the lens event"),
                                (DATA, bytes(data), "the four value texts, the five new texts, the child list of the page "
                                 "Reset/Myset, the entries of its Myset pages")):
        left = hi - lo - len(new)
        print("0x%08X: %d B, %d B left" % (lo, len(new), left))
        assert left >= 0 and o.get(lo, hi - lo) == stock[lo - C.BASE:hi - C.BASE], "the pool's bytes are in use"
        o.add(lo, new, "%s; in a string pool that nothing reads (0x%08X-0x%08X, %d B left)" % (what, lo, hi, left))
    for nm, (site, was, note) in SITES.items():
        hook = section(nm)
        if was:
            assert o.get(site, len(was) // 2) == bytes.fromhex(was) and len(hook) <= len(was) // 2, nm
            hook = hook.ljust(len(was) // 2, b"\xcb")
        if nm == ".sfixl":   # in the pieces that console-restore cut, so that tools/freespace.py can follow the edits
            assert o.get(site, 1) == hook[:1]
            o.add(site + 1, hook[1:4], note)
            site, hook = site + 4, hook[4:]
        o.add(site, hook, note)
    hits = L.branch_targets_inside([(v[0], len(section(k))) for k, v in SITES.items()], blk, work)
    assert not hits, hits

    # The pages of Myset1-4 (lists 96-99): three entries, and the routine that says which can be chosen
    for n, vtable in enumerate((0x7F00FD08, 0x7F00FDAC, 0x7F00FE50, 0x7F00FEF4)):
        d = 0x7F005E74 + 12 * n
        assert struct.unpack("<HHI", o.get(d, 8)) == (2000, 604 + n, 2)
        o.add(d + 4, struct.pack("<II", 3, items), "list %d, the page of Myset%d: 2 entries -> 3, in the pool above" % (96 + n, n + 1))
        assert o.get(vtable + 160, 4) == struct.pack("<I", 0x7EDC8F19)
        o.add(vtable + 160, struct.pack("<I", syms["ITEMS"]), "list %d, method +160 (which entries can be chosen): 0x7EDC8F19 "
              "-> ITEMS" % (96 + n))
        a = 0x7EFF0480 + 64 * n
        assert struct.unpack("<4I", o.get(a, 16)) == (1000 + n, 1, 2, 610)
        o.add(a + 12, struct.pack("<I", T_VALUE + n), "value display record of the row Myset%d, a saved Myset: text 610 "
              "\"Set\" -> %d (SETTEXT writes it)" % (n + 1, T_VALUE + n))

    # The sixth row. No menu reaches panel 651 (Mode Dial Function), whose records it takes, as myset-modescreen-2 did
    rec, picker = 0x7EFEFE0C, 0x7F00C76C
    assert struct.unpack("<HHIIHHHH", o.get(rec, 20)) == (651, 1353, 490, 2, 7, 1, 604, 0)
    o.add(rec, struct.pack("<HHIIHHHH", PANEL, 225, ROW, 2, 7, 1, T_LABEL, 0), "sub-item record 116: panel 651's Myset1 -> "
          "the sixth row of panel 9 (Reset/Myset): Mysets by Lens, setting %d" % ROW)
    o.add(kids_word, struct.pack("<I", kids), "panel 9 (Reset/Myset), child list 0x%08X -> 0x%08X: its 5 + 5 entries, with "
          "(list %d, setting %d) after each five" % (kids_old, kids, LIST, ROW))
    assert struct.unpack("<HHII", o.get(picker, 12)) == (491, 9, 0, 1)
    o.add(picker, struct.pack("<HHIII", ROW, 2, 0, 1, ITEMS257), "list %d (panel 651's Myset2 picker): setting 491 -> the "
          "stock Off / On entries of list 257 for setting %d" % (LIST, ROW))
    for a, value, was, text in ((0x7EFF6140, 0, 1371, 1371), (0x7EFF6040, 1, 1579, 198)):
        assert struct.unpack("<4I", o.get(a, 16)) == (491, value, 2, was)
        o.add(a, struct.pack("<4I", ROW, value, 2, text), "value display record of setting 491 -> setting %d, value %d: %s"
              % (ROW, value, "On" if value else "Off"))
    a = 0x7EDE2CCA
    assert o.get(a, 2) == b"\x28\x05"
    o.add(a + 1, b"\x06", "OK on a row of the page Reset/Myset opens the entry 5 -> 6 places after the row's own")

    # A lens that stops answering loses PRESENT with no event, and then stock posts none when I take the lens off, so the
    # rule would not see that it was off
    a = 0x7E5323EB
    assert o.get(a, 9) == bytes.fromhex("c809dd6deffeff0004")
    o.add(a, b"\xcb\xcb", "the mount's switch says that the lens is off (0x7E5323CF): `beq` over the lens event when PRESENT is "
          "already 0 -> nops: every removal posts the event (reattach-same-lens)")

    # Nine text ids that no menu shows, in every language: their pointers go to the texts above
    ptr = struct.pack("<9I", *at)
    for entry in range(1, 35):
        blob = Blob(b1, entry)
        off = blob.array + 4 * T_VALUE
        o.ops.append({"type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off:off + 36].hex(), "new": ptr.hex(),
                      "_note": "language %s: the pointers of the texts %d-%d (Anti-Shock 20 to 28 s, which no menu "
                      "offers) -> the new texts in segment 2" % (blob.code, T_VALUE, T_VALUE + 8)})

    C.spec(NAME, "Mysets by Lens (GitHub issue 187; %s): attaching a linked lens in P, A, S or M switches its Myset on. "
           "Shooting Menu 1 > Reset/Myset has a sixth row, Mysets by Lens (setting %d, Off by default); the page of a "
           "saved Myset has Link Lens, or Unlink Lens, below Set and Reset; the row of a linked Myset shows the lens's "
           "focal length. The links and the last lens are in the settings memory's unused tail (0x60404400, 44 B, signed), which goes to "
           "flash at each change of a link. The lens driver posts the lens event at every removal of a lens. With "
           "Debug Log On the log records what the lens rule did (myset_lens, 2835), each change of a link (myset_link, "
           "2836) and each lens that comes or goes (lens_report, 2837). %d B of code and data in four string pools of "
           "segment 2; seven call sites; nine text pointers in every language. Needs the specs of data/builds/%s.json before "
           "it, and after it a log spec, whose dictionary has the _events." % (NOTES, ROW, len(code) + len(menu) + len(more) + len(data), BASE_BUILD), o.ops,
           _events=[dict(ev, spec=NAME, feature="myset") for ev in EVENTS],
           _symbols={k: "0x%08X" % syms[k] for k in ("SEEN", "SHOWN", "LENS", "TICK", "LENSNOW", "FIXL", "OPEN", "WIPE", "FORGET", "CAME",
                                                       "RESET", "REPORT", "ACT", "LINKS", "ITEMS", "VALUE", "SETTEXT", "NUM",
                                                       "ROWNO", "log_put")})

    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; Mysets by Lens: a lens linked to a Myset switches that Myset on when it is attached in P, A, S or M; Shooting "
        "Menu 1, Reset/Myset, has the row Mysets by Lens (Off by default), and the page of a saved Myset has Link Lens "
        "or Unlink Lens; with Debug Log On the log records each lens change and each link (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", desc["specs"], BUILD, "gen/myset/mkspec_lens.py")
    desc["specs"].append("data/specs/%s-log.json" % NAME)
    desc["label"] = LABEL
    desc["first_code"] = True
    desc["menu_differs"] = {"base": BASE_BUILD, "screens": [
        {"prefix": "sm1.00", "why": "Shooting Menu 1, Reset/Myset: the sixth row Mysets by Lens and its Off / On picker"},
    ]}
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
