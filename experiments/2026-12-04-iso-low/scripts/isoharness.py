#!/usr/bin/env python3
"""Run the still exposure routine, still recording and the stage routine that writes SensorCalibration of a build in
the function harness, with a chosen headroom offset f, and write the ISO events they give as a log file (NOTES.md
section 10.5).

    uv run python experiments/2026-12-04-iso-low/scripts/isoharness.py OUT.BIN
    uv run python experiments/2026-12-04-iso-low/scripts/isoharness.py --burst [iso-low-4]

Research code, after experiments/2026-11-17-auto-iso-min-shutter/scripts/expcal.py (the same stand-ins). It runs
block 0 of data/builds/iso-low-3.json and of data/builds/snap-focus.json (the pinned build, stock for the ISO path)
for each f of FS. It prints one table per f, and it fails (exit 1) when
  - LOW's sensor ISO value is not ISO 200's (f of one stop or more) or not 0x0500 (f under one stop),
  - LOW in A does not get one stop more exposure than ISO 200, or the JPEG terms do not add up,
  - SensorCalibration's second number at LOW is not one stop over ISO 200's 256 (f of one stop or more),
  - any result at ISO 200 or above differs from the pinned build's.
OUT.BIN is a log file of the records of the run with f = 341: decode it with `epm2mod log OUT.BIN --json`.

Stand-ins, not camera values: f (0x7E550957) is the chosen value, and the curve position of set 0 that goes with
it, 256 x 2^(f/256), is put where the stage routine keeps it (RAM 0x6050E088; set 1 is 256); the sensor gain
correction (tags 0x193A and 0x1A4A) is 0; the frame context holds only the fields named below; the lens is f/1.8
to f/22 at 90 mm.
"""
import json
import math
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

EXP, REC, TAGFN = 0x7E693D00, 0x7E71053B, 0x7E562715
STAGE, FLAGS = DATA + 0x8000, DATA + 0x9000     # the stage routine's two argument blocks
ARG, MODE, SET, BV, P16, STILL, P24, LENS, AVLIM, CTX, FRAME = (DATA + o for o in (
    0, 0x100, 0x200, 0x300, 0x500, 0x600, 0x700, 0x800, 0x900, 0x2000, 0x1000))
