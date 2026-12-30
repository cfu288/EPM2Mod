"""Write data/specs/playback-cable.json, its log spec and log dictionary, and the test build data/builds/playback-cable-2.json: with the
USB cable in and the camera in MTP, the playback button shows the photos, not Olympus's print screen.

    uv run python gen/playback-cable/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The base is webcam-19. PLAN.md has the design, the stock code around it and the test plan. One site in segment 3:
startPlay 0x7ECE1501 posts GUI event 99 when the cable is in, and that event opens the print screen or the USB screen.
P_PLAY posts it only when the camera is not in MTP or a webcam session holds it. Without the cable no changed
instruction runs. Check: lab.mjs, exit 0.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

NAME, BUILD = "playback-cable", "playback-cable-2"
BASE_BUILD, LABEL = "webcam-19", "2027.03.27"
CODE, CODE_END = 0x7EE3CD98, 0x7EE3CE00  # free in reclaim-space row 6, segment 3
SITE, OLD, BACK = 0x7ECE15BA, "8063f81234", 0x7ECE15BF  # startPlay, cable in: `mov 99,d0; mov d0,(52,a2)`; its `ret`
EVENTS = [
    {"id": 3862, "name": "playback_usb", "level": "info",
     "doc": "The playback button was pressed with the USB cable in. what.mode: the USB mode (1 Storage, 2 MTP, 3 and 4 "
     "print, 0 none). what.photos: 1 = the photos, 0 = Olympus's print or USB screen. webcam: usb-tools' writes_off, not "
     "0 while a webcam session holds the camera (read only in mode 2)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "mode", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "photos", "shift": 8, "bits": 8, "format": "dec"}]},
         {"name": "webcam", "format": "dec"}]},
]

SRC = """
    .equ PC_STATE, 0x605EFE80            # the USB mode that the PC sub-app chose
    .equ WRITES_OFF_U, 0xBF0EB7FC        # in overlay B, which is loaded once the mode is 2
    .text
P_PLAY:                                  # a2 = the handler's output; startPlay's `ret` restores a2 and a3
    mov (PC_STATE),d1
    mov 0,a0
    cmp 2,d1
    bne 1f
    mov (WRITES_OFF_U),a0
    cmp 0,a0
    bne 1f
    mov 0x102,d1                         # MTP and no webcam session: no event 99, so the photos
    bra 2f
1:  extbu d1
    mov 99,d0
    mov d0,(52,a2)
2:  mov EV,d0
    call log_put,[],0
    jmp BACK

    .section .site,"ax"
    jmp P_PLAY
"""


def main():
    """Write the spec, its log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk, _ = C.image(desc["specs"])
    stock, _ = C.image([])
    o = C.Ops(blk)
    assert o.get(CODE, CODE_END - CODE) == stock[CODE - C.BASE:CODE_END - C.BASE], "the code area is in use"
    assert o.get(SITE, 5).hex() == OLD and o.get(BACK, 3).hex() == "df3010", "startPlay is not stock"
    syms, section = C.link_asm(work, "play", SRC, [(".text", CODE), (".site", SITE)], CODE,
                               [("log_put", C.find_log_put(o)), ("EV", EVENTS[0]["id"]), ("BACK", BACK)])
    code, jmp = section(".text"), section(".site")
    assert len(code) <= CODE_END - CODE, "P_PLAY does not fit: %d B" % len(code)
    assert len(jmp) == 5 and jmp[0] == 0xDC, jmp.hex()
    o.add(CODE, code, "P_PLAY (%d B in segment 3, reclaim-space row 6, entered only from startPlay in segment 3)" % len(code))
    o.add(SITE, jmp, "startPlay, cable in: `mov 99,d0; mov d0,(52,a2)` -> `jmp P_PLAY` 0x%08X" % syms["P_PLAY"])
    C.spec(NAME, "With the USB cable in and the camera in MTP, the playback button shows the photos, not Olympus's print "
           "screen or the USB screen. Storage, the print modes and a webcam session stay as before, and a cable that is "
           "plugged in during playback still opens the print screen. The Debug Log writes playback_usb (%d) "
           "(gen/playback-cable/PLAN.md). Needs the specs of data/builds/%s.json before it, and after it a log spec, whose "
           "dictionary has the _events." % (EVENTS[0]["id"], BASE_BUILD), o.ops,
           _events=[dict(e, spec=NAME, feature="playback over USB") for e in EVENTS])
    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; plugged in over USB in MTP, the playback button shows the photos in place of the print screen "
                     "(data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", desc["specs"], BUILD, "gen/playback-cable/mkspec.py")
    desc["specs"].append("data/specs/%s-log.json" % NAME)
    desc["label"] = LABEL
    C.write_build(BUILD, desc)  # menu_differs and boot_differs stay: no menu or start-up change
    print("P_PLAY %d B at %#x" % (len(code), CODE))


if __name__ == "__main__":
    main()
