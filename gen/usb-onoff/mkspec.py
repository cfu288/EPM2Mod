"""Write the spec usb-onoff, its log dictionary and the build webcam-19: webcam-18 with usb-onoff last.

    uv run python gen/usb-onoff/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

With the USB cable in, a press of ON/OFF does not stop photos (onoff.s). The hook is in Olympus's handler of the power
events, 0x7E9E64CE in segment 2. ONOFF is in the string pool of segment 1 that interval-clock uses, after its code.
Only that handler enters it (docs/dev/load-order.md, section 2).
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "usb-onoff", "webcam-18", "webcam-19", "2027.03.12"
SITE, SITE_OLD = 0x7E9E69A3, "8001dd2f35f8ff0000"  # mov 1,d0; call 0x7E969ED4,[],0
LO, END = (
    0x7E799858,
    0x7E799A10,
)  # after interval-clock's code (tools/freespace.py area)
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
TARGETS = {
    "NOPHOTO": 0x7E969ED4,  # writes d0 to 0x602B0D10; 1: the camera takes no photo
    "PORTS": 0x604F3C24,
    "GUI": 0xBE4FD096,
}
EVENT = {
    "id": 3877,
    "name": "usb_onoff",
    "level": "info",
    "doc": "ON/OFF was pressed with the USB cable in. The camera stays on and still takes photos. gui = the GUI state",
    "args": [{"name": "gui", "format": "hex"}, {"name": "zero", "format": "dec"}],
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
    assert (
        o.get(SITE, 9).hex()
        == SITE_OLD
        == stock[SITE - C.BASE : SITE - C.BASE + 9].hex()
    ), o.get(SITE, 9).hex()
    old_id, bid = C.extend_dictionary(
        desc["specs"],
        [EVENT],
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
        "usb_onoff of data/specs/%s.json. Written by gen/usb-onoff/mkspec.py."
        % (BUILD, old, prev, NAME),
        NAME,
        "usb",
    )
    with open(os.path.join(HERE, "onoff.s")) as fh:
        asm = fh.read() % {"event": EVENT["id"]}
    _, section = C.link_asm(
        work,
        "onoff",
        asm,
        [(".text", LO), (".site", SITE)],
        LO,
        dict(TARGETS, log_put=C.find_log_put(o)).items(),
    )
    code, hook = section(".text"), section(".site")
    assert LO + len(code) <= END, "onoff.s does not fit: %d B" % len(code)
    assert (
        o.get(LO, len(code)) == stock[LO - C.BASE : LO - C.BASE + len(code)]
    ), "the pool is in use there"
    assert len(hook) == 9, hook.hex()
    o.add(
        LO,
        code,
        "ONOFF, %d B in a string pool of segment 1 that nothing reads, entered only from the power event "
        "handler in segment 2: with the cable in (bit 3 of 0x%08X is 0), code 36 writes usb_onoff and not 0x602B0D10; "
        "every other code sets that word as before" % (len(code), TARGETS["PORTS"]),
    )
    o.add(
        SITE,
        hook,
        "the power event handler 0x7E9E64CE, codes 3, 4, 18, 21 and 36: `mov 1,d0; call 0x%08X` -> "
        "call ONOFF 0x%08X" % (TARGETS["NOPHOTO"], LO),
    )
    C.patch_build_id(o, blk, old_id, bid, FLUSH)
    C.spec(
        NAME,
        "With the USB cable in, a press of ON/OFF does not stop photos. Olympus's handler of the power events "
        "0x7E9E64CE sets 0x602B0D10 when ON/OFF is released (code 36), and the camera takes no photo while it is 1. "
        "Only the way to power off clears it, and with the cable in the camera stays on. ONOFF leaves the word alone "
        "for code 36 with the cable in. %d B in segment 1 at 0x%08X; usb_onoff (%d); the build id %s of "
        "data/logdict/events-%s.json in the log's block header (gen/usb-onoff/onoff.s). Needs the specs of "
        "data/builds/%s.json before it."
        % (len(code), LO, EVENT["id"], bid.hex(), bid.hex(), BASE_BUILD),
        o.ops,
        _build_id=bid.hex(),
    )
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; with the USB cable in, a press of ON/OFF does not stop photos, and with Debug Log On the log records the "
        "press (data/specs/%s.json)" % NAME
    )
    desc["specs"].append("data/specs/%s.json" % NAME)
    desc["label"] = LABEL
    C.write_build(
        BUILD, desc
    )  # menu_differs and boot_differs stay: no menu or boot change
    print("code %d B at %#x" % (len(code), LO))


if __name__ == "__main__":
    main()
