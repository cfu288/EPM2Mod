"""Write the spec raw-edit-colors, the log spec and dictionary, and the build raw-edit-colors-1: next-release-2 with Saturation,
Color, Hue, Saturation of that color, Luminance, Grain, Halation and All Edits on the Custom1 and Custom2 strips of RAW Data Edit.

    uv run python gen/raw-edit-colors/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The spec takes the place of raw-edit-sharpness and holds its row too. menu.s has the rows and develop.s the developments. Both are
in the bytes of `sdk api` handlers of the PENPAL accessory (segment 2). The strip's tables are built in RAM when a strip opens.
Nothing is in segment 1. Addresses and evidence: experiments/2026-12-30-raw-edit-colors/NOTES.md.
"""

import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in (
    "gen/log-menu",
    "gen/lss-menu",
    "gen",
    "experiments/2026-12-30-raw-edit-hsl/scripts",
):
    sys.path.insert(0, os.path.join(ROOT, _p))
import common as C  # noqa: E402
import labcheck  # noqa: E402  (the constants of the two color records)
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
    "next-release-2",
    "raw-edit-colors-1",
    "2027.03.30",
)
AREAS = {
    ".two": ("p03", "p03"),
    ".one": ("p05", "p11"),
    ".text": ("p13", "p33"),
}  # the section in the bytes of each run of handlers
SLOT1 = 15003  # the info ids of the 63 bytes of tag 0x5F01, and of 0x5F11 behind them
SHOWN = SLOT1 + 56
# text ids that no menu shows in any language: Anti-Shock 9 to 14, 16 and 17 s (the menu has 1, 2, 4, 8, 15 and 30)
TEXTS = (1793, 1794, 1795, 1796, 1797, 1798, 1800, 1801)
COLORS = ("Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta")
PARTS = (": H", " S", " L", " Hue", " Saturation", " Luminance", "Grain", "Halation", "All Edits Off", "All Edits On",
         "No effect: Dramatic Tone")  # fmt: skip
