"""Write the second ISO LOW candidate (experiments/2026-12-04-iso-low/NOTES.md section 9): the spec
data/specs/iso-low-log.json, its log dictionary data/logdict/events-BUILDID.json and the build description
data/builds/iso-low-2.json.

    uv run python experiments/2026-12-04-iso-low/scripts/mkspec_iso_log.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code, after scripts/mkspec_button4.py of the Myset button notes (branch exp/myset-button-4). The spec goes
after the specs of data/builds/iso-low.json. It holds isolog.s:
  1. the Debug Log events of the ISO setting (EVENTS below) in the bytes of the exposure module's debug capture
     0x7E69E86F and of its still printer 0x7E69E96F in segment 1, which a camera does not run past the capture's
     first test;
  2. two call sites in segment 1 (the entry of the debug capture is the third: exp_cal_still calls it already);
  3. the build id of the dictionary in the log's block header.
"""

import copy
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

BASE_BUILD, NAME, SPEC = "iso-low", "iso-low-2", "iso-low-log"
LABEL = "2026.12.18"                             # this build's date on the Firmware screen
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)                 # log-menu's flush task: the block header's build id is in its code
NOTES = "experiments/2026-12-04-iso-low/NOTES.md"
AREAS = {                                         # section -> (first address, end, what was there, what goes there)
    ".w": (0x7E69E86F, 0x7E69E92A, "the exposure module's debug capture 0x7E69E86F",
           "ISOEXP and EXPREC (iso_exposure, iso_exposure_gain; the entry is the address that exp_cal_still "
           "0x7E693D00 calls at 0x7E693E2E), ISOSET (iso_set)"),
    ".x": (0x7E69E96F, 0x7E69E9EA, "the debug capture's still printer 0x7E69E96F",
           "ISOFRM (iso_frame, iso_frame_tone)"),
}
CRUMB = (0x7E69ED17, 0x7E69ED1C)                 # 5 free bytes of the reclaimed exp debug printers (lss-core's area)
RAM = (0xBE4FD040 + 122, 1)                      # PST+122 of the log's state block
# In-place sites: name -> (address, the bytes of the base build, note)
SITES = {
    ".sfrm": (0x7E71084C, "fa72840924c440f178", "still recording 0x7E7107C9, where it stores the frame's ISO class: "
              "`movhu d0,(2436,a2); mov 16580,a0; add a2,a0` -> `call ISOFRM; nop; nop` (the same three "
              "instructions, and iso_frame, iso_frame_tone)"),
    ".sset": (0x7E67F8A7, "ddb29a02000000", "the body of Set_CameraInfo 0x7E67F899, the branch of setting 6 (ISO): "
              "`call 0x7E6A9359` (which is `exth d0`; the body has its own `exth d0` next) -> `call ISOSET` (iso_set "
              "when the value changes)"),
}
SYMBOLS = ("ISOEXP", "EXPREC", "ISOFRM", "ISOSET", "LP")
# What scripts/mkspec_iso_low3.py replaces to write the third candidate with this script's main()
DESC = (
    "ISO LOW, second candidate (%s section 9): the Debug Log records what the ISO setting does. "
    "Events iso_exposure and iso_exposure_gain (each still exposure calculation, at most three after a start, a "
    "frame or an ISO change: shutter speed, aperture, the ISO setting, the ISO the program gives, the ISO after "
    "the headroom offset, the sensor gain value, the program), iso_frame and iso_frame_tone "
    "(each frame that still recording takes or RAW Data Edit develops: the frame's ISO, the sensor gain, the "
    "digital gain, the offset, the body's headroom offset, the ISO class, the tone flag, the record type) and iso_set (each change of the "
    "active ISO setting, with the caller): %d B of code in segment 1 in place of the exposure module's debug "
    "capture 0x7E69E86F and its still printer 0x7E69E96F, which a camera never runs past the capture's first "
    "test, and a 5-byte jump in the free bytes at 0x7E69ED17; two call sites in segment 1 (exp_cal_still calls "
    "the capture's entry already). The code calls log_put in the kernel range and segment 1's own functions. "
    "The build id %s of data/logdict/events-%s.json in the log's block header. With Debug Log Off nothing is "
    "written; the exposure and frame routines read nothing, and iso_set's routine reads the ISO setting. Needs "
    "the specs of data/builds/%s.json before it.")
ASM, SECTION, GEN = "isolog.s", "section 9", "mkspec_iso_log.py"
EDITS = []                                       # (address, the base build's bytes, new bytes, note): plain byte edits
RAMNOTE = ("1 byte at 0x7E4FD0BA (uncached 0xBE4FD0BA, PST+122 of the log's state block, cleared at every "
           "start): a count of the exposure calculations logged since the last frame or ISO change")
