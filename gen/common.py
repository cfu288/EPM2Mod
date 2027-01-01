"""Shared helpers for the patch spec generators under gen/.

Provides stock/patched image loading, bytes-op recording, MN10300 assembly
linking, Debug Log dictionary extension, flush-header build-id patching, and
spec/build JSON writers.
"""

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for _p in (os.path.join(ROOT, "cli", "src"), os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from epm2mod.container import parse  # noqa: E402
from epm2mod.eventlog import build_id, expand  # noqa: E402
from epm2mod.spec import apply_specs, load_spec  # noqa: E402
from toolchain import binutils_dir  # noqa: E402

STOCK = "firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN"
BASE = 0x7E421020


def run(*cmd):
    """Run a command and return its stdout, raising on non-zero exit."""
    return subprocess.run(cmd, check=True, text=True, capture_output=True).stdout


def image(specs):
    """Return (block0_bytes, block1_bytes) of stock firmware with specs applied."""
    stock = open(os.path.join(ROOT, STOCK), "rb").read()
    if not specs:
        c = parse(stock)
    else:
        c = parse(apply_specs(stock, [load_spec(Path(ROOT, s)) for s in specs]).image)
    return bytes(c.blocks[0].payload), bytes(c.blocks[1].payload)


class Ops:
    """Accumulator of bytes patch ops against one base image."""

    def __init__(self, b0, b1=b""):
        self.b0, self.b1, self.ops = b0, b1, []

    def get(self, a, n):
        return self.b0[a - BASE : a - BASE + n]

    def add(self, addr, new, note):
        expect = self.get(addr, len(new))
        assert expect != new, note
        self.ops.append(
            {
                "type": "bytes",
                "block": 0,
                "offset": "0x%X" % (addr - BASE),
                "expect": expect.hex(),
                "new": new.hex(),
                "_addr": "0x%08X" % addr,
                "_note": note,
            }
        )

    def text(self, blob, tid, s):
        off = blob.offset(tid)
        old = blob.text(tid)
        assert len(s) <= len(old), (tid, s)
        expect = self.b1[off : off + 2 * len(old) + 2]
        new = s.encode("utf-16-le").ljust(len(expect), b"\0")
        self.ops.append(
            {
                "type": "bytes",
                "block": 1,
                "offset": "0x%X" % off,
                "expect": expect.hex(),
                "new": new.hex(),
                "_note": "English text %d: %r -> %r" % (tid, old, s),
            }
        )


def spec(name, description, ops, **extra):
    """Write data/specs/<name>.json with standard formatting."""
    d = {
        "name": name,
        "description": description,
        "base": STOCK,
        "base_sha256": hashlib.sha256(open(os.path.join(ROOT, STOCK), "rb").read()).hexdigest(),
    }
    d.update(extra)
    d["ops"] = ops
    with open(os.path.join(ROOT, "data", "specs", name + ".json"), "w") as fh:
        json.dump(d, fh, indent=1)
        fh.write("\n")
    print("wrote data/specs/%s.json: %d ops" % (name, len(ops)))


def link_asm(work, stem, asm, sections, entry, defsyms=(), extra_ld=()):
    """Assemble and link MN10300 source; return (symbols_dict, section_bytes_fn)."""
    bd = binutils_dir()
    s, ob, e, sb = (os.path.join(work, "%s.%s" % (stem, k)) for k in ("s", "o", "elf", "bin"))
    with open(s, "w") as fh:
        fh.write(asm)
    args = ["--defsym=%s=%#x" % (k, v) for k, v in defsyms]
    args += ["--section-start=%s=%#x" % (k, v) for k, v in sections]
    args += list(extra_ld)
    run(bd + "/mn10300-elf-as", "-o", ob, s)
    run(bd + "/mn10300-elf-ld", *args, "-e", "%#x" % entry, "-o", e, ob)
    syms = {}
    for line in run(bd + "/mn10300-elf-nm", e).splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[2]] = int(parts[0], 16)

    def section(nm):
        run(bd + "/mn10300-elf-objcopy", "-O", "binary", "-j", nm, e, sb)
        return open(sb, "rb").read()

    return syms, section


def find_log_put(o, base=0x7E4C9514):
    """Locate the third movm/mov-psw prologue (log_put) of log-menu."""
    at = [base + i for i in range(0x40) if o.get(base + i, 4) == bytes.fromhex("cff0f2e6")]
    assert len(at) == 3 and at[0] == base, at
    return at[2]


def patch_build_id(o, blk, old_id, new_id, flush_range):
    """Patch the two 4-byte build-id immediates inside the flush task header."""
    for half in (0, 4):
        w = b"\xfc\xcc" + old_id[half : half + 4]
        i = blk.find(w)
        assert i >= 0 and blk.find(w, i + 1) < 0 and flush_range[0] <= BASE + i < flush_range[1], half
        a, b = old_id[half : half + 4], new_id[half : half + 4]
        for k in range(4):
            if a[k] != b[k]:
                o.add(
                    BASE + i + 2 + k,
                    b[k : k + 1],
                    "flush task, block header: build id byte %d %02x -> %02x (data/logdict/events-%s.json)"
                    % (half + k, a[k], b[k], new_id.hex()),
                )


