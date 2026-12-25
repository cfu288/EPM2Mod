"""Run usb-lcd's L_GUI once for every cell of its state x event table in the function emulator. Exit status 0 when
every cell gives the action, the mode call and the log record of the table, and keeps every register and the flags.

    uv run python gen/usb-lcd/cells.py [BUILD]
    BUILD  a build description's name (usb-lcd). From webcam-16 (usb-screen-6) L_GUI in a 0x5xxx or 0x6xxx state
           stops the timer for a webcam session only (usb-tools' writes_off not 0, live 0x101); in webcam-16 not while
           SCRN runs the timer itself (its LIVE flag 2)

A cell is one call of L_GUI as T_GUI makes it: d0 = the GUI state, with the PC state (0x605EFE80), usb-tools' live_on
and the save mode (0x605A5C70) set in RAM. The stock calls are stubs: Set_Save_Brightness_Mode records its argument,
the setting getter returns the Backlit LCD value, log_put records its record. `jmp R_GUI` lands on a `retf` written at
R_GUI, so the call returns to the harness. The full start-up (the timer, the dim and a key's wake) is lab.mjs.
"""

import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import common as C  # noqa: E402
import omemu  # noqa: E402

SPEC = {op["_addr"]: op for op in json.load(open(os.path.join(ROOT, "data", "specs", "usb-lcd.json")))["ops"]}
WRITES_OFF, LIVE_FLAG = 0xBF0EB7FC, 0xBE4FD040 + 123
EV, PC_STATE, LIVE_ON, MODE, LEVEL = 3848, 0x605EFE80, 0xBF0EB7F4, 0x605A5C70, 0x605A5C74
SETMODE, GETSET = 0x7E68D7E2, 0x7E67F822

# GUI states: live view, PC live view (ShootingMovie), menu, playback, the USB mode screen, One Moment, Storage
# connected, MTP connected, another 0x6xxx
STATES = {0x5100: "live view", 0x5300: "movie/PC live view", 0x5700: "menu", 0x3000: "playback",
          0x6001: "USB mode screen", 0x6003: "One Moment", 0x6004: "Storage connected", 0x6005: "MTP connected",
          0x6010: "other PC state"}


def expected(gui, pc, live, mode, webcam, armed):
    """The table: (mode call or None, action or None). Action None means no usb_lcd record."""
    if 0x6003 <= gui <= 0x6005:
        if pc != 2:
            return None, 3                       # not MTP: nothing (never in Storage)
        if live:
            return (0, 4) if mode == 1 else (None, 5)
        return (None, 2) if mode == 1 else (1, 1)
    if gui >> 12 in (5, 6) and pc != 0 and webcam:
        if armed:
            return None, None                    # SCRN runs the timer to see a key
        return (0, 4) if mode == 1 else (None, 5)  # our webcam session: the timer stays off
    if gui == 0x5100 and pc == 2:
        return (None, None) if mode == 1 else (1, 6)  # live view after our session: start it, quietly if it runs
    return None, None                            # every other state: L_GUI does nothing


def main():
    """Run every cell; print one line per failing cell and a summary."""
    name = sys.argv[1] if len(sys.argv) > 1 else "usb-lcd"
    desc = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    blk, _ = C.image(desc["specs"])
    entry = 0x7EE3CC98
    site = blk[0x7EBF2753 - C.BASE:0x7EBF2753 - C.BASE + 5]
    assert site[0] == 0xDC and (0x7EBF2753 + struct.unpack("<i", site[1:5])[0]) & 0xFFFFFFFF == entry, site.hex()
    size = len(SPEC["0x%08X" % entry]["new"]) // 2
    code = blk[entry - C.BASE:entry - C.BASE + size]
    armed = "data/specs/usb-screen-6.json" in desc["specs"]
    by_writes_off = armed or "data/specs/usb-screen-7.json" in desc["specs"]
    assert code[-5] == 0xDC, "L_GUI does not end with jmp R_GUI"
    r_gui = (entry + len(code) - 5 + struct.unpack("<i", code[-4:])[0]) & 0xFFFFFFFF
    log_put = C.find_log_put(C.Ops(blk))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "block0.bin")
        img = bytearray(blk)
        img[r_gui - C.BASE:r_gui - C.BASE + 3] = b"\xde\x00\x00"  # retf [],0: back to the harness's call
        open(path, "wb").write(img)
        fails, cells = [], 0
        with omemu.Emu() as emu:
            emu.load(path)
            for gui in STATES:
                for pc in (0, 1, 2):
                    for live, off in ((0, 0), (1, 0), (1, 1), (1, 40)):
                        for mode in (0, 1):
                            for lcd in (8, 255):
                                cells += 1
                                emu.write(PC_STATE, struct.pack("<I", pc))
                                emu.write(LIVE_ON, struct.pack("<I", live))
                                emu.write(WRITES_OFF, struct.pack("<I", off))
                                emu.write(LIVE_FLAG, bytes([2 if off > 1 else off]))
                                emu.write(MODE, struct.pack("<I", mode))
                                emu.write(LEVEL, struct.pack("<I", 0))
                                stubs = {SETMODE: lambda e, r: {}, GETSET: lambda e, r, v=lcd: {"d0": v},
                                         log_put: lambda e, r: {}}
                                regs = {"d0": gui, "d1": 0x11111111, "d2": 0x22222222, "d3": 0x33333333,
                                        "a0": 0xA0A0A0A0, "a1": 0xA1A1A1A1, "a2": 0xA2A2A2A2, "a3": 0xA3A3A3A3,
                                        "psw": 0x0005}
                                r = emu.call(entry, regs, frame=(0, 0), stubs=stubs)
                                calls = r["stub_calls"]
                                setm = [c["args"]["d0"] for c in calls if c["stub"] == SETMODE]
                                logs = [c["args"] for c in calls if c["stub"] == log_put]
                                want_call, want_action = expected(gui, pc, live, mode, *((off, armed and off > 1) if by_writes_off
                                                                                         else (live, False)))
                                got_action = (logs[0]["d1"] >> 16) & 0xFF if logs else None
                                problems = []
                                if setm != ([] if want_call is None else [want_call]):
                                    problems.append("mode calls %s" % setm)
                                if got_action != want_action or len(logs) > 1:
                                    problems.append("records %s" % [(l["d1"], l["a0"]) for l in logs])
                                if logs and (logs[0]["d0"] & 0xFFFF != EV or logs[0]["d1"] & 0xFFFF != gui
                                             or logs[0]["d1"] >> 24 != pc or logs[0]["a0"] & 0xFF != lcd
                                             or (logs[0]["a0"] >> 24) & 0xFF != live):
                                    problems.append("record fields %s" % logs[0])
                                kept = {k: v for k, v in regs.items() if r["regs"][k] != v}
                                if kept:
                                    problems.append("registers changed %s" % sorted(kept))
                                if problems:
                                    fails.append("FAIL gui %#x (%s) pc %d live_on %d writes_off %d mode %d lcd %d: want call %s action "
                                                 "%s; %s" % (gui, STATES[gui], pc, live, off, mode, lcd, want_call,
                                                             want_action, "; ".join(problems)))
    for line in fails:
        print(line)
    print("%s %d of %d cells" % ("FAIL" if fails else "PASS", cells - len(fails), cells))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
