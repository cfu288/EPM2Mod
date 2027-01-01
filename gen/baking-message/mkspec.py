"""Write data/specs/baking-message.json and data/builds/baking-1.json: two messages in RAW Data Edit, and the Custom Menu
row Baking Message that switches them off.

    uv run python gen/baking-message/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

RAW Data Edit puts the number of the box's text into a record of its own at two places. Both now ask for the text "Baking"
(preview) or "Out for delivery" (save). Only the English texts are new: in every other menu language both numbers show that
language's "Busy". A longer Custom Menu table goes into the bytes of the tables that it replaces, in segments 2 and 3.
Addresses, evidence and what else each change reaches: experiments/2027-01-01-baking-message/NOTES.md.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for _p in ("gen/lss-menu", "gen"):
    sys.path.insert(0, os.path.join(ROOT, _p))
import common as C  # noqa: E402
from blob import Blob  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = (
    "baking-message",
    "raw-edit-colors-9",
    "baking-1",
    "2027.04.15",
)
ROWS_SPEC = "data/specs/custom-menu-rows-9.json"
#: The row: 0 is On, so that On is the default. Both bodies have 0 there (the notes).
SETTING, OFF, LIST = 531, 1, 587
RUNNER_LIST = 595  # its picker has the same two values, Off = 1 and On = 0
BUSY, BAKE, OUT, LABEL_ID, HELP_ID = 1364, 1386, 1421, 1813, 1482
MESSAGES = {BAKE: "Baking", OUT: "Out for delivery"}
ROW_TEXTS = {
    LABEL_ID: "Baking Message",
    HELP_ID: "Show friendly messages\r\nwhile RAW Data Edit works.",
}
ROWS = 87  # of the Custom Menu before this spec
AFTER = 449  # the setting of Load Looks: the new row goes below it
ITEMS_OLD, KIDS_OLD = 0x7E7CCD44, 0x7EBF1FC0
#: The dead tables: level-adjust-row's two (with myset-button-2's FIX between them) and Olympus's item table.
DEAD, DEAD_END = 0x7EBF3000, 0x7EBF3780
KIDS, KIDS_END = 0x7EFF7E80, 0x7EFF8360
FIX, M_FIX = 0x7EBF34F2, 0x7E7D8C72
GROUP_J = 0x7E8EE850 + 2 * 9
DESCRIPTORS, VALUE_TEXTS = {LIST: 0x7F00BC8C, RUNNER_LIST: 0x7F00BFFC}, 0x7F014614
SITES = {
    ".progress": (0x7EDF8076, "2c5405f89328", "RawEditProcessCallback, the text of the box: 1364 -> PROGRESS"),
    ".save": (0x7EDFAA0D, "2c5405f072", "the save page of RAW Data Edit, the text of the box: 1364 -> SAVE"),
    ".fix": (0x7EC106B1, None, "myset-lens's FIXL: the jump to M_FIX -> its copy here"),
}  # fmt: skip
#: The constants of the page that count its rows, as custom-menu-rows-9 left them -> with one row more
COUNTS = {"2dae00": "2db000", "a556": "a557", "aa57": "aa58", "8556": "8557", "8056": "8057", "a056": "a057"}  # fmt: skip


def words(blk, value):
    """The addresses of every 32-bit word with a value."""
    raw, at, out = struct.pack("<I", value), -1, []
    while (at := blk.find(raw, at + 1)) >= 0:
        out.append(C.BASE + at)
    return out


def main():
    """Write the spec and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    blk, b1 = C.image(desc["specs"])
    o = C.Ops(blk, b1)

    items = o.get(ITEMS_OLD, 16 * ROWS + 2)
    kids = o.get(KIDS_OLD, 8 * (ROWS + 1))
    assert items[-2:] == struct.pack("<H", 98) and kids[-8:] == bytes(8)
    rows = [items[16 * i : 16 * i + 16] for i in range(ROWS)]
    settings = [struct.unpack_from("<I", r, 4)[0] for r in rows]
    at = settings.index(AFTER) + 1
    order = struct.unpack_from("<H", rows[at - 1], 8)[0] + 1
    for i in range(at, ROWS):  # Debug Log and Run Custom Script, one place lower
        assert struct.unpack_from("<H", rows[i], 8)[0] == order + i - at
        rows[i] = rows[i][:8] + struct.pack("<H", order + i - at + 1) + rows[i][10:]
    assert SETTING not in settings
    rows.insert(at, struct.pack("<HHIHHHH", 9, LABEL_ID, SETTING, order, HELP_ID, LIST, 0))  # fmt: skip
    new_items = b"".join(rows) + items[-2:]
    new_kids = kids[: 8 * at] + struct.pack("<II", LIST, SETTING) + kids[8 * at :]
    code_at = DEAD + len(new_items) + -len(new_items) % 4

    # M_FIX and FIX are as myset-log-2, console-restore and myset-button-2 wrote them
    fix = o.get(FIX, 12)
    assert fix.hex() == "ddeb9ddaff0004f004cc41fa" and not words(blk, FIX)
    head, jump = o.get(M_FIX, 18), o.get(M_FIX + 18, 5)
    assert (
        head[:14].hex() == "fca8b8d04fbea000c90a2c040bcd" and head[16:].hex() == "f014"
    )
    assert jump[0] == 0xDC and M_FIX + 18 + struct.unpack("<i", jump[1:])[0] == FIX
    mlog = M_FIX + 13 + struct.unpack_from("<h", head, 14)[0]
    with open(os.path.join(HERE, "baking.s")) as fh:
        asm = fh.read()
    syms, section = C.link_asm(
        work, "baking", asm, [(".text", code_at)] + [(k, a) for k, (a, _, _) in SITES.items()], code_at,
        {"SETTING": SETTING, "OFF": OFF, "T_BUSY": BUSY, "T_BAKE": BAKE, "T_OUT": OUT, "PAGE_ASK": 616,
         "PROGRESS_BACK": 0x7EDF807C, "SAVE_BACK": 0x7EDFAA12, "GETINFO": 0x7E67F822, "MLOG": mlog,
         "FIX_GET": FIX + struct.unpack_from("<i", fix, 1)[0], "FIXA": 0x7EBF2F3C}.items(),
    )  # fmt: skip
    code = section(".text")
    code += bytes(len(code) % 2)
    texts = {}
    for k, t in ROW_TEXTS.items():
        texts[k] = code_at + len(code)
        code += (t + "\0").encode("utf-16-le")
    assert code_at + len(code) <= DEAD_END and KIDS + len(new_kids) <= KIDS_END
    print(
        "segment 2: %d B at 0x%X, %d B left"
        % (code_at + len(code) - DEAD, DEAD, DEAD_END - code_at - len(code))
    )
    print(
        "segment 3: %d B at 0x%X, %d B left"
        % (len(new_kids), KIDS, KIDS_END - KIDS - len(new_kids))
    )

    # first Olympus's bytes: this gives the range back, so that no spec before keeps a byte of it (epm2mod.spec)
    stock = C.image([])[0][DEAD - C.BASE : DEAD_END - C.BASE]
    o.add(
        DEAD,
        stock,
        "level-adjust-row's two tables and FIX are given back: nothing reads them after this spec",
    )
    o.b0 = blk[: DEAD - C.BASE] + stock + blk[DEAD_END - C.BASE :]
    o.add(DEAD, new_items, "Custom Menu item table, %d rows + the end group 98, with {group 9 (J), text %d 'Baking Message', setting %d, "
          "order %d, help %d, list %d} below Load Looks; in place of level-adjust-row's two tables, which nothing reads since "
          "custom-menu-rows, and of myset-button-2's FIX" % (ROWS + 1, LABEL_ID, SETTING, order, HELP_ID, LIST))  # fmt: skip
    o.add(
        code_at,
        code,
        "PROGRESS, SAVE, TEXT, a copy of M_FIX and FIX, and the two texts of the row",
    )
    o.add(KIDS, new_kids, "Custom Menu child list, %d entries + zero entry, in place of Olympus's item table, which nothing reads since "
          "level-adjust-row" % (ROWS + 1))  # fmt: skip
    loads, records = words(blk, ITEMS_OLD), words(blk, KIDS_OLD)
    assert len(loads) == 10 and len(records) == 11
    assert not words(blk, KIDS), "a load of Olympus's item table is left"
    for a in loads:
        o.add(a, struct.pack("<I", DEAD), "item-table address -> 0x%X" % DEAD)
    for a in records:
        o.add(a, struct.pack("<I", KIDS), "page record: child list -> 0x%X" % KIDS)
    with open(os.path.join(ROOT, ROWS_SPEC)) as fh:
        counts = [x for x in json.load(fh)["ops"] if x["new"] in COUNTS]
    assert len(counts) == 9
    for x in counts:
        a = int(x["_addr"], 16)
        assert o.get(a, len(x["new"]) // 2).hex() == x["new"]
        o.add(a, bytes.fromhex(COUNTS[x["new"]]), x["_note"].split(":")[0] + ": one row more")  # fmt: skip
    assert o.get(GROUP_J, 2) == struct.pack("<H", 9)
    o.add(
        GROUP_J,
        struct.pack("<H", 10),
        ".data image (RAM 0x602BE3A2): rows in group 9 (J), 9 -> 10",
    )
    for name, (a, was, note) in SITES.items():
        new = section(name)
        if was:
            assert o.get(a, len(new)).hex() == was, name
        else:
            jump = o.get(a, 5)
            assert jump[0] == 0xDC and a + struct.unpack("<i", jump[1:])[0] == M_FIX
        o.add(a, new, note)
    old, pick = (o.get(DESCRIPTORS[k], 16) for k in (LIST, RUNNER_LIST))
    assert struct.unpack_from("<HHII", old) == (115, 5, 0, 1)
    assert struct.unpack_from("<HHII", pick) == (448, 2, 0, 1)
    o.add(DESCRIPTORS[LIST], struct.pack("<H", SETTING) + pick[2:], "list %d (the hours to switch off, in no menu of this camera): "
          "setting 115 -> %d, with the entries Off = 1 and On = 0 of Run Custom Script" % (LIST, SETTING))  # fmt: skip
    o.add(VALUE_TEXTS + 4 * LIST, o.get(VALUE_TEXTS + 4 * RUNNER_LIST, 4),
          "the texts of the values of list %d -> those of list %d" % (LIST, RUNNER_LIST))  # fmt: skip

    for entry in range(1, 35):
        blob = Blob(b1, entry)
        target = {k: a + 0x40000000 for k, a in texts.items()}
        if blob.code == "enu":
            assert blob.text(BUSY) == "Busy"
            for k, t in MESSAGES.items():
                o.text(blob, k, t)
        else:
            target |= {k: blob.pointers[BUSY] for k in MESSAGES}
        for k, pointer in target.items():
            off = blob.array + 4 * k
            o.ops.append({
                "type": "bytes", "block": 1, "offset": "0x%X" % off, "expect": b1[off : off + 4].hex(), "new": struct.pack("<I", pointer).hex(),
                "_note": "language %s: the pointer of the text %d, which no menu shows -> %s"
                % (blob.code, k, "the language's text 1364 (Busy)" if k in MESSAGES else repr(ROW_TEXTS[k])),
            })  # fmt: skip
    C.spec(
        NAME,
        "Two messages in RAW Data Edit: with English as the menu language, the box with the progress bar reads \"Baking\" in place of "
        "\"Busy\" while the camera makes the preview, and \"Out for delivery\" while it saves the JPEG. Custom Menu J has the row Baking "
        "Message below Load Looks (setting %d: 0 = On, the default; 1 = Off). Nothing is in the kernel range or in segment 1. Needs the "
        "specs of data/builds/%s.json before it. experiments/2027-01-01-baking-message/NOTES.md." % (SETTING, BASE_BUILD),
        o.ops,
        _ram="the row-state array of the Custom Menu page grows by 2 bytes (174 -> 176), up to 0x606A31C8 (the next addressed object is 0x606A32F0)",
        _symbols={k: "0x%08X" % syms[k] for k in ("PROGRESS", "SAVE", "TEXT", "M_FIX")},
    )  # fmt: skip
    desc["specs"].append("data/specs/%s.json" % NAME)
    desc["what"] = desc["what"].replace(desc["label"], LABEL) + (
        "; two messages in RAW Data Edit, which Custom Menu J, Baking Message switches off (data/specs/%s.json)"
        % NAME
    )
    desc["label"] = LABEL
    desc["menu_differs"] = {
        "base": BASE_BUILD,
        "screens": [
            {"prefix": "custrows10.04", "why": "Custom Menu J: the new row Baking Message, and its Off / On picker"},
            {"prefix": "custrows10.05", "why": "Custom Menu J: Debug Log is one place lower"},
            {"prefix": "custrows10.06", "why": "Custom Menu J: Run Custom Script is one place lower"},
        ],
    }  # fmt: skip
    C.write_build(BUILD, desc)


if __name__ == "__main__":
    main()
