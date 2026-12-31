"""Write the spec raw-edit-sharpness, the log spec and dictionary, and the build raw-edit-sharpness-1: webcam-19 with
Sharpness on the Custom1 and Custom2 strips of RAW Data Edit.

    uv run python gen/raw-edit-sharpness/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The strip's tables get one more row in a copy, and the code is sharp.s. Both are in the bytes of the `sdk api` handlers
p03 and p05 to p11 of the PENPAL accessory (segment 2), which nothing but their own table words names. Addresses and
evidence: experiments/2026-12-30-raw-edit-sharpness/NOTES.md.
"""

import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in ("gen/log-menu", "gen/lss-menu", "gen"):
    sys.path.insert(0, os.path.join(ROOT, _p))
import common as C  # noqa: E402

_spec = importlib.util.spec_from_file_location("runner", os.path.join(ROOT, "gen", "card-runner", "mkspec.py"))
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)  # its strict reference test of the `sdk api` handlers

NAME, BASE_BUILD, BUILD, LABEL = "raw-edit-sharpness", "webcam-19", "raw-edit-sharpness-1", "2027.03.18"
RUNS = (
    ("p03", "p03"),
    ("p05", "p11"),
)  # the handlers whose bytes hold the small tables and the code, and the big tables
IDS = (632, 633)
AFTER = (515, 516)  # the row before the new one: the aspect ratio
TEXT, ICON, ICON_ON = 256, 0x55A, 0x57D  # "Sharpness"; Olympus's two "S" pictures
VALUES = range(-2, 3)  # bar kind 17 has these five steps
HI_KIND, HI_VALUE = 0x7F002A00, 0x7F002A78  # the slider's lists of the rows Hi and Sh, -7 to +7, 8 B a value
HI_RAW = 0x7E84A07A  # the s8 values -7 to +7 of settings 497 and 498
# the tables: (Custom1, Custom2), bytes of a row, rows, the constants that name them
ORDER = ((0x7F001E2C, 0x7F001E50), 4, 9, (0x7EDF4A45, 0x7EDF4A5E))
ICONS = ((0x7F002674, 0x7F002704), 16, 9, (0x7EDF5B93, 0x7EDF5BA4))
LABELS = ((0x7F0030C0, 0x7F003108), 12, 6, (0x7EDF6857, 0x7EDF6865))
BARS = ((0x7F003150, 0x7F003204), 20, 9, (0x7EDF6A2A, 0x7EDF6A3D))
# the five places that hold the rows of a table: (address of `mov 9,d0` or `cmp N,d2`, its first byte, N)
COUNTS = (
    (0x7EDF4A4A, 0x80, 9),
    (0x7EDF4A63, 0x80, 9),
    (0x7EDF5C00, 0xAA, 9),
    (0x7EDF6A0A, 0xAA, 6),
    (0x7EDF6B69, 0xAA, 9),
)
# the records of two dormant settings in the table of the values that a setting can take
RECORDS = ((0x7E84BBFC, 293), (0x7E84C408, 446))
SITES = {
    ".use": (0x7E941E72, "f1ecf0609ccdf402b010"),
    ".check": (0x7EACF7EF, "dd3300bbff0004"),
    ".row": (0x7EDF4A70, "dd7318dbff0004"),
    ".set": (0x7EDF5A40, "dd5a44bdff0004"),
}
WHAT = {
    ".use": "development with Custom1 or Custom2: the loader of the slot's values -> USE, which adds the sharpness",
    ".check": "change check of the preview: the kelvin value -> CHECK, which adds the sharpness",
    ".row": "constructor of the strip: ALLOC -> ROW, which logs raw_sharp_row first",
    ".set": "after a key changed a row's value: CONTROLLER -> SET, which logs raw_sharp_set first",
}
TARGETS = {"LOADER": 0x7E94216B, "GETINFO": 0x7E67F822, "ALLOC": 0x7EBA62E3, "CONTROLLER": 0x7E9C9E9A}
ARGS = [{"name": "setting", "format": "dec"}, {"name": "value", "format": "sdec"}]
EVENTS = [
    {
        "id": 2840 + i,
        "name": name,
        "level": "info",
        "doc": doc + " setting = 632 for Custom1, 633 for Custom2. value = its Sharpness",
        "args": ARGS,
        "spec": NAME,
        "feature": "raw",
    }
    for i, (name, doc) in enumerate(
        (
            ("raw_sharp_row", "The strip of a RAW Data Edit slot opened, with its row Sharpness."),
            ("raw_sharp_set", "A key set Sharpness in RAW Data Edit."),
            ("raw_sharp_use", "A RAW development added the Sharpness of its RAW Data Edit slot."),
        )
    )
]