SIGNS, SLIDER, STEPS, PICTURES = sharp.HI_KIND + 4, 0x3C, 17, 2  # Olympus's 15 signs; the kinds of the bar
#: Letters for the colors, as the monochrome filters and the mode dial have them, and a blue square. The second list is for the selected one.
LETTERS = (
    (0x4E7, 0x42B, 0x403, 0x517, 0x52B, 0x563, 0x529, 0x52D),
    (0x502, 0x42C, 0x40F, 0x518, 0x47C, 0x448, 0x47B, 0x47E),
)
OFF_ON = ((0x33D, 0x554), (0x336, 0x447))
#: settings of Custom1 and Custom2; where the values are; how many; bar; bytes between the pictures; 1 = a slider; the pictures and those of the
#: selected row; text (a slider's text id, or the texts of the values); the first of a slider's signs, or the bytes between the texts
ROWS = (
    (sharp.IDS, "OLYMPUS+5", 5, STEPS, 0, 1, ("P_SHARP", "P_SHARP+4"), "256", SIGNS + 40),
    (sat.IDS, "OLYMPUS+6", 5, STEPS, 0, 1, ("P_SAT", "P_SAT+4"), "227", SIGNS + 40),
    ((SHOWN, SHOWN), "SEQ", 8, PICTURES, 4, 0, ("P_COLOR", "P_COLOR+32"), "TEXT_IDS", 0),
    ((SHOWN + 1,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_HUE", "P_HUE"), "%d" % TEXTS[1], SIGNS),
    ((SHOWN + 2,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_PALE", "P_PALE"), "%d" % TEXTS[2], SIGNS),
    ((SHOWN + 3,) * 2, "SEQ", 15, SLIDER, 0, 1, ("P_LUM", "P_LUM+4"), "%d" % TEXTS[3], SIGNS),
    ((SHOWN + 4,) * 2, "SEQ+7", 8, SLIDER, 0, 1, ("P_GRAIN", "P_GRAIN+4"), "%d" % TEXTS[4], SIGNS + 56),
    ((SHOWN + 5,) * 2, "SEQ+7", 8, SLIDER, 0, 1, ("P_HALO", "P_HALO+4"), "%d" % TEXTS[5], SIGNS + 56),
    ((SHOWN + 6,) * 2, "SEQ", 2, PICTURES, 4, 0, ("P_OFF_ON", "P_OFF_ON+8"), "TEXT_IDS+4", 4),
)  # fmt: skip
PICTURE_LISTS = {
    "P_SHARP": (sharp.ICON, sharp.ICON_ON), "P_SAT": (0x560, 0x447), "P_COLOR": sum(LETTERS, ()), "P_HUE": (0x555,), "P_PALE": (0x561,),
    "P_LUM": (0x564, 0x449), "P_GRAIN": (0x568, 0x446), "P_HALO": (0x567, 0x44A), "P_OFF_ON": sum(OFF_ON, ()),
}  # fmt: skip
ROW_BYTES = 28
RAM, RAM_END = 0xBE4F7410, 0xBE4F9000  # free behind the frame list and before the log, through the uncached view


def layout():
    """The places in RAM: {name: address}."""
    at, out = RAM, {}
    nodes = sum(len(set(ids)) for ids, *_ in ROWS)
    # pictures: two lists for each row; labels: Hue, Saturation and Luminance share their two lists, and so do Grain and Halation
    lists = sum(16 * n for _, _, n, *_ in ROWS)
    seen = set()
    for _, raw, n, _, _, slider, *_ in ROWS:
        lists += 12 if slider else 8 * n
        if slider and raw not in seen:
            seen.add(raw)
            lists += 16 * n
    for name, size in (
        ("TABLE", 3028), ("VALUES", 28), ("WEIGHTS", 4), ("PAIR0", 4), ("SLOT", 4), ("SAVED", 4 * 33), ("CELLS", 64 * len(TEXTS)),
        ("RECORDS", 28 * nodes), ("ORDER", 4 * (9 + len(ROWS))), ("ICONS", 16 * (9 + len(ROWS))), ("LABELS", 12 * (6 + len(ROWS))),
        ("BARS", 20 * (9 + len(ROWS))), ("LISTS", lists),
    ):  # fmt: skip
        out[name] = at
        at += size
    print("RAM: %d B, %d B left" % (at - RAM, RAM_END - at))
    assert at <= RAM_END
    return out


SITES = sharp.SITES | sat.SITES
WHAT = sat.WHAT | {
    ".use": "development with Custom1 or Custom2: the loader of the slot's values -> USE, which adds Sharpness and Saturation",
    ".check": "change check of the preview: the kelvin value -> CHECK, which mixes all values of the slot into it",
    ".row": "constructor of the strip: ALLOC -> ROW, which builds the strip's tables, values and texts first",
    ".set": "after a key changed a row's value: CONTROLLER -> SET, which stores the value for the slot first",
    ".run": "a RAW development of RAW Data Edit: SEND -> RUN, which puts the slot's edits in place until SEND returns",
}
SLOT = {"1": "Custom1", "2": "Custom2"}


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
         "saturation and luminance of red, orange, yellow, green, aqua, blue, purple and magenta, then grain and halation",
         [{"name": "place", "format": "dec"}, {"name": "value", "format": "sdec"}]),
        ("all", "A key set All Edits in RAW Data Edit. slot = 15003 for Custom1, 15066 for Custom2; on = 0 set every edit to 0 and kept "
         "the values, 1 brought them back",
         [{"name": "slot", "format": "dec"}, {"name": "on", "format": "dec"}]),
        ("start", "A RAW development with edits starts. use.edits = 1 colors, 2 grain, 4 halation, added up; use.mode = the Picture "
         "Mode; weight = how strong the noise and the glow are, of 256",
         [{"name": "use", "format": "hex", "fields": parts("edits", ("slot", SLOT), "mode")},
          {"name": "weight", "format": "hex", "fields": halves(("grain", "dec"), ("halation", "dec"))}]),
        ("table", "The color table of the development is ready: sum = the sum of its 757 words; before = the table of the other developments",
         [{"name": "sum", "format": "hex"}, {"name": "before", "format": "hex"}]),
        ("off", "A RAW development does not take the color edits of its slot, because its filter, Dramatic Tone, switches the color stage off",
         [{"name": "mode", "format": "dec"}, {"name": "slot", "format": "dec"}]),
        ("glow", "The small picture is a glow now: light.start = the brightness where it starts, light.white = the brightest pixel, "
         "pixels = how many of the small picture are over the start",
         [{"name": "light", "format": "hex", "fields": parts("start", "white")}, {"name": "pixels", "format": "dec"}]),
        ("add", "The adder starts: pass = 0x200000 the grain, 0x400000 the same noise again, moved by 32 pixels, 0x80000 the halation; "
         "weight of 256",
         [{"name": "pass", "format": "hex"}, {"name": "weight", "format": "sdec"}]),
        ("end", "The development with edits ended and they are taken away. result = the answer of the camera's own request; table = the "
         "color table of the next development",
         [{"name": "result", "format": "dec"}, {"name": "table", "format": "hex"}]),
    ))
]  # fmt: skip


