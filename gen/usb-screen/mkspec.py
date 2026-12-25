"""Write data/specs/usb-screen-7.json and its log dictionary, and webcam-10 to webcam-14 again with the specs they were
flashed with (usb-screen to usb-screen-5): the camera switches its backlight off and on by itself over USB in MTP
(scrn.s), so no computer has to send `sdk api A11`.

    uv run python gen/usb-screen/mkspec.py WORKDIR
    uv run python gen/usb-screen/mkspec.py --build
    WORKDIR  scratch folder for the assembler files (outside the repository)
    --build  write data/builds/webcam-16.json and webcam-17.json: webcam-15 with usb-screen-6 and with usb-screen-7 in
             place of usb-screen-5 (gen/run.sh runs it after gen/usb-card-write/mkspec.py --build writes webcam-15)

The base is webcam-10 without data/specs/usb-screen.json (gen/usb-flash-screen/mkspec.py writes it first). The changes:
- usb-lcd's L_GUI ends with `jmp R_GUI`; it becomes `jmp S_GUI`, which in MTP starts task USRTEST_D once and then
  jumps to R_GUI. L_GUI runs at every GUI state change and key event (task CA_MAIN, segment 3).
- task USRTEST_D (id 0x93, priority 11, stack 0x800; its stock entry 0x7E501E63 prints a line every 3 s; the camera
  never starts it) gets SCRN as its entry: the kernel copies the CPU0 task table into its control blocks at start-up, and
  S_GUI writes the copy 0xA0758B74 (uncached) at run time, before it starts the task, only while it holds the stock entry. So no
  early-loaded byte points into segment 2 (emulator/hookcheck.py).
- the code goes into segment 2, in the bytes of the `sdk api` handlers of CustomPrint (printing, an approved group):
  S_GUI and SCRN in n11-n12, SCRN's flash and wake step and the two op handlers below in n01-n03. Their table words
  go to a stock `clr d0; retf`.
- fwop's row for 0x911C (usb-flash-mtp), the first operation of `epm2mod camera flash`, goes to F_MODE: it marks a
  firmware update, then runs the stock GetFirmwareUpdateMode. From then on SCRN keeps the screen on until the camera
  leaves MTP.
- builder B's 7 bytes that register 0x1007 (0x7F0899AA) call REG_W, which also registers our MTP operation 0x948C,
  W_OP: the computer's wake request.
- usb-lcd's L_GUI in a shooting state jumps to L_WEB, which tests usb-tools' writes_off where L_GUI tested
  live_on: only a webcam session (live 0x101) stops the timer, and a tethered session (live 1) keeps it. SCRN reads the
  same word. While a webcam session streams, S_GUI marks a key's event, and SCRN counts the light's time itself.
SCRN uses the stock Backlit LCD timer and its wake: usb-lcd starts the timer in MTP, the stock code sets the level word
to 1 when it runs out and back to 0 at a key; SCRN turns the backlight off and on at those changes, keeps it off while
our webcam session streams, and lights it when the session ends, in other screens and when the camera leaves MTP. Its
flags are in the log's state block (PST+120, +121, +123 to +127), which log-menu clears at every start. Nothing here
runs on the update path (segment 2 is not loaded there, and S_GUI starts SCRN only in MTP). Check: lab.mjs, exit 0.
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

NAME, BUILD, LABEL, BUILD_BASE = "usb-screen-7", "webcam-17", "2027.03.06", "webcam-15"
# webcam-10 and webcam-11 (both flashed 2026-12-20) keep the specs they were flashed with (usb-screen at #181
# d0cfa1db, usb-screen-2 at 5b5aca2f). In both, SCRN never ran on the camera: there USRTEST_C runs its stock test loop
# from the USB connection on (its stack holds 0x7E501E1D's frames, waiting on a semaphore with no timeout), so the
# start only queues. usb-screen-3 uses USRTEST_D, which the camera never started (its control block's word +0x34 is
# 0 and its stack is untouched, read on webcam-11, 2026-12-20). This generator writes the two old builds again
# unchanged and makes usb-screen-3 for webcam-12.
# webcam-12 (flashed 2026-12-21) did not run SCRN either. The cause of all three: the kernel reads its task control
# blocks through the uncached view (their list nodes are 0xA0758xxx), and S_GUI wrote the entry copy through the cached
# view 0x6075xxxx. The data cache is write-back, so the start read the stock entry from memory, and a later peek read
# ours once the line was written back. usb-screen-4 (webcam-13) writes and reads that word through the uncached view.
# webcam-13 (flashed 2026-12-21) ran SCRN (CHCTR read 0x000F: D-cache on, write-back), but a session that started
# with the screen already off wrote no record: usb-screen-5 (webcam-14) records the session's first off (action 3).
# webcam-14 and webcam-15 (flashed 2026-12-21 and -22) switched the screen off in every session of ours, also after
# live 1, which tethered shooting sends: usb-screen-6 (webcam-16) does it only for a webcam session (live 0x101).
FROZEN_5 = "usb-screen-5"
# webcam-16 (flashed 2026-12-25) took the stock wake for a key and the stock timer for the end of the light. While a
# movie records, the stock code sets the level back to 0 once a second, so the screen lit by itself and stayed lit to
# the session's end. usb-screen-7 (webcam-17) reads the key's own event and counts the time itself.
FROZEN_6 = "usb-screen-6"
BASE_BUILD, FROZEN, FROZEN_2, FROZEN_3, FROZEN_4 = "webcam-10", "usb-screen", "usb-screen-2", "usb-screen-3", "usb-screen-4"
_cr = importlib.util.spec_from_file_location("card_runner_mkspec", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
CR = importlib.util.module_from_spec(_cr)
_cr.loader.exec_module(CR)  # its ALIASES and transfers
# two runs of `sdk api` handlers of CustomPrint (printing), whole, in address order: n11-n12 (.text: S_GUI, SCRN) and
# n01-n03 (.scrx: the flash and wake routines); in both, the table words are the only words that point in
RUNS = {".text": (0x7E9B939A, 0x7E9B9564), ".scrx": (0x7E9B8C98, 0x7E9B8E20)}
HANDLERS = {"n11": 0x7E9B939A, "n12": 0x7E9B9440, "n01": 0x7E9B8C98, "n02": 0x7E9B8CD1, "n03": 0x7E9B8D58}
FWOP = (0x7E9B9C88, 0x7E9B9E78)              # usb-flash-mtp's fwop and its op table
FW_MODE = 0x7F09205A                         # the stock GetFirmwareUpdateMode (0x911C), fwop's first row
SITE, OLD = 0x7F0899AA, "2c0710" "8501" "9500"   # builder B's 0x1007 registration: mov 0x1007,d0; mov 1,d1; mov 0,a1
TABLE, STUB = 0x7EBF8180, 0x7E611AE7         # the `sdk api` table (636 x 12 B, handler at +8); stock `clr d0; retf`
TASK, TASK_ROW, TASK_OLD = 0x93, 0x7E439CD4, 0x7E501E63  # USRTEST_D: its entry word in the CPU0 task table
TCB_ENTRY = 0xA0758B74                       # the kernel's copy of that word in USRTEST_D's control block (+0x4C of
#                                              the block at 0xA0758B28, 0x78 B each), uncached, as the kernel reads it
L_GUI = 0x7EE3CC98                           # usb-lcd's routine; its last instruction is `jmp R_GUI`
LIVE_ON_U, WRITES_OFF_U = 0xBF0EB7F4, 0xBF0EB7FC   # usb-tools' words (gen/usb-tools/mkspec.py VARS), uncached
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
FEATURE = "usb-lcd"
EQU = {"PC_STATE": 0x605EFE80, "LIVE_ON_U": LIVE_ON_U, "WRITES_OFF_U": WRITES_OFF_U, "LEVEL_U": 0xA05A5C74, "GUI_U": 0xBE4FD096,
       "RUN": 0xBE4FD040 + 120, "OFF": 0xBE4FD040 + 121, "LIVE": 0xBE4FD040 + 123, "TICKS": 0xBE4FD040 + 124,
       "FLASH": 0xBE4FD040 + 125, "WAKE": 0xBE4FD040 + 126, "HOLD": 0xBE4FD040 + 127, "MODE_U": 0xA05A5C70,

       "TASK": TASK, "TCB_ENTRY": TCB_ENTRY, "TASK_OLD": TASK_OLD}
EVENTS = [
    {"id": 3861, "name": "usb_screen", "level": "info",
     "doc": "The camera switched its backlight over USB in MTP. what.action: 1 = off, the Backlit LCD time ran out; "
     "2 = on, a key woke the screen (1 and 2 with live_on 1: a tethered session, from webcam-16); 3 = off, our session "
     "shoots (from webcam-16 a webcam session only, live 257); 4 = on, that session ended; 5 = on, another "
     "screen (a menu, an update); 6 = on, the camera left MTP; 7 = refused: the task's entry word was not the stock one, nothing runs (result: "
     "that word); 8 = on, a firmware update started (its first operation, 0x911C): nothing switches the screen off "
     "until the camera leaves MTP; 9 = on, the computer's wake request (our MTP operation 0x948C), the Backlit "
     "LCD timer starts again; 11 = on, a key in a webcam session (from webcam-16), off again (3) after the Backlit LCD "
     "time; 10 = the task did not start (OlyTaSt's answer as result: the stock "
     "test task still ran), tried again at the next GUI event. result: ctrlLcdBacklight's result (0 = API_SUCCESS)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "gui", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "action", "shift": 16, "bits": 8, "format": "dec"},
         {"name": "live_on", "shift": 24, "bits": 8, "format": "dec"}]},
         {"name": "result", "format": "hex"}]},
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
    d["note"] = ("The dictionary of data/builds/webcam-10.json, webcam-11.json and webcam-12.json (one build id: "
                 "the screen event has the same fields in all of them, to webcam-17.json): the events of data/logdict/events-%s.json (%s) and the "
                 "screen event of data/specs/%s.json. Written by gen/usb-screen/mkspec.py." % (old, prev, NAME))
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
    full = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    desc = copy.deepcopy(full)
    desc["specs"] = [s_ for s_ in desc["specs"]
                     if s_ not in ["data/specs/%s.json" % n for n in (NAME, FROZEN, FROZEN_2, FROZEN_3, FROZEN_4,
                                                               FROZEN_5, FROZEN_6)]]
    blk, _ = image(desc["specs"])
    stock, _ = image([])
    o = Ops(blk, b"")
    assert o.get(STUB, 3) == bytes.fromhex("00de00"), "the stub is not stock"
    words = {}
    for k in range(636):
        at = TABLE + 12 * k + 8
        w = struct.unpack("<I", o.get(at, 4))[0]
        if any(lo <= w < hi for lo, hi in RUNS.values()):
            words[at] = w
    assert sorted(words.values()) == sorted(HANDLERS.values()), {hex(a): hex(w) for a, w in words.items()}
    # byte runs inside instructions that read like a word into n11 (scWcsprintf 0x7E9BC739, 0x7E9BC7E5, 0x7E9BC892
    # and 0x7F09D592 through the flash copy's alias): tools/freespace.py's pointer check, which decodes the code,
    # judges them (gen/run.sh's free-space step)
    noise = {0x7E9BC739, 0x7E9BC7E5, 0x7E9BC892, 0x7F09D592}
    transfers = CR.transfers()
    for lo, hi in RUNS.values():
        assert o.get(lo, hi - lo) == stock[lo - BASE:hi - BASE], "the handlers 0x%08X-0x%08X are in use" % (lo, hi)
        wins = []
        for al in CR.ALIASES:
            a0, a1 = (lo + al) & 0xFFFFFFFF, (hi - 1 + al) & 0xFFFFFFFF
            for top in sorted({a0 >> 16, a1 >> 16}):
                pat, i = struct.pack("<H", top), -1
                while (i := blk.find(pat, i + 1)) >= 0:
                    if i >= 2 and lo <= (struct.unpack_from("<I", blk, i - 2)[0] - al) & 0xFFFFFFFF < hi:
                        wins.append(BASE + i - 2)
        mine = sorted(a for a, w in words.items() if lo <= w < hi)
        assert sorted(w for w in wins if w not in noise) == mine, [hex(w) for w in wins]
        # no call, jump or branch from outside the run lands inside (the handlers' own branches stay inside it)
        inward = [(hex(site), hex(t)) for site, _, t in transfers if lo <= t < hi and not lo <= site < hi]
        assert not inward, inward
    assert struct.unpack("<I", o.get(TASK_ROW, 4))[0] == TASK_OLD, "USRTEST_D's entry is not stock"
    lgui = json.load(open(os.path.join(ROOT, "data", "specs", "usb-lcd.json")))["ops"]
    lcode = [op for op in lgui if BASE + int(op["offset"], 16) == L_GUI][0]["new"]
    site = L_GUI + len(lcode) // 2 - 5
    jmp = o.get(site, 5)
    assert jmp[0] == 0xDC, jmp.hex()
    r_gui = (site + struct.unpack("<i", jmp[1:5])[0]) & 0xFFFFFFFF
    code_mtp = o.get(FWOP[0], FWOP[1] - FWOP[0])
    fw_rows = {}
    for op, phase, handler in ((0x911C, 0, FW_MODE),):
        row = struct.pack("<HHI", op, phase, handler)  # fwop's row {u16 op, u16 phase, u32 handler}, found once
        i = code_mtp.find(row)
        assert i >= 0 and code_mtp.find(row, i + 1) < 0 and i % 4 == 0, hex(op)
        fw_rows[op] = FWOP[0] + i + 4
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = "".join(".equ %s, %#x\n" % kv for kv in EQU.items()) + ".equ EV_SCREEN, %d\n" % EVENTS[0]["id"]
    asm += open(os.path.join(HERE, "scrn.s")).read()
    targets = sorted(set(re.findall(r"call\s+s_([0-9a-f]{8})", asm)))
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    args += ["--defsym=log_put=%#x" % at[2], "--defsym=R_GUI=%#x" % r_gui, "--defsym=FW_MODE=%#x" % FW_MODE,
             "--defsym=REGISTER=0x7F08E975", "--section-start=.hookw=%#x" % SITE]
    args += ["--section-start=%s=%#x" % (sec, (lo + 3) & ~3) for sec, (lo, hi) in RUNS.items()]
    # L_GUI's test of our session in a 0x5xxx or 0x6xxx state, its label 6 (stop the timer) and the code after the test
    code = bytes.fromhex(lcode)
    test = b"\xfc\xa4" + struct.pack("<I", EQU["LIVE_ON_U"]) + b"\xa0\x01\xc8"
    assert code.count(test) == 2
    at_ = code.rindex(test)
    args += ["--section-start=.hookl=%#x" % (L_GUI + at_), "--defsym=__hookl=%#x" % (L_GUI + at_),
             "--defsym=L_STOP=%#x" % (L_GUI + at_ + 8 + code[at_ + 9]), "--defsym=L_NOWEB=%#x" % (L_GUI + at_ + 10)]
    s, ob, e, sb = (os.path.join(work, "scrn." + k) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", ob, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % ((RUNS[".text"][0] + 3) & ~3), "-o", e, ob)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        if len(line.split()) != 3:
            continue  # an undefined symbol
        a, _, n = line.split()
        syms[n] = int(a, 16)
    codes = {}
    for sec, (lo, hi) in RUNS.items():
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", sec, e, sb)
        codes[sec] = open(sb, "rb").read()
        assert ((lo + 3) & ~3) + len(codes[sec]) <= hi, "%s does not fit: %d B, %d free" % (sec, len(codes[sec]), hi - lo)

    for at_, w in sorted(words.items()):
        name = [n for n, a in HANDLERS.items() if a == w][0]
        o.add(at_, struct.pack("<I", STUB), "`sdk api` table 0x%08X, %s (CustomPrint, printing), handler word: 0x%08X "
              "-> 0x%08X, a stock `clr d0; retf`: the shell command cannot enter the code below" % (TABLE, name, w, STUB))
    o.add(fw_rows[0x911C], struct.pack("<I", syms["F_MODE"]), "fwop's op table (usb-flash-mtp), 0x911C's handler: "
          "GetFirmwareUpdateMode 0x%08X -> F_MODE 0x%08X, which marks a firmware update first" % (FW_MODE, syms["F_MODE"]))
    assert o.get(SITE, len(OLD) // 2).hex() == OLD, "builder B's 0x1007 registration is not stock"
    L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", ".hookw", e, sb)
    hook = open(sb, "rb").read()
    assert len(hook) == len(OLD) // 2 and hook[0] == 0xDD, hook.hex()
    assert struct.unpack("<i", hook[1:5])[0] + SITE == syms["REG_W"]
    assert not L.branch_targets_inside([(SITE, len(OLD) // 2)], blk, work)
    o.add(SITE, hook, "builder B (MTP): `mov 0x1007,d0; mov 1,d1; mov 0,a1` -> `call REG_W,[d2,d3,a2,a3],20`, which "
          "registers 0x948C, the computer's wake request, and sets d0, d1, a1 as before")
    for sec, what in ((".text", "S_GUI and SCRN: the backlight over USB in MTP, run by the camera"),
                      (".scrx", "F_MODE, REG_W, W_OP (0x948C) and SCRN's flash and wake step, KEY, L_WEB")):
        lo, hi = RUNS[sec]
        o.add((lo + 3) & ~3, codes[sec], "%s (%d B in segment 2, in the bytes of the `sdk api` handlers 0x%08X-0x%08X)"
              % (what, len(codes[sec]), lo, hi))
    new = bytes([0xDC]) + struct.pack("<i", syms["S_GUI"] - site)
    for k in range(5):
        if jmp[k] != new[k]:
            o.add(site + k, new[k:k + 1], "usb-lcd's L_GUI, last instruction: `jmp R_GUI` 0x%08X -> `jmp S_GUI` 0x%08X, "
                  "which ends with that jump (byte %d of the jmp)" % (r_gui, syms["S_GUI"], k))

    L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", ".hookl", e, sb)
    hook = open(sb, "rb").read()
    assert len(hook) <= 10, hook.hex()
    o.add(syms["__hookl"], hook, "usb-lcd's L_GUI, a 0x5xxx or 0x6xxx state: `mov (live_on),d0; cmp 1,d0; beq` -> `jmp "
          "L_WEB`, which tests writes_off, so only a webcam session stops the timer")

    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1], half
        a, b = old_id[half:half + 4], bid[half:half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(BASE + i + 2 + k, b[k:k + 1], "flush task, block header: build id byte %d %02x -> %02x "
                      "(data/logdict/events-%s.json)" % (half + k, a[k], b[k], bid.hex()))

    spec(NAME, "The camera switches its backlight over USB in MTP by itself: off when the Backlit LCD time runs out (the "
         "stock timer's level word), on at a key, off while a webcam session (live 0x101) streams, on when it ends, in other "
         "screens and when the camera leaves MTP; usb_screen (%d) for each. A "
         "tethered session (live 1) keeps the stock timer: usb-lcd's L_GUI and SCRN test usb-tools' writes_off. A key in a webcam session lights the screen for the "
         "Backlit LCD time. Task USRTEST_D (SCRN, started by S_GUI at "
         "the end of usb-lcd's L_GUI) in %d B of segment 2 from 0x%08X; the build id %s of "
         "data/logdict/events-%s.json in the log's block header. Needs the specs of data/builds/%s.json (without "
         "data/specs/%s.json) before it."
         % (EVENTS[0]["id"], sum(map(len, codes.values())), RUNS[".text"][0], bid.hex(), bid.hex(), BASE_BUILD,
            FROZEN), o.ops,
         _build_id=bid.hex())

    frozen_what = ("; plugged in over USB in MTP, the camera switches its screen off after the Backlit LCD time and on at "
                   "a button press, keeps it off during a webcam session and lights it when the session ends "
                   "(data/specs/%s.json)" % FROZEN)
    frozen_2_what = ("; plugged in over USB in MTP, the camera switches its screen off after the Backlit LCD time and on "
                     "at a button press or at the computer's wake request (0x948C), keeps it off during a webcam session "
                     "and lights it when the session ends, and keeps it lit from the first operation of a firmware update "
                     "over USB; the task that does it starts again at the next GUI event when the camera refused its "
                     "start (data/specs/%s.json)" % FROZEN_2)
    frozen_3_what = ("; plugged in over USB in MTP, the camera switches its screen off after the Backlit LCD time and on "
                     "at a button press or at the computer's wake request (0x948C), keeps it off during a webcam session "
                     "and lights it when the session ends, and keeps it lit from the first operation of a firmware update "
                     "over USB, in the test task USRTEST_D, which stock firmware leaves unused (data/specs/%s.json)"
                     % FROZEN_3)
    frozen_4_what = ("; plugged in over USB in MTP, the camera switches its screen off after the Backlit LCD time and on "
                     "at a button press or at the computer's wake request (0x948C), keeps it off during a webcam session "
                     "and lights it when the session ends, and keeps it lit from the first operation of a firmware update "
                     "over USB, in the test task USRTEST_D, whose entry it sets through the uncached view the kernel reads "
                     "(data/specs/%s.json)" % FROZEN_4)
    frozen_5_what = ("; plugged in over USB in MTP, the camera switches its screen off after the Backlit LCD time and on at a "
                "button press or at the computer's wake request (0x948C, which also answers the cache control register), "
                "keeps it off during a webcam session and lights it when the session ends, and keeps it lit from the "
                "first operation of a firmware update over USB; with Debug Log On the log records each change, also a "
                "session that starts with the screen off (data/specs/%s.json)" % FROZEN_5)
    base_what = desc["what"]
    for w in (frozen_what, frozen_2_what, frozen_3_what, frozen_4_what, frozen_5_what):
        base_what = base_what.split(w)[0]  # a second run alone adds none of them again

    def write(build, spec_name, what, label):
        d = copy.deepcopy(desc)
        d["what"] = base_what + what
        d["specs"] = d["specs"] + ["data/specs/%s.json" % spec_name]
        d["label"] = label
        for key in ("sha256", "camera_tested"):
            d.pop(key, None)
        d["no_stabilizer"].pop("sha256", None)
        with open(os.path.join(ROOT, "data", "builds", build + ".json"), "w") as fh:
            json.dump(d, fh, indent=1)
            fh.write("\n")
        print("wrote data/builds/%s.json, label %s" % (build, label))

    write(BASE_BUILD, FROZEN, frozen_what, full["label"])
    write("webcam-11", FROZEN_2, frozen_2_what, "2027.02.28")
    write("webcam-12", FROZEN_3, frozen_3_what, "2027.03.01")
    write("webcam-13", FROZEN_4, frozen_4_what, "2027.03.02")
    write("webcam-14", FROZEN_5, frozen_5_what, "2027.03.03")
    print(", ".join("%s %d B" % (k, len(v)) for k, v in codes.items()),
          " ".join("%s %#x" % (n, syms[n]) for n in ("S_GUI", "SCRN", "STEP", "F_MODE", "W_OP", "light")))


def build():
    """Write webcam-16 and webcam-17: webcam-15 with the frozen usb-screen-6 and with this spec in place of
    usb-screen-5, each under its own label."""
    with open(os.path.join(ROOT, "data", "builds", BUILD_BASE + ".json")) as fh:
        base = json.load(fh)
    old = "data/specs/%s.json" % FROZEN_5
    assert base["specs"].count(old) == 1 and base["what"].endswith("(%s)" % old), BUILD_BASE
    for build_, label, name in (("webcam-16", "2027.03.05", FROZEN_6), (BUILD, LABEL, NAME)):
        d, new = copy.deepcopy(base), "data/specs/%s.json" % name
        d["specs"] = [new if s_ == old else s_ for s_ in d["specs"]]
        d["what"] = d["what"].replace(d["label"], label).replace("(%s)" % old, "(%s)" % new)
        d["what"] += ("; tethered shooting keeps the Backlit LCD time and the wake at a button press: only a webcam "
                      "session keeps the screen off, and there a button press lights it for that time (%s)" % new)
        d["label"] = label
        for key in ("sha256", "camera_tested"):
            d.pop(key, None)
        d["no_stabilizer"].pop("sha256", None)  # menu_differs and boot_differs stay: no menu or boot change
        out = os.path.join(ROOT, "data", "builds", build_ + ".json")
        if os.path.exists(out):  # keep a recorded camera test
            with open(out) as fh:
                prev = json.load(fh)
            tested = {key: prev[key] for key in ("sha256", "camera_tested") if key in prev}
            at = list(d).index("specs") + 1  # where `epm2mod build pin` writes them
            d = dict([*list(d.items())[:at], *tested.items(), *list(d.items())[at:]])
            if "sha256" in prev.get("no_stabilizer", {}):
                d["no_stabilizer"]["sha256"] = prev["no_stabilizer"]["sha256"]
        with open(out, "w") as fh:
            json.dump(d, fh, indent=1)
            fh.write("\n")
        print("wrote data/builds/%s.json, label %s" % (build_, label))


if __name__ == "__main__":
    build() if sys.argv[1:] == ["--build"] else main()
