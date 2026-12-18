"""Write data/specs/usb-tools-12.json, its log dictionary and data/builds/usb-tools-12.json: the PTP operations 0x9484
peek, 0x9487 live, 0x948A nolimit and 0x9489 objsync for USB live view and tethering, and the switch that keeps a live view recording off the card
(experiments/2026-12-11-usb-live-view/PLAN.md, NOTES.md, ENCODER-NO-CARD.md).

    uv run python gen/usb-tools/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The code is usb.s, in the 0xFF tail of overlay B (0x7F0EB484-0x7F0EB800). Overlay B is copied from flash at every
normal start (never on the update path), and its builders run only when a USB connection starts, so nothing here runs
at power-on. The kernel's word 0x7F0EB484 at 0x7E44B720 is the start of overlay B's constructor table, which the
walker 0x7E44B6B0 reads with a count of 0 (case 5, `mov 0,d2`), so it reads none of the tail. Two hook sites replace
the first 7 bytes of one registration each in builder A (Storage) and builder B (MTP) with a call to REG_A or REG_B,
which register 0x9484, 0x9487, 0x948A and 0x9489, set the registers those bytes set, and return to the stock registration. The Debug Log writes usb_tools_reg at each op list build,
usb_peek_refused at each refused peek, usb_live_start at each live and usb_nolimit at each nolimit.

Card writes off (usb-tools-3): live with 0x100 in its parameter sets a word in the tail, `writes_off`. A third hook
replaces CloseSession's clear of the session word (0x7F0937D1, overlay B) with a call that also clears `writes_off` and
writes usb_session_close. The movie writer's call of fileif_fwrite and its error path (0x7E6D70C2-0x7E6D7104, segment
1) are rewritten in place: while `writes_off` is 1 and a session is open, a write is reported as done and nothing is
written. That code stays in segment 1 because the writer is there: the only other place, the muxer's sink in segment
3, writes asynchronously and would have to fake the packet return too (ENCODER-NO-CARD.md, option 6). It reads the
word in overlay B as data and jumps nowhere outside segment 1; it runs only while a movie records.
USB mode MTP (usb-tools-4): live also sets `live_on`, which CloseSession, TPC_OFF and a new op list clear. While it
is 1, the ADJ gate 0x7F08CDAC passes vendor operations from the MTP queue to the factory responder as it does those
of the Storage wrapper, so the shell (0x902B, 0x902A) answers over MTP (a jump at 0x7F08CDAF to `adjgate`). The PC
sub-app's state 0x6005 (MTP connected) takes the list of state 0x6004 (Storage connected), which adds the status-50
events that start shooting: a data word and a count in segment 3's table 0x7EEDAD70. The factory responder keeps its
own session, which it opens and closes when the dispatcher tells it of the wrapper's OpenSession and CloseSession; live
(when it sets `live_on`) and CloseSession (when `live_on` was 1) tell it the same way, so the shell does not answer
0x2003 over MTP (Mark One gave the E-M5's MTP
state the same list). Stock firmware never sends status 50, so a normal MTP connection is unchanged.
usb-tools-5 replaces usb-tools-4 (flashed 2026-12-12: over MTP the shell answered 0x2003, because the factory
responder never heard of a session, and ImageCaptureCore kept the session open, so CloseSession never came), which
replaced usb-tools-3. usb-tools-6 adds objsync (0x9489), whose handler is in segment 2 (the `sdk` name list, from
SEG2): it scans the card with the stock scan in the upper half of the node pool, adds each object that the list does
not hold with the stock insert under a new handle, and sends ObjectAdded for it, so a photo taken during our session
reaches the computer and no handle the computer knows changes (MTP-OBJECTS.md). usb-tools-7 replaces usb-tools-6
(flashed 2026-12-12: the camera froze when objsync scanned the card while a photo was being saved): objsync waits
while RecordController writes to the card. The build usb-tools-7 is myset-panel-14 with this
spec last; it is a developer build: peek reads any RAM address over the cable.
usb-tools-8 replaces usb-tools-7: the gather operation 0x9488 (unused by the computer since usb-tools-3) gives its place
to 0x948A nolimit, which sets the recorder's frame limit to 7,158,278 while the card writes are off and a session is
open, so a webcam session's recording does not end at its stock limit (experiments/2026-12-13-webcam-rebuild/
RECORDING-END.md on rebuild/webcam).
usb-tools-10 replaces usb-tools-9 (whose nolimit modes 1 and 2 wrote the muxer's counts from the wrong CPU, camera
2026-12-13): nolimit takes mode 0 only, and two segment-3 hooks call gates in segment 2 that wrap a full muxer sample
table in the muxer's own call, under the same guard (RECORDING-END.md sections 7 and 8).
usb-tools-11 replaces usb-tools-10: the same code, with the gates moved out of the `sdk api` handler p32, which
console-restore had made live again (the console check failed on webcam-5: p32 and p33 lost their prompt), into a run
of console-restore's string pool in segment 1 that no spec uses (tools/freespace.py checks live handlers now).
usb-tools-12 replaces usb-tools-11: wrapfull returns at once when the track's capacity is 0 (a table the muxer has not
set up, as its track constructor 0x7EEADE66 leaves it): no reset and no usb_table_wrap, so the add is refused as stock.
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

NAME, BASE_BUILD, BUILD, LABEL = "usb-tools-12", "myset-panel-14", "usb-tools-12", "2027.02.10"
NOTES = "experiments/2026-12-11-usb-live-view/NOTES.md, ENCODER-NO-CARD.md, MTP-OBJECTS.md"
SEG2, SEG2_END = 0x7EBF2280, 0x7EBF2512             # 658 B of the `sdk` name list that no spec of the base changes
SEG2B, SEG2B_END = 0x7ECB0FED, 0x7ECB1000           # 19 B of segment 2's 0xFF tail that no spec of the base uses
LO, END = 0x7F0EB488, 0x7F0EB800                 # overlay B's 0xFF tail is 0x7F0EB484-0x7F0EB800
CTOR = (0x7E44B71E, "fcde84b40e7f")              # `mov 0x7F0EB484,a2`: overlay B's constructor table, count 0
CTOR_COUNT = (0x7E44B714, "fcce00000000")        # `mov 0,d2` before it
SITE_A, OLD_A = 0x7F0898D6, "fccc17910000" "04"   # 0x9117 registration: mov 0x9117,d0; clr d1
SITE_B, OLD_B = 0x7F089941, "2c0110" "8501" "9501"   # 0x1001 registration: mov 0x1001,d0; mov 1,d1; mov 1,a1
SITE_C, OLD_C = 0x7F0937D1, "00" "fc834c036ea0"     # CloseSession: clr d0; movhu d0,(0xA06E034C)
SITE_D, OLD_D = 0x7F089442, "92" "fcdc22380d7f"     # TPC_OFF: mov a0,a2; mov 0x7F0D3822,a0
# the muxer's capacity tests (segment 3): video `mov (a0),d0; mov (20,sp),d1; inc d0; add 396,d1`, audio
# `mov 404,a1; add a0,a1; mov a1,(8,sp)`; and the gates' place: a run of console-restore's string pool
# 0x7E79944E-0x7E79A16B in segment 1 (tools/space-ledger/candidates.tsv, exp-restore 2026-12-09) that no spec of the
# base uses (tools/freespace.py area 0x7E799790: free 0x7E79978F-0x7E799A10)
SITE_V, OLD_V = 0x7EEAE2D8, "70591440fac18c01"
SITE_T, OLD_T = 0x7EEB117D, "259401f1714708"
SEG2C, SEG2C_END = 0x7E799790, 0x7E799A10
VARS = 0x7F0EB7F4                                   # live_on, saved_a1, writes_off (camlink.WRITES_OFF_WORD: the third)
SITE_E, OLD_E = 0x7F08CDAF, "cd72c50004"            # the ADJ gate: call 0x7F089321,[],4
# the PC sub-app's state table 0x7EEDAD70 {state, list, count}: 0x6005's list (3 entries) becomes 0x6004's (8), which
# holds the same 3 and the link callback's status-50 events 0x0300004E-52; stock sends status 50 never, only live does
STATE_6005, OLD_6005, NEW_6005 = 0x7EEDADAC, "05600000" "c0a7ed7e" "03000000", "05600000" "40a7ed7e" "08000000"
# QT_FILE's writer from its fileif_fwrite call to its `clr d0; ret [d2,d3,a2],16` at 0x7E6D7105, which stays
SITE_W = 0x7E6D70C2
OLD_W = ("800189" "98" "dd73e2eeff0018" "83" "ab" "c836" "fccc00800000" "fcdca24a807e" "cde0a22008"
         "fccc28000704" "fccd02ff0000" "9000" "dd1c9e1a00c00c" "80ff" "fcdcd14a807e" "8d" "cd4fa38008")
TARGETS = {"REGISTER": 0x7F08E975, "PTP_SEND": 0x7F08EAF5, "PC_CALLBACK": 0x7ECE0A5F, "FWRITE": 0x7E5C5339,
           "EVPOST": 0x7E880F0C, "QUEUE_IS_WRAPPER": 0x7F089321, "ADJ_BACK": 0x7F08CDB4, "ADJ_NOTE": 0x7F08D214,
           # objsync: what OpenSession 0x7F09368A calls in plain mode, CloseSession's database close, the event sender
           "DB_CLOSE": 0x7F08FA37, "DRIVE": 0x7E67F822, "STORAGE_ID": 0x7F09347F, "FILTER_SET": 0x7F08A7D2,
           "DB_OPEN": 0x7F08FA0B, "FILTER": 0x7F08A7E3, "EVENT": 0x7F08ECAF, "INSERT": 0x7F09165C,
           # the audio add-sample's next instruction after its capacity test set-up (agate jumps back there)
           "A_BACK": 0x7EEB1184}
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
EVENTS = [
    {"id": 3840, "name": "usb_tools_reg", "level": "info",
     "doc": "A USB connection built its op list and the build registered 0x9484 peek, 0x9487 live and 0x948A nolimit. builder: 0 = "
     "builder A (Storage), 1 = builder B (MTP)",
     "args": [{"name": "builder", "format": "dec"}, {"name": "zero", "format": "hex"}]},
    {"id": 3841, "name": "usb_peek_refused", "level": "warn",
     "doc": "0x9484 peek answered 0x201D and sent nothing: the address is odd or outside 0x80000000-0xBFFFFFFF, the "
     "length is 0 or over 2 MiB, or the range runs past 0xC0000000",
     "args": [{"name": "address", "format": "hex"}, {"name": "length", "format": "hex"}]},
    {"id": 3842, "name": "usb_live_start", "level": "info",
     "doc": "0x9487 live. what.answer: 0x2001 = the link callback got status 50 with the parameter's low byte and "
     "the card writes are off for the session when the parameter has 0x100 (257, 258), or 512 ended the session "
     "(live_on and writes_off cleared), or 3 opened our session only (live_on set, no status 50, writes_off as it was), "
     "0x201D = the parameter is not 1, 2, 3, 257, 258 or 512, 0x2019 = no PC object (the word 0x605EFEB0 is 0 or not of the PC class); what.parameter: the "
     "parameter sent. object: the word 0x605EFEB0",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "answer", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "parameter", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "object", "format": "hex"}]},
    {"id": 3846, "name": "usb_nolimit", "level": "info",
     "doc": "0x948A nolimit, mode 0. limit: the recorder's frame limit (ctx+40, 0x605B1D44) after; answer: 0x2001 = it "
     "was set to 7,158,278 (card writes off and a PTP session open), 0x2019 = nothing stored (card writes on, or no "
     "session), so the recording keeps its stock limit",
     "args": [{"name": "limit", "format": "dec"}, {"name": "answer", "format": "hex"}]},
    {"id": 3844, "name": "usb_session_close", "level": "info",
     "doc": "CloseSession closed the PTP session and switched the card writes back on. writes_off: 0 when they were on; "
     "n >= 1 when a live with 0x100 had switched them off, and n - 1 movie writes were skipped",
     "args": [{"name": "writes_off", "format": "dec"}, {"name": "zero", "format": "hex"}]},
    {"id": 3845, "name": "usb_objsync", "level": "info",
     "doc": "0x9489 objsync. what.answer: 0x2001 = the card was scanned and each object the list did not hold was added "
     "under a new handle with ObjectAdded, 0x2019 = not now (no live session of ours, the list not in use in plain "
     "mode, or a movie writing to the card), 0x2002 = the list is too long for the scan (over 9,000 slots, or the scan "
     "filled its 10,000 slots); what.added: the objects added. count: 0 (usb-tools-7)",
     "args": [{"name": "what", "format": "hex", "fields": [
         {"name": "answer", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "added", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "count", "format": "dec"}]},
    {"id": 3847, "name": "usb_table_wrap", "level": "info",
     "doc": "A muxer track's sample table was full while the card writes were off and a session open: wrapfull set its "
     "sample and chunk counts to 0 in the muxer's own call, so the recording goes on. track: the track object; "
     "samples: its sample count before",
     "args": [{"name": "track", "format": "hex"}, {"name": "samples", "format": "dec"}]},
]


def dictionary(specs):
    """Write the dictionary: the events of the build's last dictionary and EVENTS. Return the two build ids."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert L.build_id(d["events"]).hex() == old, prev
    assert not {e["id"] for e in EVENTS} & {e["id"] for e in d["events"]}
    events = d["events"] + [dict(copy.deepcopy(e), spec=NAME, feature="usb-live-view") for e in EVENTS]
    bid = L.build_id(events)
    d["note"] = ("The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and the USB "
                 "events of data/specs/%s.json (%s). Written by gen/usb-tools/mkspec.py." % (BUILD, old, prev, NAME, NOTES))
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
    o = Ops(blk, b"")
    for site, old in (CTOR, CTOR_COUNT, (SITE_A, OLD_A), (SITE_B, OLD_B), (SITE_C, OLD_C), (SITE_D, OLD_D), (SITE_W, OLD_W),
                      (SITE_E, OLD_E), (STATE_6005, OLD_6005), (SITE_V, OLD_V), (SITE_T, OLD_T)):
        assert o.get(site, len(old) // 2).hex() == old, hex(site)
    assert o.get(0x7F0EB484, 0x7F0EB800 - 0x7F0EB484) == b"\xff" * (0x7F0EB800 - 0x7F0EB484), "the tail is in use"
    old_id, bid = dictionary(desc["specs"])

    lo_put = 0x7E4C9514                          # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu
    at = [lo_put + i for i in range(0x40) if o.get(lo_put + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo_put, at

    asm = "".join(".equ %s, %d\n" % (e, v["id"]) for e, v in zip(("EV_REG", "EV_PEEK", "EV_LIVE", "EV_NOLIMIT", "EV_CLOSE",
                                                                  "EV_SYNC", "EV_WRAP"), EVENTS))
    asm += open(os.path.join(HERE, "usb.s")).read()
    args = ["--defsym=%s=%#x" % kv for kv in TARGETS.items()] + ["--defsym=log_put=%#x" % at[2]]
    args += ["--section-start=.text=%#x" % LO, "--section-start=.hooka=%#x" % SITE_A, "--section-start=.hookb=%#x" % SITE_B,
             "--section-start=.hookc=%#x" % SITE_C, "--section-start=.hookw=%#x" % SITE_W,
             "--section-start=.hookd=%#x" % SITE_D, "--section-start=.vars=%#x" % VARS,
             "--section-start=.hooke=%#x" % SITE_E, "--section-start=.seg2=%#x" % SEG2, "--section-start=.seg2b=%#x" % SEG2B,
             "--section-start=.seg2c=%#x" % SEG2C, "--section-start=.hookv=%#x" % SITE_V,
             "--section-start=.hookt=%#x" % SITE_T]
    s, ob, e, sb = (os.path.join(work, "usb." + k) for k in ("s", "o", "elf", "bin"))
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
    assert LO + len(code) <= VARS, "usb.s does not fit: %d B, %d free" % (len(code), VARS - LO)
    assert (syms["live_on"], syms["saved_a1"], syms["writes_off"]) == (VARS, VARS + 4, VARS + 8), syms
    used = len(code)
    code += b"\xff" * (VARS - LO - used) + section(".vars")
    assert LO + len(code) == END
    o.add(LO, code, "REG_A, REG_B, peek (0x9484), live (0x9487), nolimit (0x948A, mode 0), close and tpcoff: %d B in overlay B's 0xFF "
          "tail (0x7F0EB484-0x7F0EB800; the constructor table word 0x7F0EB484 is read with a count of 0), %d B left; "
          "the words saved_a1 and writes_off at 0x%08X" % (used, VARS - LO - used, VARS))
    stock, _ = image([])
    seg2 = section(".seg2")
    assert SEG2 + len(seg2) <= SEG2_END, "objsync does not fit: %d B" % len(seg2)
    assert o.get(SEG2, SEG2_END - SEG2) == stock[SEG2 - BASE:SEG2_END - BASE], "the segment 2 area is in use"
    o.add(SEG2, seg2, "objsync (0x9489) and its registration: %d B in the `sdk` shell name list of segment 2, which "
          "nothing reads; it scans the card into the pool's upper half as OpenSession does in plain mode, puts the "
          "list of before back, and adds each new object with the stock insert and ObjectAdded" % len(seg2))
    seg2b = section(".seg2b")
    assert SEG2B + len(seg2b) <= SEG2B_END, "copy12 does not fit: %d B" % len(seg2b)
    assert o.get(SEG2B, SEG2B_END - SEG2B) == b"\xff" * (SEG2B_END - SEG2B), "the tail area is in use"
    o.add(SEG2B, seg2b, "objsync's descriptor copy (copy12): %d B in segment 2's 0xFF tail" % len(seg2b))
    for site, old, sect, what in ((SITE_A, OLD_A, ".hooka", "builder A (Storage): `mov 0x9117,d0; clr d1` -> "
                                   "`call REG_A,[d2,d3,a2,a3],20`, which registers 0x9484, 0x9487, 0x948A and 0x9489 and sets d0 and d1 as before"),
                                  (SITE_B, OLD_B, ".hookb", "builder B (MTP): `mov 0x1001,d0; mov 1,d1; mov 1,a1` -> "
                                   "`call REG_B,[d2,d3,a2,a3],20`, which registers 0x9484, 0x9487, 0x948A and 0x9489 and sets d0, d1, a1 as before")):
        hook = section(sect)
        assert len(hook) == len(old) // 2 and hook[0] == 0xDD, hook.hex()
        assert struct.unpack("<i", hook[1:5])[0] + site == syms["REG_A" if sect == ".hooka" else "REG_B"]
        o.add(site, hook, what)
    hook = section(".hookc")
    assert len(hook) == len(OLD_C) // 2 and hook[0] == 0xDD and struct.unpack("<i", hook[1:5])[0] + SITE_C == syms["close"]
    o.add(SITE_C, hook, "CloseSession (both builders): `clr d0; movhu d0,(0xA06E034C)` -> `call close,[],16`, which does "
          "the same, clears writes_off and writes usb_session_close")
    hook = section(".hooke")
    assert len(hook) == len(OLD_E) // 2 and hook[0] == 0xDC and struct.unpack("<i", hook[1:5])[0] + SITE_E == syms["adjgate"]
    o.add(SITE_E, hook, "the ADJ gate 0x7F08CDAC: `call 0x7F089321,[],4` -> `jmp adjgate`, which answers 2 (the "
          "Storage wrapper's queue) while live_on is 1, so 0x902B/0x902A reach the shell over MTP in our session; "
          "otherwise the stock call")
    o.add(STATE_6005 + 4, bytes.fromhex(NEW_6005[8:]), "the PC sub-app's state 0x6005 (MTP connected) takes the list of "
          "0x6004 (Storage connected), 0x7EEDA740 with 8 entries: its own 3 and the status-50 events 0x0300004E-52 "
          "that start shooting; only the live operation sends status 50")
    seg2c = section(".seg2c")
    assert SEG2C + len(seg2c) <= SEG2C_END, "the gates do not fit: %d B" % len(seg2c)
    assert o.get(SEG2C, SEG2C_END - SEG2C) == stock[SEG2C - BASE:SEG2C_END - BASE], "the gates' area is in use"
    o.add(SEG2C, seg2c, "vgate, agate and wrapfull: %d B in a run of console-restore's string pool in segment 1 that "
          "no spec uses; while the card writes are off and a session is open they set a full muxer table's "
          "sample and chunk counts to 0 in the muxer's own call, and write usb_table_wrap" % len(seg2c))
    for name, site, old, gate in ((".hookv", SITE_V, OLD_V, "vgate"), (".hookt", SITE_T, OLD_T, "agate")):
        hook = section(name)
        assert len(hook) == len(old) // 2 and hook[0] == (0xDD if gate == "vgate" else 0xDC)
        assert struct.unpack("<i", hook[1:5])[0] + site == syms[gate]
        o.add(site, hook, "the muxer's %s track add-sample (segment 3): its capacity test set-up -> %s, "
              "which runs wrapfull first and then the same steps" % ("video" if gate == "vgate" else "audio",
                                                                    "`call vgate,[],12` and a nop" if gate == "vgate"
                                                                    else "`jmp agate` and two nops"))
    hook = section(".hookd")
    assert len(hook) == len(OLD_D) // 2 and hook[0] == 0xDD and struct.unpack("<i", hook[1:5])[0] + SITE_D == syms["tpcoff"]
    o.add(SITE_D, hook, "TPC_OFF 0x7F089442, the USB task's disconnect command: `mov a0,a2; mov 0x7F0D3822,a0` -> "
          "`call tpcoff,[],8`, which clears writes_off and does the same two moves")
    write = section(".hookw")
    room = len(OLD_W) // 2
    assert SITE_W + room == 0x7E6D7105 and o.get(SITE_W + room, 4).hex() == "00dfe010", "the writer's end moved"
    assert len(write) <= room, "the writer's rewrite does not fit: %d B, %d" % (len(write), room)
    write += b"\xcb" * (room - len(write))  # nop up to the stock `clr d0; ret`
    o.add(SITE_W, write, "QT_FILE's card writer 0x7E6D70A0 (segment 1), its fileif_fwrite call and short-write path: while "
          "writes_off (overlay B, read as data) is 1 and the PTP session word 0xA06E034C is 1, the write is taken as "
          "done and fileif_fwrite is not called; otherwise as stock. A short write posts RECMOVIE_ERROR 0x04070028 "
          "code 0xFF02 as stock; its two debug prints are left out to make room")
    hits = L.branch_targets_inside([(SITE_A, len(OLD_A) // 2), (SITE_B, len(OLD_B) // 2), (SITE_C, len(OLD_C) // 2),
                                    (SITE_D, len(OLD_D) // 2), (SITE_E, len(OLD_E) // 2),
                                    (SITE_W, room), (SITE_V, len(OLD_V) // 2), (SITE_T, len(OLD_T) // 2)], blk, work)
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

    spec(NAME, "USB live view's PTP operations (%s): 0x9484 peek (parameter 1 address, parameter 2 length) sends that "
         "much RAM from the uncached view 0x80000000-0xBFFFFFFF (even address, 1 B to 2 MiB) and answers 0x2001, or "
         "answers 0x201D and sends nothing; 0x9487 live (parameter 1 or 2) sends the PC sub-app's link callback "
         "status 50 with that parameter and answers 0x2001, or 0x2019 when there is no PC object; 0x948A nolimit with mode 0, while the card "
         "writes are off and a session is open, sets the recorder's frame limit (0x605B1D44) to 7,158,278 so a live view "
         "recording does not end at its stock limit, or answers 0x2019 and stores nothing; under the same guard, the muxer's video and audio "
         "add-sample (segment 3, 0x7EEAE2D8, 0x7EEB117D) call gates in segment 1 (0x%08X) that set a full sample table's counts to 0 "
         "so the RAM tables never end the recording; 0x9489 objsync, while live holds our session, adds each "
         "object of the card that the MTP object list does not hold under a new handle and sends ObjectAdded for it, or "
         "answers 0x2019 or 0x2002. live with 0x100 in its parameter (257, 258) also switches "
         "the movie writer's card writes off until CloseSession, a new USB connection or power-off; the writer "
         "(segment 1, 0x7E6D70C2) then writes nothing while a session is open. All need an open "
         "session and are registered in builder A (Storage) and builder B (MTP) just before a stock registration. "
         "%d B of code in overlay B's 0xFF tail (from 0x%08X) and objsync in segment 2; seven hook sites (two in builders A and "
         "B, CloseSession, TPC_OFF and the ADJ gate in overlay B; the video and audio add-sample in segment 3), one edit of the "
         "PC sub-app's state table (segment 3, 0x%08X) and the movie writer rewritten in place (segment 1, 0x%08X); the Debug Log writes "
         "usb_tools_reg, usb_peek_refused, usb_live_start, usb_nolimit, usb_table_wrap, usb_session_close and usb_objsync (%d-%d); the build id %s of "
         "data/logdict/events-%s.json in the log's block header. Developer tool: peek reads any RAM. Needs the specs "
         "of data/builds/%s.json before it." % (NOTES, SEG2C, used, LO, STATE_6005 + 4, SITE_W, EVENTS[0]["id"], max(e["id"] for e in EVENTS), bid.hex(),
                                                 bid.hex(), BASE_BUILD), o.ops, _build_id=bid.hex(),
         _ram="live_on, saved_a1 and writes_off at 0x%08X-0x%08X (overlay B's tail); objsync's scan in the upper half of "
         "OpenSession's node pool from 0xBDDD6000 + 10,001 x 48 and its descriptor copy after it" % (VARS, END))

    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += ("; a developer tool for USB live view: over the USB cable, `epm2mod camera live` reads the "
                     "screen's video page with the operation 0x9484 and shows it on the computer, after it starts "
                     "shooting from the computer connection with 0x9487; with 0x9487's parameter 257 or 258 the movie a live view session records is not written to the card "
                     "; in USB mode MTP the shell answers and live starts shooting while a session of ours holds live view, "
                     "and live with 3 opens that session without shooting; "
                     "0x9489 objsync lists a photo taken during the session and sends ObjectAdded for it; 0x948A nolimit lifts the "
                     "frame limit of a recording while its card writes are off, and the muxer's full sample tables are wrapped "
                     "in its own call, so a webcam session needs no restart "
                     "(data/specs/%s.json)" % NAME)
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)  # menu_differs stays: usb-tools changes no menu screen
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
    print("wrote data/builds/%s.json, code %d B at %#x" % (BUILD, used, LO))


if __name__ == "__main__":
    main()
