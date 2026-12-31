"""Can the version with Disable IBIS be told apart over USB? Reads the bytes that its two specs change. Read-only.

    PYTHONPATH=cli/src python read_ibis.py        the camera in USB mode MTP. Exit status 0: all places agree (standard or Disable IBIS), 1: they do not
    PYTHONPATH=cli/src python read_ibis.py check  compares the expected bytes with the specs, without a camera"""
import json, sys
from pathlib import Path
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]
PLACES = {0x7E506FE3: ("01", "00"), 0x7E53DCDE: ("c916", "cbcb"), 0x7EC1C460: ("36989e7e", "e013467e"), 0x7EC1C7C0: ("54", "3e"), 0x7EC1D015: ("54", "3e"), 0x7EC1CDED: ("54", "3e")}  # address: (standard, Disable IBIS)


def check():
    ops = [o for s in ("no-ibis", "no-ibis-menu") for o in json.loads((ROOT / f"data/specs/{s}.json").read_text())["ops"]]
    assert {int(o["_addr"], 16): (o["expect"], o["new"]) for o in ops} == PLACES; print("ok   the places and bytes are those of the specs"); return 0


def main():
    from epm2mod.camera import Camera
    found = set()
    with Camera.connect(RepoPaths(ROOT), wait=60) as camera:
        print("version", camera.firmware()[0])
        for at, (standard, disabled) in PLACES.items():
            got = camera.peek(at, len(standard) // 2).hex(); says = {standard: "standard", disabled: "Disable IBIS"}.get(got, "neither"); found.add(says); print(f"0x{at:08X} {got:8} standard {standard:8} Disable IBIS {disabled:8} -> {says}")
    print("RESULT", *found); return int(len(found) != 1 or "neither" in found)


if __name__ == "__main__": sys.exit(check() if sys.argv[1:] == ["check"] else main())
