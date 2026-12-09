#!/usr/bin/env python3
"""Drive the bracket frame copy 0x7E71099C of a build in the function harness with the state of an ART BKT capture,
and compare the take's ImageDescription with what FILMNAME writes for the same Picture Mode value (NOTES.md).

    uv run python experiments/2026-12-07-artbkt-capture-names/scripts/harness.py [OUT.BIN]

Research code. For each build (the pinned iso-low-4 and artbkt-names) and each case it sets up a take (17784 B) whose
ImageDescription holds the selected Picture Mode's name, as the template copy leaves it, a frame list at take+17154
and a look-pack store at 0x603F8000 in FILMNAME's record layout, then calls 0x7E71099C(a0 = take, d0 = value) as
bracket_update does. Expected on artbkt-names: the frame's text equals FILMNAME's text for that value (FILMNAME run in
the same harness, prm_get stubbed to the value), the frame's fields are copied as on the pinned build, and one
bkt_name / bkt_name_text pair is logged. Exit 1 on any difference. OUT.BIN: the records of the look-pack case as an EPM2LOG.BIN
(decode it with `epm2mod log OUT.BIN --json`).
"""
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "emulator"))
import omemu  # noqa: E402
import patchblock  # noqa: E402
from omemu import DATA  # noqa: E402

COPY, FILMNAME, PRM_GET = 0x7E71099C, 0x7EE53C11, 0x7E457C75
TEMPLATE_DESC = 0x605BAEC0
STORE, STOREOK = 0x603F8000, 0xBECB0FBE
TAKE = DATA
OLY = b"OLYMPUS DIGITAL CAMERA".ljust(31) + b"\0"
SELECTED = b"Velvia".ljust(31) + b"\0"           # the selected Picture Mode's name, in the take before the copy
FILMS = {0: b"Portra 400", 1: b"Velvia", 4: b"Superia 400", 10: b"Gold 200", 11: b"Nostalgic Neg. 1"}
# the frame list: current Picture Mode (ART 2, value 101), then ART 1, ART 3 (Olympus's Pale & Light Color), ART 5
# (hidden value 111), ART 11 (115), ART 12 (118, a 16-character name), a stock value (Watercolor 120), Natural (2)
FRAMES = [101, 100, 102, 111, 115, 118, 120, 2]
BUILDS = tuple(os.environ.get("HARNESS_BUILDS", "iso-low-4,artbkt-names").split(","))   # HARNESS_BUILDS: pinned,candidate


def store_bytes(films):
    out = bytearray(32 + 1708 * len(films))
    out[5] = len(films)
    for k, (slot, name) in enumerate(sorted(films.items())):
        r = 32 + 1708 * k
        out[r] = slot
        out[r + 4:r + 20] = name.ljust(16, b"\0")
    return bytes(out)


def frame_list():
    out = bytearray()
    for k, v in enumerate(FRAMES):
        out += bytes([v, 0]) + struct.pack("<HHH", 0x100 + k, 0x200 + k, 0x300 + k) + bytes(range(8 + k, 18 + k))
    return bytes(out + bytes(18))


