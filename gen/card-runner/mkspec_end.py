"""Write the spec SPEC, its log dictionary and the build BUILD (BASE_BUILD with SPEC last): the card runner ends
each run on the Firmware screen, not with three half presses of the shutter button (end.s).

    uv run python gen/card-runner/mkspec_end.py WORKDIR [SPEC BASE_BUILD BUILD LABEL]
    uv run python gen/card-runner/mkspec_end.py WORKDIR --any-mode
    WORKDIR  scratch folder for the assembler files (outside the repository)
    SPEC ... default card-runner-end usb-tools-7 runner-end 2027.01.31; gen/run.sh gives them for each webcam
             build, for example card-runner-end-6 usb-tools-12 webcam-7 2027.02.11
    --any-mode  write only the spec card-runner-end-7: card-runner-end-6 with the walk that reaches the Firmware screen
             in every shooting mode (ANYMODE of end.s). It takes card-runner-end-6's place in a build, so it keeps that
             spec's build id; gen/interval/mkspec_clock.py writes the dictionary with cmd_shown's new text

console-restore moved card-runner-10's code unchanged into the string pool
0x7E813170-0x7E813ED0 of segment 1 (tools/space-ledger/candidates.tsv: nothing reads it); the end's loop is found
there by its bytes. The 82 bytes from the loop to RUNNER's `ret` become `jmp ENDW` and nops; ENDW and its walk go
into the same pool after the last piece that console-restore put there. The Debug Log gets cmd_shown (3335) and
the cmd_end text without the half presses, so the build id in the flush's block header changes.
"""

import copy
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

NAME, BASE_BUILD, BUILD, LABEL = "card-runner-end", "usb-tools-7", "runner-end", "2027.01.31"
if len(sys.argv) == 6:  # the same end on another base: WORKDIR SPEC BASE_BUILD BUILD LABEL (webcam-1)
    NAME, BASE_BUILD, BUILD, LABEL = sys.argv[2:]
ANYMODE, BEFORE = sys.argv[2:] == ["--any-mode"], "card-runner-end-6"
if ANYMODE:
    NAME, BASE_BUILD = "card-runner-end-7", "usb-tools-12"
POOL = (0x7E813170, 0x7E813ED0)                  # console-restore's pool for the runner
LO = 0x7E813DC0                                  # after console-restore's last piece there (BK21, to 0x7E813DBE)
# R_END from `mov 3,d3` (the half presses) to RUNNER's `ret [d2,d3,a2,a3],48`; S_HALF's address is read from it
OLD = re.compile(re.escape(bytes.fromhex("8f038a30fcdd")) + b"(....)" + re.escape(bytes.fromhex("8510cd")), re.S)
SPAN = 82
TAIL = bytes.fromhex("00fc8295d04fbedff030")    # clr d0; movbu d0,(RUN); ret [d2,d3,a2,a3],48
KEYS = {k["name"]: k["code"] for k in json.load(open(os.path.join(ROOT, "data", "cam", "script.json")))["format"]["keys"]}
# Setup Menu, Firmware from live view in P, A, S or M with the cursor at tab 0, row 0: UP wraps from the first tab to
# the last, Setup Menu (lab: the same frame as data/cam/script-screens.json's walk Firmware, MENU RIGHT OK DOWN x5 ...)
WALK = "MENU RIGHT OK UP RIGHT DOWN DOWN DOWN DOWN DOWN RIGHT"
if ANYMODE:  # from SETUP on the mode screen; the first UP wraps to Setup Menu, the second one to its last row, Firmware
    WALK = "OK UP RIGHT UP RIGHT"
PACE = 700                                       # ms after each key
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
NOTES = "gen/card-runner/end.s"
END_DOC = ("The run ended; the flush follows, then the camera opens the Firmware screen (cmd_shown). end.status: 0 every "
           "operation ran, 2 a shell line is on the deny-list, 3 no EPM2CMD.BIN, 4 longer than 2048 B, 5 no live view in "
           "120 s, 6 no console capture, 7 the file does not read or is shorter than its header, 8 not a script of this "
           "format or a malformed operation, 9 the stamp is not this build's stamp of the file; nothing ran unless the "
           "status is 0. end.offset = the offset of the last operation looked at; state = the GUI state")
