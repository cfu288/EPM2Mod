"""Develop a RAW with a new aspect ratio in the emulator, and read where the capture date is.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/lab.py IMAGE.BIN WORK

WORK: a scratch folder outside the repository. The script writes the row of an aspect code that no menu uses (8, which is 4608 x 3288) in
the size tables of the emulated camera, sets Custom1 to that code, and develops. The image hardware does not run: the script
reads the sizes that the firmware prepares for it and writes to the file.
"""

from __future__ import annotations

import base64
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in ("experiments/2026-12-30-raw-edit-hsl/scripts", "gen", "emulator", "cli/tests", "cli/tests/features"):
    sys.path.insert(0, str(ROOT / p))
import labcheck as L  # noqa: E402
from test_raw_colors import store  # noqa: E402

WIDTH, HEIGHT = 0x7E854044, 0x7E8541AC  # u16 [9 codes][20 columns]
SOURCE_W, SOURCE_H = 0x7E8544B0, 0x7E8544D4  # u16 [9 codes]
CODE, CUSTOM1_ASPECT = 8, 515
PLACES = {
    0x7E94470C: "resize", 0x7E714E4E: "jpeg L", 0x7E715071: "jpeg small", 0x7E713657: "engine L", 0x7E713CCE: "engine small",
    0x7E7130F7: "header", 0x7E719F20: "thumbnail", 0x7E718641: "preview JPEG", 0x7E941FB2: "exif", 0x7E70A446: "date",
}  # fmt: skip


def even(x: float, step: int = 8) -> int:
    """The nearest multiple of ``step``."""
    return round(x / step) * step


def columns(run: L.Run, ratio: float) -> tuple[list[int], list[int]]:
    """The widths of the code's row, with heights for ``ratio``; an empty column stays empty."""
    w = struct.unpack("<20H", run.peek(WIDTH + 40 * (CODE - 1), 40))
    h = struct.unpack("<20H", run.peek(HEIGHT + 40 * (CODE - 1), 40))
    return list(w), [even(a / ratio) if b else 0 for a, b in zip(w, h)]


def markers(jpeg: bytes) -> list[str]:
    """The JPEG's marker segments, with the size in SOF0."""
    out, i = [], 2
    while i < len(jpeg) - 9 and jpeg[i] == 0xFF:
        n = struct.unpack(">H", jpeg[i + 2 : i + 4])[0]
        size = "%d x %d" % struct.unpack(">HH", jpeg[i + 5 : i + 9])[::-1] if jpeg[i + 1] == 0xC0 else ""
        out.append(f"{jpeg[i + 1]:02X}:{n} {size}".strip())
        i += 2 + n
    return out


def exif(jpeg: bytes) -> dict[int, object]:
    """The size, thumbnail and date tags of the file's EXIF block."""
    t = jpeg[12:]
    order = "<" if t[:2] == b"II" else ">"
    out: dict[int, object] = {}

    def ifd(at: int) -> int:
        (n,) = struct.unpack_from(order + "H", t, at)
        for k in range(n):
            tag, kind, count, value = struct.unpack_from(order + "HHII", t, at + 2 + 12 * k)
            if kind == 3 and count == 1:
                (value,) = struct.unpack_from(order + "H", t, at + 10 + 12 * k)
            if tag in (0x132, 0x9003, 0x9004):
                out[tag] = t[value : value + count].decode("latin1")
            elif tag in (0x100, 0x101, 0xA002, 0xA003, 0x201, 0x202):
                out[tag] = value
            elif tag == 0x8769:
                ifd(value)
        return struct.unpack_from(order + "I", t, at + 2 + 12 * n)[0]

    after = ifd(struct.unpack_from(order + "I", t, 4)[0])
    if after:
        ifd(after)
    return out


def main(image: Path, work: Path) -> None:
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(L.RAW, photos)
    subprocess.run([str(ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    for name, code, ratio, glow in (
        ("stock 4:3", 1, 0, 0), ("stock 16:9", 3, 0, 0), ("65:24", CODE, 65 / 24, 0), ("21:9", CODE, 21 / 9, 0), ("65:24 halation", CODE, 65 / 24, 3),
    ):  # fmt: skip
        run = L.Run(image, work, {})
        lab = run.lab
        print("==", name)
        if ratio:
            w, h = columns(run, ratio)
            put = lambda at, v: lab.ask("poke", at=at, bytes=list(struct.pack(f"<{len(v)}H", *v)))  # noqa: E731
            put(HEIGHT + 40 * (CODE - 1), h)
            put(SOURCE_H + 2 * (CODE - 1), h[:1])
            print("   row", list(zip(w, h)), "source", [struct.unpack("<H", run.peek(a + 2 * (CODE - 1), 2))[0] for a in (SOURCE_W, SOURCE_H)])
        lab.ask("put", values={CUSTOM1_ASPECT: code, 293: 0})  # 293: else the first use after a reset clears the edits
        store(lab, 1, [0] * 25 + [glow, 0])
        for at, what in PLACES.items():
            lab.ask("watch", at=at, name=what)
        while run.cursor > 1:
            lab.key("UP")
            run.cursor -= 1
        for step, ms in (("preview", 8000), ("save", 15000)):
            lab.ask("events")
            lab.key("OK", ms)
            for e in lab.ask("events"):
                note = ""
                if e[0] == "header":
                    job = run.peek(e[3], 160)
                    take = struct.unpack_from("<I", job, 84)[0]
                    note = "size %d x %d code %d take %08X date %r packed %s aspect tag %s" % (
                        *struct.unpack_from("<HH", job, 132), struct.unpack_from("<H", job, 146)[0], take,
                        run.peek(take + 0x905, 20), run.peek(take + 0x3FA8, 20).hex(), run.peek(take + 0x1228, 10).hex())  # fmt: skip
                if e[0] == "resize":
                    note = " ".join(str(x) for x in struct.unpack("<16H", run.peek(e[3], 32)))
                print("  ", step, e[0], " ".join(f"{x:X}" for x in e[1:]), note)
            lab.ask("shot", file=str(work / f"{name.replace(':', '-').replace(' ', '-')}-{step}.png"))
        for f in lab.ask("files"):
            if f.endswith(".JPG"):
                jpeg = base64.b64decode(lab.ask("file", path=f))
                print("  ", f, len(jpeg), markers(jpeg), {hex(k): v for k, v in exif(jpeg).items()})
        lab.restart(work / "again.json")
        print("   setting 515 after a restart:", lab.ask("get", id=CUSTOM1_ASPECT))
        lab.process.kill()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