def data():
    """The constants of develop.s and menu.s."""
    out = [labcheck.data(), ".balign 4", "GRAIN_PASSES:"]
    out += [".long %#x, %#x, %s" % x for x in probe.GRAIN_PASSES] + [
        ".long 0xFFFFFFFF"
    ]
    star, soft = probe.STAR, probe.SOFT
    out += ["SWAPS:"] + [
        ".long %#x, %s, %#x" % x
        for x in (  # address, the word for the development, Olympus's word
            (star, "0", 0x0000FFFF), (star + 4, "0", 0x00010000), (star + 8, "GRAIN", 0x7E71E76D), (star + 12, "0xFFFFFFFF", 0x0001FFFF),
            (soft + 0x20, "GLOW", probe.ENLARGE), (soft + 0x2C, "GLOW_ADD", probe.SOFT_ADD),
        )
    ]  # fmt: skip
    out += ["ROWS:"] + [
        ".long %s\n.short %d, %d\n.byte %d, %d, %d, %d\n.long %s, %s, %s, %#x"
        % (raw, *ids, n, bar, step, slider, *icons, text, signs)
        for ids, raw, n, bar, step, slider, icons, text, signs in ROWS
    ]
    out += [
        "ROWS_END:",
        "TEXT_IDS: .long %d, %d, %d" % (TEXTS[0], TEXTS[6], TEXTS[7]),
        *("%s: .long %s" % (k, ", ".join(map(hex, v))) for k, v in PICTURE_LISTS.items()),
        "SEQ: .byte " + ",".join(map(str, range(15))),
        "NAMES: " + "\n".join('.asciz "%s"' % c for c in COLORS),
        "PARTS: " + "\n".join('.asciz "%s"' % p for p in PARTS),
    ]
    return "\n".join(out)


