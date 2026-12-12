"""fakecam.py CARD camera live ARGS...: run `epm2mod camera live` against a made-up camera, with no camera attached.

    python experiments/2026-12-11-usb-live-view/scripts/fakecam.py /tmp/card camera live --report r.json

stage1check.py --fake uses it, so the check script's own paths (start, signals, report, controls, card listing) run
on any computer. The camera is a ``camlink.Transport`` with the layout the camera showed (2026-12-11/12): the op
list, the battery, the media state, the GUI state word, the video page that changes, the pool table, the
recorder's limit, the framework heap with 60 video samples, and the ring at 0xA52B2400. While it records, a thread
writes an H.264 stream (libx264 through PyAV, 640 x 360, access unit delimiters, GOP 15) at 29.97 fps into the ring
and its samples. The movie button, and `mov exec 1` and `2`, start and stop the recording and make a 0-byte MOV in CARD/DCIM/100OLYMP; a photo
ends the recording, writes a JPEG and an ORF there and ignores the movie button for LOCKOUT seconds. The PTP object
operations answer from CARD as it is now (the real camera's list over MTP holds only the files of the connection).
Research code.
"""

from __future__ import annotations

import io
import struct
import sys
import threading
import time
from pathlib import Path

from epm2mod import camh264, camlink, camlive, camshell, cli

LOCKOUT = 1.2
#: After the first end, the seconds before MOV_TASK waits for the second (camera movx4: the first end was done at
#: once after its answer).
ENDING = 0.1
#: How long each `mov exec` line takes to answer: the first end, the second end, a start (camera runseg, df8e5b3e:
#: the three took 1.50-1.53 s together; split as the owner's camera log read them, 0.6 / 0.5 / 0.3 s, and the rest
#: are the waits between).
ANSWER = {"first end": 0.6, "second end": 0.5, "start": 0.3}
SAMPLES = 0xA07E3144
HEAP_LO = 0x607E0000
RING = 0xA52B2400


def stream(frames: int = 60) -> list[bytes]:
    """Access units of a short H.264 stream that starts with an IDR every 15 frames."""
    import av
    from PIL import Image

    out = io.BytesIO()
    container = av.open(out, "w", format="h264")
    s = container.add_stream(
        "libx264", rate=30, options={"x264-params": "aud=1:bframes=0:keyint=15"}
    )
    s.width, s.height, s.pix_fmt = 640, 360, "yuv420p"
    for i in range(frames):
        frame = av.VideoFrame.from_image(
            Image.new("RGB", (640, 360), (i * 4 % 256, 100, 200))
        )
        for packet in s.encode(frame):
            container.mux(packet)
    for packet in s.encode(None):
        container.mux(packet)
    container.close()
    return [camh264.AUD + u for u in out.getvalue().split(camh264.AUD) if u]


