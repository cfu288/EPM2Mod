"""Firmware update over USB mode MTP with the stock update ops (build usb-flash-mtp, ../NOTES.md).

    uv run python experiments/2026-12-18-usb-flash-mtp/scripts/mtpflash.py probe
    uv run python experiments/2026-12-18-usb-flash-mtp/scripts/mtpflash.py write NAME IMAGE --i-flash-a-known-build

probe: label; on a build in ``SOURCES``, 0x911C; prints `0x911C 0x2001` when the camera takes the update ops over
MTP. Writes nothing.
write: refuses unless IMAGE's sha256 is in ``KNOWN`` (passed hookcheck, boot-test and update-path-test) and the camera
runs a build with the MTP update ops (its label is in ``SOURCES``) on mains or a battery at 80 % or more. Then, in one
connection: 0x911C, 0x9125, 0x9119 per 0xF800-byte chunk, 0x9121, and 0x9122 every second until the check passed
(0xA06E02EE = 1 by peek; 180 s at most). Only then 0x9123, once; then 0x9122 every second until the camera stops
answering. The camera keeps one upload per power-on (0xA06E02E8 is never reset): run write right after a power-on.
Every step goes to results/NAME.jsonl as it happens. Exit 0 when the camera took 0x9123.
On Linux it uses pyusb (no root, udev rule); on macOS the ImageCaptureCore helper (``epm2mod camera agent``).
"""

import hashlib
import json
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camlink, camshell, catalogue, fileio

#: Disable IBIS images: sha256 -> (build, label). Each passed hookcheck, boot-test and update-path-test (NOTES.md 4).
KNOWN = {
    "0a19b1a58b70bf0216722cfc65e703a346db1814ea7219f4c9ac7f27c35a3baa": ("usb-flash-mtp", "2027.02.23"),
    "df40e1faa01228ec946ccd3e2a41f305cf4bcb5dd7af59fd4e59d8e16b5700a3": ("usb-flash-mtp-b", "2027.02.24"),
    # the pinned build, camera-tested 2026-12-15 (data/builds/webcam-7-pin-hole-wb.json, no_stabilizer.sha256)
    "0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b": ("webcam-7-pin-hole-wb", "2027.02.15"),
}
#: Labels of the builds that take the update ops over MTP (the source of a write).
SOURCES = {"2027.02.23", "2027.02.24"}
FLAG = "--i-flash-a-known-build"
OK, CHUNK, LABEL, LABEL_BYTES = 0x2001, 0xF800, 0xBEBB300A, 20
PASSED, STATE, RECEIVED = 0xA06E02EE, 0xA06E0300, 0xA06E02E8
ALLOWED = {0x911C: (0, None), 0x9125: (1, 12), 0x9119: (2, -1), 0x9121: (0, None), 0x9122: (0, None)}
UPDATE = 0x9123
MIN_LEVEL = 80
RESULTS = Path(__file__).resolve().parent.parent / "results"


class Link:
    """The MTP link's wrap, sending only ``ALLOWED`` ops with their parameter counts, and 0x9123 once when armed."""

    def __init__(self, transport: camlink.PtpTransport) -> None:
        self.t, self.armed = transport, False

    def op(self, code: int, params: list[int], send: bytes | None = None) -> tuple[int, list[int]]:
        """Send one op; refuse any other op, parameter count or data phase before it reaches the cable."""
        if code == UPDATE and self.armed and not params and send is None:
            self.armed = False
        elif code not in ALLOWED or len(params) != ALLOWED[code][0] or (send is None) != (ALLOWED[code][1] is None):
            raise PermissionError(f"op 0x{code:04X} {params} is not allowed here")
        with self.t.lock:
            answer, rparams, _ = self.t.wrap.request(code, params, send=send, limit=64)
        return answer, rparams

    def word(self, address: int, size: int = 4) -> int:
        """Read a camera word with peek (uncached view)."""
        return int.from_bytes(self.t.peek(address - (address & 1), 4)[:size], "little")


def label(link: Link) -> str:
    """The build label the Firmware screen shows (YYYY.MM.DD)."""
    text = link.t.peek(LABEL, LABEL_BYTES).decode("utf-16-le", "replace")
    m = re.search(r"\d{4}\.\d{2}\.\d{2}", text)
    return m[0] if m else text


