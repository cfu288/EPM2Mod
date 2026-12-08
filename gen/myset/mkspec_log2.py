"""Write data/specs/myset-log-2.json and its dictionary: myset-log (myset-button-4) on the base of the combined build.

    uv run python gen/myset/mkspec_log2.py

Notes: experiments/2026-12-08-combined-1/NOTES.md. It reads data/specs/myset-log.json (a committed spec file that no
generator makes; experiments/2026-12-06-myset-button-4/NOTES.md). The ops are myset-log's, byte for byte, except the two
build id words in the log flush's block header: they expect the id of artbkt-names (the spec before this one in the
combined build) and write the id of a dictionary that holds artbkt-names' events and tables and myset-log's.
"""

import copy
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
import mkspec_log as L  # noqa: E402

BASE_SPEC, OLD, NEW = "artbkt-names", "myset-log", "myset-log-2"
NOTES = "experiments/2026-12-08-combined-1/NOTES.md"


def load(name):
    return json.load(open(os.path.join(ROOT, "data", "specs", name + ".json")))


def dictionary(bid):
    return json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid)))


def main():
    base, old = load(BASE_SPEC), load(OLD)
    bd, od = dictionary(base["_build_id"]), dictionary(old["_build_id"])
    have = {e["id"] for e in bd["events"]}
    add = [copy.deepcopy(e) for e in od["events"] if e.get("spec") == OLD or e["id"] not in have]
    assert {e["name"] for e in add} == {"myset_press", "myset_mode", "myset_recall", "myset_save", "myset_start",
                                        "myset_check", "myset_rows", "set_write"}, [e["name"] for e in add]
    assert not {e["id"] for e in add} & have
    d = copy.deepcopy(bd)
    for k, v in od["tables"].items():
        if k in d["tables"]:
            assert all(d["tables"][k].get(x, y) == y for x, y in v.items()), k
            d["tables"][k].update(v)
        else:
            d["tables"][k] = v
    d["events"] = bd["events"] + [dict(e, spec=NEW) for e in add]
    bid = L.build_id(d["events"])
    # the note names the script that first wrote this file: the committed dictionary stays byte for byte
    d["note"] = ("The dictionary of %s: the events of data/logdict/events-%s.json (%s) and those of data/specs/%s.json "
                 "(myset-log rebased, %s). Written by scripts/mkspec_myset_log2.py there."
                 % (NEW, base["_build_id"], BASE_SPEC, NEW, NOTES))
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    was, now = bytes.fromhex(base["_build_id"]), bid
    ops, n = [], 0
    for o in old["ops"]:
        o = dict(o)
        if o["_note"].startswith("flush task, block header: build id bytes"):
            half = 0 if "bytes 0-3" in o["_note"] else 4
            a, b = was[half:half + 4], now[half:half + 4]
            note = "flush task, block header: build id bytes %d-%d %s -> %s (data/logdict/events-%s.json)" % (
                half, half + 3, a.hex(), b.hex(), bid.hex())
            # one op per run of changed bytes: a byte both ids share stays out, so that no later spec finds it kept
            off, i = int(o["offset"], 16), 0
            while i < 4:
                if a[i] == b[i]:
                    i += 1
                    continue
                j = i
                while j < 4 and a[j] != b[j]:
                    j += 1
                ops.append(dict(o, offset="0x%X" % (off + i), _addr="0x%08X" % (int(o["_addr"], 16) + i),
                                expect=a[i:j].hex(), new=b[i:j].hex(), _note=note))
                i = j
            n += 1
            continue
        ops.append(o)
    assert n == 2
    spec = dict(old, name=NEW, _build_id=bid.hex(), ops=ops, description=old["description"].split(" Needs ")[0].replace(old["_build_id"], bid.hex()) +
                " Rebased for the combined build (%s): the build id words expect artbkt-names' id %s and write %s "
                "(data/logdict/events-%s.json). Needs the specs of data/builds/iso-low-4.json, artbkt-names, "
                "myset-button-2 and myset-coverage before it." % (NOTES, base["_build_id"], bid.hex(), bid.hex()))
    path = os.path.join(ROOT, "data", "specs", NEW + ".json")
    with open(path, "w") as fh:
        json.dump(spec, fh, indent=1)
        fh.write("\n")
    print("wrote", os.path.relpath(path, ROOT), os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
