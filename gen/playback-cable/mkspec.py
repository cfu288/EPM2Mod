"""Write data/specs/playback-cable-2.json, its log spec and log dictionary, and the test build data/builds/playback-cable-3.json:
with the USB cable in and the camera in MTP, the playback button shows the photos that are on the card, not Olympus's print screen.

    uv run python gen/playback-cable/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The base is webcam-19. PLAN.md has the design, the stock code around it and the test plan. playback.s has the code. Its
sites:

- startPlay 0x7ECE1501 posts GUI event 99 when the cable is in, and that event opens the print screen or the USB screen.
  P_PLAY posts it only when the camera is not in MTP, a webcam session holds it, or the list of photos cannot be read again.
- The app task's GUI state (0x7ECDF6E4, a chain of our own hooks): P_GUI reads the list again before a menu or playback does.
- Builder B's registrations of DeleteObject and of our card write 0x948B: P_DEL and P_CW note that the card has changed.

Without the cable only P_GUI runs, two instructions a pass. Check: lab.mjs, exit 0.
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
_spec.loader.exec_module(runner)  # the `sdk api` handlers and their stub

NAME, BUILD = "playback-cable-2", "playback-cable-3"
BASE_BUILD, LABEL = "webcam-19", "2027.03.31"
# free areas (docs/reference/code-space-map.md): section -> (start, end)
AREAS = {
    ".rebuild": (0x7E9BB6BA, 0x7E9BB74A),  # segment 2: `sdk api` p34, but for two functions at its end that q01 and q23 use
    ".open": (0x7E9BA4CA, 0x7E9BA504),  # segment 2: `sdk api` p04
    ".listlog": (0x7E9B9E50, 0x7E9B9E78),  # segment 2: `sdk api` n34, which card-runner-10 replaced
    ".ops": (0x7E9B933D, 0x7E9B939A),  # segment 2: the end of usb-card-write-2's area
    ".play": (0x7EE3CD98, 0x7EE3CE00),  # segment 3: reclaim-space row 6
}
SITE, OLD, BACK = 0x7ECE15BA, "8063f81234", 0x7ECE15BF  # startPlay, cable in: `mov 99,d0; mov d0,(52,a2)`; its `ret`
HANDLERS = ("p04", "p34")  # of the PENPAL accessory, which the owner gave up (2026-12-28): `sdk api` commands that do nothing now
GUI_SITE = 0x7ECDF6E4  # `jmp` to the last of our hooks on the GUI state
DEL_SITE, DELETE = 0x7F0899FA, 0x7F0940BA  # builder B (MTP): the address in `mov DeleteObject,a0`
CARDW_REG = 0x7E9B8F2F  # REG_C of usb-card-write-2, which registers cardw
DEFS = {
    "s_LOCK": 0x7F091736, "s_UNLOCK": 0x7F0917C5, "s_MOUNT": 0x7F0960FE, "s_CLEAR": 0x7F096158,
    "s_SLEEP": 0x7E449605, "s_DELETE": DELETE,
}
EVENTS = [
    {"id": 3862, "name": "playback_usb", "level": "info",
     "doc": "The playback button was pressed with the USB cable in. what.mode: the USB mode (1 Storage, 2 MTP, 3 and 4 "
     "print, 0 none). what.photos: 1 = the photos, 0 = Olympus's print or USB screen. webcam: usb-tools' writes_off, not "
     "0 while a webcam session holds the camera (read only in mode 2)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "mode", "shift": 0, "bits": 8, "format": "dec"},
         {"name": "photos", "shift": 8, "bits": 8, "format": "dec"}]},
         {"name": "webcam", "format": "dec"}]},
    {"id": 3863, "name": "photo_list", "level": "info",
     "doc": "The computer had changed the card over USB, and playback or a menu opened: the camera read its list of photos "
     "again. result: 0 = read again, 65535 = not now (a file was being written for 2 s, and playback stays closed), "
     "another number = the error of Olympus's scan. what.before and what.after: the number of photos in the list",
     "args": [{"name": "result", "format": "dec"}, {"name": "what", "format": "hex", "fields": [
         {"name": "before", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "after", "shift": 16, "bits": 16, "format": "dec"}]}]},
    {"id": 3864, "name": "delete_refused", "level": "info",
     "doc": "The computer asked to delete a file while the camera showed photos or a menu. The camera answered 0x2019 (busy) "
     "and deleted nothing. handle: the file's MTP handle; gui: the GUI state",
     "args": [{"name": "handle", "format": "dec"}, {"name": "gui", "format": "hex"}]},
]


def main():
    """Write the spec, its log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk, _ = C.image(desc["specs"])
    stock, _ = C.image([])
    o = C.Ops(blk)
    for lo, hi in AREAS.values():
        assert o.get(lo, hi - lo) == stock[lo - C.BASE:hi - C.BASE], "the code area %#x is in use" % lo
    assert o.get(SITE, 5).hex() == OLD and o.get(BACK, 3).hex() == "df3010", "startPlay is not stock"
    assert o.get(GUI_SITE, 1) == b"\xdc" and o.get(DEL_SITE, 4) == struct.pack("<I", DELETE)
    chain = GUI_SITE + struct.unpack("<i", o.get(GUI_SITE + 1, 4))[0]
    at = o.get(CARDW_REG, 24).index(b"\xfc\xdc") + 2  # `mov cardw,a0`
    cardw = struct.unpack("<I", o.get(CARDW_REG + at, 4))[0]
    assert o.get(cardw, 5).hex() == "cff0f8fef0", "cardw's prologue moved: %#x" % cardw
    # closef begins with `mov (handle_u),d0`, the first use of the word that holds the open card file
    handle = {struct.unpack("<I", o.get(a + 2, 4))[0] for a in range(CARDW_REG, AREAS[".ops"][0])
              if o.get(a, 2) == b"\xfc\xa4" and CARDW_REG <= struct.unpack("<I", o.get(a + 2, 4))[0] - 0x40000000 < AREAS[".ops"][0]}
    handle_u = min(handle)
    with open(os.path.join(HERE, "playback.s")) as fh:
        src = fh.read()
    defs = {**DEFS, "log_put": C.find_log_put(o), "BACK": BACK, "CHAIN": chain, "CARDW": cardw, "HANDLE_U": handle_u}
    defs.update({"EV_PLAY": EVENTS[0]["id"], "EV_LIST": EVENTS[1]["id"], "EV_REFUSED": EVENTS[2]["id"]})
    at_ = [(n, lo) for n, (lo, _) in AREAS.items()] + [(".site", SITE), (".gui", GUI_SITE)]
    syms, section = C.link_asm(work, "play", src, at_, AREAS[".play"][0], list(defs.items()))
    for name, (lo, hi) in AREAS.items():
        code = section(name)
        assert len(code) <= hi - lo, "%s does not fit: %d B, %d free" % (name, len(code), hi - lo)
        o.add(lo, code, "playback.s %s: %d B" % (name, len(code)))
        print(name, len(code), "of", hi - lo)
    assert len(section(".site")) == len(section(".gui")) == 5
    handlers = runner.handlers(stock)
    for name in HANDLERS:
        o.add(handlers[name][2], struct.pack("<I", runner.STUB), "`sdk api` table, %s's handler word -> 0x%08X, a stock "
              "`clr d0; retf`: the command does nothing" % (name, runner.STUB))
    o.add(SITE, section(".site"), "startPlay, cable in: `mov 99,d0; mov d0,(52,a2)` -> `jmp P_PLAY` 0x%08X" % syms["P_PLAY"])
    o.add(GUI_SITE, section(".gui"), "GUI state: `jmp 0x%08X` -> `jmp P_GUI` 0x%08X, which ends with the old jump" % (chain, syms["P_GUI"]))
    o.add(DEL_SITE, struct.pack("<I", syms["P_DEL"]), "builder B (MTP): DeleteObject's handler 0x%08X -> P_DEL" % DELETE)
    o.add(CARDW_REG + at, struct.pack("<I", syms["P_CW"]), "REG_C: 0x948B cardwrite's handler 0x%08X -> P_CW" % cardw)
    C.spec(NAME, "With the USB cable in and the camera in MTP, the playback button shows the photos, not Olympus's print "
           "screen or the USB screen. Storage, the print modes and a webcam session stay as before, and a cable that is "
           "plugged in during playback still opens the print screen. After the computer deletes a file or writes one, the "
           "camera reads its list of photos again, with Olympus's own scan, before playback or a menu opens; while playback "
           "or a menu shows, DeleteObject answers 0x2019 and deletes nothing. The Debug Log writes playback_usb (3862), "
           "photo_list (3863) and delete_refused (3864) (gen/playback-cable/PLAN.md). Needs the specs of data/builds/%s.json "
           "before it, and after it a log spec, whose dictionary has the _events." % BASE_BUILD, o.ops,
           _events=[dict(e, spec=NAME, feature="playback over USB") for e in EVENTS])
    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; plugged in over USB in MTP, the playback button shows the photos in place of the print screen, also "
                     "after the computer deleted some (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", desc["specs"], BUILD, "gen/playback-cable/mkspec.py")
    desc["specs"].append("data/specs/%s-log.json" % NAME)
    desc["label"] = LABEL
    C.write_build(BUILD, desc)  # menu_differs and boot_differs stay: no menu or start-up change


if __name__ == "__main__":
    main()
