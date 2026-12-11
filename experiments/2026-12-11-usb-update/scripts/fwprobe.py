"""Ask an E-PM2 in USB mode Storage whether its firmware-update PTP ops answer. Sends two read-only ops, nothing else.

    uv run --extra usb python experiments/2026-12-11-usb-update/scripts/fwprobe.py          # Linux
    sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync --extra usb python \
        experiments/2026-12-11-usb-update/scripts/fwprobe.py                               # macOS (eject the card first)

Steps: OpenSession (``epm2mod.camshell.open_camera``), 0x911C GetFirmwareUpdateMode (the handler only writes its
response: 0x2001 with parameter 1), 0x9120 GetVersions (reads a setting and builds strings; in the lab it answers
``OLYE101000000000-00001600-00000001``), CloseSession. See NOTES.md section 5.
"""

import struct
import sys

from epm2mod.camshell import open_camera

#: The only ops this script sends after OpenSession: each one reads (NOTES 1 and 2). Never add 0x9119, 0x9121-0x9123,
#: 0x9125 or 0x9117: they load or install firmware.
ALLOW = {0x911C: False, 0x9120: True}


def strings(data: bytes) -> list[str]:
    """Decode a GetVersions data phase: a u32 count, then PTP strings (a length byte, then UCS-2 with its NUL)."""
    count, o, out = struct.unpack_from("<I", data)[0], 4, []
    for _ in range(count):
        n = data[o]
        out.append(data[o + 1 : o + 1 + 2 * n].decode("utf-16-le").rstrip("\0"))
        o += 1 + 2 * n
    return out


def main() -> int:
    """Run the probe; print each op's answer."""
    session, close = open_camera()
    try:
        for op, receive in ALLOW.items():
            code, params, data = session.wrap.request(op, [], receive=receive)
            shown = strings(data) if receive and code == 0x2001 else data.hex()
            print(f"0x{op:04X} -> 0x{code:04X} params {params} {shown}")
    finally:
        close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
