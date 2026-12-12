"""mediaflag.py OUT: measure on the camera whether the media-writing word covers a photo's whole save, with peeks only.

    uv run python experiments/2026-12-11-usb-live-view/scripts/mediaflag.py OUT

macOS, camera in USB mode MTP, firmware usb-tools-6 or later (live 3; usb-tools-5: live 0x101), card in, through the
launch agent (`macptp.open_mtp`). Camera just switched on, in P mode, RAW+JPEG if the owner wants the ORF timed too.

1. live 3 (our session only, no shooting; else live 0x101), the card's free bytes (GetStorageInfo, before), the GUI
   state and the word 0x602B0D08 (MediaCtrl::isMediaWriting's flag, ``camprim.MEDIA_WRITING``).
2. One photo through the allowed key lines (half, full, release). Then only peeks for 15 s, every 20 ms: the flag,
   and the GUI state; nothing else is sent (no file listing, no free-space read, during the save).
3. The free bytes again (after the 15 s, when the save is over).
4. An aborted shot: a half press and its release, no full press; peeks for 5 s.
5. live 0x200 ends the session.

It prints each change of the flag and of the GUI state with its time from the full press, the time the flag was 1
in each stretch (one stretch per file if the camera sets it for the ORF and the JPEG apart), and whether the flag
was set and cleared by the aborted shot. Writes OUT/mediaflag.json. A shell line after the photo is sent only after
the 15 s of peeks. Research code: exit status 0 when every step answered.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camlink, camprim, camrecipes, camshell, macptp

ROOT = Path(__file__).resolve().parents[3]
PERIOD, PHOTO_WINDOW, HALF_WINDOW = 0.02, 15.0, 5.0


def watch(link: camlink.Transport, seconds: float, t0: float) -> list[tuple[float, int, int]]:
    """(time from t0, flag, GUI state) at each change, peeked every PERIOD for ``seconds``."""
    changes: list[tuple[float, int, int]] = []
    last = None
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        now = (int(camprim.media_writing(link)), camprim.gui_state(link))
        if now != last:
            changes.append((round(time.monotonic() - t0, 3), *now))
            last = now
        time.sleep(PERIOD)
    return changes


def stretches(changes: list[tuple[float, int, int]], index: int, value: int) -> list[tuple[float, float | None]]:
    """(from, to) of each run of ``value`` in column ``index``; to is None if it still held at the end."""
    out: list[tuple[float, float | None]] = []
    start = None
    for change in changes:
        if change[index] == value and start is None:
            start = change[0]
        elif change[index] != value and start is not None:
            out.append((start, change[0]))
            start = None
    if start is not None:
        out.append((start, None))
    return out


def press(link: camlink.Transport, presses: tuple[camrecipes.KeyPress, ...]) -> float:
    """Send key presses 0.25 s apart; return the time of the last one."""
    for i, key in enumerate(presses):
        if i:
            time.sleep(0.25)
        link.shell(camrecipes.key_line(key))
    return time.monotonic()


def main() -> int:
    """Run the probe."""
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    allow = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8")))
    link = macptp.open_mtp(allow)
    doc: dict[str, Any] = {}
    try:
        code = link.live(camlink.OPEN_ONLY)
        doc["live"] = f"live 3 -> 0x{code:04X}"
        if code != camlink.OK:
            code = link.live(1 | camlink.WRITES_OFF)
            doc["live"] += f"; live 0x101 -> 0x{code:04X}"
        print(doc["live"], flush=True)
        doc["free_before"] = camlink.free_bytes(link)
        doc["before"] = {"flag": int(camprim.media_writing(link)), "gui": f"0x{camprim.gui_state(link):04X}"}
        print(f"before: {doc['before']}, free {doc['free_before']} B", flush=True)
        t0 = press(link, camrecipes.PHOTO)  # the time of the release, after the full press
        photo = watch(link, PHOTO_WINDOW, t0)
        doc["free_after"] = camlink.free_bytes(link)
        doc["photo"] = photo
        doc["photo_flag"] = stretches(photo, 1, 1)
        doc["photo_saving_gui"] = stretches(photo, 2, camprim.SAVING_PHOTO)
        t1 = press(link, camrecipes.HALF)
        half = watch(link, HALF_WINDOW, t1)
        doc["half"] = half
        doc["half_flag"] = stretches(half, 1, 1)
    finally:
        try:
            link.live(camlink.END_SESSION)
        finally:
            link.close()
    for t, flag, gui in doc["photo"]:
        print(f"photo +{t:6.3f} s: flag {flag}, GUI 0x{gui:04X}")
    print(f"photo: the flag was 1 during {doc['photo_flag']} s (from the release); GUI 0x5302 during "
          f"{doc['photo_saving_gui']} s; free space {doc['free_before'] - doc['free_after']} B less")
    print(f"photo: {len(doc['photo_flag'])} stretch(es) of the flag (two would be one per file: ORF and JPEG)")
    for t, flag, gui in doc["half"]:
        print(f"half press +{t:6.3f} s: flag {flag}, GUI 0x{gui:04X}")
    held = [s for s in doc["half_flag"] if s[1] is None]
    print(f"aborted shot: the flag was 1 during {doc['half_flag']} s; still 1 at the end: {bool(held)}")
    (out / "mediaflag.json").write_text(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
