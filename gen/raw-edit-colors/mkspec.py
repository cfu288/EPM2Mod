"""Write the spec raw-edit-colors, the log spec and dictionary, and the build raw-edit-colors-12: natural-regions-1 with Saturation,
Color, Hue, Saturation of that color, Luminance, Grain, Mist, Date Stamp and All Edits on the Custom1 and Custom2 strips of RAW Data
Edit, and with 21:9 and 65:24 in their Aspect row.

    uv run python gen/raw-edit-colors/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The spec takes the place of raw-edit-sharpness and holds its row too. menu.s has the rows, develop.s the developments, and date.s the crop and the
date. All are in the bytes of `sdk api` handlers of the PENPAL accessory and of its printing commands (segment 2). The strip's tables are built in RAM when a strip opens.
Nothing is in segment 1. Addresses and evidence: experiments/2026-12-30-raw-edit-colors/NOTES.md.
"""

import hashlib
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
import glow  # noqa: E402  (how strong and how wide Mist is)
import icons  # noqa: E402  (the new pictures)
import look  # noqa: E402  (how the date looks)
from blob import Blob  # noqa: E402


def load(name):
    """A generator of another folder."""
    found = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(ROOT, "gen", name, "mkspec.py")
    )
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


sat = load("raw-edit-saturation")
probe = load("raw-edit-probe")
sharp, runner = sat.sharp, sat.runner

NAME, BASE_BUILD, BUILD, LABEL = (
    "raw-edit-colors",
    "natural-regions-1",
    "raw-edit-colors-12",
    "2027.04.20",
)
#: the runs of handlers that hold only tables, and the section in the bytes of each other run, from the lowest address on
TABLE_AREAS, RAM_AREA = ("p01", "T03", "T09", "n23"), ("m01", "m08")
AREAS = {
    ".crop": ("T11", "T15"),
    ".rows": RAM_AREA,
    ".date": ("n13", "n25"),
    ".blur": ("n27", "n27"),
    ".two": ("p03", "p03"),
    ".one": ("p05", "p11"),
    ".text": ("p13", "p33"),
}  # the section in the bytes of each run of handlers
SLOT1 = 15003  # the info ids of the 63 bytes of tag 0x5F01, and of 0x5F11 behind them
SHOWN = SLOT1 + 56
DATE = SLOT1 + 2 * 63 - 7  # the Date Stamp of Custom1; that of Custom2 follows
# text ids that no menu shows in any language: Anti-Shock 9 to 14, 16 and 17 s (the menu has 1, 2, 4, 8, 15 and 30)
TEXTS = (1793, 1794, 1795, 1796, 1797, 1800, 1801)
#: the same for 3, 5, 6, 7, 14, 18 and 19 s: texts that never change, so they are in the update file (1804 to 1812 are those of myset-lens)
FIXED = {1787: "Mist Low", 1789: "Mist High", 1798: "Mist Off", 1790: "21:9", 1791: "65:24", 1802: "Date Stamp Off", 1803: "Date Stamp On"}
#: Olympus's texts 4:3, 16:9, 3:2, 6:6 and 3:4 for its codes in the order of the keys, and the two new ones
RATIOS, RATIO_TEXTS = (1, 3, 2, 4, 9, 7, 8), (292, 291, 293, 294, 295, 1790, 1791)
RATIO_PICTURES = (
    (0x1DD, 0x1DC, 0x1DE, 0x9C8, 0x1DF, icons.NORMAL["21:9"], icons.NORMAL["65:24"]),
    (0x1D8, 0x1D7, 0x1D9, 0x9C7, 0x1DB, icons.CHOSEN["21:9"], icons.CHOSEN["65:24"]),
)
SHARES = [round(65536 * h / w) for w, h in ((21, 9), (65, 24))]
WIDTHS, HEIGHTS, SOURCE_WIDTHS, SOURCE_HEIGHTS = 0x7E854044, 0x7E8541AC, 0x7E8544B0, 0x7E8544D4  # by ratio, 20 sizes for each
EDGE = 64  # pixels around the digits of the date that get light
COLORS = ("Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta")
PARTS = (": H", " S", " L", " Hue", " Saturation", " Luminance", "Grain", "All Edits Off", "All Edits On",
         "No effect in this mode")  # fmt: skip
