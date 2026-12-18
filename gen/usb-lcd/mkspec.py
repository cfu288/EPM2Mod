"""Dim the screen after the Backlit LCD time while the camera is connected over USB in MTP: the spec usb-lcd, its log
dictionary and the build usb-lcd (experiments/2026-12-18-usb-backlight/NOTES.md, PLAN.md).

    uv run python gen/usb-lcd/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Stock firmware arms the Backlit LCD timer (timer 31, setting 161) only from the shooting sub-app, and the cable's plug
event stops it, so the PC sub-app (GUI 0x6003-0x6005) never dims the screen (NOTES.md sections 1 and 2). L_GUI runs
at every GUI state change: log-menu's T_GUI ends with `jmp R_GUI` (the card runner), which becomes `jmp L_GUI`, and
L_GUI ends with `jmp R_GUI`. Every register and the flags are kept. In 0x6003-0x6005 with the PC state 2 (MTP) and no
session of ours (usb-tools' live_on not 1) it calls the stock api_tft_Set_Save_Brightness_Mode(1) when the mode is not
1 already: the stock code then reads setting 161 (255, Hold, never dims) and starts the timer, and a key press wakes
the screen and starts the timer again (stock). In a 0x6xxx or 0x5xxx state while our session holds live view
(live_on 1, PC state not 0) it calls Set_Save_Brightness_Mode(0) when the mode is 1, so the timer never acts during a
webcam session, where the computer sets the backlight. Each call, and each refusal in 0x6003-0x6005, writes usb_lcd.
The code sits in a run of console-restore's string pool in segment 1 (0x7E799818-0x7E799A10) that no spec uses, as
log-pc-off's and usb-tools-12's code do; only T_GUI, in segment 2, enters it, so it never runs before segment 2 is
loaded and never on the update path. The build usb-lcd is webcam-7-pin-hole-wb with
this spec last.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "usb-lcd", "webcam-7-pin-hole-wb", "usb-lcd", "2027.02.16"
NOTES = "experiments/2026-12-18-usb-backlight/NOTES.md"
TGUI_JMP = 0x7EBF2753                     # log-menu's T_GUI, last instruction: jmp R_GUI (card-runner-10)
# a run of console-restore's string pool in segment 1 that no spec of the base uses (tools/freespace.py area 0x7E799818),
# beside usb-tools-12's gates and log-pc-off's code; the reclaimed `sdk` run that NOTES.md section 5 names holds the
# `sdk api` handlers p32 and p33 again since console-restore, so it has no room
CODE, CODE_END = 0x7E799818, 0x7E799A10
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)          # the flush task: the log block header's build id
PC_STATE = 0x605EFE80                     # the PC sub-app's USB mode: 0 none, 1 Storage, 2 MTP (NOTES.md section 2)
LIVE_ON_U = 0x7F0EB7F4 + 0x40000000       # usb-tools-12's live_on (overlay B), the uncached view as usb.s reads it
MODE, LEVEL = 0x605A5C70, 0x605A5C74      # the save mode (1 = timer on) and the level (0 bright, 1 saved)
TARGETS = {"SETMODE": 0x7E68D7E2,         # api_tft_Set_Save_Brightness_Mode(d0), `call ...,[d2],8` as its callers
           "GETSET": 0x7E67F822}          # the setting getter that SETMODE uses for 161, `call ...,[],4`
EVENTS = [
    {"id": 3848, "name": "usb_lcd", "level": "info",
     "doc": "A GUI state change in the PC sub-app (0x6003-0x6005), or in a 0x5xxx/0x6xxx state while our USB session "
     "holds live view. what.action: 1 = the Backlit LCD timer started (MTP, no session), 2 = it runs already, "
     "3 = not MTP (Storage or no mode yet): nothing done, 4 = stopped for our session, 5 = our session and no timer "
     "to stop. state: setting 161 (Backlit LCD: 8, 30, 60 s, 255 Hold), the save mode and the level (0 bright, "
     "1 dimmed) after the action, and usb-tools' live_on",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "gui", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "action", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "pc", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "state", "format": "hex", "fields": [
             {"name": "backlit_lcd", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "mode", "shift": 8, "bits": 8, "format": "dec"},
             {"name": "level", "shift": 16, "bits": 8, "format": "dec"},
             {"name": "live_on", "shift": 24, "bits": 8, "format": "dec"}]}]},
]

SRC = """
    .equ PC_STATE, %(pc)#x
    .equ LIVE_ON_U, %(live)#x
    .equ MODE, %(mode)#x
    .equ LEVEL, %(level)#x
    .equ EV_LCD, %(ev)d
    .text