WHAT = ("; with Debug Log On the log records each still exposure, each recorded or developed frame and each change "
        "of the ISO setting with the ISO, the sensor gain and the digital gain it used")

Q8 = "in 1/256 EV"
SV = "an ISO value in 1/256 EV: 0x0500 = ISO 100 (LOW), 0x0600 = ISO 200, 0x0700 = ISO 400"
EVENTS = [
    {"id": 3072, "name": "iso_exposure", "level": "info",
     "doc": "The still exposure routine exp_cal_still 0x7E693D00 is done: at a start, a changed setting, a "
     "half-press and a release. At most three are logged after a start, a recorded frame or an ISO change. "
     "exposure.tv = the shutter speed and exposure.av = the aperture, " + Q8 + " (tv 0x0600 = 1/64 s, av 0x0400 = "
     "f/4). iso.used = the ISO the program gives; iso.setting = the ISO setting, 0 = Auto: " + SV + ". "
     "iso_exposure_gain follows",
     "args": [{"name": "exposure", "format": "hex", "fields": [
         {"name": "tv", "shift": 0, "bits": 16, "format": "sdec"},
         {"name": "av", "shift": 16, "bits": 16, "format": "sdec"}]},
         {"name": "iso", "format": "hex", "fields": [
             {"name": "used", "shift": 0, "bits": 16, "format": "hex"},
             {"name": "setting", "shift": 16, "bits": 16, "format": "hex"}]}]},
    {"id": 3073, "name": "iso_exposure_gain", "level": "info",
     "doc": "The second record of iso_exposure. gain.sensor_iso = the ISO after the headroom offset, which the "
     "sensor gain is set for (" + SV + "); iso.used of the record before minus this is the offset. gain.value = "
     "the sensor gain value that 0x7E695262 gives for it (table tag 0x193A, row (3 x (sensor_iso - 0x0500)) / 256, "
     "plus tag 0x1A4A). state.program = the exposure program (3 P, 4 A, 5 S, 6 M); state.offset_applied = 1 when "
     "the routine took the offset off (ISO 200 or more); state.over_exp = the routine's result 'over_exp': 2 = the "
     "light is over the range of the shutter speeds and apertures, so the photo is over-exposed (with ISO Auto: "
     "the ISO is at its lowest and cannot go lower); state.bv = the metered brightness " + Q8,
     "names": {"state.program": "exposure_program"},
     "args": [{"name": "gain", "format": "hex", "fields": [
         {"name": "sensor_iso", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "value", "shift": 16, "bits": 16, "format": "sdec"}]},
         {"name": "state", "format": "hex", "fields": [
             {"name": "program", "shift": 0, "bits": 8, "format": "dec"},
             {"name": "offset_applied", "shift": 8, "bits": 4, "format": "dec"},
             {"name": "over_exp", "shift": 12, "bits": 4, "format": "dec"},
             {"name": "bv", "shift": 16, "bits": 16, "format": "sdec"}]}]},
    {"id": 3074, "name": "iso_frame", "level": "info",
     "doc": "Still recording 0x7E7107C9 has the ISO of a frame: a captured frame, or a RAW that RAW Data Edit "
     "develops (iso_frame_tone says which). iso.frame = the frame's ISO; iso.sensor = the sensor gain as an ISO "
     "value (" + SV + "). gain.digital = the digital gain, 256 = 1.0; gain.offset = the headroom offset taken off "
     "before the digital gain was made, 1/256 EV, 0 = none. For a RAW Data Edit frame the four values are the ones "
     "the RAW carries from its capture (seen in the emulator). iso_frame_tone follows",
     "args": [{"name": "iso", "format": "hex", "fields": [
         {"name": "frame", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "sensor", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "gain", "format": "hex", "fields": [
             {"name": "digital", "shift": 0, "bits": 16, "format": "dec"},
             {"name": "offset", "shift": 16, "bits": 16, "format": "sdec"}]}]},
    {"id": 3075, "name": "iso_frame_tone", "level": "info",
     "doc": "The second record of iso_frame. record.type = the record type; record.headroom = the headroom "
     "offset f of this body now, 1/256 EV (0x7E550957, from two calibration values). "
     "flags.gain_control = the frame's ISO class, which the photo's EXIF GainControl shows: 0 = the base ISO (LOW), "
     "1 = up to twice the base (ISO 200), 2 = more; flags.tone = the tone flag (1 for ISO 200 or more; the RAW's "
     "own when the frame is from a RAW); flags.from_raw = 1 when the values come from a RAW (RAW Data Edit: "
     "record.type 4099 for the preview and 4111 for the saved JPEG, seen in the emulator)",
     "args": [{"name": "record", "format": "hex", "fields": [
         {"name": "type", "shift": 0, "bits": 16, "format": "dec"},
         {"name": "headroom", "shift": 16, "bits": 16, "format": "dec"}]},
         {"name": "flags", "format": "hex", "fields": [
             {"name": "gain_control", "shift": 0, "bits": 4, "format": "dec"},
             {"name": "tone", "shift": 4, "bits": 4, "format": "dec"},
             {"name": "from_raw", "shift": 8, "bits": 8, "format": "dec"}]}]},
    {"id": 3076, "name": "iso_set", "level": "info",
     "doc": "The active ISO setting changes (the body of Set_CameraInfo 0x7E67F899, setting 6). change.old and "
     "change.new: 0 = Auto, else " + SV + ". caller = the return address of the function that asked for it: the "
     "caller of Set_CameraInfo, or the caller of its body. The gui_state record before this one says which screen "
     "was open",
     "names": {"caller": "iso_setter"},
     "args": [{"name": "change", "format": "hex", "fields": [
         {"name": "old", "shift": 0, "bits": 16, "format": "hex"},
         {"name": "new", "shift": 16, "bits": 16, "format": "hex"}]},
         {"name": "caller", "format": "addr"}]},
]
TABLES = {
    "exposure_program": {"3": "P", "4": "A", "5": "S", "6": "M", "76": "movie P (seen in the emulator)"},
    "iso_setter": {},                            # filled from SETTERS: the callers seen in the emulator
}
# iso_set's caller -> who it is (seen in the boot lab on this image, NOTES.md section 9.6)
SETTERS = {
    0x7E6FEA4B: "one setting written (Set_CameraInfo, called by the mode controller): live control, Super Control "
    "Panel, a menu list",
    0x7E68010D: "a set of settings loaded (the body's caller 0x7E680108): Myset recall, Reset, a change to or from "
    "movie mode",
}
EV = {"iso_exposure": "EV_EXP", "iso_exposure_gain": "EV_EXPG", "iso_frame": "EV_FRM", "iso_frame_tone": "EV_FRMT",
      "iso_set": "EV_SET"}


def base_block(specs):
    """Return block 0 of the stock firmware with the BytesOps of `specs` applied, and stock block 0."""
    blk = bytearray(parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload)
    stock = bytes(blk)
    for s in specs:
        for op in load_spec(Path(ROOT, s)).ops:
            assert isinstance(op, BytesOp), s
            if op.block == 0:
                assert bytes(blk[op.offset:op.offset + len(op.expect)]) == op.expect, s
                blk[op.offset:op.offset + len(op.new)] = op.new
    return bytes(blk), stock


def dictionary():
    """Write the dictionary of this build: the events and tables of data/logdict/events.json and this spec's."""
    d = json.load(open(os.path.join(ROOT, "data", "logdict", "events.json")))
    old = L.build_id(d["events"])
    TABLES["iso_setter"].update({"0x%08X" % k: v for k, v in SETTERS.items()})
    events = d["events"] + [dict(e, spec=SPEC, feature="iso") for e in copy.deepcopy(EVENTS)]
    assert len({e["id"] for e in events}) == len(events) and not set(TABLES) & set(d["tables"])
    bid = L.build_id(events)
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    json.dump({"format": d["format"], "record_size": d["record_size"], "time": d["time"], "levels": d["levels"],
               "note": "The dictionary of data/builds/%s.json: the events of events.json and those of data/specs/%s.json "
               "(%s %s). Written by scripts/%s there." % (NAME, SPEC, NOTES, SECTION, GEN),
               "tables": {**d["tables"], **TABLES}, "events": events},
              open(out, "w"), indent=1, ensure_ascii=False)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    return old, bid


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    build = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, stock = base_block(build["specs"])
    get = lambda a, n: blk[a - L.BASE:a - L.BASE + n]  # noqa: E731
    old_id, bid = dictionary()

    ops, taken = [], set()

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (addr, old.hex(), expect.hex())
        assert old != new and not taken & set(range(addr, addr + len(new))), note
        taken.update(range(addr, addr + len(new)))
        ops.append({"type": "bytes", "block": 0, "offset": "0x%X" % (addr - L.BASE), "expect": old.hex(),
                    "new": new.hex(), "_addr": "0x%08X" % addr, "_note": note})

    # log_put: the third `movm [d2,d3,a2,a3],(sp); mov psw,d2` of log-menu's kernel run (log_chg, log_cnt, log_put)
    lo = 0x7E4C9514
    at = [lo + i for i in range(0x40) if get(lo + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == lo, at
    # The capture's entry is called once, from exp_cal_still; the still printer's one caller is inside the capture
    # (0x7E69E922), which this spec overwrites (NOTES.md 9.4).
    assert get(0x7E693E2E, 7) == bytes.fromhex("dd41aa00002008"), "exp_cal_still's call of the debug capture"
    assert stock[0x7E69E922 - L.BASE:][:5] == bytes.fromhex("cd4d000004"), "the capture's call of the still printer"
    hits = L.branch_targets_inside([(lo, hi - lo) for lo, hi, _, _ in AREAS.values()]
                                   + [(a, len(w) // 2) for a, w, _ in SITES.values()], blk, work)
    assert not hits, hits                         # no word of block 0 points into the replaced bytes
    for a in range(RAM[0], RAM[0] + RAM[1]):      # no code of the base build names the RAM bytes (either alias)
        for alias in (a, a - 0x40000000):
            assert blk.find(struct.pack("<I", alias)) < 0, "RAM 0x%08X is named in the base build" % alias

    asm = open(os.path.join(HERE, ASM)).read()
    targets = sorted(set(re.findall(r"(?:call|jmp|C16)\s+(?:0x|s_)([0-9a-f]{8})", asm)))
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    ids = {e["name"]: e["id"] for e in EVENTS}
    args = ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = "".join(".equ %s, %d\n" % (EV[n], i) for n, i in ids.items()) + asm
    args += ["--defsym=log_put=%#x" % at[2]]
    args += ["--section-start=%s=%#x" % (k, v[0]) for k, v in AREAS.items()] + ["--section-start=.lp=%#x" % CRUMB[0]] + ["--section-start=%s=%#x" % (k, v[0]) for k, v in SITES.items()]
    s, o, e, sb = (os.path.join(work, "isolog." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % AREAS[".w"][0], "-o", e, o)
    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)

    def section(nm):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    total = 0
    for nm, (lo, hi, where, what) in AREAS.items():
        b = section(nm)
        print("%s: %d B of %d, %d left" % (nm, len(b), hi - lo, hi - lo - len(b)))
        assert len(b) <= hi - lo, nm
        assert get(lo, hi - lo) == stock[lo - L.BASE:hi - L.BASE], "%s is in use" % nm
        op(lo, b, "code: %s, in segment 1 in place of %s (%d B at 0x%08X, %d B left)" % (what, where, len(b), lo,
                                                                                         hi - lo - len(b)))
        total += len(b)
    assert syms["ISOEXP"] == AREAS[".w"][0]
    lp = section(".lp")
    assert len(lp) == CRUMB[1] - CRUMB[0] and get(CRUMB[0], len(lp)) == stock[CRUMB[0] - L.BASE:CRUMB[1] - L.BASE]
    op(CRUMB[0], lp, "code: LP, `jmp log_put` (kernel range), which the routines call with a 5-byte call; in the 5 "
       "free bytes 0x7E69ED17-0x7E69ED1B of the reclaimed exp debug printers, between two pieces of snap-focus")
    for nm, (addr, was, what) in SITES.items():
        b = section(nm)
        assert len(b) == len(was) // 2, (nm, len(b), b.hex())
        op(addr, b, "%s (%d B in place)" % (what, len(b)), bytes.fromhex(was))

    for addr, was, new, what in EDITS:
        op(addr, bytes.fromhex(new), what, bytes.fromhex(was))

    for half in (0, 4):
        word = b"\xfc\xcc" + old_id[half:half + 4]
        i = blk.find(word)
        assert i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= L.BASE + i < FLUSH[1], half
        op(L.BASE + i + 2, bid[half:half + 4], "flush task, block header: build id bytes %d-%d %s -> %s "
           "(data/logdict/events-%s.json)" % (half, half + 3, old_id[half:half + 4].hex(), bid[half:half + 4].hex(), bid.hex()))

    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    json.dump({
        "name": SPEC,
        "description": DESC % (NOTES, total, bid.hex(), bid.hex(), BASE_BUILD),
        "base": L.STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, L.STOCK), "rb").read()).hexdigest(),
        "_build_id": bid.hex(),
        "_ram": RAMNOTE,
        "_symbols": {k: "0x%08X" % v for k, v in sorted(syms.items()) if k in SYMBOLS},
        "ops": ops}, open(out, "w"), indent=1)
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops")

    for key in ("sha256", "camera_tested"):
        build.pop(key, None)
    assert build["label"] in build["what"] and build["label"] != LABEL
    build["what"] = build["what"].replace(build["label"], LABEL) + WHAT
    build["label"] = LABEL
    build["specs"] = build["specs"] + ["data/specs/%s.json" % SPEC]
    bout = os.path.join(ROOT, "data", "builds", NAME + ".json")
    json.dump(build, open(bout, "w"), indent=1, ensure_ascii=False)
    open(bout, "a").write("\n")
    print("wrote", os.path.relpath(bout, ROOT))


if __name__ == "__main__":
    main()
