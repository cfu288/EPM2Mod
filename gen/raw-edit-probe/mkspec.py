"""Write the spec raw-edit-probe, the log spec and dictionary, and the build raw-edit-probe-2: webcam-19 with built-in edits
of RAW Data Edit for one camera test. A probe, not a feature: setting 293 chooses the edit, and there are no menu rows.

    uv run python gen/raw-edit-probe/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The code (probe.s) is in the bytes of the `sdk api` handlers p13 to p31 of the PENPAL accessory (segment 2). The image has no
change in segment 1. Addresses and evidence: experiments/2026-12-30-raw-edit-hsl/PROBE-2.md. The files of raw-edit-probe-1 stay as they were flashed: the generator that
wrote them is in commit 6aa29d0a4.
"""

import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in (
    "gen/raw-edit-probe",
    "gen/log-menu",
    "gen/lss-menu",
    "gen",
):
    sys.path.insert(0, os.path.join(ROOT, _p))
import common as C  # noqa: E402
from variants import (  # noqa: E402
    BASE_BUILD, BUILD, ENLARGE, FILM, HUE_CHROMA, LABEL, LUM_CHROMA, MINUS, NODES, PLUS, RAM, SAT_CHROMA, SCALES, SOFT, SOFT_ADD,
    STANDARD, STAR, VARIANTS, WINDOWS,
)  # fmt: skip

_spec = importlib.util.spec_from_file_location(
    "runner", os.path.join(ROOT, "gen", "card-runner", "mkspec.py")
)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)  # its strict reference test of the `sdk api` handlers

NAME = "raw-edit-probe-2"
FIRST, LAST = "p13", "p31"  # p32 and p33 are the Saturation row's
SITES = {
    ".run": (0x7E948EE8, "ddb7d9bbffc00c"),
    ".check": (0x7EACF7EF, "dd3300bbff0004"),
}
WHAT = {
    ".run": "play_rec_raw_edit, the call that sends a RAW development and waits for it: -> RUN, which puts the edit in place "
    "before it and takes it away after it",
    ".check": "change check of the preview: the kelvin value -> CHECK, which adds the variant",
}
SYMS = {
    "VARIANT": 293, "ROW": 527, "GETINFO": 0x7E67F822, "SEND": 0x7E50689F, "TAKEOF": 0x7E94BDF0,
    "MODE": 0x405F, "EFFECTS": 0x42F3, "STANDARD": STANDARD, "FILM": FILM, "KEY": 0x605100C8,
    "TABLE": RAM, "VALUES": RAM + 3028, "EDIT": RAM + 3052, "WEIGHTS": RAM + 3056, "PICTURE": RAM + 3060,
    "PASSES": 0x7E7285A4, "ENLARGE": ENLARGE, "FREE": 0x7E5072FB, "FREE_PICTURE": 0x7E7294D2,
    "ADDER_FREE": 0x7E72955C, "ADDER": 0x7E728D14, "SIZE": 0x7E729047, "ADDER_SET": 0x7E728D95, "ADDER_RUN": 0x7E722610,
    "FILE_NAME": 0x7E85808C,
}  # fmt: skip
#: Olympus's grain passes that stay: {done before, not yet done, function}; NOISE_ADD and NOISE_TAKE replace two.
GRAIN_PASSES = (
    (0x0000FFFF, 0x00010000, "0x7E722A83"),
    (0x0001FFFF, 0x00020000, "0x7E722B38"),
    (0x0003FFFF, 0x00040000, "0x7E722D82"),
    (0x0007FFFF, 0x00080000, "0x7E7230E3"),
    (0x000FFFFF, 0x00100000, "0x7E72328B"),
    (0x001FFFFF, 0x00200000, "NOISE_ADD"),
    (0x003FFFFF, 0x00400000, "NOISE_TAKE"),
    (0x007FFFFF, 0x00800000, "0x7E7235DC"),
    (0x00FFFFFF, 0x01000000, "0x7E723683"),
    (0x7FFFFFFF, 0x80000000, "0x7E7236E0"),
)


def two(a, b):
    """The fields of an argument with two 16-bit numbers."""
    return [
        {"name": n, "shift": 16 * i, "bits": 16, "format": f}
        for i, (n, f) in enumerate((a, b))
    ]


EVENTS = [
    {"id": 2860 + i, "name": "raw_probe_" + name, "level": "info", "doc": doc, "args": args, "spec": NAME, "feature": "raw"}
    for i, (name, doc, args) in enumerate((
        ("start", "A RAW development with a built-in edit starts. use.variant = setting 293, use.row = 1 Custom1, 2 Custom2, "
         "use.mode = the Picture Mode; weight.grain and weight.halation of 256",
         [{"name": "use", "format": "hex", "fields": [
             {"name": n, "shift": 8 * k, "bits": 8, "format": "dec"} for k, n in enumerate(("variant", "row", "mode"))]},
          {"name": "weight", "format": "hex", "fields": two(("grain", "dec"), ("halation", "dec"))}]),
        ("table", "The color table of the development: records.before and records.after = its records in use, one bit each; "
         "sum = the sum of its 757 words",
         [{"name": "records", "format": "hex", "fields": two(("before", "hex"), ("after", "hex"))},
          {"name": "sum", "format": "hex"}]),
        ("end", "The development ended and the edit is taken away. result = the answer of the camera's own request; table = the color table of the next job",
         [{"name": "result", "format": "dec"}, {"name": "table", "format": "hex"}]),
        ("add", "The adder starts: pass = 0x200000 the grain, 0x400000 the same noise again, moved by 32 pixels, 0x80000 the halation; weight of 256",
         [{"name": "pass", "format": "hex"}, {"name": "weight", "format": "sdec"}]),
        ("glow", "The small picture is a glow now: pixels = its pixels over the threshold; middle = the four bytes of the pixel "
         "in its middle before the change (Y, Cb, Cr, 0 from the lowest byte)",
         [{"name": "pixels", "format": "dec"}, {"name": "middle", "format": "hex"}]),
    ))
]  # fmt: skip


