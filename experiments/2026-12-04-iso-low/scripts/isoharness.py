#!/usr/bin/env python3
"""Run the still exposure routine and still recording of a build in the function harness with the Debug Log on, and
write the ISO events they give as a log file (NOTES.md section 9.6).

    uv run python experiments/2026-12-04-iso-low/scripts/isoharness.py OUT.BIN [--base]

Research code, after experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py (the same stand-ins). It runs
block 0 of data/builds/iso-low-2.json, and with --base also data/builds/iso-low.json, and prints one line per case
with the routine's results; with --base it stops when a result differs between the two builds.
OUT.BIN is a log file of the records: decode it with `epm2mod log OUT.BIN --json`.

Stand-ins, not camera values: the headroom offset f (0x7E550957) is 341, the value the owner's RAW files carry; the
sensor gain table (tags 0x193A and 0x1A4A) is 0, as in the boot lab; the frame context of still recording holds
only the fields named below; the lens is f/1.8 to f/22 at 90 mm.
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

EXP, REC = 0x7E693D00, 0x7E71053B
ARG, MODE, SET, BV, P16, STILL, P24, LENS, AVLIM, CTX, FRAME = (DATA + o for o in (
    0, 0x100, 0x200, 0x300, 0x500, 0x600, 0x700, 0x800, 0x900, 0x2000, 0x1000))
STATE = 0x605A7C50               # 18 halfwords that 0x7E692BF3 copies (the live-view exposure state)
PST = 0xBE4FD040                 # the log's state block: +2 LOGON, +122 the count of logged calculations
F = 341


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Run:
    def __init__(self, emu, spec):
        self.emu, self.records = emu, []
        self.lp = int(spec["_symbols"]["LP"], 16) if spec else None

    def stubs(self, extra):
        out = {
            0x7E457C75: lambda e, g: {"d0": extra.get(g["d0"] & 0xFFFF, 0)},     # the settings read, by tag
            0x7E51FD09: lambda e, g: {"a0": LENS}, 0x7E53840B: lambda e, g: {"d0": 90},
            0x7E51F366: lambda e, g: {"a0": AVLIM}, 0x7E5224D5: lambda e, g: {"d0": 0},
            0x7E5E2976: lambda e, g: {"d0": 0x0800}, 0x7E426D4B: lambda e, g: {"d0": 0},
            0x7E550957: lambda e, g: {"d0": F},
            0x7E507E4B: lambda e, g: {"d0": g["d0"].bit_length() - 1 if g["d0"] else 32},
        }
        if self.lp:
            out[self.lp] = lambda e, g: self.records.append((g["d0"] & 0xFFFF, g["d1"], g["a0"])) or {}
        return out

    def log_on(self):
        self.emu.write(PST, bytes(128))
        self.emu.write(PST + 2, b"\x01")

    def exposure(self, mode, sv_set, bv, tv_set=0x0300, av_set=0x0200):
        """exp_cal_still: P (mode 3), A (4) or M (6); returns tv, av, sv, sv after the offset, over."""
        e = self.emu
        self.log_on()
        e.write(ARG, struct.pack("<7I", MODE, SET, BV, 0, P16, STILL, P24))
        m = bytearray(44)
        m[3], m[27] = mode, 1                       # +27 = 1: no ISO bracketing
        struct.pack_into("<4h", m, 16, 0x0800, 0, 0x0900, 0x0600)   # X-Sync, -, High Limit 1600, Default 200
        struct.pack_into("<h", m, 24, 0x0600)
        e.write(MODE, bytes(m))
        e.write(SET, struct.pack("<8h", s16(tv_set), s16(sv_set), s16(av_set), 0, 0, 85, 0, 0))
        e.write(BV, struct.pack("<6h", *[s16(bv)] * 6) + bytes(196))
        e.write(P16, bytes(68)); e.write(STILL, bytes(56)); e.write(P24, bytes(32)); e.write(STATE, bytes(36))
        e.write(AVLIM, struct.pack("<3h", 0, 435, 2283))
        e.call(EXP, {"a0": ARG}, stubs=self.stubs({0x94BA: 0x0800, 0x810A: sv_set}), frame=(0xF0, 68), trace=False)
        st = e.read(STILL, 56)
        f = struct.unpack_from("<6h", st, 0)
        return dict(tv=f[1], av=f[4], sv=f[3], sensor=f[2], over_exp=st[22], applied=st[40])

    def frame(self, sv, sensor, raw=None):
        """Still recording 0x7E71053B for a captured frame, or with raw=(type, digital exponent) for a RAW's values.
        Returns the frame record's ISO and gain and the context's class, tone flag, digital gain and offset."""
        e = self.emu
        self.log_on()
        e.write(CTX, bytes(0x4200)); e.write(FRAME, bytes(256))
        e.write(FRAME + 84, struct.pack("<I", CTX))
        e.write(FRAME + 88, struct.pack("<H", raw[0] if raw else 4097))
        e.write(CTX + 16560, struct.pack("<H", sv)); e.write(CTX + 16556, struct.pack("<H", sensor))
        e.write(CTX + 2402, struct.pack("<H", round(100 * 2 ** ((sv - 0x0500) / 256))))
        if raw:
            e.write(CTX + 16496, b"\x01"); e.write(CTX + 16458, struct.pack("<h", raw[1]))
        stubs = self.stubs({})
        for a in (0x7E5586B1, 0x7E558691, 0x7E70DBDE):       # two block copies and a mode test of the frame context
            stubs[a] = lambda e, g: {"d0": 0}
        e.call(REC, {"a0": CTX, "a1": FRAME, "d0": 0}, stubs=stubs, trace=False)
        fr, cx = e.read(FRAME, 128), e.read(CTX, 0x4200)
        h = lambda b, o: struct.unpack_from("<H", b, o)[0]  # noqa: E731
        return dict(iso=h(fr, 122), digital=h(fr, 120), cls=h(cx, 2436), tone=h(cx, 4484), w=h(cx, 4358),
                    offset=h(cx, 4486), level=h(cx, 5730))


CASES = [("exposure", dict(mode=4, sv_set=0x0600, bv=0x0300)), ("exposure", dict(mode=4, sv_set=0x0500, bv=0x0300)),
         ("exposure", dict(mode=6, sv_set=0x0600, bv=0x0300)), ("exposure", dict(mode=6, sv_set=0x0500, bv=0x0300)),
         ("exposure", dict(mode=3, sv_set=0x0655, bv=0x0300)), ("exposure", dict(mode=3, sv_set=0x0700, bv=0x0300))] + [
    ("exposure", dict(mode=3, sv_set=0, bv=bv)) for bv in (0x0300, 0x0500, 0x0A00, 0x0E00, 0x1000, 0x1400)] + [
    ("frame", dict(sv=0x0600, sensor=0x0600 - F)), ("frame", dict(sv=0x0500, sensor=0x0500)),
    ("frame", dict(sv=0x0655, sensor=0x0655 - F)), ("frame", dict(sv=0x0700, sensor=0x0700 - F)),
    ("frame", dict(sv=0x0800, sensor=0x0800 - F)),
    ("frame", dict(sv=0x0500, sensor=0x0500, raw=(4111, 0))), ("frame", dict(sv=0x0600, sensor=0x0600 - F, raw=(4111, 0)))]


def run_build(name):
    """Return (results, records) of every case on block 0 of the build `name`."""
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    specs = [os.path.join(ROOT, s) for s in build["specs"]]
    log = [s for s in specs if s.endswith("iso-low-log.json")]
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", dir="/dev/shm", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0(specs)[1])
    try:
        with omemu.Emu() as emu:
            emu.load(tmp)
            run = Run(emu, json.load(open(log[0])) if log else None)
            results = [getattr(run, kind)(**args) for kind, args in CASES]
            return results, run.records, json.load(open(log[0]))["_build_id"] if log else None
    finally:
        os.unlink(tmp)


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
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    results, records, build_id = run_build("iso-low-2")
    for (kind, args), r in zip(CASES, results):
        print(kind, " ".join("%s=%s" % (k, hex(v) if isinstance(v, int) else v) for k, v in args.items()), "->",
              " ".join("%s=%#x" % kv for kv in r.items()))
    open(argv[0], "wb").write(log_file(records, build_id))
    print("wrote %s: %d records" % (argv[0], len(records)))
    if "--base" in argv:
        base = run_build("iso-low")[0]
        diff = [(c, a, b) for c, a, b in zip(CASES, base, results) if a != b]
        print("against data/builds/iso-low.json: %d of %d cases differ" % (len(diff), len(CASES)), *diff, sep="\n")
        return 1 if diff else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
