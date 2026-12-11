"""peekcam.py: read camera memory over USB with the RAM test's peek (op 0x9124 after the blob is loaded).

Research code for the RAM test of experiments/2026-12-11-usb-live-view (NOTES.md section 4). Camera in USB mode
Storage, the card's disk ejected, and EPM2RAM.BIN loaded with `epm2mod camera run load.txt --allow-ram-write BLOB`.

    uv run python experiments/2026-12-11-usb-live-view/scripts/peekcam.py verify BLOB
    uv run python experiments/2026-12-11-usb-live-view/scripts/peekcam.py read ADDRESS LENGTH OUT.bin
    uv run python experiments/2026-12-11-usb-live-view/scripts/peekcam.py page OUT.png [--times N]
    uv run python experiments/2026-12-11-usb-live-view/scripts/peekcam.py --self-test

verify: reads the 512 loaded bytes back (0xBF092180) and compares them with BLOB. Run it first: a mismatch means
the card's EPM2RAM.BIN is not BLOB; switch the camera off and on before anything else.
read: one peek. page: reads the word 0xA0505F40 (the shown video page's address), reads that page if it is one of
the two video pages, decodes 720 x 480 packed YUYV to OUT.png, and with --times N reads it N times and prints the
rate. Only peek (0x9124), OpenSession and CloseSession are sent; peek answers 0x201D for an odd address, one outside
0x80000000-0xBFFFFFFF or a length over 2 MiB, and this script refuses those before sending.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import time

PEEK = 0x9124
LOADED = 0xBF092180  # the blob in overlay B, uncached view
SHOWN = 0xA0505F40  # word 0: the shown video page's address (screen-grab NOTES section 6)
PAGES = (0xBD73E000, 0xBD8BE000)
PAGE, LINE, W, H = 0x180000, 2048, 720, 480
MAXLEN = 0x200000


def check(address: int, length: int) -> None:
    """Refuse what the camera's peek refuses, before anything is sent."""
    if address & 1 or address & 0xC0000000 != 0x80000000 or not 0 < length <= MAXLEN:
        raise SystemExit(f"refused: 0x{address:08x}, {length} bytes (even, 0x80000000-0xBFFFFFFF, 1 B to 2 MiB)")
    if address + length > 0xC0000000:
        raise SystemExit(f"refused: 0x{address:08x} + {length} runs past 0xC0000000")


def peek(wrap, address: int, length: int) -> bytes:  # type: ignore[no-untyped-def]
    """One peek through the SCSI wrapper: command, data header, data, response (camshell.Wrap's CDBs)."""
    check(address, length)
    head = struct.pack("<IHHI", 20, 1, PEEK, wrap.tid) + struct.pack("<II", address, length)
    wrap.scsi(0, True, head)
    size = struct.unpack_from("<I", wrap.scsi(4, False, length=64), 12)[0]
    data = wrap.scsi(2, False, length=size)[12:] if size > 12 else b""
    code = struct.unpack_from("<H", wrap.scsi(3, False, length=64), 6)[0]
    wrap.tid += 1
    if code != 0x2001 or len(data) != length:
        raise SystemExit(f"peek 0x{address:08x} {length}: response 0x{code:04x}, {len(data)} bytes")
    return data


def yuyv_png(raw: bytes, out: str) -> None:
    """Write the 720 x 480 packed YUYV picture at the top left of a 1024 x 768 page as a PNG (full-range BT.601)."""
    import numpy as np
    from PIL import Image

    a = np.frombuffer(raw, np.uint8, LINE * H).reshape(H, LINE)[:, : W * 2].astype(np.float32)
    y, u, v = a[:, 0::2], np.repeat(a[:, 1::4], 2, 1) - 128, np.repeat(a[:, 3::4], 2, 1) - 128
    rgb = np.stack([y + 1.402 * v, y - 0.344 * u - 0.714 * v, y + 1.772 * u], -1)
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(out)


def self_test() -> int:
    """The address rule and the decoder on made-up input; exit status 0 = pass."""
    for bad in ((0xBE421021, 4), (0x7E421020, 4), (0xBE421020, 0), (0xBE421020, MAXLEN + 2), (0xBFFFFFF0, 0x20)):
        try:
            check(*bad)
        except SystemExit:
            continue
        print("FAIL: accepted", bad)
        return 1
    check(0xBD73E000, PAGE)
    import tempfile

    gray = bytes([128, 128] * (LINE // 2) * 768)
    with tempfile.TemporaryDirectory() as d:
        yuyv_png(gray, d + "/g.png")
        from PIL import Image

        px = Image.open(d + "/g.png").getpixel((10, 10))
    print("ok" if px == (128, 128, 128) else f"FAIL: gray decodes to {px}")
    return 0 if px == (128, 128, 128) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("action", nargs="?", choices=("verify", "read", "page"))
    ap.add_argument("args", nargs="*")
    ap.add_argument("--times", type=int, default=1)
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    sys.path.insert(0, "cli/src")
    from epm2mod import camshell

    session, close = camshell.open_camera()
    try:
        wrap = session.wrap
        if a.action == "verify":
            blob = open(a.args[0], "rb").read()
            got = peek(wrap, LOADED, len(blob))
            same = got == blob
            print(f"loaded bytes {'EQUAL' if same else 'DIFFER from'} {a.args[0]} "
                  f"(sha256 {hashlib.sha256(got).hexdigest()})")
            return 0 if same else 1
        if a.action == "read":
            address, length, out = int(a.args[0], 16), int(a.args[1], 0), a.args[2]
            open(out, "wb").write(peek(wrap, address, length))
            print(f"wrote {out}")
            return 0
        shown = struct.unpack("<I", peek(wrap, SHOWN, 4))[0]
        page = shown | 0x80000000 if (shown | 0x80000000) in PAGES else PAGES[0]
        print(f"word 0x{SHOWN:08x} = 0x{shown:08x}; reading page 0x{page:08x}")
        t0 = time.monotonic()
        for _ in range(a.times):
            raw = peek(wrap, page, LINE * H)
        dt = time.monotonic() - t0
        print(f"{a.times} reads of {LINE * H} B in {dt:.2f} s: {a.times / dt:.1f} per second, "
              f"{a.times * LINE * H / dt / 1e6:.1f} MB/s")
        yuyv_png(raw, a.args[0])
        print(f"wrote {a.args[0]}")
        return 0
    finally:
        close()


if __name__ == "__main__":
    sys.exit(main())
