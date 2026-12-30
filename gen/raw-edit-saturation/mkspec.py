"""Write the spec raw-edit-saturation, the log spec and dictionary, and the build raw-edit-saturation-1:
raw-edit-sharpness-1 with Saturation on the Custom1 and Custom2 strips of RAW Data Edit.

    uv run python gen/raw-edit-saturation/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The spec takes the place of raw-edit-sharpness: it holds Sharpness's code at the same address, and the strip's tables with
both rows. The tables and the code of the strip (saturation.s) are in the bytes of `sdk api` handlers of the PENPAL
accessory (segment 2). The routine of the saturation stage and the lookup of a setting's values are in segment 1, because
live view runs the stage too. Addresses and evidence:
experiments/2026-12-30-raw-edit-saturation/NOTES.md.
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

_spec = importlib.util.spec_from_file_location("sharp", os.path.join(ROOT, "gen", "raw-edit-sharpness", "mkspec.py"))
sharp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sharp)  # the strip's tables and hooks
runner = sharp.runner

NAME, BASE_BUILD, BUILD, LABEL = "raw-edit-saturation", "raw-edit-sharpness-1", "raw-edit-saturation-1", "2027.03.22"
RUNS = (*sharp.RUNS, ("p32", "p33"))  # the handlers whose bytes hold the tables and the code
CODE_FROM = 0x7E9BB480  # in p32: the bytes before it belong to card-looks-11, which the same build gives back
IDS = (37, 583)  # settings that nothing on the camera uses (experiments/2026-11-18-look-editor/settings.md, tier 1)
FULL_RESET = (0x7E84D850 + 2 * 291, 293)  # Reset Full's list of settings: the entry of a setting that nothing uses
VALUES = sharp.VALUES
# Settings of Custom1 and Custom2, the row before, Olympus's text, its two pictures, and how the settings read at -2 to +2:
# the settings of Saturation are unsigned bytes, so -2 reads 254 and -1 reads 255.
ROWS = (
    (sharp.IDS, sharp.AFTER, sharp.TEXT, (sharp.ICON, sharp.ICON_ON), tuple(VALUES)),
    (IDS, sharp.IDS, 227, (0x560, 0x447), (254, 255, 0, 1, 2)),  # "Saturation"; the pictures of Live Guide's Change Color Saturation
)
EARLY = (0x7E799888, 0x7E799A10)  # free bytes of the string pool that already holds code of six specs in webcam-19
NO_GAINS = 0x7E56DD28  # where the saturation stage goes for an ART entry that has no gains of its own
PAIRS = (0x7E76966A, 0x7E769696)  # Olympus's gains of the normal Picture Modes, 11 steps of 4 B
SITES = {
    ".current": (0x7E941D9B, "ddda5eb1ffc00c"),
    ".gain": (0x7E56DD79, "f06bf86302"),
    ".bracket": (0x7E7109CD, "f86106fa705c40"),
    ".found": (0x7E707844, "c808"),
    ".none": (0x7E70784C, "b500c90394"),
}
WHAT = {
    ".current": "development with [Current] or ART BKT, the saturation: -> CURRENT, which gives an ART entry 0",
    ".use": "development with Custom1 or Custom2: the loader of the slot's values -> USE, which adds the sharpness and the saturation",
    ".check": "change check of the preview: the kelvin value -> CHECK, which adds the sharpness and 5 times the saturation",
    ".row": "constructor of the strip: ALLOC -> ROW, which logs raw_sat_row and raw_sharp_row first",
    ".set": "after a key changed a row's value: CONTROLLER -> SET, which logs raw_sat_set or raw_sharp_set first",
    ".gain": "saturation stage, the gains are chosen: -> GAIN, which scales those of an ART entry by the saturation",
    ".bracket": "a bracket sets the values of its next frame, the saturation: -> BRACKET, which gives an ART entry 0",
    ".found": "record of the values that a setting can take, found: -> the return behind the next hook",
    ".none": "record of the values that a setting can take, none: -> VALUES, which gives settings 37 and 583 the record of 632",
}
ARGS = [{"name": "setting", "format": "dec"}, {"name": "value", "format": "sdec"}]
EVENTS = [
    {
        "id": 2843 + i,
        "name": name,
        "level": "info",
        "doc": doc + " setting = 37 for Custom1, 583 for Custom2. value = its Saturation",
        "args": ARGS,
        "spec": NAME,
        "feature": "raw",
    }
    for i, (name, doc) in enumerate(
        (
            ("raw_sat_row", "The strip of a RAW Data Edit slot opened, with its row Saturation."),
            ("raw_sat_set", "A key set Saturation in RAW Data Edit."),
            ("raw_sat_use", "A RAW development read the Saturation of its RAW Data Edit slot, which it adds in every Picture Mode but Monotone."),
        )
    )
]


def tables(o, areas):
    """Lay out the tables in ``areas`` {name: address}: return ({name: bytes}, {constant's address: its table})."""
    data, names = {k: b"" for k in areas}, {}

    def put(area, new):
        data[area] += new
        return areas[area] + len(data[area]) - len(new)

    skip = 8 * (VALUES[0] + 7)
    rows = []  # for each new row: its settings, the row before it, its slider, its two lists of pictures
    for ids, after, text, icons, stored in ROWS:
        marks = [sharp.HI_KIND + skip, sharp.HI_VALUE + skip]
        if stored != tuple(VALUES):  # Olympus's lists hold -2 and -1
            for k, area in enumerate(("icons", "labels")):
                old = o.get(marks[k], 8 * len(stored))
                marks[k] = put(area, b"".join(struct.pack("<I", v) + old[8 * n + 4 : 8 * n + 8] for n, v in enumerate(stored)))
        slider = put("labels", struct.pack("<III", text, *marks))
        lists = [put("code", b"".join(struct.pack("<iI", v, p) for v in stored)) for p in icons]
        rows.append((ids, after, slider, lists))
    for k in range(2):  # Custom1, Custom2
        for (olds, size, n, consts), area, new in (
            (sharp.ORDER, "code", lambda sid, slider, lists: struct.pack("<I", sid)),
            (sharp.LABELS, "labels", lambda sid, slider, lists: struct.pack("<HHIHH", sid, 1, slider, len(VALUES), 0)),
            (sharp.ICONS, "icons", lambda sid, slider, lists: struct.pack("<HHIIHH", sid, 0, *lists, len(VALUES), 0)),
            (sharp.BARS, "icons", lambda sid, slider, lists: struct.pack("<HHHHIIHH", sid, 1, 17, 0, 0, 0, 0, 0)),
        ):
            table = o.get(olds[k], size * n)
            for ids, after, slider, lists in rows:
                # the strip's order needs its place; the other tables are searched by the setting
                cut = table.index(struct.pack("<I", after[k])) + size if size == 4 else len(table)
                table = table[:cut] + new(ids[k], slider, lists) + table[cut:]
            names[consts[k]] = put(area, table)
    return data, names


def main():
    """Write the specs, the log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    assert desc["specs"][-2:] == ["data/specs/%s%s.json" % (sharp.NAME, x) for x in ("", "-log")]
    desc["specs"] = desc["specs"][:-2]
    blk = C.image(desc["specs"])[0]
    stock = C.image([])[0]
    o = C.Ops(blk)

    def same(a, n):
        """The bytes at ``a``, which must be the stock ones."""
        assert o.get(a, n) == stock[a - C.BASE : a - C.BASE + n], hex(a)
        return o.get(a, n)

    handlers = runner.handlers(blk)
    names, spans = [], []
    for first, last in RUNS:
        run = runner.run_of(handlers, first, last=last)
        lo, hi = runner.strict(blk, handlers, run, work)
        same(lo, hi - lo)
        names += run
        spans.append((lo + -lo % 4, hi))
    # Sharpness's code keeps its address and its bytes; its tables, which stood before it, are laid out again
    small, big = spans[0][0], spans[1][0]
    sharp_at = small + len(sharp.tables(o, small, big)[0][small])
    areas = {"labels": small, "icons": big, "code": CODE_FROM}
    ends = {"labels": sharp_at, "icons": spans[1][1], "code": spans[2][1]}
    data, points = tables(o, areas)
    code_at = CODE_FROM + len(data["code"])
    log_put = C.find_log_put(o)

    def fill(folder, name, events):
        with open(os.path.join(ROOT, "gen", folder, name)) as fh:
            return fh.read() % {e["name"].rsplit("_", 1)[1]: e["id"] for e in events}

    syms, section = C.link_asm(
        work,
        "sharp",
        fill(sharp.NAME, "sharp.s", sharp.EVENTS),
        [(".text", sharp_at)] + [(k, a) for k, (a, _) in sharp.SITES.items()],
        sharp_at,
        dict(sharp.TARGETS, log_put=log_put).items(),
    )
    sharp_code = section(".text")
    sites = sharp.SITES | SITES
    _, section = C.link_asm(
        work,
        "saturation",
        fill(NAME, "saturation.s", EVENTS),
        [(".text", code_at), (".early", EARLY[0])] + [(k, a) for k, (a, _) in sites.items()],
        code_at,
        dict(
            {"SHARP_" + k: syms[k] for k in ("USE", "CHECK", "ROW", "SET")},
            GETINFO=sharp.TARGETS["GETINFO"],
            log_put=log_put,
            GETTAG=0x7E457C75,
            NO_GAINS=NO_GAINS,
            BRACKET_BACK=SITES[".bracket"][0] + 7,
            PAIRS=PAIRS[0],
            PAIRS_END=PAIRS[1],
            GAIN_BACK=SITES[".gain"][0] + 5,
            FOUND=SITES[".none"][0] + 5,
            RECORD_632=sharp.RECORDS[0][0],
        ).items(),
    )
    code, early = section(".text"), section(".early")
    data["code"] += code
    for area, what in (
        ("labels", "labels of the strip with the rows Sharpness and Saturation"),
        ("icons", "column icons and bars of the strip with the two rows"),
        ("code", "pictures and row order of the strip with the two rows, then USE, CHECK, ROW, SET and READ of saturation.s"),
    ):
        assert areas[area] + len(data[area]) <= ends[area], "%s: %d B too much" % (
            area,
            areas[area] + len(data[area]) - ends[area],
        )
        o.add(areas[area], data[area], "%s, %d B in the bytes of `sdk api` handlers" % (what, len(data[area])))
    o.add(sharp_at, sharp_code, "USE, CHECK, ROW, SET and READ of sharp.s, as in the spec %s" % sharp.NAME)
    assert EARLY[0] + len(early) <= EARLY[1]
    same(EARLY[0], len(early))
    o.add(EARLY[0], early, "GAIN, BRACKET and VALUES of saturation.s, %d B in a string pool that nothing reads" % len(early))
    for n in names:
        o.add(
            handlers[n][2],
            struct.pack("<I", runner.STUB),
            "`sdk api` table, %s's handler word -> 0x%08X, a stock `clr d0; retf`: the command does nothing"
            % (n, runner.STUB),
        )
    for a, new in points.items():
        same(a, 4)
        o.add(a, struct.pack("<I", new), "the strip's table -> its copy with the two rows at 0x%08X" % new)
    for a, first, n in sharp.COUNTS:
        assert same(a, 2) == bytes((first, n)), hex(a)
        o.add(a + 1, bytes((n + 2,)), "number of rows in the strip's table: %d -> %d" % (n, n + 2))
    raw = sharp.HI_RAW + VALUES[0] + 7
    assert o.get(raw, 5) == struct.pack("5b", *VALUES)
    for (a, was), sid in zip(sharp.RECORDS, sharp.IDS):
        assert struct.unpack("<H", same(a, 20)[:2])[0] == was
        o.add(
            a,
            struct.pack("<HHIIHBBBBH", sid, 128, raw, 0, len(VALUES), 1, 0, 1, 2, 0),
            "values that a setting can take: the record of the dormant setting %d -> setting %d, -2 to +2" % (was, sid),
        )
    a, was = FULL_RESET
    assert struct.unpack("<H", same(a, 2))[0] == was
    o.add(a, struct.pack("<H", IDS[1]), "settings that Reset Full sets to their default: %d -> %d" % (was, IDS[1]))
    for k, (a, was) in sites.items():
        new = section(k)
        assert same(a, len(new)).hex() == was, k
        o.add(a, new, WHAT[k])
    C.spec(
        NAME,
        "Sharpness and Saturation, each -2 to +2, on the Custom1 and Custom2 strips of RAW Data Edit, before Noise Filter. "
        "Sharpness is that of data/specs/%s.json: the same code at the same address. Each slot keeps its own Saturation in the "
        "dormant settings 37 and 583, 0 by default. A development with the slot adds the value to the saturation that "
        "Olympus's loader sets, which is 0 for an ART entry (Monotone stays as it is), and the saturation stage scales the fixed gains of an ART entry "
        "(a film simulation or a filter of Olympus) by a tenth for each step. The tables and the code are in place of the "
        "PENPAL developer commands `sdk api` p03, p05 to p11, p32 and p33, and %d B of code at 0x%08X "
        "(gen/raw-edit-saturation/). In place of data/specs/%s.json: needs the specs of data/builds/%s.json before it, and a "
        "log spec after it for its events." % (sharp.NAME, len(early), EARLY[0], sharp.NAME, sharp.BASE_BUILD),
        o.ops,
        _events=sharp.EVENTS + EVENTS,
    )
    specs = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", specs, BUILD, "gen/raw-edit-saturation/mkspec.py")
    desc["specs"] = specs + ["data/specs/%s-log.json" % NAME]
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; Saturation on the Custom1 and Custom2 strips of RAW Data Edit (data/specs/%s.json)" % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)
    for area in areas:
        print("%s: %d B at %#x, %d B left" % (area, len(data[area]), areas[area], ends[area] - areas[area] - len(data[area])))
    print("code %d B at %#x, early code %d B at %#x" % (len(code), code_at, len(early), EARLY[0]))


if __name__ == "__main__":
    main()