def main():
    """Write the specs, the log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    old = "data/specs/%s.json" % sharp.NAME
    log = "data/specs/%s-log.json" % BASE_BUILD
    desc["specs"] = [s for s in desc["specs"] if s not in (old, log)]
    blk, b1 = C.image(desc["specs"])
    stock = C.image([])[0]
    o = C.Ops(blk, b1)

    def same(a, n):
        """The bytes at ``a``, which must be the stock ones."""
        assert o.get(a, n) == stock[a - C.BASE : a - C.BASE + n], hex(a)
        return o.get(a, n)

    handlers = runner.handlers(blk)
    names, spans = [], {}
    for section, (first, last) in AREAS.items():
        run = runner.run_of(handlers, first, last=last)
        lo, hi = runner.strict(blk, handlers, run, work)
        same(lo, hi - lo)
        names += run
        spans[section] = (lo + -lo % 4, hi)
    ram = layout()
    asm = ".equ SLOT1, %d\n.equ SHOWN, %d\n.equ ROW_BYTES, %d\n" % (SLOT1, SHOWN, ROW_BYTES)
    for name in ("menu.s", "develop.s"):
        with open(os.path.join(HERE, name)) as fh:
            asm += fh.read()
    events = {e["name"][len("raw_edit_") :]: e["id"] for e in EVENTS}
    events |= {"sharp_" + e["name"].rsplit("_", 1)[1]: e["id"] for e in sharp.EVENTS}
    events |= {"sat_" + e["name"].rsplit("_", 1)[1]: e["id"] for e in sat.EVENTS}
    raw = sharp.HI_RAW
    assert o.get(raw, 15) == struct.pack("15b", *range(-7, 8))
    syms, section = C.link_asm(
        work, "colors", asm % (events | {"data": data()}),
        [(k, lo) for k, (lo, _) in spans.items()] + [(k, a) for k, (a, _) in SITES.items()], spans[".text"][0],
        (ram | sharp.TARGETS | {k: probe.SYMS[k] for k in ("SEND", "TAKEOF", "MODE", "EFFECTS", "STANDARD", "FILM", "PASSES", "ENLARGE", "FREE",
            "FREE_PICTURE", "ADDER_FREE", "ADDER", "SIZE", "ADDER_SET", "ADDER_RUN", "FILE_NAME")} | {
            "log_put": C.find_log_put(o), "SETINFO": 0x7E67F882, "RECORD_OF": 0x7E70782A, "LISTS_OF": sat.LISTS,
            "ART_CODE": 0x7E70DC05, "CODE_OF": 0x7E71BD94, "STAGE_JUMP": 0x7E78C514, "DEFAULT_PAIR": 0x7E76967E,
            "STAGE_KEY": probe.SYMS["KEY"] + 0xAA, "NATURAL_TABLE": 0x7E76C3C8, "OLYMPUS": raw,
            "HI_KIND": sharp.HI_KIND, "HI_VALUE": sharp.HI_VALUE,
            "STOCK_ORDER": sharp.ORDER[0][0], "STOCK_ICONS": sharp.ICONS[0][0], "STOCK_LABELS": sharp.LABELS[0][0],
            "STOCK_BARS": sharp.BARS[0][0],
        }).items(),
    )  # fmt: skip
    text = section(".text")
    assert all(syms[k] == v for k, v in ram.items()), "a label of the code has the name of a place in RAM"
    assert syms["ROWS_END"] - syms["ROWS"] == ROW_BYTES * len(ROWS)
    swaps = struct.unpack("<18I", text[syms["SWAPS"] - spans[".text"][0] :][:72])
    assert all(
        struct.unpack("<I", same(a, 4))[0] == was
        for a, was in zip(swaps[::3], swaps[2::3])
    )
    for name, what in (
        (".two", "USE, READ, CHECK, LOAD, FRESH and ROW of menu.s"),
        (".one", "LINK, TABLES, COPY and LIST of menu.s"),
        (".text", "the other routines of menu.s, develop.s and the constants"),
    ):
        lo, hi = spans[name]
        new = section(name)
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
    for a, first, n in sharp.COUNTS:
        assert same(a, 2) == bytes((first, n)), hex(a)
        o.add(a + 1, bytes((n + len(ROWS),)), "number of rows in the strip's table: %d -> %d" % (n, n + len(ROWS)))
    for k, (a, was) in SITES.items():
        new = section(k)
        assert same(a, len(new)).hex() == was, k
        o.add(a, new, WHAT[k])
    for entry in range(1, 35):
        blob = Blob(b1, entry)
        for first, n in ((0, 6), (6, 2)):  # 1799 is Anti-Shock 15 s
            off = blob.array + 4 * TEXTS[first]
            new = struct.pack("<%dI" % n, *(ram["CELLS"] + 64 * k for k in range(first, first + n)))
            o.ops.append({
                "type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off : off + 4 * n].hex(), "new": new.hex(),
                "_note": "language %s: the pointers of the texts %d-%d (Anti-Shock times that no menu offers) -> the row texts, which "
                "TEXT writes in RAM" % (blob.code, TEXTS[first], TEXTS[first + n - 1]),
            })  # fmt: skip
    C.spec(
        NAME,
        "Nine rows on the Custom1 and Custom2 strips of RAW Data Edit, before Noise Filter: Sharpness and Saturation of the whole picture "
        "(-2 to +2), Color, then Hue, Saturation and Luminance of that color (-7 to +7), Grain and Halation (0 to 7), and All Edits (Off "
        "sets the slot's rows to 0, On brings the values back). Each slot keeps its own values in the two unused arrays of the tags "
        "0x5F01 and 0x5F11, which setting 293 clears after Reset Full. A development with the slot gets its own color table, and the "
        "passes of Star Light and Soft Focus make its grain and its halation. RUN puts all this in place before the development and takes "
        "it away after it. The code is in place of the PENPAL developer commands `sdk api` p03, p05 to p11 and p13 to p33 "
        "(gen/raw-edit-colors/). In place of data/specs/%s.json: needs the specs of data/builds/%s.json before it, and a log spec after it "
        "for its events." % (sharp.NAME, sharp.BASE_BUILD),
        o.ops,
        _events=sharp.EVENTS + sat.EVENTS + EVENTS,
        _symbols={k: "0x%08X" % syms[k] for k in ("GRAIN", "GLOW", "GLOW_ADD", "NOISE_ADD", "NOISE_TAKE", "RUN")} | {k: "0x%08X" % v for k, v in ram.items()},
    )  # fmt: skip
    specs = desc["specs"] + ["data/specs/%s.json" % NAME]
    C.log_spec(NAME + "-log", specs, BUILD, "gen/raw-edit-colors/mkspec.py")
    desc["specs"] = specs + ["data/specs/%s-log.json" % NAME]
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; Saturation, edits of eight colors, Grain, Halation and All Edits on the Custom1 and Custom2 strips of RAW Data Edit "
        "(data/specs/%s.json)" % NAME
    )
    desc["label"] = LABEL
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