EVENT = {"id": 3335, "name": "cmd_shown", "level": "info",
         "doc": "After cmd_end and its flush: the runner pressed MENU until still-shooting live view (presses), and in P, "
         "A, S or M set the menu's cursor bytes to tab 0, row 0 and walked to Setup Menu, Firmware; no walk when "
         "presses is 8 (no live view) or 9 (not P, A, S or M). state = the GUI state at the end. A second flush follows",
         "args": [{"name": "presses", "format": "dec"}, {"name": "state", "format": "hex"}]}


def dictionary(specs):
    """Write the dictionary: the build's last one with cmd_end's new text and EVENT. Return the two build ids."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert L.build_id(d["events"]).hex() == old, prev
    assert EVENT["id"] not in {e["id"] for e in d["events"]}
    events = copy.deepcopy(d["events"])
    ends = [e for e in events if e["name"] == "cmd_end"]
    assert len(ends) == 1 and "three half presses" in ends[0]["doc"], ends
    ends[0]["doc"], ends[0]["spec"] = END_DOC, NAME
    feature = ends[0].get("feature")
    events.append(dict(copy.deepcopy(EVENT), spec=NAME, **({"feature": feature} if feature else {})))
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s), cmd_end's text "
                 "without the half presses and cmd_shown of data/specs/%s.json. Written by gen/card-runner/mkspec_end.py."
                 % (BUILD, old, prev, NAME))
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    subprocess.run([sys.executable, "-m", "epm2mod", "--project", ROOT, "log", "compact", out], check=True,
                   stdout=subprocess.DEVNULL)
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def rel_call(blk, at):
    """The target of the `call d16` (0xCD) at address at."""
    assert blk[at - BASE] == 0xCD, hex(at)
    return at + struct.unpack("<h", blk[at - BASE + 1:at - BASE + 3])[0]


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = image(desc["specs"])
    stock, _ = image([])
    hits = [m for m in OLD.finditer(blk) if POOL[0] <= BASE + m.start() < POOL[1]]
    assert len(hits) == 1, len(hits)
    site = BASE + hits[0].start()
    assert blk[site - BASE + SPAN - len(TAIL):site - BASE + SPAN] == TAIL, "R_END's end moved"
    # before the loop: call CARDWAIT (5 B), call F_ORIG (5 B), mov 1,d0 (2 B), movbu d0,(LBUSY) (6 B)
    assert blk[site - BASE - 8:site - BASE] == bytes.fromhex("8001fc8240d04fbe"), "R_END's start moved"
    cardwait, f_orig = rel_call(blk, site - 18), rel_call(blk, site - 13)
    assert blk[site - BASE - 25] == 0xDD, "no log_put call"
    log_put = site - 25 + struct.unpack("<i", blk[site - BASE - 24:site - BASE - 20])[0]
    assert log_put == 0x7E4C9531, hex(log_put)  # log-menu's record routine (data/cam/script.json, lab.log_put)
    o = Ops(blk, b"")
    if ANYMODE:
        ids = [json.load(open(os.path.join(ROOT, "data", "specs", n + ".json")))["_build_id"] for n in
               (os.path.basename(BASE_BUILD), BEFORE)]
        old_id, bid = map(bytes.fromhex, ids)
    else:
        old_id, bid = dictionary(desc["specs"])

    walk = [KEYS[k] for k in WALK.split()]
    assert all(0 < c < 256 for c in walk), walk
    asm = ".equ ANYMODE, %d\n" % ANYMODE + open(os.path.join(HERE, "end.s")).read() % {
        "menu": KEYS["MENU"], "right": KEYS["RIGHT"], "cmd_shown": EVENT["id"], "pace": PACE, "walk_text": WALK,
        "walk": ",".join(str(c) for c in walk)}
    targets = sorted(set(re.findall(r"(?:call|jmp)\s+0x([0-9a-f]{8})", asm)))
    asm = re.sub(r"((?:call|jmp)\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    args += ["--defsym=%s=%#x" % kv for kv in (("CARDWAIT", cardwait), ("F_ORIG", f_orig), ("log_put", log_put))]
    s, ob, e, sb = (os.path.join(work, "end." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "--section-start=.text=%#x" % LO, "--section-start=.site=%#x" % site,
          "-e", "%#x" % LO, "-o", e, ob)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    code, jump = section(".text"), section(".site")
    assert LO + len(code) <= POOL[1], "end.s does not fit: %d B" % len(code)
    if ANYMODE:  # no byte more than the spec whose place it takes
        with open(os.path.join(ROOT, "data", "specs", BEFORE + ".json")) as fh:
            assert len(code) <= len(json.load(fh)["ops"][0]["new"]) // 2, "%d B" % len(code)
    assert blk[LO - BASE:LO - BASE + len(code)] == stock[LO - BASE:LO - BASE + len(code)], "the pool is in use there"
    assert len(jump) <= SPAN
    if ANYMODE:
        how = ("the walk to SETUP on the mode screen (RIGHT until block 99 of the GUI's data model reads 10), the menu "
               "cursor bytes 0x602BE48C and 0x602BE490 to 0 and the walk")
    else:
        how = "the menu cursor bytes 0x602BE48C and 0x602BE490 to 0 and, in P, A, S or M, the walk"
    o.add(LO, code, "ENDW%s: the runner's end, %d B in console-restore's pool of segment 1 that nothing "
          "reads (0x%08X-0x%08X): MENU until live view (at most 8), %s %s at %d ms a key, cmd_shown, a second flush, then "
          "RUNNER's end (capture block, RUN, ret)" % ("" if ANYMODE else ", KP and WALK", len(code), POOL[0], POOL[1], how, WALK, PACE))
    o.add(site, jump + b"\xcb" * (SPAN - len(jump)), "R_END of the card runner (moved by console-restore): the three "
          "half presses of the shutter button (`ui key skey 256`) and RUNNER's end -> `jmp ENDW`%s and nops"
          % (", KP, WALK" if ANYMODE else ""))
    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))
    if ANYMODE:
        how = ("still-shooting or movie live view (at most 8 times), opens the mode screen, presses RIGHT until SETUP, sets the "
               "menu's cursor bytes to tab 0, row 0 and walks")
    else:
        how = ("still-shooting live view (at most 8 times) and, in P, A, S or M (setting 43), sets the menu's cursor bytes to "
               "tab 0, row 0 and walks")
    spec(NAME, "The card runner's end (%s): after cmd_end and its flush, a run ends on the Firmware screen in place "
         "of three half presses of the shutter button, so the end shows on the screen and nothing focuses. R_END "
         "jumps to ENDW, which presses MENU until %s %s; it writes cmd_shown (%d) and flushes again. %d B in the string pool "
         "0x%08X-0x%08X of segment 1. The build id %s of data/logdict/events-%s.json in the log's block header. "
         "Needs the specs of data/builds/%s.json before it."
         % (NOTES, how, WALK, EVENT["id"], len(code), POOL[0], POOL[1], bid.hex(), bid.hex(), BASE_BUILD), o.ops,
         _build_id=bid.hex())
    if ANYMODE:
        return

    desc = dict(desc)
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; a run of Run Custom Script ends on the Firmware screen, not with three half presses of the shutter button, "
        "and with Debug Log On the log records cmd_shown after cmd_end (data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    out = os.path.join(ROOT, "data", "builds", BUILD + ".json")
    with open(out, "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json, code %d B at %#x" % (BUILD, len(code), LO))


if __name__ == "__main__":
    main()
