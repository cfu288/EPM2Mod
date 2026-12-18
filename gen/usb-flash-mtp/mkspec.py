"""Write data/specs/usb-flash-mtp.json, its log dictionary and the release build webcam-8: the stock firmware-update
operations in USB mode MTP (fwmtp.s, experiments/2026-12-18-usb-flash-mtp/NOTES.md).

    uv run python gen/usb-flash-mtp/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The base is usb-lcd-frames (webcam-7-pin-hole-wb with usb-lcd and frame-list), and its log events join usb-lcd's
dictionary. One hook in builder B (MTP) at 0x7F089975 calls REG_F, which registers 0x911C, 0x9121, 0x9122, 0x9123,
0x9117, 0x9120, 0x9119, 0x9124 and 0x9125 to the wrapper fwop. The code is in segment 2, in the bytes of the `sdk api`
handlers n28-n34 of CustomPrint (printing, an approved group; iso-low took n27 the same way), whose table words go to a
stock `clr d0; retf`: segment 3's reclaimed run now holds usb-lcd's L_GUI and frame-list's F_LIST, and the other free
runs are live `sdk api` handlers again since console-restore. Builder B runs only when a USB connection in MTP
starts, so nothing here runs at power-on or on the update path. webcam-8 is the release build of the webcam release:
it keeps the card runner (developer_tool), as myset-panel-14 did for v2026.12.11.
"""

import copy
import json
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402  (gen/log-menu)
from mkspec import BASE, Ops, image, spec  # noqa: E402  (gen/lss-menu)
from epm2mod.eventlog import expand  # noqa: E402

NAME, BASE_BUILD = "usb-flash-mtp", "usb-lcd-frames"
BUILDS = (("webcam-8", "2027.02.25"),)
NOTES = "experiments/2026-12-18-usb-flash-mtp/NOTES.md"
# segment 2: the `sdk api` handlers n28-n34 of CustomPrint (printing, an approved group, as iso-low's n27), whole
# functions in address order; each table word goes to a stock `clr d0; retf`, so no shell line enters them
LO, HI = 0x7E9B9C88, 0x7E9B9E78
TABLE, STUB = 0x7EBF8180, 0x7E611AE7         # the `sdk api` table (636 x 12 B, handler at +8); stock `clr d0; retf`
HANDLERS = {"n28": 0x7E9B9C88, "n29": 0x7E9B9D43, "n30": 0x7E9B9D77, "n31": 0x7E9B9DB8, "n32": 0x7E9B9DEB,
            "n33": 0x7E9B9E1E, "n34": 0x7E9B9E51}
SITE, OLD = 0x7F089975, "2c0410" "8501" "9500"   # builder B's 0x1004 registration: mov 0x1004,d0; mov 1,d1; mov 0,a1
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
FEATURE = "usb-flash"
EVENTS = [
    {"id": 3856, "name": "usb_fw_reg", "level": "info",
     "doc": "A USB connection in MTP built its op list and the build registered the 9 firmware-update operations "
     "(0x911C, 0x9121, 0x9122, 0x9123, 0x9117, 0x9120, 0x9119, 0x9124, 0x9125) to its wrapper",
     "args": [{"name": "count", "format": "dec"}, {"name": "zero", "format": "hex"}]},
    {"id": 3857, "name": "usb_fw_op", "level": "info",
     "doc": "A firmware-update operation over MTP answered. what.op: the operation; what.answer: its response code; "
     "received: the bytes the upload holds (0xA06E02E8). For 0x9119 only the chunk at offset 0, a refused chunk and "
     "the chunk that completes the upload are written",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "op", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "answer", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "received", "format": "dec"}]},
    {"id": 3858, "name": "usb_fw_check", "level": "info",
     "doc": "0x9122 over MTP answered another parameter than the last one written. what.answer: 1 = the check runs, "
     "2 = passed or no check, 3 and 4 = the check failed; what.passed: 1 when the camera's check passed "
     "(0xA06E02EE); state: the check state (0xA06E0300)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "answer", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "passed", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "state", "format": "dec"}]},
    {"id": 3859, "name": "usb_fw_refused", "level": "warn",
     "doc": "0x9123 or 0x9117 over MTP answered 0x2002 and did not start the update. what.reason: 1 = no 0x9121 "
     "in this connection, or 0x9125 or 0x9119 after the last one, 2 = the camera's check has not passed; passed: 0xA06E02EE",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "op", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "reason", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "passed", "format": "dec"}]},
]


