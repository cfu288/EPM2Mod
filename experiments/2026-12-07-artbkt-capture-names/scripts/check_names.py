#!/usr/bin/env python3
"""Print each photo of the camera test (NOTES.md section 5) beside the film simulation it must name, and the Debug
Log's bkt_name records.

    uv run python experiments/2026-12-07-artbkt-capture-names/scripts/check_names.py FOLDER

FOLDER holds the copied DCIM/100OLYMP folder (or the photos) and EPM2LOG.BIN. Needs exiftool. The photos of the
ART BKT press are the newest group with one DateTimeOriginal: one ORF and five JPEGs, in file-number order: the
current Picture Mode ART 1, then ART 2, 3, 4, 5. Exit 1 when a name differs.
"""
import json
import os
import subprocess
import sys

OLY = "OLYMPUS DIGITAL CAMERA"
WANT = [("ART 1", "Portra 400"), ("ART 2", "Velvia"), ("ART 3 Pale & Light Color", OLY), ("ART 4", "Gold 200"),
        ("ART 5", "Superia 400")]


def main(folder):
    paths = sorted(os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs
                   if f.upper().endswith((".JPG", ".ORF")))
    rows = json.loads(subprocess.check_output(["exiftool", "-j", "-FileName", "-DateTimeOriginal", "-ArtFilter",
                                               "-ImageDescription", *paths]))
    last = max(r["DateTimeOriginal"] for r in rows)
    group = sorted((r for r in rows if r["DateTimeOriginal"] == last), key=lambda r: r["FileName"])
    jpgs = [r for r in group if r["FileName"].upper().endswith(".JPG")]
    orfs = [r for r in group if r["FileName"].upper().endswith(".ORF")]
    bad = int(len(jpgs) != len(WANT) or len(orfs) != 1)
    print("press at %s: %d JPEG, %d ORF (expected 5 and 1)" % (last, len(jpgs), len(orfs)))
    for k, r in enumerate(jpgs):
        entry, want = WANT[k] if k < len(WANT) else ("-", "-")
        got = str(r.get("ImageDescription", "")).strip()
        ok = got == want
        bad += not ok
        print("%-14s %-26s %-24s want %-24s %s  ArtFilter %s" % (r["FileName"], entry, got, want,
                                                                 "ok" if ok else "WRONG", r.get("ArtFilter")))
    for r in orfs:
        got = str(r.get("ImageDescription", "")).strip()
        bad += got != "Portra 400"
        print("%-14s %-26s %-24s want %-24s %s" % (r["FileName"], "RAW", got, "Portra 400",
                                                   "ok" if got == "Portra 400" else "WRONG"))
    log = next((os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs if f.upper() == "EPM2LOG.BIN"), None)
    if log:
        events = json.loads(subprocess.check_output(["uv", "run", "epm2mod", "log", log, "--json"]))["events"]
        recs = [e for e in events if e.get("event") in ("bkt_name", "bkt_name_text")]
        print("log: %d bkt_name records" % sum(e["event"] == "bkt_name" for e in recs))
        for a, b in zip(recs[::2], recs[1::2]):
            f = a["args"]["frame"]
            f = f if isinstance(f, dict) else {"index": f & 0xFF, "value": f >> 8 & 0xFF, "entry": f >> 16 & 0xFF,
                                               "named": f >> 24}
            text = b"".join(int(x, 16).to_bytes(4, "little") for x in (a["args"]["text"], b["args"]["text4"],
                                                                     b["args"]["text8"]))
            print("  session %s frame %s value %s entry %s named %s text %r" % (
                a.get("session"), f["index"], f["value"], f["entry"], f["named"], text.decode("latin-1")))
    else:
        print("no EPM2LOG.BIN")
    print("FAIL: %d" % bad if bad else "PASS")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
