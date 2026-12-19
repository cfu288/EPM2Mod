"""Camera probe of 0x948B cardwrite (webcam-9): write the four allow-list files over USB mode MTP in one sequence, read
each back over MTP, compare byte-exact, and put the card back (../NOTES.md section 4).

    uv run python experiments/2026-12-19-usb-card-write/scripts/cardprobe.py UPDATE.BIN

UPDATE.BIN: the Disable IBIS image of the build the camera runs (it goes to DCOLYMP/E1019999.BIN, where it is the
same update file a card update would take). EPM2LOOK.BIN: the card's own look pack is read first and written back
unchanged (none on the card: the probe writes none). EPM2CMD.BIN: 4,000 test bytes, deleted after (the card runner
runs only a file with its stamp). DCIM/<last picture folder>/LUTC9999.ORF: 300,000 test bytes, deleted after.
Prints PASS or FAIL per file and exits 0 when all pass.
"""

import hashlib
import os
import re
import sys
from pathlib import Path

from epm2mod import camcard, camconnect, camprim, camrecipes, catalogue


def objects(link: camconnect.PtpTransport) -> dict[str, tuple[int, camprim.ObjectInfo]]:
    """Every object of the camera's list by name (after objsync, so files the camera wrote are listed)."""
    camprim.objsync(link)
    out = {}
    for handle in camprim.object_handles(link):
        info = camprim.object_info(link, handle)
        out[info.name.upper()] = (handle, info)
    return out


def main(argv: list[str]) -> int:
    """Run the probe."""
    if len(argv) != 1:
        print(__doc__)
        return 2
    update = Path(argv[0]).read_bytes()
    data = catalogue.locate().checkout()
    fails = 0
    with camconnect.connected(data) as link:
        if not camcard.can_write(link.peek):
            print("FAIL the camera runs no build with 0x948B: flash webcam-9 first")
            return 1
        camrecipes.open_session(camrecipes.Cam(link))
        before = objects(link)
        folders = sorted(n for n, (_, i) in before.items() if i.folder and re.fullmatch(r"\d{3}[A-Z0-9_]{5}", n))
        if not folders:
            print("FAIL no picture folder on the card")
            return 1
        look = before.get("EPM2LOOK.BIN")
        files = {"DCOLYMP/E1019999.BIN": update, "EPM2CMD.BIN": os.urandom(4000),
                 f"DCIM/{folders[-1]}/LUTC9999.ORF": os.urandom(300000)}
        if look:
            files["EPM2LOOK.BIN"] = camprim.read_object(link, look[0], look[1].size)
        for name, content in files.items():  # one sequence, as install and the LUT check write
            with link.lock:
                camcard.write_file(link.wrap, name, content)
            print(f"written {name} {len(content)} B sha256 {hashlib.sha256(content).hexdigest()[:16]}")
        after = objects(link)
        for name, content in files.items():
            got = after.get(name.rsplit("/", 1)[-1].upper())
            back = camprim.read_object(link, got[0], got[1].size) if got else b""
            ok = back == content
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} {name}: read back {len(back)} of {len(content)} B over MTP")
        for name in ("EPM2CMD.BIN", "LUTC9999.ORF"):  # put the card back
            if name in after:
                print(f"deleted {name}: 0x{camprim.delete_object(link, after[name][0]):04X}")
        camprim.live(link, 0x200)
    print("all files passed" if not fails else f"FAIL: {fails} files")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