class FakeCamera:
    """A ``camlink.Transport`` that records into a made-up ring (see the module text)."""

    def __init__(self, card: Path) -> None:
        self.root = card
        self.ids: dict[Path, int] = {}
        self.card = card / "DCIM" / "100OLYMP"
        self.card.mkdir(parents=True, exist_ok=True)
        self.mem: dict[int, int] = {}  # word address -> value
        self.blocks: dict[int, bytearray] = {
            RING: bytearray(camh264.RING_SPAN),
            SAMPLES: bytearray(60 * 0xF4),
        }
        for k in range(60):
            at = k * 0xF4
            struct.pack_into("<I", self.blocks[SAMPLES], at, camh264.SAMPLE_CLASS)
            struct.pack_into(
                "<I", self.blocks[SAMPLES], at + 0x70, camh264.SAMPLE_SECOND
            )
            struct.pack_into(
                "<I", self.blocks[SAMPLES], at + 0x5C, camh264.VIDEO_CAPACITY
            )
        heap = [
            1,
            1,
            0,
            0,
            0,
            0,
            SAMPLES - 0x40000000,
            SAMPLES - 0x40000000 + 60 * 0xF4,
        ] + [0] * 441
        self.blocks[camh264.HEAP] = bytearray(struct.pack("<449I", *heap))
        self.mem.update(
            {
                camh264.MEDIA_OVERRIDE: 0xFFFF,
                camh264.MEDIA_STATE: camh264.MEDIA_READY,
                camh264.LIMIT: 47850,
                camlink.WRITES_OFF_WORD: 0,
                camh264.RING_ENTRY: RING,
            }
        )
        self.units = stream()
        self.recording, self.number, self.at, self.page = False, 0, 0, 0
        self.busy_until = 0.0
        self.ended_at = -1e9
        #: True after a first end: MOV_TASK waits in 0x7E6C5758 (state 10) for the second (camera movx3).
        self.wants_second = False
        self.lock = threading.Lock()
        self.values = {2: 0, 43: 3, 9: 0}
        threading.Thread(target=self.encoder, daemon=True).start()

    def encoder(self) -> None:
        """Write one access unit every frame time while recording."""
        start = time.monotonic()
        while True:
            start += camh264.PERIOD
            time.sleep(max(0.0, start - time.monotonic()))
            with self.lock:
                if not self.recording:
                    continue
                unit = self.units[self.number % len(self.units)]
                self.number += 1
                if self.at + len(unit) > 0x2A0000:
                    self.at = 0
                self.blocks[RING][self.at : self.at + len(unit)] = unit
                sample = ((self.number - 1) % 60) * 0xF4
                struct.pack_into(
                    "<II", self.blocks[SAMPLES], sample + 0x50, self.number, 0
                )
                struct.pack_into(
                    "<I", self.blocks[SAMPLES], sample + 0x58, RING + self.at
                )
                struct.pack_into(
                    "<II", self.blocks[SAMPLES], sample + 0x64, len(unit) + 1, 1
                )
                self.at += len(unit)
                if self.mem[camlink.WRITES_OFF_WORD]:
                    self.mem[camlink.WRITES_OFF_WORD] += 1

    def peek(self, address: int, length: int) -> bytes:
        with self.lock:
            if address == camh264.MOV_CONTEXT:
                return struct.pack("<I", self.mov_function()).ljust(length, b"\0")
            if address == camh264.MOV_STATE:
                return struct.pack("<I", self.mov_state()).ljust(length, b"\0")
            if address == camh264.GUI_STATE:
                return struct.pack(
                    "<H", 0x2B00 if time.monotonic() < self.busy_until else 0x5100
                )
            if address in self.mem:
                return struct.pack("<I", self.mem[address]).ljust(length, b"\0")
            if address == camlive.PAGES[0]:
                self.page += 1
                return bytes([self.page & 0xFF]) * length
            for base, data in self.blocks.items():
                if base <= address < base + len(data):
                    return bytes(data[address - base : address - base + length]).ljust(
                        length, b"\0"
                    )
            return bytes(length)

    def mov_state(self) -> int:
        """MOV_TASK's state number: 6 recording; 10 for ``ENDING`` s after the first end and then until the second
        end; else 2 (ready)."""
        if self.recording:
            return 6
        return 10 if self.ending() or self.wants_second else 2

    def ending(self) -> bool:
        """True while the first end's wait (0x7E6C5542) runs."""
        return time.monotonic() - self.ended_at < ENDING

    def mov_function(self) -> int:
        """MOV_TASK's state function."""
        if self.mov_state() != 10:
            return 0x7E6C506C if self.recording else 0x7E6C48D0
        return camh264.MOV_ENDING if self.ending() else camh264.MOV_ENDED

    def live(self, parameter: int) -> int:
        with self.lock:
            self.mem[camlink.WRITES_OFF_WORD] = parameter >> 8
        return camlink.OK

    def has_op(self, code: int) -> bool:
        return code in (camlink.PEEK, camlink.LIVE)

    def shell(self, line: str) -> str:
        with self.lock:
            if line == "pwr level":
                return "Level : 00000064\n"
            if line.startswith("app Get_CameraInfo "):
                return f"value:{self.values.get(int(line.split()[2]), 0)}\n"
            if line.startswith("app Set_CameraInfo "):
                _, _, info, value = line.split()
                self.values[int(info)] = int(value)
                return ""
            if line in (
                "mov exec 1",
                "mov exec 2",
            ):  # the movie task's own start and stop (camera 2026-12-12)
                start = line.endswith("1")
                second = not start and self.mov_function() == camh264.MOV_ENDED
                self.lock.release()  # the camera's answer time; peeks still answer meanwhile
                try:
                    time.sleep(
                        ANSWER[
                            (
                                "start"
                                if start
                                else "second end" if second else "first end"
                            )
                        ]
                    )
                finally:
                    self.lock.acquire()
                if (start and self.mov_state() != 2) or (
                    not start and not self.recording and not second
                ):
                    # the camera drops the command (or a second end too early takes the first one's answer) and
                    # the shell line never answers (camera movx2, movx3)
                    self.lock.release()
                    try:
                        time.sleep(1e9)
                    finally:
                        self.lock.acquire()
                if second:
                    self.wants_second = False  # MOV_TASK goes back to state 2
                elif not start and self.recording:
                    self.ended_at, self.wants_second = time.monotonic(), True
                if start and not self.recording:
                    self.number = 0
                    n = len(list(self.card.glob("*.MOV"))) + 1
                    (self.card / f"P{n:07d}.MOV").write_bytes(b"")
                self.recording = start
                name = "START" if start else "END"
                return f"mov_dbg_exec \n 0000000{line[-1]}\nmov debug commands MOV_CMD_RECORD_{name}\n"
            if line == "mov through":
                return (
                    "ucStateThroughStart : 00000001\nucStateThroughNormal: 00000001\n"
                )
            if (
                line == "ui key skey 257 1"
            ):  # a photo ends the movie and keeps the camera busy
                self.recording = False
                self.busy_until = time.monotonic() + LOCKOUT
                n = len(list(self.card.glob("*.JPG"))) + 1
                (self.card / f"P{n:07d}.JPG").write_bytes(
                    b"\xff\xd8" + bytes(100000) + b"\xff\xd9"
                )
                (self.card / f"P{n:07d}.ORF").write_bytes(b"IIRO" + bytes(3000000))
                return ""
            if line == "ui key skey 4617 1" and time.monotonic() >= self.busy_until:
                self.recording = not self.recording
                if self.recording:
                    self.number = 0
                    n = len(list(self.card.glob("*.MOV"))) + 1
                    (self.card / f"P{n:07d}.MOV").write_bytes(b"")
            return "event = 00001209\nstate = 00000000\n"

    def read(self, code: int, params: list[int]) -> tuple[int, bytes]:
        """The PTP object operations over the files in the card folder (handles in the order first seen)."""
        for path in sorted(self.root.rglob("*")):
            if path.is_file():
                self.ids.setdefault(path, len(self.ids) + 1)
        paths = {h: p for p, h in self.ids.items() if p.exists()}
        if code == 0x1004:
            return camlink.OK, struct.pack("<II", 1, 0x10001)
        if code == 0x1005:
            import shutil

            free = shutil.disk_usage(self.root).free
            return camlink.OK, struct.pack("<HHHQQ", 4, 2, 0, 1 << 40, free) + bytes(8)
        if code == 0x1007:
            return camlink.OK, struct.pack(
                f"<{len(paths) + 1}I", len(paths), *sorted(paths)
            )
        if code == 0x1008:
            if params[0] not in paths:
                return 0x2009, b""
            path = paths[params[0]]
            units = (path.name + "\0").encode("utf-16-le")
            head = struct.pack(
                "<IHHI", 0x10001, 0x3801, 0, path.stat().st_size
            ) + bytes(26)
            return (
                camlink.OK,
                head
                + struct.pack("<IHII", 0, 0, 0, 0)
                + bytes([len(units) // 2])
                + units,
            )
        if code == 0x101B:
            handle, offset, most = params
            return camlink.OK, paths[handle].read_bytes()[offset : offset + most]
        return camlink.NOT_SUPPORTED, b""

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def close(self) -> None:
        with self.lock:
            self.mem[camlink.WRITES_OFF_WORD] = 0


if __name__ == "__main__":
    card = Path(sys.argv[1])
    camera = FakeCamera(card)
    camlink.open_link = lambda allow, transport="auto": camera  # type: ignore[assignment]

    def card_files(link: object) -> dict[str, object]:
        """The made-up card's files, as the PTP object list gives them."""
        import shutil

        files = {
            str(p.relative_to(card)): p.stat().st_size
            for p in sorted(card.rglob("*"))
            if p.is_file()
        }
        return {"free": shutil.disk_usage(card).free, "files": files}

    camlink.card_files = card_files  # type: ignore[assignment]
    camshell.open_camera = None  # type: ignore[assignment]  # nothing reaches a real camera
    sys.exit(cli.main(sys.argv[2:]))