# L_GUI: from the end of log-menu's T_GUI (task CA_MAIN, d0 = the new GUI state, every register as at the hook); it
# ends with the jump that was there, to R_GUI. Every register and the flags are kept.
L_GUI:
    movm [d2,d3,a2,other],(sp)
    mov psw,d2
    mov d0,d3
    add -0x6003,d0               # 0x6003-0x6005: the PC sub-app's states after the USB mode is chosen
    cmp 2,d0
    bhi 5f
    mov 3,a2                     # 3: not MTP, nothing done (never in Storage)
    mov (PC_STATE),d0
    cmp 2,d0
    bne 8f
    mov (LIVE_ON_U),d0
    cmp 1,d0
    beq 6f
    mov 2,a2                     # 2: the timer runs already
    mov (MODE),d0
    cmp 1,d0
    beq 8f
    mov 1,a2                     # 1: start it; the stock code reads setting 161 (Hold: no timer)
    mov 1,d0
    call SETMODE,[d2],8
    bra 8f
5:  mov d3,d0                    # a shooting (0x5xxx) or other PC (0x6xxx) state: only while our session runs
    lsr 12,d0
    cmp 5,d0
    beq 4f
    cmp 6,d0
    bne 9f
4:  mov (PC_STATE),d0            # live_on is in overlay B, loaded once a USB mode is chosen
    cmp 0,d0
    beq 9f
    mov (LIVE_ON_U),d0
    cmp 1,d0
    bne 9f
6:  mov 5,a2                     # 5: our session, no timer to stop
    mov (MODE),d0
    cmp 1,d0
    bne 8f
    mov 4,a2                     # 4: stop it for our session (the computer sets the backlight)
    clr d0
    call SETMODE,[d2],8
8:  mov 161,d0                   # usb_lcd: gui | action << 16 | pc << 24, 161 | mode << 8 | level << 16 | live_on << 24
    call GETSET,[],4
    extbu d0
    mov d0,d1
    movbu (MODE),d0
    asl 8,d0
    or d0,d1
    movbu (LEVEL),d0
    asl 16,d0
    or d0,d1
    movbu (LIVE_ON_U),d0
    asl 24,d0
    or d0,d1
    mov d1,a0
    mov a2,d1
    asl 16,d1
    movbu (PC_STATE),d0
    asl 24,d0
    or d0,d1
    mov d3,d0
    exthu d0
    or d0,d1
    mov EV_LCD,d0
    call log_put,[],0
9:  mov d2,psw
    nop
    nop
    movm (sp),[d2,d3,a2,other]
    jmp R_GUI