SIGNS, SLIDER, STEPS, PICTURES = sharp.HI_KIND + 4, 0x3C, 17, 2  # Olympus's 15 signs; the kinds of the bar
#: R, Or, Ye, G, A, B, P and M from Olympus's letters for the monochrome filters, the tones and the shooting modes. The second list has them in green, for the
#: selected one. The same letters in a box have no green A.
LETTERS = (
    (0x219, 0x218, 0x217, 0x21A, 0x251, 0x21D, 0x21E, 0x253),
    (0x20F, 0x20E, 0x20D, 0x210, 0x243, 0x213, 0x214, 0x245),
)
OFF_ON = ((0x33D, 0x554), (0x336, 0x447))
#: settings of Custom1 and Custom2; where the values are; how many; bar; bytes between the pictures; 1 = a slider; the pictures and those of the
#: selected row; text (a slider's text id, or the texts of the values); the first of a slider's signs, or the bytes between the texts
ROWS = (
    ((515, 516), "RATIOS", 7, 0x39, 2, 0, ("P_RATIO", "P_RATIO_ON"), "RATIO_TEXTS", 2),
    (sharp.IDS, "OLYMPUS+5", 5, STEPS, 0, 1, ("P_SHARP", "P_SHARP+2"), "256", SIGNS + 40),
    (sat.IDS, "OLYMPUS+6", 5, STEPS, 0, 1, ("P_SAT", "P_SAT+2"), "227", SIGNS + 40),
    ((SHOWN, SHOWN), "SEQ", 8, PICTURES, 2, 0, ("P_COLOR", "P_COLOR_ON"), "TEXT_IDS", 0),
    ((SHOWN + 1,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_HUE", "P_HUE"), "%d" % TEXTS[1], SIGNS),
    ((SHOWN + 2,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_PALE", "P_PALE"), "%d" % TEXTS[2], SIGNS),
    ((SHOWN + 3,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_LUM", "P_LUM+2"), "%d" % TEXTS[3], SIGNS),
    ((SHOWN + 4,) * 2, "SEQ+7", 8, SLIDER, 0, 1, ("P_GRAIN", "P_GRAIN+2"), "%d" % TEXTS[4], SIGNS + 56),
    ((SHOWN + 5,) * 2, "SEQ+7", 3, PICTURES, 2, 0, ("P_MIST", "P_MIST_ON"), "MIST_TEXTS", 2),
    ((DATE, DATE + 1), "SEQ", 2, PICTURES, 2, 0, ("P_DATE", "P_DATE_ON"), "DATE_TEXTS", 2),
    ((SHOWN + 6,) * 2, "SEQ", 2, PICTURES, 2, 0, ("P_OFF", "P_ON"), "TEXT_IDS+2", 2),
)  # fmt: skip
PICTURE_LISTS = {
    "P_SHARP": (sharp.ICON, sharp.ICON_ON), "P_SAT": (0x560, 0x447), "P_COLOR": LETTERS[0], "P_COLOR_ON": LETTERS[1], "P_HUE": (0x555,), "P_PALE": (0x561,),
    "P_LUM": (0x564, 0x449), "P_GRAIN": (0x568, 0x446), "P_OFF": OFF_ON[0], "P_ON": OFF_ON[1],
    "P_RATIO": RATIO_PICTURES[0], "P_RATIO_ON": RATIO_PICTURES[1],
    "P_MIST": tuple(icons.NORMAL["MIST " + v] for v in ("OFF", "LOW", "HIGH")), "P_MIST_ON": tuple(icons.CHOSEN["MIST " + v] for v in ("OFF", "LOW", "HIGH")),
    "P_DATE": (icons.NORMAL["DATE OFF"], icons.NORMAL["DATE ON"]), "P_DATE_ON": (icons.CHOSEN["DATE OFF"], icons.CHOSEN["DATE ON"]),
}  # fmt: skip
ROW_BYTES = 28
RAM, RAM_END = 0xBE4F7410, 0xBE4F9000  # free behind the frame list and before the log, through the uncached view


def layout(low):
    """The places in RAM: {name: address}. BARS is at ``low``, in the bytes of handlers, and the end of them is END_LOW."""
    at, out = RAM, {}
    nodes = sum(len(set(ids)) for ids, *_ in ROWS)
    # pictures: two lists for each row; labels: Hue, Saturation and Luminance share their two lists
    lists = sum(16 * n for _, _, n, *_ in ROWS)
    seen = set()
    for _, raw, n, _, _, slider, *_ in ROWS:
        lists += 12 if slider else 8 * n
        if slider and raw not in seen:
            seen.add(raw)
            lists += 16 * n
    for name, size in (
        ("TABLE", 3028), ("VALUES", 28), ("WEIGHTS", 4), ("PAIR0", 4), ("SLOT", 4), ("MIST_AT", 4), ("SAVED", 4 * 33), ("CELLS", 64 * len(TEXTS)),
        ("RECORDS", 28 * nodes), ("ICONS", 16 * (9 + len(ROWS))), ("LABELS", 12 * (6 + len(ROWS))),
        ("LISTS", lists), ("TAKE_AT", 4), ("ORDER", 4 * (8 + len(ROWS))),
        # POINTS writes past both ends of POINT, and RUN uses the 124 bytes from POINT on for words
        ("LEVELS", 120), ("POINT", 96), ("ARCLIST", 24), ("RING", 4),
    ):  # fmt: skip
        out[name] = at
        at += size
    out |= {"BARS": low, "END_LOW": low + 20 * (9 + len(ROWS))}
    print("RAM: %d B, %d B left" % (at - RAM, RAM_END - at))
    assert at <= RAM_END and not out["POINT"] % 4
    return out


SITES = sharp.SITES | sat.SITES | {".size": (0x7EDF6758, "dd11acfdfff01c")}
WHAT = sat.WHAT | {
    ".use": "development with Custom1 or Custom2: the loader of the slot's values -> USE, which adds Sharpness and Saturation",
    ".check": "change check of the preview: the kelvin value -> CHECK, which mixes all values of the slot into it",
    ".row": "constructor of the strip: ALLOC -> ROW, which builds the strip's tables, values and texts first",
    ".set": "after a key changed a row's value: CONTROLLER -> SET, which stores the value for the slot first",
    ".size": "the text of the Aspect row: the sizes by ratio -> SIZE_TEXT, which knows 21:9 and 65:24 too",
    ".run": "a RAW development of RAW Data Edit: SEND -> RUN, which puts the slot's edits in place until SEND returns",
}
SLOT = {"1": "Custom1", "2": "Custom2"}
WAYS = {"1": "kept", "2": "region 9 first", "3": "no regions", "4": "replaced"}
STEPS = {"0": "started", "1": "another size or no picture", "2": "no memory", "3": "ready"}
MIST_ROWS = {str(glow.ROW * k): "%s mm" % r for k, r in enumerate(("under %d" % glow.FROM[0], "%d to %d" % (glow.FROM[0], glow.FROM[1] - 1), "%d or more" % glow.FROM[1]))}
WHYS = {"0": "fits", "1": "too many arcs", "2": "a border", "3": "no first arc"}


def parts(*names):
    """The bytes of an argument from the lowest one; a name can have an enum."""
    return [
        {"name": n if isinstance(n, str) else n[0], "shift": 8 * k, "bits": 8} | ({"format": "dec"} if isinstance(n, str) else {"enum": n[1]})
        for k, n in enumerate(names)
    ]  # fmt: skip


def halves(*names):
    """The two 16-bit numbers of an argument."""
    return [{"name": n, "shift": 16 * k, "bits": 16, "format": f} for k, (n, f) in enumerate(names)]


EVENTS = [
    {"id": 2865 + i, "name": "raw_edit_" + name, "level": "info", "doc": doc, "args": args, "spec": NAME, "feature": "raw"}
    for i, (name, doc, args) in enumerate((
        ("set", "A key set an edit in RAW Data Edit. place = its info id: from 15003 for Custom1 and from 15066 for Custom2, hue, "
         "saturation and luminance of red, orange, yellow, green, aqua, blue, purple and magenta, then grain and mist; 15122 and 15123 "
         "Date Stamp of Custom1 and Custom2",
         [{"name": "place", "format": "dec"}, {"name": "value", "format": "sdec"}]),
        ("all", "A key set All Edits in RAW Data Edit. slot = 15003 for Custom1, 15066 for Custom2; on = 0 set every edit to 0 and kept "
         "the values, 1 brought them back",
         [{"name": "slot", "format": "dec"}, {"name": "on", "format": "dec"}]),
        ("start", "A RAW development with edits starts. use.edits = 1 colors, 2 the passes of the grain and the date, 4 mist, 8 date, added up; use.mode = the Picture "
         "Mode; weight.grain = how strong the noise is, of 256; weight.mist = how much of 256 the photo keeps, the layer of the mist has the rest, 0 = no mist",
         [{"name": "use", "format": "hex", "fields": parts("edits", ("slot", SLOT), "mode")},
          {"name": "weight", "format": "hex", "fields": halves(("grain", "dec"), ("mist", "dec"))}]),
        ("table", "The color table of the development is ready: regions = a bit for each of its regions that is on. build.way = what "
         "became of Natural's own regions: kept = all of them work as before; region 9 first = the edit changes yellow or green, so the "
         "region of pale yellow-green goes before the others and region 7 goes; no regions = the picture has none; replaced = only the edit "
         "works. build.why = why it is replaced. build.arcs = the parts of the hue circle that the edit needs, 7 = more than 6",
         [{"name": "regions", "format": "hex"},
          {"name": "build", "format": "hex", "fields": parts(("way", WAYS), "arcs", ("why", WHYS))}]),
        ("off", "A RAW development does not take the color edits of its slot, because its Picture Mode makes no use of them: Dramatic Tone or i-Enhance",
         [{"name": "mode", "format": "dec"}, {"name": "slot", "format": "dec"}]),
        ("glow", "The small picture is the layer of Mist now: light.mean = the mean brightness of the photo, "
         "light.row = the range of the focal length of the RAW, under it also when the lens gives none, pixels = the pixels of the small picture, -1 = no memory, so no mist",
         [{"name": "light", "format": "hex", "fields": parts("mean", ("row", MIST_ROWS))}, {"name": "pixels", "format": "sdec"}]),
        ("add", "The adder starts: pass = 0x200000 the grain, 0x400000 the same noise again, moved by 32 pixels, 0x80000 the mist; "
         "weight of 256",
         [{"name": "pass", "format": "hex"}, {"name": "weight", "format": "sdec"}]),
        ("end", "The development with edits ended and they are taken away. result = the answer of the camera's own request; table = the "
         "color table of the next development",
         [{"name": "result", "format": "dec"}, {"name": "table", "format": "hex"}]),
        ("crop", "A RAW development crops to a new ratio. ratio = 7 for 21:9, 8 for 65:24; height = the lines of the largest photo",
         [{"name": "ratio", "format": "dec"}, {"name": "height", "format": "dec"}]),
        ("date", "The date of the RAW goes into the picture. step = where: started, ready, or why there is none; place = the address of its corner",
         [{"name": "date", "format": "hex", "fields": parts(("step", STEPS))},
          {"name": "place", "format": "hex"}]),
    ))
]  # fmt: skip


def pieces():
    """The tables of the code by name, the largest first. Those that fit go into HOLES."""
    blocks = ((0, 28, 168), (336, 64, 1344), (720, 64, 1344), (1104, 32, 1344), (1296, 32, 1344), (1488, 32, 1344))
    shorts = lambda *n: struct.pack("<%dH" % len(n), *n)  # noqa: E731
    out = {
        "HEAD": probe.region() + struct.pack("<3h", *probe.MINUS),  # a region, and the effects of the minuses
        "BLOCKS": struct.pack("<18H", *sum(blocks, ())),  # of region 0 in a table: where, how long, and how far on group 2 is
        "OFFSETS": struct.pack("<7H", 338, 336, 1489, 720, 722, 1105, 1297),  # its curves in LEVELS; odd: 2 bytes from point to point
        "RISES": bytes((0, 21, 0, 8, 0, 32, 63, 0)),  # at 0 and for each point: lightness, saturation and hue over chroma, all over luma
        "NODES": bytes(probe.NODES),
        "COPIES": bytes((9, 0, 0, 1, 1, 2, 2, 3, 3, 4, 8, 5, 0, 0, 1, 1, 2, 2, 3, 3, 8, 4, 7, 5)),
        "SEQ": bytes(range(15)),
        "NAMES": b"".join(c.encode() + b"\0" for c in COLORS),
        "TEXT_IDS": shorts(TEXTS[0], TEXTS[5], TEXTS[6]),
        "RATIOS": bytes(RATIOS), "RATIO_TEXTS": shorts(*RATIO_TEXTS), "DATE_TEXTS": shorts(1802, 1803), "MIST_TEXTS": shorts(1798, 1787, 1789), **glow.tables(),
        "OTHERS": shorts(*sharp.IDS[:1], 446, DATE, 633, 550, DATE + 1),
    } | {k: shorts(*v) for k, v in PICTURE_LISTS.items()} | {"FIXED%d" % k: (t + "\0").encode("utf-16-le") for k, t in FIXED.items()}
    return dict(sorted(out.items(), key=lambda x: -len(x[1])))


#: Free places in the texts of debug lines that nothing names, and behind other changes in segment 3: (address, bytes)
HOLES = (
    (0x7EC129A8, 14), (0x7EE53D54, 22), (0x7EBB2EE8, 24), (0x7EE40838, 24), (0x7EE46D70, 24), (0x7EE3CE8C, 24), (0x7EC108BC, 52),
    (0x7EC1216C, 55),
)  # fmt: skip


def fit(new, more):
    """The place of each table that fits into a hole: {name: address}. Each one starts at a multiple of 4."""
    free, out = dict((*HOLES, *more)), {}
    for name, raw in new.items():
        for at in sorted(free, key=free.get):
            if len(raw) <= free[at]:
                size = free.pop(at)
                out[name] = at
                used = len(raw) + -len(raw) % 4
                if size > used:
                    free[at + used] = size - used
                break
    return out


def data(rest):
    """The constants for the places of p13 to p33, and those for m01 to m08; rest = the tables without a hole."""
    star, soft = probe.STAR, probe.SOFT
    out = ["SWAPS:"] + [
        ".long %#x, %s, %#x" % x
        for x in (  # address, the word for the development, Olympus's word
            # bits 0-15 of the state: the image hardware has made the picture. Without this wait the date can come too early
            (star, "0xFFFF", 0x0000FFFF), (star + 4, "0", 0x00010000), (star + 8, "GRAIN", 0x7E71E76D), (star + 12, "0xFFFFFFFF", 0x0001FFFF),
            (soft + 0x20, "GLOW", probe.ENLARGE), (soft + 0x2C, "GLOW_ADD", probe.SOFT_ADD),
        )
    ]  # fmt: skip
    out += ["PARTS: " + "\n".join('.asciz "%s"' % p for p in PARTS)]
    rows = ["ROWS:"] + [
        ".long %s\n.short %d, %d\n.byte %d, %d, %d, %d\n.long %s, %s, %s, %#x"
        % (raw, *ids, n, bar, step, slider, *icons, text, signs)
        for ids, raw, n, bar, step, slider, icons, text, signs in ROWS
    ] + ["ROWS_END:"]
    assert all(len(raw) <= 14 for raw in rest.values())  # only lists of 16-bit numbers are left: 2 bytes align them
    fixed = []  # one text goes behind CROP, where it fits
    for name, raw in rest.items():
        (fixed if name == "FIXED1791" else rows).extend((".balign 2", "%s: .byte %s" % (name, ",".join(map(str, raw)))))
    return {"text_data": "\n".join(out), "data": "\n".join(rows), "fixed": "\n".join(fixed)}


def main():
    """Write the specs, the log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    old = "data/specs/%s.json" % sharp.NAME
    desc["specs"] = [s for s in desc["specs"] if s != old]
    blk, b1 = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b1)

    def same(a, n):
        """The bytes at ``a``, which must be the stock ones."""
        assert o.get(a, n) == stock[a - C.BASE : a - C.BASE + n], hex(a)
        return o.get(a, n)

    handlers = runner.handlers(stock)  # next-release-3 has code in p04 and p34, which end two of the runs
    names, spans = [], {}
    for section, (first, last) in AREAS.items():
        run = runner.run_of(handlers, first, last=last)
        lo, hi = runner.strict(blk, handlers, run, work)
        same(lo, hi - lo)
        names += run
        spans[section] = (lo + -lo % 4, hi)
    ram = layout(spans[".rows"][0] - 0x7E000000 + 0xBE000000)
    tables = pieces()
    more = []
    for name in TABLE_AREAS:
        lo, hi = runner.strict(blk, handlers, [name], work)
        same(lo, hi - lo)
        names.append(name)
        more.append((lo + -lo % 4, hi - lo - -lo % 4))
    places = fit(tables, more)
    print("tables without a hole:", {k: len(v) for k, v in tables.items() if k not in places})
    asm = ".equ SLOT1, %d\n.equ SHOWN, %d\n.equ ROW_BYTES, %d\n.equ DATE, %d\n" % (SLOT1, SHOWN, ROW_BYTES, DATE)
    # one section with gaps, so that the assembler takes the short form of a call from place to place
    start = spans[".crop"][0]
    for n, (lo, _) in enumerate(spans.values()):
        asm += ".text %d\n.org %d\n" % (n, lo - start)
    for name in ("menu.s", "develop.s", "table.s", "date.s"):
        with open(os.path.join(HERE, name)) as fh:
            asm += fh.read()
    events = {e["name"][len("raw_edit_") :]: e["id"] for e in EVENTS}
    events |= {"sharp_" + e["name"].rsplit("_", 1)[1]: e["id"] for e in sharp.EVENTS}
    events |= {"sat_" + e["name"].rsplit("_", 1)[1]: e["id"] for e in sat.EVENTS}
    raw = sharp.HI_RAW
    assert o.get(raw, 15) == struct.pack("15b", *range(-7, 8))
    syms, section = C.link_asm(
        work, "colors", (asm + "".join("\n.text %d\nEND%d:" % (n, n) for n in range(len(spans))) + "\n") % (events | look.fields() | glow.fields() | data({k: v for k, v in tables.items() if k not in places}) | {
            "constants": ram["END_LOW"] - 0x40000000 - start, "shares": "%d,%d" % tuple(SHARES),
            "date_data": look.data(),
            "orders": "ORDERS: .byte 2,3,4,5,6,4,8,9, 8,9,4,5,6,4,2,3, 5,6,4,8,9,4,2,3",  # Y/M/D, D/M/Y, M/D/Y; 4 is a ":"
            "high": look.HIGH, "edge": EDGE, "lines": look.HIGH + 2 * EDGE, "left": 2 * (4608 // 2 - 200 - 764 - EDGE),
            "source_widths": 4608 * 0x10001, "source_heights": 1976 | 1704 << 16,
        }),
        [(".text", start)] + [(k, a) for k, (a, _) in SITES.items()], start,
        (ram | sharp.TARGETS | {k: probe.SYMS[k] for k in ("SEND", "TAKEOF", "MODE", "EFFECTS", "STANDARD", "FILM", "PASSES", "ENLARGE", "FREE",
            "FREE_PICTURE", "ADDER_FREE", "ADDER", "SIZE", "ADDER_SET", "ADDER_RUN", "FILE_NAME")} | {
            "log_put": C.find_log_put(o), "SETINFO": 0x7E67F882, "RECORD_OF": 0x7E70782A, "LISTS_OF": sat.LISTS,
            "ART_CODE": 0x7E70DC05, "CODE_OF": 0x7E71BD94, "STAGE_JUMP": 0x7E78C514, "DEFAULT_PAIR": 0x7E76967E,
            "STAGE_KEY": probe.SYMS["KEY"] + 0xAA, "OLYMPUS": raw, "SELECT": 0x7E56E495, "SPACE": 0x405E, "STAR_PASSES": 0x7E8586B0, **places,
            "HI_KIND": sharp.HI_KIND, "HI_VALUE": sharp.HI_VALUE,
            "STOCK_ORDER": sharp.ORDER[0][0], "STOCK_ICONS": sharp.ICONS[0][0], "STOCK_LABELS": sharp.LABELS[0][0],
            "STOCK_BARS": sharp.BARS[0][0],
            "SIZE_OF": 0x7EDD1369, "PICTURE_KIND": 0x7E729367, "TAKE_PICTURE": 0x7E7293DE, "TAKE_BLOCK": 0x7E507325, "GIVE_BLOCK": 0x7E507333, "HEIGHT_OF": 0x7E719234, "WIDTH_OF": 0x7E719220,  # a block of 16 KB
            "WIDTHS_16_9": WIDTHS + 40 * 2, "WIDTH_ROWS": WIDTHS + 40 * 6, "HEIGHT_ROWS": HEIGHTS + 40 * 6,
            "SOURCE_WIDTHS": SOURCE_WIDTHS + 2 * 6, "SOURCE_HEIGHTS": SOURCE_HEIGHTS + 2 * 6,
        }).items(),
    )  # fmt: skip
    text = section(".text")
    for name, a in places.items():
        same(a, len(tables[name]))
        o.add(a, tables[name], "%s, a table of %d B, in a free place" % (name, len(tables[name])))
    assert all(syms[k] == v for k, v in ram.items()), "a label of the code has the name of a place in RAM"
    assert syms["ROWS_END"] - syms["ROWS"] == ROW_BYTES * len(ROWS)
    swaps = struct.unpack("<18I", text[syms["SWAPS"] - start :][:72])
    assert all(
        struct.unpack("<I", same(a, 4))[0] == was
        for a, was in zip(swaps[::3], swaps[2::3])
    )
    for n, (name, what) in enumerate((
        (".crop", "CROP of date.s, and MIST_ROW of develop.s"),
        (".rows", "BARS, which TABLES of menu.s writes, and the constants"),
        (".date", "the date, date.s, and SHINE of develop.s"),
        (".blur", "BLUR of develop.s, and ORDERS of date.s"),
        (".two", "USE, READ, CHECK, LOAD, FRESH and ROW of menu.s"),
        (".one", "LINK, TABLES, COPY and LIST of menu.s"),
        (".text", "the other routines of menu.s, develop.s and table.s"),
    )):
        lo, hi = spans[name]
        new = text[lo - start : syms["END%d" % n] - start]
        print("%s: %d B at %#x, %d B left" % (name, len(new), lo, hi - lo - len(new)))
        assert lo + len(new) <= hi, "%s: %d B too much" % (name, lo + len(new) - hi)
        o.add(
            lo,
            new,
            "%s, %d B in the bytes of `sdk api` handlers" % (what, len(new)),
        )
    for n in names:
        o.add(
            handlers[n][2],
            struct.pack("<I", runner.STUB),
            "`sdk api` table, %s's handler word -> 0x%08X, a stock `clr d0; retf`: the command does nothing"
            % (n, runner.STUB),
        )
    for table, (olds, size, n, consts) in (
        ("ORDER", sharp.ORDER), ("ICONS", sharp.ICONS), ("LABELS", sharp.LABELS), ("BARS", sharp.BARS)
    ):  # fmt: skip
        assert olds[1] - olds[0] == size * n, table
        for was, a in zip(olds, consts):
            assert same(a, 4) == struct.pack("<I", was)
            o.add(a, struct.pack("<I", ram[table]), "the strip's table -> the one that ROW builds in RAM at 0x%08X" % ram[table])
    for k, (a, first, n) in enumerate(sharp.COUNTS):
        assert same(a, 2) == bytes((first, n)), hex(a)
        rows = n + len(ROWS) - (k < 2)  # the first two are for ORDER, where our Aspect takes the place of Olympus's
        o.add(a + 1, bytes((rows,)), "number of rows in the strip's table: %d -> %d" % (n, rows))
    for at, was in ((WIDTHS, 4608), (HEIGHTS, 3456)):
        assert struct.unpack("<H", same(at, 40 * 9)[:2])[0] == was
    wide = struct.unpack("<20H", same(WIDTHS + 80, 40))
    for share, (w, h), tall in zip(SHARES, ((21, 9), (65, 24)), (1976, 1704)):
        rows = [((x * share >> 16) + 4) & -8 for x in wide]
        assert rows == [round(x * h / w / 8) * 8 for x in wide] and rows[0] == tall
    for k, (a, was) in SITES.items():
        new = section(k)
        assert same(a, len(new)).hex() == was, k
        o.add(a, new, WHAT[k])
    for entry in range(1, 35):
        blob = Blob(b1, entry)
        for first, n in ((0, 5), (5, 2)):  # 1799 is Anti-Shock 15 s
            off = blob.array + 4 * TEXTS[first]
            new = struct.pack("<%dI" % n, *(ram["CELLS"] + 64 * k for k in range(first, first + n)))
            o.ops.append({
                "type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off : off + 4 * n].hex(), "new": new.hex(),
                "_note": "language %s: the pointers of the texts %d-%d (Anti-Shock times that no menu offers) -> the row texts, which "
                "TEXT writes in RAM" % (blob.code, TEXTS[first], TEXTS[first + n - 1]),
            })  # fmt: skip
        for k, words in FIXED.items():
            off = blob.array + 4 * k
            new = struct.pack("<I", (places | syms)["FIXED%d" % k] + 0x40000000)
            o.ops.append({
                "type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off : off + 4].hex(), "new": new.hex(),
                "_note": "language %s: the pointer of the text %d (an Anti-Shock time that no menu offers) -> %s" % (blob.code, k, words),
            })  # fmt: skip
    for off, new, note in icons.edits(bytes(b1)):
        copy = isinstance(new, tuple)
        size = new[1] if copy else len(new)
        old = b1[off : off + size]
        what = {"copy_from": new[0]} if copy else {"new": new.hex()}
        if size > 32:  # Olympus's pictures stay out of the spec
            op = {"type": "hashed-bytes", "block": 1, "offset": "0x%X" % off, "size": size, "expect_sha256": hashlib.sha256(old).hexdigest()}
        else:
            op = {"type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": old.hex()}
        o.ops.append(op | what | {"_note": note})
    C.spec(
        NAME,
        "Ten rows on the Custom1 and Custom2 strips of RAW Data Edit, before Noise Filter: Sharpness and Saturation of the whole picture "
        "(-2 to +2), Color, then Hue, Saturation and Luminance of that color (-7 to +7), Grain (0 to 7), Mist (Off, Low, High), Date Stamp (the date of the RAW in the corner), and All Edits (Off "
        "sets the slot's rows to 0, On brings the values back). The row Aspect also has 21:9 and 65:24. Each slot keeps its own values in the two unused arrays of the tags "
        "0x5F01 and 0x5F11, which setting 293 clears after Reset Full. A development with the slot gets its own color table, and the "
        "passes of Star Light and Soft Focus make its grain and its mist. RUN puts all this in place before the development and takes "
        "it away after it. The code is in place of the PENPAL developer commands `sdk api` p01, p03, p05 to p11, p13 to p33, and of the "
        "printing commands T03, T09, T11 to T15, m01 to m08, n13 to n25, n23 and n27 "
        "(gen/raw-edit-colors/). In place of data/specs/%s.json: needs the specs of data/builds/%s.json before it, and a log spec after it "
        "for its events." % (sharp.NAME, sharp.BASE_BUILD),
        o.ops,
        _events=sat.EVENTS + EVENTS,  # those of Sharpness are in the dictionary of the base
        _symbols={k: "0x%08X" % (places | syms)[k] for k in ("MIST", "MIST_ROW", "GRAIN", "GLOW", "GLOW_ADD", "NOISE_ADD", "NOISE_TAKE", "RUN", "EDITED", "SIZED", "DATE_INIT", "DATE_LINE")} | {k: "0x%08X" % v for k, v in ram.items()},
    )  # fmt: skip
    specs = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", specs, BUILD, "gen/raw-edit-colors/mkspec.py")
    desc["specs"] = specs + ["data/specs/%s-log.json" % NAME]
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; Saturation, edits of eight colors, Grain, Mist, Date Stamp and All Edits on the Custom1 and Custom2 strips of RAW Data Edit, and 21:9 and 65:24 in their Aspect row "
        "(data/specs/%s.json)" % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
