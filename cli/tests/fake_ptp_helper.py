"""A stand-in for ptp_helper.swift in stdio mode, for test_macptp.py: the frames of the real helper, a made-up camera.

    python fake_ptp_helper.py [fail MESSAGE | old]

With old, its hello does not say that it answers request 0 (a helper from before tethering).

The camera's memory holds an op list with peek and live, one word at 0xBE421020, and a card with one folder and two
files. Shell lines (0x902B sub-op 15 with the line as data, then 0x902A sub-op 47) answer "Level : 00000064" for
`pwr level` and echo the line otherwise. A photo (`ui key skey 257 1`) adds P3.JPG (3000 bytes) as handle 5 and
an ObjectAdded event for it, and, as the camera does over MTP, leaves GetObjectHandles as it was at the start.
SendObjectInfo and SendObject add a file to the card's root, and DeleteObject removes one. Every request is logged to
stderr as "op params".
"""

from __future__ import annotations

import json
import struct
import sys

LIST_ROOT, ROOT, NODE1, NODE2 = 0xA06DFC74, 0xA06DECD8, 0x606E0000, 0x606E0020
WORDS = {LIST_ROOT: ROOT, ROOT + 12: NODE1, NODE1 + 0x40000000: 0x9484, NODE1 + 0x4000000C: NODE2,
         NODE2 + 0x40000000: 0x9487, NODE2 + 0x4000000C: 0, 0xBE421020: 0x12345678}


def ptp_string(text: str) -> bytes:
    units = (text + "\0").encode("utf-16-le")
    return bytes([len(units) // 2]) + units


def info(fmt: int, size: int, parent: int, name: str) -> bytes:
    head = struct.pack("<IHHI", 0x10001, fmt, 0, size) + bytes(26) + struct.pack("<IHII", parent, 0, 0, 0)
    return head + ptp_string(name)


OBJECTS = {1: info(0x3001, 0, 0, "DCIM"), 2: info(0x3001, 0, 1, "100OLYMP"), 3: info(0x3801, 5000, 2, "P1.JPG"),
           4: info(0x300D, 0, 2, "P2.MOV")}
DATA = {3: bytes(range(256)) * 19 + bytes(136)}


def frame(code: int, params: list[int], data: bytes = b"") -> None:
    body = struct.pack(f"<HH{len(params)}I", code, len(params), *params) + data
    sys.stdout.buffer.write(struct.pack("<I", len(body)) + body)
    sys.stdout.buffer.flush()


def main() -> None:
    if sys.argv[1:2] == ["fail"]:
        frame(0, [], sys.argv[2].encode())
        return
    hello = {"product": 303, "name": "E-PM2"} | ({} if sys.argv[1:2] == ["old"] else {"events": True})
    frame(0x2001, [], json.dumps(hello).encode())
    captured, events = b"", b""
    sent: tuple[int, int] | None = None  # the handle and size that SendObjectInfo announced
    last = 5  # the last handle given out: a new object gets the next
    while True:
        head = sys.stdin.buffer.read(4)
        if len(head) < 4:
            return
        body = sys.stdin.buffer.read(struct.unpack("<I", head)[0])
        code, n = struct.unpack_from("<HH", body)
        params = list(struct.unpack_from(f"<{n}I", body, 4))
        out = body[4 + 4 * n :]
        print(f"{code:04x} {params}", file=sys.stderr, flush=True)
        if code == 0:  # the helper's own: what it heard
            frame(0x2001, [], json.dumps({"events": events.hex(), "items": []}).encode())
            events = b""
        elif code == 0x9484:
            address, length = params
            data = struct.pack("<I", WORDS.get(address, 0)).ljust(length, b"\0")[:length] if length <= 4 else bytes(length)
            frame(0x2001, [], data)
        elif code == 0x9487:
            frame(0x2001, [])
        elif code == 0x902B:
            line = out.decode()
            if line == "ui key skey 257 1":
                OBJECTS[5], DATA[5] = info(0x3801, 3000, 2, "P3.JPG"), b"\xff\xd8" + bytes(2996) + b"\xff\xd9"
                events += struct.pack("<IHHII", 16, 4, 0x4002, 0, 5)
            captured = (b"Level : 00000064\n" if line == "pwr level" else out + b"\n") + b"\0"
            frame(0x2001, [0])
        elif code == 0x902A:
            frame(0x2001, [], captured)
        elif code == 0x1004:
            frame(0x2001, [], struct.pack("<II", 1, 0x10001))
        elif code == 0x1005:
            frame(0x2001, [], struct.pack("<HHHQQ", 4, 2, 0, 32 << 30, 1 << 30) + bytes(8))
        elif code == 0x1007:  # folder 0: every object; 0xFFFFFFFF: the root only
            every = [h for h in [1, 2, 3, 4, *range(6, 20)] if h in OBJECTS]
            parent = {0xFFFFFFFF: 0, 0: None}.get(params[2], params[2])  # the root, every object, or a folder's
            handles = [h for h in every if parent is None or struct.unpack_from("<I", OBJECTS[h], 38)[0] == parent]
            frame(0x2001, [], struct.pack(f"<{len(handles) + 1}I", len(handles), *handles))
        elif code == 0x1008:
            frame(0x2001, [], OBJECTS[params[0]]) if params[0] in OBJECTS else frame(0x2009, [])
        elif code == 0x101B:
            handle, offset, most = params
            frame(0x2001, [], DATA[handle][offset : offset + min(most, 1024)])
        elif code == 0x100C:  # SendObjectInfo: the dataset's size and name (offset 8 and 52)
            size = struct.unpack_from("<I", out, 8)[0]
            name = out[53 : 53 + 2 * out[52]].decode("utf-16-le").rstrip("\0")
            last += 1
            folder = 0 if params[1] == 0xFFFFFFFF else params[1]
            OBJECTS[last], sent = info(0x3000, size, folder, name), (last, size)
            frame(0x2001, [params[0], 0, last])
        elif code == 0x100D:
            if sent is None or len(out) != sent[1]:
                frame(0x2006, [])  # Parameter not supported: no SendObjectInfo before, or the wrong size
            else:
                DATA[sent[0]], sent = out, None
                frame(0x2001, [])
        elif code == 0x100B:
            OBJECTS.pop(params[0], None)
            DATA.pop(params[0], None)
            frame(0x2001, [])
        else:
            frame(0x2005, [])


if __name__ == "__main__":
    main()