STATE = 0x605A7C50               # 18 halfwords that 0x7E692BF3 copies (the live-view exposure state)
PST = 0xBE4FD040                 # the log's state block: +2 LOGON, +122 the count of logged calculations
FS = (341, 256, 300, 400, 512, 200)
BUILD, STOCK, SPEC = "iso-low-3", "snap-focus", "iso-low-gain.json"


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Run:
    def __init__(self, emu, spec):
        self.emu, self.records, self.f = emu, [], 341
        self.lp = int(spec["_symbols"]["LP"], 16) if spec else None

    def stubs(self, extra):
        out = {
            0x7E457C75: lambda e, g: {"d0": extra.get(g["d0"] & 0xFFFF, 0)},     # the settings read, by tag
            0x7E51FD09: lambda e, g: {"a0": LENS}, 0x7E53840B: lambda e, g: {"d0": 90},
            0x7E51F366: lambda e, g: {"a0": AVLIM}, 0x7E5224D5: lambda e, g: {"d0": 0},
            0x7E5E2976: lambda e, g: {"d0": 0x0800}, 0x7E426D4B: lambda e, g: {"d0": 0},
            0x7E550957: lambda e, g: {"d0": self.f},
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

    def tag(self, tone):
        """The stage routine 0x7E562715 on the context that frame() left: SensorCalibration's second number."""
        e = self.emu
        e.write(0x6050E084, struct.pack("<IHH", 1, min(1023, round(256 * 2 ** (self.f / 256))), 256))
        e.write(STAGE, bytes(0x400)); e.write(FLAGS, bytes(0x80))
        e.write(STAGE + 96, struct.pack("<I", FLAGS)); e.write(FLAGS, struct.pack("<I", CTX))
        e.write(FLAGS + 20, struct.pack("<I", tone))        # bit 0: the frame has the tone flag (seen in the files)
        e.write(CTX + 16384, struct.pack("<H", 2)); e.write(CTX + 16432, struct.pack("<H", 0))
        e.call(TAGFN, {"a0": STAGE + 0x200, "a1": STAGE}, stubs={0x7E562830: lambda e, g: {"d0": 0}}, trace=False)
        return struct.unpack("<H", e.read(CTX + 4490, 2))[0]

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


ISOS = (("LOW", 0x0500), ("200", 0x0600), ("250", 0x0655), ("400", 0x0700), ("800", 0x0800), ("25600", 0x0D00))
AUTO_BV = (0x0300, 0x0500, 0x0A00, 0x0E00, 0x1000, 0x1400)


def one_f(run, f, low):
    """Every case with the headroom offset f. Returns {case: result}. low: the build has LOW."""
    run.f, out = f, {}
    for name, sv in ISOS:
        if name == "LOW" and not low:
            continue
        for mode, key in ((4, "A"), (6, "M")):
            out[key, name] = run.exposure(mode, sv, 0x0300)
        fr = run.frame(sv, out["A", name]["sensor"] & 0xFFFF)
        fr["tag"] = run.tag(fr["tone"])
        out["frame", name] = fr
    for bv in AUTO_BV:
        out["P auto", "bv %#x" % bv] = run.exposure(3, 0, bv)
    return out


def run_build(name):
    """Return ({f: results}, records of f = 341, build id) for block 0 of the build `name`."""
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    specs = [os.path.join(ROOT, s) for s in build["specs"]]
    log = [s for s in specs if s.endswith(SPEC)]
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", dir="/dev/shm", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0(specs)[1])
    try:
        with omemu.Emu() as emu:
            emu.load(tmp)
            run = Run(emu, json.load(open(log[0])) if log else None)
            res = {}
            for f in FS:
                run.records = []
                res[f] = one_f(run, f, bool(log))
                if f == FS[0]:
                    first = list(run.records)
            return res, first, json.load(open(log[0]))["_build_id"] if log else None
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


BURSTS = {"iso-low-3": ("iso-low-gain.json", 4),   # build -> (its spec with the symbol LP, records per frame)
          "iso-low-2": ("iso-low-log.json", 8),    # iso_frame, iso_frame_tone and three calculations (two records each)
          "iso-low-4": ("iso-low-play.json", 8)}   # the same code as iso-low-2


def burst(n=24, name=BUILD):
    """A burst-like sequence on the build: n frames in M, LOW and ISO 200 in turn, the Debug Log On and its state
    block kept between the frames (as on a camera, where only a start clears it). Each frame runs the exposure
    routine, still recording and the stage routine. Fails when a frame's results differ from the first frame of its
    ISO or the exposure routine logs more than one calculation after a frame. It cannot show a wait or a lock:
    log_put, the card and the other tasks are not there (NOTES.md section 11)."""
    build = json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))
    specs = [os.path.join(ROOT, s) for s in build["specs"]]
    spec, per_frame = BURSTS[name]
    tmp = tempfile.NamedTemporaryFile(suffix=".block0.bin", dir="/dev/shm", delete=False).name
    open(tmp, "wb").write(patchblock.patched_block0(specs)[1])
    bad, first = [], {}
    try:
        with omemu.Emu() as emu:
            emu.load(tmp)
            run = Run(emu, json.load(open([s for s in specs if s.endswith(spec)][0])))
            run.log_on()
            run.log_on = lambda: None            # keep the state block from here on
            for i in range(n):
                sv, before = (0x0500, 0x0600)[i % 2], len(run.records)
                x = run.exposure(6, sv, 0x0300)
                fr = run.frame(sv, x["sensor"] & 0xFFFF)
                fr["tag"] = run.tag(fr["tone"])
                x2 = run.exposure(6, sv, 0x0300)                 # the calculations after the frame
                run.exposure(6, sv, 0x0300)
                got, records = (x, fr, x2), len(run.records) - before
                if first.setdefault(sv, got) != got:
                    bad.append("frame %d (Sv %#x): results differ from the first frame's" % (i + 1, sv))
                if i and records != per_frame:
                    bad.append("frame %d: %d records, not %d" % (i + 1, records, per_frame))
    finally:
        os.unlink(tmp)
    print("burst on %s: %d frames, LOW and ISO 200 in turn, %d records" % (name, n, len(run.records)))
    print("FAIL:" if bad else "PASS: every frame as the first of its ISO, %d records per frame" % per_frame, *bad, sep="\n")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["--burst"] and len(argv) <= 2:
        return burst(name=argv[1] if len(argv) == 2 else BUILD)
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    new, records, build_id = run_build(BUILD)
    old = run_build(STOCK)[0]
    bad = []
    for f in FS:
        r = new[f]
        print("\nf = %d (%.2f stop): sensor ISO value, digital gain, tone flag, level, offset, GainControl class, "
              "SensorCalibration" % (f, f / 256))
        for name, _ in ISOS:
            a, m, fr = r["A", name], r["M", name], r["frame", name]
            print("  ISO %-5s A: tv %#06x av %#06x sensor %#06x | M: sensor %#06x | frame: digital %d tone %d level "
                  "%d offset %d class %d tag %d" % (name, a["tv"] & 0xFFFF, a["av"] & 0xFFFF, a["sensor"] & 0xFFFF,
                                                    m["sensor"] & 0xFFFF, fr["digital"], fr["tone"], fr["level"],
                                                    fr["offset"], fr["cls"], fr["tag"]))
        print("  ISO Auto, P, bv %s: ISO %s" % (" ".join("%#x" % b for b in AUTO_BV), " ".join(
            "%#06x" % r["P auto", "bv %#x" % b]["sv"] for b in AUTO_BV)))
        low, i200, lf, f200 = r["A", "LOW"], r["A", "200"], r["frame", "LOW"], r["frame", "200"]
        want = 0x0600 - f if f >= 256 else 0x0500
        for mode in "AM":
            if r[mode, "LOW"]["sensor"] & 0xFFFF != want:
                bad.append("f %d %s: LOW's sensor value is %#x, not %#x" % (f, mode, r[mode, "LOW"]["sensor"], want))
            if f >= 256 and r[mode, "LOW"]["sensor"] != r[mode, "200"]["sensor"]:
                bad.append("f %d %s: LOW's sensor value is not ISO 200's" % (f, mode))
        if (low["tv"] + low["av"]) - (i200["tv"] + i200["av"]) != -256:
            bad.append("f %d: LOW in A is not one stop more exposure than ISO 200" % f)
        # JPEG side: sensor gain + digital gain + the lift of the curve set (f with the tone flag) is the frame ISO
        for name, sv in ISOS:
            fr, sensor = r["frame", name], r["A", name]["sensor"]
            total = sensor + round(256 * math.log2(fr["digital"] / 256)) + (f if fr["tone"] else 0)
            if abs(total - sv) > 1:
                bad.append("f %d ISO %s: sensor + digital + lift = %#x, not %#x" % (f, name, total, sv))
        if lf["tone"] != 0 or lf["cls"] != 0 or lf["offset"] != 0:
            bad.append("f %d: LOW frame tone %d class %d offset %d" % (f, lf["tone"], lf["cls"], lf["offset"]))
        p0 = min(1023, round(256 * 2 ** (f / 256)))
        if abs(lf["tag"] - (512 if f >= 256 else p0)) > (2 if f < 512 else 3) or f200["tag"] != 256:
            bad.append("f %d: SensorCalibration LOW %d, ISO 200 %d" % (f, lf["tag"], f200["tag"]))
        diff = [k for k in old[f] if old[f][k] != r[k]]
        print("  against data/builds/%s.json, ISO 200 and above and ISO Auto: %d of %d results differ %s"
              % (STOCK, len(diff), len(old[f]), diff or ""))
        bad += ["f %d: %s differs from the pinned build" % (f, k) for k in diff]
    open(argv[0], "wb").write(log_file(records, build_id))
    print("\nwrote %s: %d records (f = %d)" % (argv[0], len(records), FS[0]))
    print("FAIL:" if bad else "PASS: every check holds for f = %s" % ", ".join(map(str, FS)), *bad, sep="\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
