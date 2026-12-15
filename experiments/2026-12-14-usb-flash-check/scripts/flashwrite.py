"""Write a known build to the camera over USB with the stock update ops: upload, check (0x9121), then 0x9123.

    flashwrite.py NAME IMAGE --i-flash-a-known-build      # USB mode Storage (root on macOS: the cable helper)

Refuses, before any op that writes, unless: IMAGE's sha256 is a build in ``KNOWN`` (each one passed the emulator's
boot-test and update-path-test, camera log 2026-12-14); the camera runs a build in ``KNOWN`` (its label); the camera
is on mains or on a battery at 80 % or more (``pwr get_src`` 0x200 is the battery value of camera 2026-12-07, which a dummy battery on mains also reports); and in this same session
the upload and 0x9121 passed (0xA06E02EE = 1). Then it sends 0x9123 once and logs 0x9122 and the update variables
every second until the camera stops answering (the update ends on its result screen, which waits for the power
switch). Every step is appended to results/NAME.jsonl as it happens. See ../NOTES.md section 4.
"""

import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import flashcheck
from epm2mod import camshell

#: Disable IBIS images of builds that passed hookcheck, boot-test and update-path-test: sha256 -> (build, label).
KNOWN = {
    # flashed and run 2026-12-13 (docs/camera-log/2026-12-13-webcam-2.md on rebuild/webcam); emulator 2026-12-15:
    # update-path-test PASS, boot-test differs only in webcam-2.json's declared Disable IBIS lines
    "01fd8cf0c6f324b5e81847227c278ba28502ef6f8d7f6b63254996cef8d1dd2b": (
        "webcam-2",
        "2027.02.04",
    ),
    "23080b8e33491050ddfe3473fd36b8a866d3a970d3b3e92cabe3f2bc03ef6399": (
        "webcam-5",
        "2027.02.07",
    ),
    "c3630f2fdf01ea229e22c3a0e046cc98946b44ae8ff69c63a5ad59b1d2a9882c": (
        "webcam-6",
        "2027.02.09",
    ),
    "25f802444e727541c20789f5e6c6520852a7a563a34d9d490b1f6f9dc5873800": (
        "webcam-7",
        "2027.02.11",
    ),
    "0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b": (
        "webcam-7-pin-hole-wb",
        "2027.02.15",
    ),
}
FLAG = "--i-flash-a-known-build"
#: 0x9123 and 0x9117 are registered with the same handler 0x7F092453 (builder A 0x7F0898C1-0x7F0898E0). 0x9123 is the
#: op the PEN-F host sends (oly_fw_analysis USB_UPDATE.md).
UPDATE = 0x9123
BATTERY_SRC = 0x200
MIN_LEVEL = 80  # pwr level percent; a dummy battery on mains also reports the battery source


class WriteLink(flashcheck.CheckLink):
    """``CheckLink`` that also lets 0x9123 through, once, after ``arm``."""

    armed = False

    def request(
        self, code: int, params: list[int], send: bytes | None = None, limit: int = 0
    ) -> tuple[int, list[int], bytes]:
        """As ``CheckLink.request``; 0x9123 with no parameters passes once after ``arm``."""
        if code == UPDATE and self.armed and not params and send is None:
            self.armed = False
            return self.wrap.request(code, [], limit=64)
        return super().request(code, params, send=send, limit=limit)


def main(argv: list[str]) -> int:
    """Run the write; exit 0 when the camera took 0x9123 (the result screen is the owner's to read)."""
    if len(argv) != 3 or argv[2] != FLAG:
        print(__doc__)
        return 2
    name, path = argv[0], argv[1]
    image = Path(path).read_bytes()
    sha = hashlib.sha256(image).hexdigest()
    log = flashcheck.RESULTS / f"{name}.jsonl"
    flashcheck.RESULTS.mkdir(exist_ok=True)

    def note(step: str, **data: Any) -> None:
        line = {"t": round(time.time(), 1), "step": step, **data}
        with log.open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    flashcheck.selftest()
    note("start", image=path, sha256=sha)
    if sha not in KNOWN:
        note("refused", why="the image is not a known build")
        return 2
    session, close = camshell.open_camera()
    link = WriteLink(session.wrap)
    try:
        lab = flashcheck.label(link)
        src_text = session.run("pwr get_src")
        level_text = session.run("pwr level")
        m = re.search(r"src\s*:\s*([0-9A-Fa-f]+)", src_text)
        src = int(m[1], 16) if m else BATTERY_SRC
        note(
            "camera",
            label=lab,
            src=src_text.strip(),
            level=level_text.strip(),
            image_build=KNOWN[sha],
        )
        if lab not in {v[1] for v in KNOWN.values()}:
            note("refused", why=f"the camera runs no known build (label {lab!r})")
            return 2
        lv = re.search(r"Level\s*:\s*([0-9A-Fa-f]+)", level_text)
        level = int(lv[1], 16) if lv else 0
        # On battery, the write needs at least 80 % (pwr level, hex): a write that loses power is the risk.
        if src == BATTERY_SRC and level < MIN_LEVEL:
            note("refused", why=f"the camera is on battery at {level} % (needs {MIN_LEVEL} % or mains)")
            return 2
        result = flashcheck.check(link, image)
        note(
            "check",
            **{k: v for k, v in result.items() if k != "polls"},
            polls=result.get("polls", [])[-3:],
        )
        polls = result.get("polls") or [{}]
        if polls[-1].get("passed") != 1:
            note("refused", why="0x9121 did not pass in this session")
            return 1
        link.armed = True
        code, params, _ = link.request(UPDATE, [])
        note("0x9123", code=hex(code), params=params)
        if code != 0x2001:
            return 1
        t0, last = time.monotonic(), None
        while time.monotonic() - t0 < 900:
            try:
                c, p, _ = link.request(0x9122, [])
                tv = flashcheck.tpc_vars(link)
            except (
                Exception
            ) as error:  # the camera leaves USB when the update takes over
                note("no answer", s=round(time.monotonic() - t0, 1), error=str(error))
                break
            now = (c, tuple(p), tv["state"], tv["passed"])
            if now != last:
                note(
                    "poll",
                    s=round(time.monotonic() - t0, 1),
                    code=hex(c),
                    params=p,
                    **tv,
                )
                last = now
            time.sleep(1)
    finally:
        try:
            close()
        except Exception as error:
            note("close", error=str(error))
    note("end")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main(sys.argv[1:]))