def region():
    """The 28 bytes of the color record of the pluses."""
    return struct.pack("<6H3h2x6B2x", *WINDOWS, *PLUS, *SCALES)


def data():
    """The constants of probe.s."""
    point = lambda curve, k: curve[k] << 8 | curve[k + 1] - curve[k]  # noqa: E731  (level, slope)
    ints = lambda x: ",".join(map(str, x))  # noqa: E731
    out = [
        "HEAD: .byte " + ints(region()),
        "MINUS: .short " + ints(MINUS) + ",0",
        "WIDE: .long " + ints(point(LUM_CHROMA, k) | point(SAT_CHROMA, k) << 16 for k in range(9)),
        "NARROW: .short " + ints(point(HUE_CHROMA, k) for k in range(3)),
        "NODES: .byte " + ints(NODES),
        ".balign 4",
        "GRAIN_PASSES:",
    ]
    out += [".long %#x, %#x, %s" % x for x in GRAIN_PASSES] + [".long 0xFFFFFFFF"]
    out += ["SWAPS:"] + [
        ".long %#x, %s, %#x" % x
        for x in (  # address, the word for the development, Olympus's word
            (STAR, "0", 0x0000FFFF), (STAR + 4, "0", 0x00010000), (STAR + 8, "GRAIN", 0x7E71E76D),
            (STAR + 12, "0xFFFFFFFF", 0x0001FFFF), (SOFT + 0x20, "GLOW", ENLARGE), (SOFT + 0x2C, "GLOW_ADD", SOFT_ADD),
        )
    ]  # fmt: skip
    out += ["LIST:"] + [
        ".byte %d,%d,%d,%d\n.short %d,%d,%d,%d" % (*v, f, *rest) for v, f, *rest in VARIANTS
    ]
    return "\n".join(out)


def main():
    """Write the specs, the log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk, stock = C.image(desc["specs"])[0], C.image([])[0]
    o = C.Ops(blk)

    def same(a, n):
        """The bytes at ``a``, which must be the stock ones."""
        assert o.get(a, n) == stock[a - C.BASE : a - C.BASE + n], hex(a)
        return o.get(a, n)

    handlers = runner.handlers(blk)
    names = runner.run_of(handlers, FIRST, last=LAST)
    lo, hi = runner.strict(blk, handlers, names, work)
    same(lo, hi - lo)
    at = lo + -lo % 4
    with open(os.path.join(HERE, "probe.s")) as fh:
        asm = fh.read() % (
            {e["name"].rsplit("_", 1)[1]: e["id"] for e in EVENTS}
            | {"data": data(), "last": len(VARIANTS), "blue": 5}
        )
    syms, section = C.link_asm(
        work, "probe", asm, [(".text", at)] + [(k, a) for k, (a, _) in SITES.items()], at,
        dict(SYMS, log_put=C.find_log_put(o)).items(),
    )  # fmt: skip
    words = struct.unpack("<18I", section(".text")[syms["SWAPS"] - at :][:72])
    assert all(
        struct.unpack("<I", same(a, 4))[0] == old
        for a, old in zip(words[::3], words[2::3])
    )
    code = section(".text")
    assert at + len(code) <= hi, "%d B too much" % (at + len(code) - hi)
    o.add(at, code, "probe.s: code, constants and the list of %d variants, %d B in the bytes of `sdk api` handlers"
          % (len(VARIANTS), len(code)))  # fmt: skip
    for n in names:
        o.add(
            handlers[n][2],
            struct.pack("<I", runner.STUB),
            "`sdk api` table, %s's handler word -> 0x%08X, a stock `clr d0; retf`: the command does nothing"
            % (n, runner.STUB),
        )
    for k, (a, was) in SITES.items():
        assert same(a, 7).hex() == was, (k, o.get(a, 7).hex())
        o.add(a, section(k), WHAT[k])
    C.spec(
        NAME,
        "A probe for one camera test, not a feature. Setting 293 = 1 to %d gives a RAW development with Custom1 or Custom2 one "
        "of the built-in edits of gen/raw-edit-probe/variants.py: hue, saturation and luminance of eight colors, grain with a "
        "weight, a glow of the bright areas. Every other value of the setting, and every other development, changes nothing. "
        "%d B from 0x%08X in place of the PENPAL developer commands `sdk api` %s to %s (segment 2), and two calls in segments "
        "2 and 3. Nothing in segment 1. Needs the specs of data/builds/%s.json before it, and a log spec after it."
        % (len(VARIANTS), len(code), at, FIRST, LAST, BASE_BUILD),
        o.ops,
        _events=EVENTS,
    )  # fmt: skip
    specs = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", specs, BUILD, "gen/raw-edit-probe/mkspec.py")
    desc["specs"] = specs + ["data/specs/%s-log.json" % NAME]
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; a probe: setting 293 chooses a built-in edit for RAW Data Edit's Custom1 and Custom2 (data/specs/%s.json)"
        % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)
    print(
        "%d B at %#x, %d B left" % (len(code), at, hi - at - len(code)),
        {k: hex(v) for k, v in syms.items() if v >= at and v < hi},
    )


if __name__ == "__main__":
    main()
