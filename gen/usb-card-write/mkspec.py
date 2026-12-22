"""Write data/specs/usb-card-write-2.json and its log dictionary, or the build webcam-15: card file writes over USB
mode MTP (cardw.s, experiments/2026-12-19-usb-card-write/NOTES.md).

    uv run python gen/usb-card-write/mkspec.py WORKDIR
    uv run python gen/usb-card-write/mkspec.py --build
    WORKDIR  scratch folder for the assembler files (outside the repository)
    --build  write data/builds/webcam-15.json: webcam-14 with usb-card-write-2 in place of usb-card-write (gen/run.sh
             runs it after gen/usb-screen/mkspec.py writes webcam-14)

webcam-9 to webcam-14 keep data/specs/usb-card-write.json, the spec they were flashed with: its handler received the
data phase into a `scheap` block, whose address has bit 30 set, so the stock receive helper moved nothing and every
path was refused (camera, webcam-14, 2026-12-22: usb_card_refused mode 4 reason 1 bytes 0). usb-card-write-2
receives into a buffer of the stock PTP data pool and answers error 7 when a receive fails. Check: lab.mjs, exit 0.

The base is webcam-8. One hook in builder B (MTP) at 0x7F089987 calls REG_C, which registers 0x948B cardwrite. The
code is in segment 2, in the bytes of the `sdk api` handlers n06-n10 of CustomPrint (printing, an approved group),
whose table words go to a stock `clr d0; retf`. The run passes the card runner's strict reference test
(gen/card-runner/mkspec.py `strict`), and no spec of the base covers its bytes: the handlers p13-p33 and m01-m08,
which console-restore gave back, are still covered by card-runner-10 and myset-modescreen-3. Builder B runs only when
a USB connection in MTP starts, so nothing here runs at power-on or on the update path.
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

NAME, BASE_BUILD, FROZEN = "usb-card-write-2", "webcam-8", "usb-card-write"
BUILD, LABEL, BUILD_BASE = "webcam-15", "2027.03.04", "webcam-14"
NOTES = "experiments/2026-12-19-usb-card-write/NOTES.md"
_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)  # its `handlers` and `strict`
# segment 2: the `sdk api` handlers n06-n10 of CustomPrint, whole functions in address order
FIRST, LAST = "n06", "n10"
LO, HI = 0x7E9B8F2F, 0x7E9B939A
TABLE, STUB = 0x7EBF8180, 0x7E611AE7         # the `sdk api` table (636 x 12 B, handler at +8); stock `clr d0; retf`
SITE, OLD = 0x7F089987, "2c0510" "8501" "9500"   # builder B's 0x1005 registration: mov 0x1005,d0; mov 1,d1; mov 0,a1
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
FEATURE = "usb-card-write"
EVENTS = [
    {"id": 3872, "name": "usb_card_open", "level": "info",
     "doc": "0x948B cardwrite opened a card file over MTP. what.entry: its allow-list entry (0 C:\\DCOLYMP\\E1019999.BIN, "
     "1 C:\\EPM2LOOK.BIN, 2 C:\\EPM2CMD.BIN, 3 C:\\DCIM\\###?????\\LUTC9999.ORF); what.answer: 0x2001; handle: the file",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "entry", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "answer", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "handle", "format": "hex"}]},
    {"id": 3873, "name": "usb_card_close", "level": "info",
     "doc": "0x948B cardwrite closed the card file it wrote over MTP. bytes: the bytes written; answer: 0x2001",
     "args": [{"name": "bytes", "format": "dec"}, {"name": "answer", "format": "hex"}]},
    {"id": 3874, "name": "usb_card_refused", "level": "warn",
     "doc": "0x948B cardwrite answered 0x201D and changed nothing. what.reason: 1 = the path is not on the allow-list, "
     "2 = no file is open, 5 = another mode; what.mode: the mode sent; bytes: the length of its data",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "mode", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "reason", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "bytes", "format": "dec"}]},
    {"id": 3876, "name": "usb_card_remove", "level": "info",
     "doc": "0x948B cardwrite mode 4 removed, or tried to remove, a card file of the allow-list over MTP. what.entry: "
     "its allow-list entry; what.answer: 0x2001 removed (or no such file), 0x2002 the file system refused (a locked card); "
     "result: the file system's result (0 removed)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "entry", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "answer", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "result", "format": "hex"}]},
    {"id": 3875, "name": "usb_card_error", "level": "warn",
     "doc": "0x948B cardwrite answered 0x2002. what.reason: 3 = the open failed (no card, a locked card, a full card), "
     "4 = a short write (the card is full; the file is closed), 6 = no buffer, 7 = the data phase was not received (an "
     "open file is closed); what.mode: the mode sent; bytes: the "
     "bytes written to the file before",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "mode", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "reason", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "bytes", "format": "dec"}]},
]


def dictionary(specs):
    """Write the dictionary: the events of the base build's last dictionary and EVENTS. Return the two build ids."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert L.build_id(d["events"]).hex() == old, prev
    assert not {e["id"] for e in EVENTS} & {e["id"] for e in d["events"]}
    events = d["events"] + [dict(copy.deepcopy(e), spec=FROZEN, feature=FEATURE) for e in EVENTS]  # webcam-9's
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/webcam-9.json: the events of data/logdict/events-%s.json (%s) and the "
                 "card write events of data/specs/%s.json (%s). Written by gen/usb-card-write/mkspec.py."
                 % (old, prev, FROZEN, NOTES))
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
    assert o.get(SITE, len(OLD) // 2).hex() == OLD, "builder B's 0x1005 registration moved"
    assert o.get(LO, HI - LO) == stock[LO - BASE:HI - BASE], "the handlers n06-n10 are in use"
    assert o.get(STUB, 3) == bytes.fromhex("00de00"), "the stub is not stock"
    hs = CR.handlers(blk)
    order = sorted(hs, key=lambda n: hs[n][0])
    names = order[order.index(FIRST):order.index(LAST) + 1]
    assert (hs[names[0]][0], hs[names[-1]][1]) == (LO, HI), [(n, hex(hs[n][0])) for n in names]
    assert CR.strict(blk, hs, names, work) == (LO, HI)
    for s_ in desc["specs"]:  # no spec of the base covers a byte of the run, even with stock bytes
        for op in json.load(open(os.path.join(ROOT, s_)))["ops"]:
            if "new" in op and op.get("block", 0) == 0:
                a = BASE + int(op["offset"], 16)
                assert a + len(op["new"]) // 2 <= LO or a >= HI, (s_, hex(a))
    words = {hs[n][2]: hs[n][0] for n in names}
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = "".join(".equ %s, %d\n" % (n, e["id"]) for n, e in zip(("EV_OPEN", "EV_CLOSE", "EV_REFUSED", "EV_REMOVE", "EV_ERROR"), EVENTS))
    asm += open(os.path.join(HERE, "cardw.s")).read()
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    args += ["--defsym=REGISTER=0x7F08E975", "--defsym=log_put=%#x" % at[2],
             "--section-start=.text=%#x" % LO, "--section-start=.hookc=%#x" % SITE]
    s, ob, e, sb = (os.path.join(work, "cardw." + k) for k in ("s", "o", "elf", "bin"))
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
    assert LO + len(code) <= HI, "cardw.s does not fit: %d B, %d free" % (len(code), HI - LO)
    for at_, w in sorted(words.items()):
        name = [n for n in names if hs[n][0] == w][0]
        o.add(at_, struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s (CustomPrint, printing), handler word: 0x%08X -> 0x%08X, a "
              "stock `clr d0; retf`: the shell command cannot enter the code below" % (TABLE, name, w, STUB))
    o.add(LO, code, "REG_C, cardw (0x948B), its allow-list and its two words (handle, total): %d B in segment 2, in "
          "the bytes of the `sdk api` handlers n06-n10 (CustomPrint) 0x%08X-0x%08X" % (len(code), LO, HI))
    hook = section(".hookc")
    assert len(hook) == len(OLD) // 2 and hook[0] == 0xDD, hook.hex()
    assert struct.unpack("<i", hook[1:5])[0] + SITE == syms["REG_C"]
    o.add(SITE, hook, "builder B (MTP): `mov 0x1005,d0; mov 1,d1; mov 0,a1` -> `call REG_C,[d2,d3,a2,a3],20`, which "
          "registers 0x948B cardwrite and sets d0, d1, a1 as before")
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

    spec(NAME, "Card file writes over USB mode MTP (%s): builder B (MTP) registers 0x948B cardwrite (host to camera). "
         "Mode 1 opens a path of the allow-list (C:\\DCOLYMP\\E1019999.BIN, C:\\EPM2LOOK.BIN, C:\\EPM2CMD.BIN, "
         "C:\\DCIM\\###?????\\LUTC9999.ORF) with \"w\", mode 2 writes the data, mode 3 closes it, mode 4 removes a path of the list, all through the "
         "camera's own file system; any other path or mode answers 0x201D, a failed open, short write or receive 0x2002. The data phase is received into a buffer of the stock PTP data pool (0x7F08EAA5). One "
         "hook at 0x%08X; %d B in segment 2 from 0x%08X; the Debug Log writes usb_card_open, usb_card_close, "
         "usb_card_refused, usb_card_remove and usb_card_error (%d-%d); the build id %s of data/logdict/events-%s.json in the log's "
         "block header. Needs the specs of data/builds/%s.json before it."
         % (NOTES, SITE, len(code), LO, min(e["id"] for e in EVENTS), max(e["id"] for e in EVENTS), bid.hex(), bid.hex(), BASE_BUILD),
         o.ops, _build_id=bid.hex())

    print("code %d B at %#x" % (len(code), LO))


def build():
    """Write data/builds/webcam-15.json: webcam-14 with this spec in place of the frozen one, under its own label."""
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BUILD_BASE + ".json")))
    old, new = "data/specs/%s.json" % FROZEN, "data/specs/%s.json" % NAME
    assert desc["specs"].count(old) == 1 and "(%s)" % old in desc["what"], BUILD_BASE
    d = copy.deepcopy(desc)
    d["specs"] = [new if s_ == old else s_ for s_ in d["specs"]]
    d["what"] = d["what"].replace(d["label"], LABEL).replace("(%s)" % old, "(%s)" % new)
    d["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        d.pop(key, None)
    d["no_stabilizer"].pop("sha256", None)  # menu_differs and boot_differs stay: no menu or boot change
    out = os.path.join(ROOT, "data", "builds", BUILD + ".json")
    if os.path.exists(out):  # keep a recorded camera test
        with open(out) as fh:
            prev = json.load(fh)
        for key in ("sha256", "camera_tested"):
            if key in prev:
                d[key] = prev[key]
        if "sha256" in prev.get("no_stabilizer", {}):
            d["no_stabilizer"]["sha256"] = prev["no_stabilizer"]["sha256"]
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json, label %s" % (BUILD, LABEL))


if __name__ == "__main__":
    build() if sys.argv[1:] == ["--build"] else main()