def extend_dictionary(specs, new_events, note_fn, spec_name, feature, changes=None):
    """Extend the build's last log dictionary with new_events, compact it, and return (old_id, new_id).

    ``changes``: {name of an event in it: the keys to replace}, such as its doc."""
    prev = [x for x in specs if "_build_id" in json.load(open(os.path.join(ROOT, x)))][-1]
    old = json.load(open(os.path.join(ROOT, prev)))["_build_id"]
    raw = json.load(open(os.path.join(ROOT, "data", "logdict", "events-%s.json" % old)))
    d = expand(raw, json.load(open(os.path.join(ROOT, "data", "logdict", "definitions.json"))))
    assert build_id(d["events"]).hex() == old, prev
    existing = {e["id"] for e in d["events"]}
    for ev in new_events:
        assert ev["id"] not in existing, ev["id"]
    events = d["events"] + [
        {**copy.deepcopy(ev), "spec": ev.get("spec", spec_name), "feature": ev.get("feature", feature)}
        for ev in new_events
    ]
    for name, change in (changes or {}).items():
        next(e for e in events if e["name"] == name).update(change)
    bid = build_id(events)
    d["note"] = note_fn(old, prev)
    d["events"] = events
    out = os.path.join(ROOT, "data", "logdict", "events-%s.json" % bid.hex())
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    subprocess.run(
        [sys.executable, "-m", "epm2mod", "--project", ROOT, "log", "compact", out],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print("wrote", os.path.relpath(out, ROOT))
    return bytes.fromhex(old), bid


def log_spec(name, specs, build, generator, flush_range=(0x7EBF2BE4, 0x7EBF2DF8)):
    """Write data/specs/<name>.json, the last spec of ``build`` after ``specs``: the build id of a log dictionary with the
    ``_events`` of the specs after the last one with a build id. Two features whose own specs hold no build id can then be
    in one build, or each in its own."""
    loaded = [(x, json.load(open(os.path.join(ROOT, x)))) for x in specs]
    last = max(i for i, (_, s) in enumerate(loaded) if "_build_id" in s)
    new = [(x, s) for x, s in loaded[last + 1 :] if "_events" in s]
    events = [ev for _, s in new for ev in s["_events"]]
    names = ", ".join(x for x, _ in new)
    blk = image(specs)[0]
    o = Ops(blk)
    old_id, bid = extend_dictionary(
        specs,
        events,
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s) and of %s. "
        "Written by %s." % (build, old, prev, names, generator),
        name,
        "log",
    )
    patch_build_id(o, blk, old_id, bid, flush_range)
    spec(
        name,
        "The log's block header names the dictionary data/logdict/events-%s.json, which has the events of %s. Needs the "
        "specs of data/builds/%s.json before it." % (bid.hex(), names, build),
        o.ops,
        _build_id=bid.hex(),
    )


def join_builds(base, parts, build, label, generator):
    """Write data/builds/<build>.json, ``base`` with the features of several builds, and its log spec and dictionary.
    ``parts``: {spec of the feature: the build of the feature alone, whose description says what it adds}. Each feature's
    spec must apply without the others."""

    def description(name):
        return json.load(open(os.path.join(ROOT, "data", "builds", name + ".json")))

    desc, screens = description(base), []
    base_what = desc["what"].replace(desc["label"], label)
    desc["what"] = base_what
    for spec_name, alone in parts.items():
        with open(os.path.join(ROOT, "data", "specs", spec_name + ".json")) as fh:
            assert "_build_id" not in json.load(fh), "%s has a log dictionary of its own: give it a log spec" % spec_name
        one = description(alone)
        what = one["what"].replace(one["label"], label)
        assert what.startswith(base_what), "%s is not on %s" % (alone, base)
        desc["what"] += what[len(base_what):]
        differs = one.get("menu_differs", {})
        # a build that changes no menu screen still has the declaration of the base, against an older build
        if differs.get("base") == base:
            screens += differs["screens"]
        desc["specs"].append("data/specs/%s.json" % spec_name)
    log_spec(build + "-log", desc["specs"], build, generator)
    desc["specs"].append("data/specs/%s-log.json" % build)
    desc["label"] = label
    desc["first_code"] = True
    desc["menu_differs"] = {"base": base, "screens": screens}
    write_build(build, desc)


def write_build(build_name, desc):
    """Write data/builds/<build_name>.json, preserving sha256 and camera_tested right after specs, and the
    no_stabilizer variant's sha256 at the end of no_stabilizer."""
    desc = dict(desc)
    for key in ("sha256", "camera_tested"):
        desc.pop(key, None)
    if "no_stabilizer" in desc:
        desc["no_stabilizer"] = {k: v for k, v in desc["no_stabilizer"].items() if k != "sha256"}
    out = os.path.join(ROOT, "data", "builds", build_name + ".json")
    if os.path.exists(out):
        with open(out) as fh:
            old = json.load(fh)
        record = {key: old[key] for key in ("sha256", "camera_tested") if key in old}
        at = list(desc).index("specs") + 1
        desc = dict(list(desc.items())[:at] + list(record.items()) + list(desc.items())[at:])
        if "sha256" in old.get("no_stabilizer", {}) and "no_stabilizer" in desc:
            desc["no_stabilizer"]["sha256"] = old["no_stabilizer"]["sha256"]
    with open(out, "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json" % build_name)
