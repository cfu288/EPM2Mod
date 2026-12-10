"""Write data/specs/myset-label.json, its log dictionary and data/builds/myset-panel-13.json: the label of the Myset
place on the mode screen names the Myset that is on, and only then (experiments/2026-12-10-myset-touch/NOTES.md
section 5).

    uv run python gen/myset/mkspec_label.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

On myset-panel-12, after a Myset was left, the label over the picture's "iAUTO" still read the Myset that the place
held (My1), which reads as that Myset being on. The code is label.s, after myset-touch's TOUCH in the same string pool
of segment 1; one call site in PANEL (myset-panel-4's code, where console-restore moved it). The Debug Log writes
myset_label each time PANEL shows or hides the label. The build myset-panel-13 is myset-panel-12 with this spec last.
"""

import copy
import importlib.util
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.eventlog import expand  # noqa: E402

_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)
BASE = CR.BASE

NAME, BASE_BUILD, BUILD, LABEL = "myset-label", "myset-panel-12", "myset-panel-13", "2027.01.22"
NOTES = "experiments/2026-12-10-myset-touch/NOTES.md"
END = 0x7E799A10                       # the free run of the pool 0x7E79944E-0x7E79A16B ends here
SITE, OLD = 0x7E813AAA, "dda7dd5a00e010"   # PANEL's `call 0x7EDC1851,[d2,d3,a2],16` that shows widget 16, the label
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENT = {"id": 2832, "name": "myset_label", "level": "info",
         "doc": "The label of the Myset place on the mode screen (the cursor on another place, the row Mysets for "
         "iAUTO On, a Myset saved): label.shown 1 = it shows the name of the Myset that is on, 0 = no Myset is on and "
         "the label is hidden, so the picture's iAUTO shows; label.mode: the mode dial state (16-19 = Myset1-4)",
         "args": [{"name": "label", "format": "hex", "fields": [
             {"name": "shown", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "mode", "shift": 8, "bits": 8, "format": "dec"}]},
             {"name": "unused", "format": "hex"}]}


def dictionary(specs):
    """Write the dictionary: the events of the build's last dictionary and myset_label. Return the two build ids."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert L.build_id(d["events"]).hex() == old, prev
    assert EVENT["id"] not in {e["id"] for e in d["events"]}
    events = d["events"] + [dict(copy.deepcopy(EVENT), spec=NAME, feature="myset")]
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and "
                 "myset_label of data/specs/%s.json (%s). Written by gen/myset/mkspec_label.py."
                 % (BUILD, old, prev, NAME, NOTES))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    # the kept form: each event and table once, in data/logdict/definitions.json
    subprocess.run([sys.executable, "-m", "epm2mod", "--project", ROOT, "log", "compact", out], check=True, stdout=subprocess.DEVNULL)
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = CR.image(desc["specs"])
    stock = CR.image([])[0]
    o = CR.Ops(blk, b"")
    touch = json.load(open(os.path.join(ROOT, "data", "specs", "myset-touch.json")))
    lo = max(int(x["_addr"], 16) + len(x["new"]) // 2 for x in touch["ops"] if x["_note"].startswith("TOUCH"))
    pat = "My1".encode("utf-16-le") + b"\0\0" + "My2".encode("utf-16-le")   # panel2.s's MY, moved by console-restore
    my = blk.find(pat)
    assert my > 0 and blk.find(pat, my + 1) < 0
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = ".equ EV_LABEL, %d\n.equ MY, %#x\n" % (EVENT["id"], BASE + my) + open(os.path.join(HERE, "label.s")).read()
    targets = sorted(set(re.findall(r"s_([0-9a-f]{8})", asm)))
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets] + ["--defsym=log_put=%#x" % at[2]]
    args += ["--section-start=.x=%#x" % lo, "--section-start=.shook=%#x" % SITE]
    s, ob, e, sb = (os.path.join(work, "label." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % lo, "-o", e, ob)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code = section(".x")
    assert lo + len(code) <= END and o.get(lo, END - lo) == stock[lo - BASE:END - BASE], "the pool's bytes are in use"
    print(".x: %d B at 0x%08X, %d B of the free run left" % (len(code), lo, END - lo - len(code)))
    o.add(lo, code, "SHOWL: the label of the Myset place names the Myset that is on, or is hidden; in a string pool of "
          "segment 1 that nothing reads, after myset-touch's TOUCH (free 0x%08X-0x%08X, %d B left)"
          % (lo, END, END - lo - len(code)))
    hook = section(".shook")
    assert len(hook) == len(OLD) // 2 and o.get(SITE, len(hook)) == bytes.fromhex(OLD)
    o.add(SITE, hook, "PANEL (myset-panel-4, moved by console-restore): `call 0x7EDC1851,[d2,d3,a2],16` (show the label "
          "over the picture's iAUTO) -> `call SHOWL,[d2,d3,a2],16` (the name of the Myset that is on, or hidden)")

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    CR.spec(NAME, "The label of the Myset place on the mode screen names the Myset that is on, and only then (%s). "
            "With the cursor on another place, PANEL's label over the picture's iAUTO read the Myset that OK on the "
            "place loads, also after that Myset was left. Now it reads the name of the Myset that is on (the mode dial "
            "state 16-19), and with no Myset on it is hidden, so the picture's own iAUTO shows. The list on the place "
            "is as before. The Debug Log writes myset_label (%d). %d B of code in a string pool of segment 1 (from "
            "0x%08X); one call site in PANEL; the build id %s of data/logdict/events-%s.json in the log's block "
            "header. Needs the specs of data/builds/%s.json before it."
            % (NOTES, EVENT["id"], len(code), lo, bid.hex(), bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
            _symbols={k: "0x%08X" % v for k, v in sorted(syms.items()) if k == "SHOWL"})

    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; the label over iAUTO names the Myset that is on, and with no Myset on the place shows iAUTO's "
                     "own label (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    out = os.path.join(ROOT, "data", "builds", BUILD + ".json")
    if os.path.exists(out):
        with open(out) as fh:
            old = json.load(fh)
        record = {key: old[key] for key in ("sha256", "camera_tested") if key in old}
        at2 = list(desc).index("specs") + 1
        desc = dict(list(desc.items())[:at2] + list(record.items()) + list(desc.items())[at2:])
    with open(out, "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json" % BUILD)


if __name__ == "__main__":
    main()
