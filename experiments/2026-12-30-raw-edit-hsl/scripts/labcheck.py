"""Run the prototype hsl.s in the emulator: which table each development of RAW Data Edit uses.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/labcheck.py IMAGE.BIN WORK

IMAGE.BIN: webcam-19 or later. WORK: a scratch folder outside the repository. The code goes into the RAM of the emulated
camera after its start. The image hardware does not run: the check compares the numbers that the firmware prepares for it.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (HERE, ROOT / "gen", ROOT / "emulator", ROOT / "cli" / "tests", ROOT / "cli" / "tests" / "features"):
    sys.path.insert(0, str(p))
import common as C  # noqa: E402
import hsl  # noqa: E402
import tables as T  # noqa: E402
from featurelab import Lab  # noqa: E402
from test_raw_art_bkt import playback  # noqa: E402

RAM = 0xBE4F6800  # the uncached view of 0x7E4F6800
SYMS = {
    "TABLE": RAM, "DESC": RAM + 3028, "TAKE": RAM + 3080, "SERIAL": RAM + 3084, "VALUES": RAM + 3088,
    "SELECTOR": 0x7E56E661, "BUILDER": 0x7E56E186, "LOADER": 0x7E94216B, "PRMGET": 0x7E457C75, "COUNTER": 0x602AF338,
    "FLAT": 0x7E769BC4, "TAG1": 0x5F01, "TAG2": 0x5F11,
}  # fmt: skip
SITE, USE, EARLY, LATE = 0x7E56B932, 0x7E941E72, 0x7E880F76, 0x7E4F7600


def data() -> str:
    """The constants of hsl.s, from hsl.py."""
    out = []
    w = np.rint(6 * hsl.weights()).astype(int)
    for row in w:
        a, *b = np.flatnonzero(row)
        if b and (int(a), b[0]) == (0, 7):
            a, b = 7, [0]  # from magenta to red
        share = row[b[0]] if b else 0
        out.append(int(a) | (int(b[0]) if b else 0) << 3 | (share - 1 if share else 0) << 6)
    plus, minus = hsl.records(np.zeros((8, 3)))
    t = T.encode([plus, minus] + [None] * 10, 3)
    curves = T.decode(t)["recs"][0]["curves"]
    word = lambda c, k: int(curves[c, k, 0]) << 8 | int(curves[c, k, 1]) & 255  # noqa: E731
    ints = lambda x: ",".join(map(str, x))  # noqa: E731
    return "\n".join((
        "HEAD: .byte " + ints(t[:28]), "MINUS: .byte " + ints(t[28 + 12:28 + 20]),
        "WIDE: .long " + ints(word(2, k) | word(3, k) << 16 for k in range(9)),
        "NARROW: .short " + ints(word(4, k) for k in range(3)), "NODES: .byte " + ints(out),
    ))  # fmt: skip


def assemble(work: Path) -> dict[int, bytes]:
    """The prototype's bytes by address."""
    asm = (HERE / "hsl.s").read_text() % {"data": data()}
    places = [(".site", SITE), (".use", USE), (".early", EARLY), (".text", LATE)]
    _, section = C.link_asm(str(work), "hsl", asm, places, LATE, SYMS.items())
    out = {at: section(name) for name, at in places}
    print("code and constants: %d B in segment 1 (limit 138), %d B late" % (len(out[EARLY]), len(out[LATE])))
    assert len(out[EARLY]) <= 138 and len(out[USE]) == 10 and len(out[SITE]) == 12, {hex(k): len(v) for k, v in out.items()}
    return out


STAGE_BLOCK, HARDWARE = 0x6050E08C, 0x9C000000
RAW = ROOT / "emulator" / "testraw" / "PB130001.ORF"
NATURAL, PORTRA, CUSTOM = 2, 100, {1: 509, 2: 510}  # the Picture Modes, and the settings with the mode of each slot
LOAD = "MENU RIGHT OK DOWN DOWN DOWN RIGHT" + " DOWN" * 9 + " RIGHT" + " DOWN" * 5 + " RIGHT DOWN OK"


class Run:
    """One emulated camera in RAW Data Edit, with the prototype or without."""

    def __init__(self, image: Path, work: Path, code: dict[int, bytes], modes=(NATURAL, NATURAL), films=False):
        self.lab = Lab(image, state=str(work / "p.json"), card=str(work / "card"), settled=True)
        lab = self.lab
        lab.ask("put", values={CUSTOM[1]: modes[0], CUSTOM[2]: modes[1]})
        if films:
            lab.key(LOAD)
            lab.ask("run", ms=1000)
            lab.key("MENU MENU", 1500)
        playback(lab, None)
        for at, new in code.items():
            lab.ask("poke", at=at, bytes=list(new))
        for name, at in (("site", SITE), ("build", SYMS["BUILDER"])):
            lab.ask("watch", at=at, name=name)
        self.cursor = 3

    def word(self, at: int) -> int:
        return int(struct.unpack("<I", self.peek(at, 4))[0])

    def peek(self, at: int, n: int) -> bytes:
        return bytes(self.lab.ask("peek", at=at, n=n))

    def place(self, slot: int) -> int:
        """Where the settings store has the array of a slot."""
        return self.word(0x603A0E38 + 8 * (SYMS[f"TAG{slot}"] >> 4) + 4)

    def values(self, slot: int, v) -> None:
        """Store the 24 values of a slot."""
        self.lab.ask("poke", at=self.place(slot), bytes=[int(x) & 255 for x in np.ravel(v)])

    def develop(self, row: int, save=True) -> list[dict]:
        """Develop with a row of RAW Data Edit; what the stage block holds after the preview and after the save."""
        while self.cursor > row:
            self.lab.key("UP")
            self.cursor -= 1
        out = []
        for ms in (8000, 15000)[: 1 + save]:
            self.lab.ask("events")
            self.lab.key("OK", ms)
            names = [e[0] for e in self.lab.ask("events")]
            block = self.peek(STAGE_BLOCK, 0x400)
            at = struct.unpack_from("<I", block, 884)[0] - 336
            out.append({
                "stages": names.count("site"), "builds": names.count("build"), "at": at, "block": block[568:924],
                "table": self.peek(at, T.TABLE_BYTES), "mask": struct.unpack_from("<I", block, 856)[0],
                "curves": self.peek(HARDWARE + 0x6400, 0x1400),
            })  # fmt: skip
        return out