""" % dict(pc=PC_STATE, live=LIVE_ON_U, mode=MODE, level=LEVEL, ev=EVENTS[0]["id"])


def main():
    """Write the spec, its log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    o = C.Ops(blk)
    site = o.get(TGUI_JMP, 5)
    assert site[0] == 0xDC, "T_GUI does not end with a 32-bit jmp: %s" % site.hex()
    r_gui = (TGUI_JMP + struct.unpack("<i", site[1:5])[0]) & 0xFFFFFFFF
    assert o.get(r_gui, 1)[0] == 0xCF, "R_GUI does not start with movm: %#x" % r_gui
    stock = C.image([])[0]
    assert o.get(CODE, CODE_END - CODE) == stock[CODE - C.BASE:CODE_END - C.BASE], "the code area is in use"
    old_id, bid = C.extend_dictionary(
        desc["specs"], EVENTS,
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
        "usb_lcd of data/specs/%s.json (%s). Written by gen/usb-lcd/mkspec.py." % (BUILD, old, prev, NAME, NOTES),
        NAME, "usb-lcd")
    ext = dict(TARGETS, R_GUI=r_gui, log_put=C.find_log_put(o))
    syms, section = C.link_asm(work, "lcd", SRC, [(".text", CODE)], CODE, ext.items())
    code = section(".text")
    assert CODE + len(code) <= CODE_END, "L_GUI does not fit: %d B" % len(code)
    o.add(CODE, code, "L_GUI (%d B in console-restore's string pool, entered only from T_GUI in segment 2): in 0x6003-0x6005 with the PC state 2 (MTP) "
          "and no session of ours, Set_Save_Brightness_Mode(1) when the mode is not 1; in a 0x5xxx/0x6xxx state while "
          "live_on is 1, Set_Save_Brightness_Mode(0) when the mode is 1; writes usb_lcd; then jmp R_GUI" % len(code))
    _, site_section = C.link_asm(work, "site", "    .text\n    jmp L_GUI\n", [(".text", TGUI_JMP)], TGUI_JMP,
                                 [("L_GUI", syms["L_GUI"])])
    jmp = site_section(".text")
    assert len(jmp) == 5 and jmp[0] == 0xDC, jmp.hex()
    # only the bytes that change: the jump's displacement is an in-place edit of console-restore's and card-runner-10's
    # output, which tools/freespace.py follows only over the same bytes
    old = o.get(TGUI_JMP, 5)
    lo = next(i for i in range(5) if old[i] != jmp[i])
    hi = next(i for i in range(5, 0, -1) if old[i - 1] != jmp[i - 1])
    o.add(TGUI_JMP + lo, jmp[lo:hi], "log-menu's T_GUI, last instruction: `jmp R_GUI` 0x%08X -> `jmp L_GUI` 0x%08X, "
          "which ends with that jump (bytes %d-%d of the jmp)" % (r_gui, syms["L_GUI"], lo, hi - 1))
    C.patch_build_id(o, blk, old_id, bid, FLUSH)
    C.spec(NAME, "While the camera is connected over USB in MTP and no session of ours holds live view, start the "
           "Backlit LCD timer (setting 161, stock api_tft_Set_Save_Brightness_Mode(1)) at each GUI state change of the "
           "PC sub-app (0x6003-0x6005), so the screen dims after the user's Backlit LCD time and a key wakes it; never "
           "in Storage; while our session holds live view, stop it (mode 0). %d B at 0x%08X (a run of console-restore's string pool, entered only from segment 2) and one "
           "5-byte jump at the end of log-menu's T_GUI; the Debug Log writes usb_lcd (%d); the build id %s of "
           "data/logdict/events-%s.json in the log's block header (%s). Needs the specs of data/builds/%s.json "
           "before it." % (len(code), CODE, EVENTS[0]["id"], bid.hex(), bid.hex(), NOTES, BASE_BUILD),
           o.ops, _build_id=bid.hex())
    desc = dict(desc)
    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; while the camera is connected over USB in MTP with no webcam session, the screen dims after "
                     "the Backlit LCD time and a button press wakes it, as in normal use; never in Storage, and the "
                     "timer is stopped while a webcam session holds live view; with Debug Log On the log records "
                     "each start, refusal and stop (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    desc["no_stabilizer"] = {k: v for k, v in desc["no_stabilizer"].items() if k != "sha256"}
    C.write_build(BUILD, desc)  # menu_differs stays: usb-lcd changes no menu screen
    print("code %d B at %#x, L_GUI %#x, R_GUI %#x" % (len(code), CODE, syms["L_GUI"], r_gui))


if __name__ == "__main__":
    main()
