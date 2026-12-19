"""Write data/specs/usb-flash-screen.json, its log dictionary and the build webcam-10: the backlight on before a firmware
update over USB mode MTP starts (screen.s), so the update screen is never dark as it was for webcam-9 on 2026-12-19.

    uv run python gen/usb-flash-screen/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The base is webcam-9. fwop (gen/usb-flash-mtp/fwmtp.s) calls the stock UpdateInitiate 0x7F092453 for 0x9123 and
0x9117 through two words of its op table, and only after the camera's check passed. Those two words go to SCR_UP,
which switches the backlight on as `sdk api A11 1` does, writes usb_fw_screen and calls UpdateInitiate. The code is
in segment 2, in the free stock bytes after cardw (usb-card-write) in the `sdk api` handlers n06-n10 of CustomPrint,
whose table words usb-card-write already sent to a stock `clr d0; retf`; no word or branch of webcam-9 points into
them. No hook site changes: fwop runs only for these ops in a USB connection in MTP, so nothing here runs at power-on
or on the card update path. Check: lab.mjs (the backlight call comes before
UpdateInitiate, and never for a refused start), exit status 0.
"""

import copy
import importlib.util
import json
import os
import re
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

NAME, BASE_BUILD = "usb-flash-screen", "webcam-9"
BUILDS = (("webcam-10", "2027.02.27"),)
_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)  # its ALIASES and transfers
RUN = (0x7E9B8F2F, 0x7E9B939A)               # the `sdk api` handlers n06-n10: usb-card-write's run; cardw at its start
FWOP = (0x7E9B9C88, 0x7E9B9E78)              # usb-flash-mtp's code: fwop and its op table
UPDATE = 0x7F092453                          # the stock UpdateInitiate (0x9123 and 0x9117)
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
FEATURE = "usb-flash"
EVENTS = [
    {"id": 3860, "name": "usb_fw_screen", "level": "info",
     "doc": "A firmware update over MTP passed its check, and the camera switched its backlight on just before the "
     "update started. what.op: 0x9123 or 0x9117; what.result: ctrlLcdBacklight's result (0 = API_SUCCESS); on: 1",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "op", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "result", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "on", "format": "dec"}]},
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
    d["note"] = ("The dictionary of data/builds/webcam-10.json: the events of data/logdict/events-%s.json (%s) and the "
                 "backlight event of data/specs/%s.json. Written by gen/usb-flash-screen/mkspec.py." % (old, prev, NAME))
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
    cardw = json.load(open(os.path.join(ROOT, "data", "specs", "usb-card-write.json")))["ops"]
    ends = [BASE + int(op["offset"], 16) + len(op["new"]) // 2 for op in cardw
            if RUN[0] <= BASE + int(op["offset"], 16) < RUN[1]]
    assert len(ends) == 1, ends
    LO, HI = (ends[0] + 3) & ~3, RUN[1]
    assert o.get(LO, HI - LO) == stock[LO - BASE:HI - BASE], "the bytes after cardw are in use"
    for s_ in desc["specs"]:  # no spec of the base covers a byte of the run, even with stock bytes
        for op in json.load(open(os.path.join(ROOT, s_)))["ops"]:
            if "new" in op and op.get("block", 0) == 0:
                a = BASE + int(op["offset"], 16)
                assert a + len(op["new"]) // 2 <= LO or a >= HI, (s_, hex(a))
    # the strict reference test of gen/card-runner for this part of the run, in webcam-9: no word in any address
    # alias points into it, and no stock call, jump or branch from outside lands inside
    wins = []
    for al in CR.ALIASES:
        a0, a1 = (LO + al) & 0xFFFFFFFF, (HI - 1 + al) & 0xFFFFFFFF
        for top in sorted({a0 >> 16, a1 >> 16}):
            pat, i = struct.pack("<H", top), -1
            while (i := blk.find(pat, i + 1)) >= 0:
                if i >= 2 and LO <= (struct.unpack_from("<I", blk, i - 2)[0] - al) & 0xFFFFFFFF < HI:
                    wins.append(hex(BASE + i - 2))
    assert not wins, "a window into the bytes after cardw: %s" % wins
    assert not L.branch_targets_inside([(LO, HI - LO)], blk, work)
    # sites inside the run are cardw or dead stock code (the run's table words go to the stub)
    assert not [t for site, _, t in CR.transfers() if LO <= t < HI and not RUN[0] <= site < RUN[1]]
    # fwop's table rows {u16 op, u16 phase 0, u32 UpdateInitiate} for 0x9123 and 0x9117, each found once
    code_mtp = o.get(FWOP[0], FWOP[1] - FWOP[0])
    rows = {}
    for op in (0x9123, 0x9117):
        row = struct.pack("<HHI", op, 0, UPDATE)
        i = code_mtp.find(row)
        assert i >= 0 and code_mtp.find(row, i + 1) < 0 and i % 4 == 0, hex(op)
        rows[op] = FWOP[0] + i + 4
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = ".equ EV_SCREEN, %d\n.equ UPDATE, %#x\n" % (EVENTS[0]["id"], UPDATE)
    asm += open(os.path.join(HERE, "screen.s")).read()
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    args += ["--defsym=log_put=%#x" % at[2], "--section-start=.text=%#x" % LO]
    s, ob, e, sb = (os.path.join(work, "screen." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % LO, "-o", e, ob)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", ".text", e, sb)
    code = open(sb, "rb").read()
    assert LO + len(code) <= HI, "screen.s does not fit: %d B, %d free" % (len(code), HI - LO)
    assert syms["SCR_UP"] == LO

    o.add(LO, code, "SCR_UP: the backlight on (ctrlLcdBacklight 1, as `sdk api A11 1`), usb_fw_screen, then the stock "
          "UpdateInitiate 0x%08X: %d B in segment 2, in the free stock bytes after cardw in the `sdk api` handlers "
          "n06-n10 (CustomPrint) 0x%08X-0x%08X" % (UPDATE, len(code), LO, HI))
    for op, row in sorted(rows.items()):
        o.add(row, struct.pack("<I", LO), "fwop's op table (usb-flash-mtp), 0x%04X's handler: UpdateInitiate 0x%08X "
              "-> SCR_UP 0x%08X, which lights the screen first" % (op, UPDATE, LO))

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    spec(NAME, "The backlight on before a firmware update over USB mode MTP starts: fwop's table words for 0x9123 and "
         "0x9117 go from the stock UpdateInitiate 0x%08X to SCR_UP, which calls CameraCommon::ctrlLcdBacklight(1) as "
         "`sdk api A11 1` does, writes usb_fw_screen (%d) and then calls UpdateInitiate. fwop reaches them only after "
         "the camera's check passed. %d B in segment 2 from 0x%08X; no hook site; the build id %s of "
         "data/logdict/events-%s.json in the log's block header. Needs the specs of data/builds/%s.json before it."
         % (UPDATE, EVENTS[0]["id"], len(code), LO, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex())

    for build, label in BUILDS:
        d = copy.deepcopy(desc)
        d["what"] = d["what"].replace(d["label"], label) + (
            "; a firmware update over USB mode MTP switches the camera's screen on before it starts, so its update "
            "screen and end screen are always visible, and with Debug Log On the log records it (data/specs/%s.json)" % NAME)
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
