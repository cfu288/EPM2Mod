"""Camera probe of 0x948B cardwrite (webcam-9): back the card up over MTP, then write the four allow-list files one
at a time, each read back over MTP and compared byte-exact before the next (../NOTES.md section 4).

    uv run python experiments/2026-12-19-usb-card-write/scripts/cardprobe.py UPDATE.BIN

1. Backup: every file of the camera's MTP list is copied (GetPartialObject) into ~/usb-probe/card-backup-<date>/
   as <handle>-<name>. The count and every size must match the list; otherwise the probe stops before any write.
2. Writes, in this order, each followed by objsync, a read back and a byte compare; the first mismatch or error stops
   the probe and leaves the card as it is (no retry that writes):
   - DCOLYMP/E1019999.BIN: UPDATE.BIN, the Disable IBIS image of the build the camera runs (the same update file a
     card update would take);
   - EPM2LOOK.BIN: the card's own look pack, written back unchanged (none on the card: skipped);
   - EPM2CMD.BIN: 4,000 test bytes (the card runner runs only a file with its stamp);
   - DCIM/<last picture folder>/LUTC9999.ORF: 300,000 test bytes.
3. After all four passed: EPM2CMD.BIN and LUTC9999.ORF are deleted (DeleteObject).
Exit 0 when every step passed.
"""

import datetime
import hashlib
import os
import re
import sys
from pathlib import Path

from epm2mod import camcard, camconnect, camprim, camrecipes, catalogue


def objects(link: camconnect.PtpTransport) -> dict[int, camprim.ObjectInfo]:
    """The camera's object list (after objsync, so files the camera wrote are in it): handle -> info."""
    camprim.objsync(link)
    return {h: camprim.object_info(link, h) for h in sorted(camprim.object_handles(link))}


def by_name(listing: dict[int, camprim.ObjectInfo], name: str) -> tuple[int, camprim.ObjectInfo] | None:
    """The one file of that name (the four names are unique on a camera card)."""
    hits = [(h, i) for h, i in listing.items() if i.name.upper() == name.upper() and not i.folder]
    return hits[0] if len(hits) == 1 else None


def main(argv: list[str]) -> int:
    """Run the probe."""
    if len(argv) != 1:
        print(__doc__)
        return 2
    update = Path(argv[0]).read_bytes()
    data = catalogue.locate().checkout()
    backup = Path.home() / "usb-probe" / f"card-backup-{datetime.date.today().isoformat()}"
    with camconnect.connected(data) as link:
        if not camcard.can_write(link.peek):
            print("STOP: the camera runs no build with 0x948B: flash webcam-9 first")
            return 1
        camrecipes.open_session(camrecipes.Cam(link))
        try:
            listing = objects(link)
            files = {h: i for h, i in listing.items() if not i.folder}
            backup.mkdir(parents=True, exist_ok=True)
            for h, info in files.items():
                (backup / f"{h:08x}-{info.name}").write_bytes(camprim.read_object(link, h, info.size))
            saved = {p.name: p.stat().st_size for p in backup.iterdir()}
            want = {f"{h:08x}-{i.name}": i.size for h, i in files.items()}
            if saved != want:
                missing = sorted(set(want.items()) ^ set(saved.items()))[:5]
                print(f"STOP: the backup in {backup} is incomplete ({len(saved)} of {len(want)} files; {missing})")
                return 1
            print(f"backup: {len(saved)} files, {sum(saved.values())} B in {backup}, count and sizes as listed")
            folders = sorted(i.name for i in listing.values() if i.folder and re.fullmatch(r"\d{3}[A-Z0-9_]{5}", i.name))
            if not folders:
                print("STOP: no picture folder on the card")
                return 1
            plan = [("DCOLYMP/E1019999.BIN", update)]
            look = by_name(listing, "EPM2LOOK.BIN")
            if look:
                plan.append(("EPM2LOOK.BIN", camprim.read_object(link, look[0], look[1].size)))
            plan += [("EPM2CMD.BIN", os.urandom(4000)), (f"DCIM/{folders[-1]}/LUTC9999.ORF", os.urandom(300000))]
            for name, content in plan:
                try:
                    with link.lock:
                        camcard.write_file(link.wrap, name, content)
                except camcard.CardWriteError as error:
                    print(f"STOP: {error}; the card is left as it is")
                    return 1
                got = by_name(objects(link), name.rsplit("/", 1)[-1])
                back = camprim.read_object(link, got[0], got[1].size) if got else b""
                if back != content:
                    print(f"STOP: {name} reads back {len(back)} of {len(content)} B, not byte-exact; the card is left as it is")
                    return 1
                print(f"PASS {name}: {len(content)} B written and read back byte-exact, sha256 {hashlib.sha256(content).hexdigest()[:16]}")
            after = objects(link)
            for name in ("EPM2CMD.BIN", "LUTC9999.ORF"):
                hit = by_name(after, name)
                if hit:
                    print(f"deleted {name}: 0x{camprim.delete_object(link, hit[0]):04X}")
        finally:
            camprim.live(link, 0x200)
    print("all files passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