def tables(o, small, big):
    """Return ({address: bytes} of the tables in the areas from ``small`` and ``big``, {constant's address: its copy})."""
    data, names = {small: b"", big: b""}, {}

    def put(area, new):
        at = area + len(data[area])
        data[area] += new
        return at

    icon, icon_on = (put(big, b"".join(struct.pack("<iI", v, p) for v in VALUES)) for p in (ICON, ICON_ON))
    skip = 8 * (VALUES[0] + 7)
    slider = put(small, struct.pack("<III", TEXT, HI_KIND + skip, HI_VALUE + skip))
    for k, sid in enumerate(IDS):
        for (olds, size, rows, consts), area, new in (
            (ORDER, small, struct.pack("<I", sid)),
            (ICONS, big, struct.pack("<HHIIHH", sid, 0, icon, icon_on, len(VALUES), 0)),
            (LABELS, small, struct.pack("<HHIHH", sid, 1, slider, len(VALUES), 0)),
            (BARS, big, struct.pack("<HHHHIIHH", sid, 1, 17, 0, 0, 0, 0, 0)),
        ):
            old = o.get(olds[k], size * rows)
            # the strip's order needs its place; the other tables are searched by the setting
            cut = old.index(struct.pack("<I", AFTER[k])) + size if size == 4 else len(old)
            names[consts[k]] = put(area, old[:cut] + new + old[cut:])
    return data, names


def main():
    """Write the specs, the log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk = C.image(desc["specs"])[0]
    stock = C.image([])[0]
    o = C.Ops(blk)

    def same(a, n):
        """The bytes at ``a``, which must be the stock ones."""
        assert o.get(a, n) == stock[a - C.BASE : a - C.BASE + n], hex(a)
        return o.get(a, n)

    handlers = runner.handlers(blk)
    names, ends = [], {}
    for first, last in RUNS:
        run = runner.run_of(handlers, first, last=last)
        lo, hi = runner.strict(blk, handlers, run, work)
        same(lo, hi - lo)
        names += run
        ends[lo + -lo % 4] = hi
    small, big = ends
    data, points = tables(o, small, big)
    code_at = small + len(data[small])
    with open(os.path.join(HERE, "sharp.s")) as fh:
        asm = fh.read() % {e["name"].rsplit("_", 1)[1]: e["id"] for e in EVENTS}
    _, section = C.link_asm(
        work,
        "sharp",
        asm,
        [(".text", code_at)] + [(k, a) for k, (a, _) in SITES.items()],
        code_at,
        dict(TARGETS, log_put=C.find_log_put(o)).items(),
    )
    code = section(".text")
    for area, what in (
        (
            small,
            "row order and labels of the strip with the row Sharpness, then USE, CHECK, ROW, SET and READ of sharp.s",
        ),
        (big, "column icons and bars of the strip with the row Sharpness"),
    ):
        new = data[area] + (code if area == small else b"")
        assert area + len(new) <= ends[area], "%d B too much" % (area + len(new) - ends[area])
        o.add(area, new, "%s, %d B in the bytes of `sdk api` handlers" % (what, len(new)))
    for n in names:
        o.add(
            handlers[n][2],
            struct.pack("<I", runner.STUB),
            "`sdk api` table, %s's handler word -> 0x%08X, a stock `clr d0; retf`: the command does nothing"
            % (n, runner.STUB),
        )
    for a, new in points.items():
        same(a, 4)
        o.add(a, struct.pack("<I", new), "the strip's table -> its copy with the row Sharpness at 0x%08X" % new)
    for a, first, n in COUNTS:
        assert same(a, 2) == bytes((first, n)), hex(a)
        o.add(a + 1, bytes((n + 1,)), "number of rows in the strip's table: %d -> %d" % (n, n + 1))
    raw = HI_RAW + VALUES[0] + 7
    assert o.get(raw, 5) == struct.pack("5b", *VALUES)
    for (a, was), sid in zip(RECORDS, IDS):
        assert struct.unpack("<H", same(a, 20)[:2])[0] == was
        o.add(
            a,
            struct.pack("<HHIIHBBBBH", sid, 128, raw, 0, len(VALUES), 1, 0, 1, 2, 0),
            "values that a setting can take: the record of the dormant setting %d -> setting %d, -2 to +2" % (was, sid),
        )
    for k, (a, was) in SITES.items():
        new = section(k)
        assert same(a, len(new)).hex() == was, k
        o.add(a, new, WHAT[k])
    C.spec(
        NAME,
        "Sharpness, -2 to +2, on the Custom1 and Custom2 strips of RAW Data Edit, before Noise Filter. Each slot keeps its "
        "own value in the dormant settings 632 and 633, 0 by default. A development with the slot adds the value to the "
        "sharpness that Olympus's loader sets, which is 0 for a film simulation. %d B of tables and %d B of code from "
        "0x%08X and 0x%08X, in place of the PENPAL developer commands `sdk api` p03 and p05 to p11 "
        "(gen/raw-edit-sharpness/). Needs the specs of data/builds/%s.json before it, and a log spec after it for its "
        "events." % (len(data[small] + data[big]), len(code), small, big, BASE_BUILD),
        o.ops,
        _events=EVENTS,
    )
    specs = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", specs, BUILD, "gen/raw-edit-sharpness/mkspec.py")
    desc["specs"] = specs + ["data/specs/%s-log.json" % NAME]
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; Sharpness on the Custom1 and Custom2 strips of RAW Data Edit (data/specs/%s.json)" % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)
    print("tables %d + %d B, code %d B at %#x" % (len(data[small]), len(data[big]), len(code), code_at))


if __name__ == "__main__":
    main()