def connect() -> Link:
    """Open the camera in USB mode MTP."""
    allow = camshell.AllowList.load(fileio.read_json(catalogue.locate().checkout().cam_allow))
    t = camlink.connect(allow, "mtp")
    assert t is not None
    return Link(t)


def main(argv: list[str]) -> int:
    """Run probe or write."""
    if argv[:1] == ["probe"] and len(argv) == 1:
        link = connect()
        try:
            lab = label(link)
            print("label", lab)
            if lab not in SOURCES:  # an op the MTP list lacks can stall both bulk endpoints until a replug
                print(f"refused: the camera runs {lab!r}, a build without the MTP update ops")
                return 2
            code, params = link.op(0x911C, [])
            print(f"0x911C 0x{code:04X} {params}")
            return 0 if code == OK else 1
        finally:
            link.t.close()
    if len(argv) != 4 or argv[0] != "write" or argv[3] != FLAG:
        print(__doc__)
        return 2
    name, image = argv[1], Path(argv[2]).read_bytes()
    sha = hashlib.sha256(image).hexdigest()
    RESULTS.mkdir(exist_ok=True)
    log = RESULTS / f"{name}.jsonl"

    def note(step: str, **data: Any) -> None:
        line = json.dumps({"t": round(time.time(), 1), "step": step, **data})
        with log.open("a") as fh:
            fh.write(line + "\n")
        print(line, flush=True)

    note("start", image=argv[2], sha256=sha)
    if sha not in KNOWN:
        note("refused", why="the image is not a known build")
        return 2
    link = connect()
    try:
        lab = label(link)
        level_text = link.t.shell("pwr level")
        src_text = link.t.shell("pwr get_src")
        note("camera", label=lab, level=level_text.strip(), src=src_text.strip(), image_build=KNOWN[sha])
        if lab not in SOURCES:
            note("refused", why=f"the camera runs {lab!r}, a build without the MTP update ops")
            return 2
        lv = re.search(r"Level\s*:\s*([0-9A-Fa-f]+)", level_text)
        src = re.search(r"src\s*:\s*([0-9A-Fa-f]+)", src_text)
        if (not src or int(src[1], 16) == 0x200) and (not lv or int(lv[1], 16) < MIN_LEVEL):
            note("refused", why=f"battery below {MIN_LEVEL} %")
            return 2
        note("0x911C", answer=hex(link.op(0x911C, [])[0]))
        info = struct.pack("<IHHI", 0x80000001, 0xB001, 0, len(image))
        note("0x9125", answer=hex(link.op(0x9125, [0x80000001], info)[0]))
        t0 = time.monotonic()
        for off in range(0, len(image), CHUNK):
            part = image[off:off + CHUNK]
            code, _ = link.op(0x9119, [off, len(part)], part)
            if code != OK:
                note("0x9119 refused", offset=off, answer=hex(code), received=link.word(RECEIVED))
                return 1
        note("upload", chunks=-(-len(image) // CHUNK), s=round(time.monotonic() - t0, 1))
        note("0x9121", answer=hex(link.op(0x9121, [])[0]))
        passed, t0 = 0, time.monotonic()
        while time.monotonic() - t0 < 180:
            code, params = link.op(0x9122, [])
            passed, state = link.word(PASSED, 2), link.word(STATE)
            note("poll", answer=hex(code), params=params, passed=passed, state=state)
            if passed == 1 or (params and params[0] in (3, 4)):
                break
            time.sleep(1)
        if passed != 1:
            note("refused", why="the camera's check did not pass: nothing is written")
            return 1
        link.armed = True
        code, params = link.op(UPDATE, [])
        note("0x9123", answer=hex(code), params=params)
        if code != OK:
            return 1
        t0 = time.monotonic()
        while time.monotonic() - t0 < 900:
            try:
                code, params = link.op(0x9122, [])
            except Exception as error:  # the camera leaves USB when the update takes over
                note("no answer", s=round(time.monotonic() - t0, 1), error=str(error))
                break
            note("poll after 0x9123", s=round(time.monotonic() - t0, 1), answer=hex(code), params=params)
            time.sleep(1)
    finally:
        try:
            link.t.close()
        except Exception as error:
            note("close", error=str(error))
    note("end")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