def dictionary(specs):
    """Write the dictionary: the events of the base build's last dictionary and EVENTS. Return the two build ids."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert L.build_id(d["events"]).hex() == old, prev
    assert not {e["id"] for e in EVENTS} & {e["id"] for e in d["events"]}
    events = d["events"] + [dict(copy.deepcopy(e), spec=NAME, feature=FEATURE) for e in EVENTS]
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/webcam-8.json: the events of "
                 "data/logdict/events-%s.json (%s) and the update events of data/specs/%s.json (%s). Written by "
                 "gen/usb-flash-mtp/mkspec.py." % (old, prev, NAME, NOTES))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    subprocess.run([sys.executable, "-m", "epm2mod", "--project", ROOT, "log", "compact", out], check=True,
                   stdout=subprocess.DEVNULL)
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = image(desc["specs"])
    stock, _ = image([])
    o = Ops(blk, b"")
    assert o.get(SITE, len(OLD) // 2).hex() == OLD, "builder B's 0x1004 registration moved"
    assert o.get(LO, HI - LO) == stock[LO - BASE:HI - BASE], "the handlers n28-n34 are in use"
    assert o.get(STUB, 3) == bytes.fromhex("00de00"), "the stub is not stock"
    words = {}
    for k in range(636):
        at = TABLE + 12 * k + 8
        w = struct.unpack("<I", o.get(at, 4))[0]
        if LO <= w < HI:
            words[at] = w
    assert sorted(words.values()) == sorted(HANDLERS.values()), {hex(a): hex(w) for a, w in words.items()}
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = "".join(".equ %s, %d\n" % (n, e["id"]) for n, e in zip(("EV_REG", "EV_OP", "EV_CHECK", "EV_REFUSED"), EVENTS))
    asm += open(os.path.join(HERE, "fwmtp.s")).read()
    args = ["--defsym=REGISTER=0x7F08E975", "--defsym=log_put=%#x" % at[2],
            "--section-start=.text=%#x" % LO, "--section-start=.hookf=%#x" % SITE]
    s, ob, e, sb = (os.path.join(work, "fwmtp." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % LO, "-o", e, ob)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code = section(".text")
    assert LO + len(code) <= HI, "fwmtp.s does not fit: %d B, %d free" % (len(code), HI - LO)
    for at, w in sorted(words.items()):
        name = [n for n, a in HANDLERS.items() if a == w][0]
        o.add(at, struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s (CustomPrint, printing), handler word: 0x%08X "
              "-> 0x%08X, a stock `clr d0; retf`: the shell command cannot enter the code below" % (TABLE, name, w, STUB))
    o.add(LO, code, "REG_F, fwop, its table of the 9 update ops and its two words (dirty, last): %d B in segment 2, in "
          "the bytes of the `sdk api` handlers n28-n34 (CustomPrint) 0x%08X-0x%08X" % (len(code), LO, HI))
    hook = section(".hookf")
    assert len(hook) == len(OLD) // 2 and hook[0] == 0xDD, hook.hex()
    assert struct.unpack("<i", hook[1:5])[0] + SITE == syms["REG_F"]
    o.add(SITE, hook, "builder B (MTP): `mov 0x1004,d0; mov 1,d1; mov 0,a1` -> `call REG_F,[d2,d3,a2,a3],20`, which "
          "registers the 9 update ops to fwop and sets d0, d1, a1 as before")
    hits = L.branch_targets_inside([(SITE, len(OLD) // 2)], blk, work)
    assert not hits, hits

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    spec(NAME, "The stock firmware-update operations in USB mode MTP (%s): builder B (MTP) registers 0x911C, 0x9121, "
         "0x9122, 0x9123, 0x9117, 0x9120, 0x9119, 0x9124 and 0x9125 as builder A (Storage) does, to a wrapper that "
         "calls the stock handler and writes a Debug Log record. Over MTP, 0x9123 and 0x9117 start the update only "
         "after the camera's check (0x9121) passed for the data in the buffer; otherwise they answer 0x2002. One hook "
         "at 0x%08X; %d B in segment 2 from 0x%08X; the Debug Log writes usb_fw_reg, usb_fw_op, usb_fw_check and "
         "usb_fw_refused (%d-%d); the build id %s of data/logdict/events-%s.json in the log's block header. Needs the "
         "specs of data/builds/%s.json before it." % (NOTES, SITE, len(code), LO, EVENTS[0]["id"], EVENTS[-1]["id"],
                                                     bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex())

    for build, label in BUILDS:
        d = copy.deepcopy(desc)
        d["what"] = d["what"].replace(d["label"], label) + (
            "; in USB mode MTP the camera takes the stock firmware-update operations, so a computer can update its "
            "firmware over the cable without switching to Storage, and with Debug Log On the log records each "
            "update operation, each change of the check's answer and each refused start (data/specs/%s.json)" % NAME)
        d["specs"] = d["specs"] + ["data/specs/%s.json" % NAME]
        d["label"] = label
        for key in ("sha256", "camera_tested"):
            d.pop(key, None)
        d["no_stabilizer"].pop("sha256", None)  # menu_differs and boot_differs stay: no menu or boot change
        out = os.path.join(ROOT, "data", "builds", build + ".json")
        if os.path.exists(out):  # keep a recorded camera test
            with open(out) as fh:
                old = json.load(fh)
            for key in ("sha256", "camera_tested"):
                if key in old:
                    d[key] = old[key]
            if "sha256" in old.get("no_stabilizer", {}):
                d["no_stabilizer"]["sha256"] = old["no_stabilizer"]["sha256"]
        with open(out, "w") as fh:
            json.dump(d, fh, indent=1)
            fh.write("\n")
        print("wrote data/builds/%s.json, label %s" % (build, label))
    print("code %d B at %#x" % (len(code), LO))


if __name__ == "__main__":
    main()
