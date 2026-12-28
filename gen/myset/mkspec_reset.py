"""Write data/specs/myset-reset-basic.json, its log dictionary and data/builds/fix-reset-basic-1.json: Reset, Basic with
a Myset on leaves the Myset and gives the default settings.

    uv run python gen/myset/mkspec_reset.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Olympus's Basic reset writes the settings in use and no bank. With a Myset on, these are the Myset's: the settings from
before it stayed in bank 0 and came back when the Myset was left. The code is reset.s, after usb-flash-screen's code in the
bytes of the `sdk api` handler n10 of CustomPrint (printing), whose table word usb-card-write-2 points at a stock
`clr d0; retf`. One call site, in SettingController::resetSetting (segment 2). The build is fix-preset-mf-1 with this spec last.
"""

import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import common as C  # noqa: E402
import mkspec_log as L  # noqa: E402

BASE = C.BASE

NAME, BASE_BUILD, BUILD, LABEL = "myset-reset-basic", "fix-preset-mf-1", "fix-reset-basic-1", "2027.03.08"
LO, END = 0x7E9B92D7, 0x7E9B939A           # the rest of the handlers n06-n10 after usb-flash-screen's code
HANDLERS = (0x7E9B8F2F, END)               # these handlers, whole
TABLE, ROWS = 0x7EBF8180, 636              # the `sdk api` table, 12 B a row, the handler at +8
SITE, OLD = 0x7E9E7C7A, 0x7E6FCF58         # `call 0x7E6FCF58,[d2],8`
LOGON = 0xBE4FD042                         # the log's state block (gen/log-menu/mkspec_log.py), 2 = Debug Log Off
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENT = {"id": 2834, "name": "myset_reset", "level": "info",
         "doc": "Reset/Myset, Reset, Basic with a Myset on: the Myset is left before the settings are reset. left.myset "
         "= the mode dial state before, 53-56 = Myset1-4; left.dial = the mode dial state now, 1-4 = P, A, S, M; bank = "
         "the bank of settings in use, 0 = the user's own (the reset is then for these). myset_mode follows at the "
         "return to live view",
         "names": {"left.myset": "mode_dial", "left.dial": "mode_dial"},
         "args": [{"name": "left", "format": "hex", "fields": [
             {"name": "myset", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "dial", "shift": 8, "bits": 8, "format": "dec"}]},
             {"name": "bank", "format": "dec"}]}


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b"")
    assert o.get(LO, END - LO) == stock[LO - BASE:END - BASE], "the run's bytes are in use"
    words = [struct.unpack("<I", o.get(TABLE + 12 * k + 8, 4))[0] for k in range(ROWS)]
    assert not [hex(w) for w in words if HANDLERS[0] <= w < HANDLERS[1]], "an `sdk api` command still enters the run"
    old_id, bid = C.extend_dictionary(
        desc["specs"], [EVENT],
        lambda old, prev: ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
                           "myset_reset of data/specs/%s.json. Written by gen/myset/mkspec_reset.py."
                           % (BUILD, old, prev, NAME)),
        NAME, "myset",
    )

    asm = open(os.path.join(HERE, "reset.s")).read()
    button = json.load(open(os.path.join(ROOT, "data", "specs", "myset-button-2.json")))["_symbols"]
    defsyms = [("s_" + t, int(t, 16)) for t in sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))]
    defsyms += [("log_put", C.find_log_put(o)), ("PREV", int(button["PREV"], 16))]
    asm = ".equ EV_RESET, %d\n.equ LOGON, %#x\n" % (EVENT["id"], LOGON) + asm
    syms, section = C.link_asm(work, "reset", asm, [(".x", LO), (".site", SITE)], LO, defsyms)

    code = section(".x")
    assert LO + len(code) <= END, "RESET does not fit: %d B, %d free" % (len(code), END - LO)
    print(".x: %d B at 0x%08X, %d B of the free run left" % (len(code), LO, END - LO - len(code)))
    o.add(LO, code, "RESET: with a Myset on, back to the mode and settings from before it, then the stock Basic reset; in "
          "the bytes of the `sdk api` handler n10 of CustomPrint (printing), after usb-flash-screen's code (free "
          "0x%08X-0x%08X, %d B left)" % (LO, END, END - LO - len(code)))
    hook, was = section(".site"), b"\xdd" + struct.pack("<i", OLD - SITE) + bytes.fromhex("8008")
    assert len(hook) == len(was) and o.get(SITE, len(was)) == was, o.get(SITE, 7).hex()
    o.add(SITE, hook, "SettingController::resetSetting 0x7E9E7C53, Basic: `call 0x7E6FCF58,[d2],8` "
          "(mcon_if_standard_reset) -> `call RESET,[d2,d3],12`, which ends with that call")
    hits = L.branch_targets_inside([(SITE, len(hook))], blk, work)
    assert not hits, hits

    C.patch_build_id(o, blk, old_id, bid, FLUSH)

    C.spec(NAME, "Reset/Myset, Reset, Basic with a Myset on leaves the Myset and gives the default settings, as Basic "
           "does with no Myset on. Before the stock reset the code goes back to the mode and settings from before the "
           "Myset (the mode dial state, then changeMode's own step mcon_if_camera_set), so the reset is for the user's own settings. The "
           "saved Mysets do not change. The Debug Log writes myset_reset (%d). %d B of code in segment 2 (from 0x%08X); "
           "one call site in SettingController::resetSetting (segment 2); the build id %s of data/logdict/events-%s.json "
           "in the log's block header. Needs the specs of data/builds/%s.json before it."
           % (EVENT["id"], len(code), LO, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
           _symbols={"RESET": "0x%08X" % syms["RESET"]})

    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; Reset/Myset, Reset, Basic with a Myset on leaves the Myset and gives the default settings, and "
                     "with Debug Log On the log records it (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