def with_edit(table: bytes, values) -> bytes:
    """A table with the two records of an edit in its first two records that are off, as hsl.py makes them."""
    out, mask = bytearray(table), struct.unpack_from("<H", table, T.MASK_AT)[0]
    for r in hsl.records(values):
        i = next(i for i in range(12) if not mask >> i & 1)
        one = T.encode([None] * i + [r] + [None] * (11 - i), 0)
        g, j = divmod(i, 6)
        a = T.GROUP[g]
        for at, n in ((28 * i, 28), *((a[k] + 64 * j, 64) for k in (0, 1)), *((a[k] + 32 * j, 32) for k in (2, 3, 4))):
            out[at : at + n] = one[at : at + n]
        mask |= 1 << i
    struct.pack_into("<H", out, T.MASK_AT, mask)
    return bytes(out)


def main(image: Path, work: Path) -> None:
    """The cases of NOTES.md section 3."""
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(RAW, photos)
    pack = work / "card" / "EPM2LOOK.BIN"
    films = [sys.executable, "-m", "epm2mod", "films", "set", "-o", str(pack), "--film=ART1=portra-400"]
    subprocess.run(films, check=True, capture_output=True)
    subprocess.run([str(ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    code = assemble(work)
    rng = np.random.default_rng(3)
    one, two = rng.integers(-5, 6, (2, 8, 3))

    def check(name, ok, note=""):
        print("%-4s %s %s" % ("ok" if ok else "FAIL", name, note), flush=True)
        failed.append(name) if not ok else None

    failed: list[str] = []
    for mode, name in ((NATURAL, "Natural"), (PORTRA, "film simulation")):
        plain = Run(image, work, {}, (mode, mode), mode == PORTRA)
        stock = plain.develop(1)
        print("     %s: Olympus's table at %#x, mask %#x, %d records free" % (name, stock[0]["at"], stock[0]["mask"], 12 - bin(stock[0]["mask"]).count("1")))
        zero = Run(image, work, code, (mode, mode), mode == PORTRA).develop(1)
        same = all(a[k] == b[k] for a, b in zip(stock, zero) for k in ("block", "table", "curves", "stages", "builds"))
        check(name + ": all values 0 = the same stage block, table, curves and builds as without the patch", same)
        run = Run(image, work, code, (mode, mode), mode == PORTRA)
        run.values(1, one)
        run.values(2, two)
        got = run.develop(1)
        want = with_edit(stock[0]["table"], one)
        for x, what in zip(got, ("preview", "JPEG")):
            bad = [i for i in range(T.TABLE_BYTES) if x["table"][i] != want[i]]
            check(f"{name}: Custom1, {what}: its table is Olympus's plus the two records", not bad and x["at"] == RAM, f"{bad[:6]} mask {x['mask']:#x}")
            check(f"{name}: Custom1, {what}: the curves in the hardware's memory are the table's", in_hardware(x["curves"], want))
        run = Run(image, work, code, (mode, mode), mode == PORTRA)
        run.values(1, one)
        run.values(2, two)
        x = run.develop(2, save=False)[0]
        check(name + ": Custom2 has its own values", x["table"] == with_edit(stock[0]["table"], two))
        run.lab.key("MENU", 1500)
        run.cursor = 2
        x = run.develop(0, save=False)[0]
        check(name + ": [Current] after it has Olympus's table again", x["at"] != RAM and x["builds"] > 0, "at %#x" % x["at"])
    run = Run(image, work, {})
    run.lab.ask("poke", at=RAM - 0x40000000, bytes=[0xA5] * 10240)
    run.values(1, one)
    run.values(2, two)
    run.develop(1)
    for keys in ("MENU MENU MENU", "S1 S2", "MENU RIGHT RIGHT MENU", "PLAY PLAY"):
        run.lab.key(keys, 1500)
    check("webcam-19 itself writes nothing to 0x7E4F6800-0x7E4F9000", set(run.peek(RAM - 0x40000000, 10240)) == {0xA5})
    run.lab.restart(work / "after.json")
    kept = [run.peek(run.place(slot), 24) == bytes(int(x) & 255 for x in np.ravel(v)) for slot, v in ((1, one), (2, two))]
    check("the 48 values are there after off and on", all(kept))
    print("FAILED: " + ", ".join(failed) if failed else "all passed")
    sys.exit(bool(failed))


def in_hardware(got: bytes, table: bytes) -> bool:
    """The ten arrays that 0x7E5501AF copies: (place from +0x6400, offset in the table, bytes of a point)."""
    arrays = (
        (0x000, 336, 4), (0x200, 1680, 4), (0x400, 720, 4), (0x600, 1104, 2), (0x800, 2064, 4),
        (0xA00, 2448, 2), (0xC00, 1296, 2), (0xE00, 2640, 2), (0x1000, 1488, 2), (0x1200, 2832, 2),
    )  # fmt: skip
    points = {4: "<96I", 2: "<96H"}
    return all(struct.unpack_from("<96I", got, a) == struct.unpack_from(points[n], table, b) for a, b, n in arrays)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