def run(name, cases):
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0([os.path.join(ROOT, s) for s in build["specs"]])[1])
    lp = 0x7E69ED17
    out = []
    try:
        with omemu.Emu() as emu:
            emu.load(tmp)
            for storeok, films in cases:
                emu.write(STORE, store_bytes(films))
                emu.write(STOREOK, bytes([storeok]))
                for k, v in enumerate(FRAMES):
                    recs = []
                    emu.write(TAKE, bytes(17784))
                    emu.write(TAKE + 0x5A8, SELECTED)
                    emu.write(TAKE + 17154, frame_list())
                    regs = {"a0": TAKE, "d0": v, "d2": 0x22222222, "d3": 0x33333333, "a2": 0xA2A2A2A2,
                            "a3": 0xA3A3A3A3}
                    r = emu.call(COPY, regs, frame=(0xA0, 8), trace=False,
                                 stubs={lp: lambda e, g: recs.append((g["d0"], g["d1"], g["a0"])) or {}})
                    kept = all(r["regs"][x] == regs[x] for x in ("d2", "d3", "a2", "a3"))
                    desc = emu.read(TAKE + 0x5A8, 32)
                    fields = emu.read(TAKE + 16446, 17146 - 16446)   # the fields the copy writes
                    emu.write(TEMPLATE_DESC, bytes(32))
                    emu.call(FILMNAME, {}, frame=(0x00, 0), trace=False,    # FILMNAME ends with rets
                             stubs={PRM_GET: lambda e, g, v=v: {"d0": v}})
                    want = emu.read(TEMPLATE_DESC, 32)
                    out.append({"storeok": storeok, "k": k, "value": v, "desc": desc, "filmname": want,
                                "mode": emu.read(TAKE + 16479, 1)[0], "fields": fields, "kept": kept, "recs": recs})
    finally:
        os.unlink(tmp)
    return out


def text(b):
    return b.split(b"\0")[0].rstrip(b" ").decode("latin-1")


def log_file(records, build_id):
    """The records as blocks of an EPM2LOG.BIN (docs/reference/logging.md): 30 records per 512-byte block."""
    out = b""
    for first in range(0, len(records), 30):
        part = records[first:first + 30]
        body = b"".join(struct.pack("<HHIII", ev, (first + i) & 0xFFFF, (0x3FFFFFFF - 1000 * (first + i)), a0, a1)
                        for i, (ev, a0, a1) in enumerate(part))
        head = b"EPLG" + bytes([1, 16, 0, 32]) + bytes.fromhex(build_id) + struct.pack("<4I", first, len(part), 0, 1)
        out += (head + body).ljust(512, b"\0")
    return out


def main(argv):
    cases = [(1, FILMS), (0, FILMS)]
    res = {n: run(n, cases) for n in BUILDS}
    bad = 0
    print("%-7s %-5s %-5s | %-22s | %-22s | %-22s | %s" % ("storeok", "frame", "value", "iso-low-4 (pinned)",
                                                           "artbkt-names", "FILMNAME for the value", "log"))
    for old, new in zip(*res.values()):
        ok = (new["desc"] == new["filmname"] and new["kept"] and old["kept"] and new["mode"] == old["mode"]
              and new["fields"] == old["fields"] and old["desc"] == SELECTED and len(new["recs"]) == 2
              and not old["recs"])
        if new["recs"]:
            (e0, a0, t0), (e1, t4, t8) = new["recs"]
            logged = struct.pack("<III", t0, t4, t8)
            ok = ok and (e0, e1) == (1283, 1284) and (a0 & 0xFF) == new["k"] and (a0 >> 8 & 0xFF) == new["value"] \
                and logged == new["desc"][:12] and (a0 >> 24) == (text(new["desc"]) != text(OLY))
            log = "frame %d value %d entry %d named %d text %r" % (a0 & 0xFF, a0 >> 8 & 0xFF, a0 >> 16 & 0xFF,
                                                                    a0 >> 24, logged)
        else:
            log = "none"
        bad += not ok
        print("%-7d %-5d %-5d | %-22s | %-22s | %-22s | %s%s" % (new["storeok"], new["k"], new["value"],
                                                                 text(old["desc"]), text(new["desc"]),
                                                                 text(new["filmname"]), log, "" if ok else "  FAIL"))
    print("FAIL: %d case(s)" % bad if bad else "PASS: every frame records FILMNAME's text for its value; the frame's "
          "fields, the Picture Mode byte and the callee-saved registers as on the pinned build")
    if argv:
        bid = os.environ.get("HARNESS_BID") or json.load(open(os.path.join(ROOT, "data", "specs", "artbkt-names.json")))["_build_id"]
        recs = [(1, 1, 0)] + [r for n in res[BUILDS[1]] if n["storeok"] for r in n["recs"]]   # a boot record first
        open(argv[0], "wb").write(log_file(recs, bid))
        print("wrote", argv[0], len(recs), "records")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
