"""Run each variant of the build raw-edit-probe-1 in the emulator and check what the firmware prepares for the image engine.

    uv run python experiments/2026-12-30-raw-edit-hsl/scripts/probecheck.py IMAGE.BIN WORK [MODE[:VARIANT,...]]

WORK: a scratch folder outside the repository, one for each run at a time. MODE: 2 Natural, 100 a film simulation (default:
both). The image hardware does not run, so nothing here shows a picture.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import labcheck as L  # noqa: E402  (it adds the emulator's folder to the path)
import camera_run  # noqa: E402  isort:skip
import emuenv  # noqa: E402  isort:skip

_spec = importlib.util.spec_from_file_location("probe", ROOT / "gen" / "raw-edit-probe" / "mkspec.py")
assert _spec and _spec.loader
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

PASSES = {0x7E722A83: "g1", 0x7E722B38: "g2", 0x7E722D82: "g3", 0x7E7230E3: "g4", 0x7E72328B: "g5", 0x7E7234B5: "g7",
          0x7E7235DC: "g8", 0x7E723683: "g9", 0x7E7236E0: "g ERROR", 0x7E721701: "s1", 0x7E7217AB: "s2", 0x7E7218C0: "s3",
          0x7E721A55: "s4 stock", 0x7E721B78: "s5", 0x7E721BEA: "s6", 0x7E721C47: "s ERROR", 0x7E723311: "g6 stock"}  # fmt: skip
#: As Olympus's Grainy Film and Soft Focus, which also run in the preview only: the JPEG is the preview's picture.
GRAIN = ["g1", "g2", "g3", "g3", "g3", "g4", "g4", "g5", "ADD", "g8", "g9"]
GLOW = ["s1", "s2", "s3", "ADD", "s5", "s6"]
VARIANT, BACK = 293, 0x7E948EEF
STANDARD, FILM = P.SYMS["STANDARD"], P.SYMS["FILM"]


def server(work: Path) -> Path:
    """A copy of the lab server whose `watch` also reads the adder's weights and the CPU."""
    s = (ROOT / "emulator" / "boot" / "lab-serve.mjs").read_text()
    old = "events.push([name, R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0, R[A1] >>> 0]);"
    assert old in s
    out = work / "serve.mjs"
    out.write_text(s.replace(old, old[:-3] + ", e.r32((R[A0] + 32) >>> 0) >>> 0, e.r32(0x8050) >>> 0]);"))
    return out


def tables(lab: L.Run) -> bytes:
    """The words of the firmware's tables that a development changes."""
    return b"".join(lab.peek(a, n) for a, n in ((STANDARD, 4), (FILM, 4), (P.STAR, 16), (P.SOFT, 84)))


def values(hsl, flags) -> np.ndarray:
    """The 8 x 3 values of a variant."""
    v = np.tile(hsl, (8, 1))
    if flags & 3 == P.EVERY_SECOND:
        v[1::2] *= -1
    if flags & 3 == P.BLUE:
        v[np.arange(8) != 5] = 0
    return v


def main() -> None:
    """One lab for each variant: the preview and the JPEG."""
    image, work = Path(sys.argv[1]), Path(sys.argv[2])
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(os.environ.get("RAW", L.RAW), photos)
    (work / "card" / "EPM2LOOK.BIN").write_bytes(camera_run.look_pack())
    subprocess.run([str(ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    command, copy = emuenv.tool_command, str(server(work))
    emuenv.tool_command = lambda tool, args=(): command(copy if tool == "lab-serve.mjs" else tool, args)
    wanted = sys.argv[3:] or ["2", "100", "extra"]
    failed = 0
    if "extra" in wanted:
        wanted.remove("extra")
        failed = extra(image, work)
    for item in wanted:
        mode, _, some = item.partition(":")
        mode = int(mode)
        stock: list[dict] = []
        for n in sorted({0, *(int(x) for x in some.split(","))}) if some else range(len(P.VARIANTS) + 1):
            hsl, flags, grain, halo = P.VARIANTS[n - 1] if n else ((0, 0, 0), 0, 0, 0)
            run = L.Run(image, work, {}, (mode, mode), mode == 100)
            before = tables(run)
            run.lab.ask("put", values={VARIANT: n})
            for at, name in PASSES.items():
                run.lab.ask("watch", at=at, name=name)
            run.lab.ask("watch", at=0x7E722610, name="ADD")
            run.lab.ask("watch", at=BACK, name="result")
            run.lab.ask("watch", at=0x7E7293DE, name="new")  # a picture buffer of the art effects
            run.lab.ask("watch", at=0x7E7294D2, name="free")
            got = develop(run)
            bad = []
            for x, y, preview in zip(got, stock, (True, False)):
                want = L.with_edit(y["used"], values(hsl, flags)) if any(hsl) else y["used"]
                if flags & P.NATURAL:
                    want = run.peek(0x7E76C3C8, L.T.TABLE_BYTES)  # Natural's table in the firmware
                if x["used"] != want:
                    bad.append("table")
                mask = struct.unpack_from("<H", want, L.T.MASK_AT)[0]
                if mask and not L.in_hardware(x["curves"], want):  # with no record the firmware copies no curve
                    bad.append("curves")
                chain = (GRAIN * bool(flags & P.GRAIN) + GLOW * bool(flags & P.HALO)) * preview
                if [e[0] for e in x["chain"]] != chain:
                    bad.append("passes %s" % [e[0] for e in x["chain"]])
                weights = [256 | w << 16 for w, f in ((grain, P.GRAIN), (halo, P.HALO)) if flags & f and preview]
                if [e[5] for e in x["chain"] if e[0] == "ADD"] != weights:
                    bad.append("weights %s" % [hex(e[5]) for e in x["chain"] if e[0] == "ADD"])
                if x["result"] != y["result"]:
                    bad.append("result %s, stock %s" % (x["result"], y["result"]))
                if x["buffers"][0] != x["buffers"][1]:
                    bad.append("%d buffers taken, %d given back" % x["buffers"])
            if not n:
                stock = got
            if tables(run) != before:
                bad.append("the tables are not back")
            failed += bool(bad)
            print("%-4s mode %d variant %2d %s sum %s result %s buffers %s %s" % (
                "FAIL" if bad else "ok", mode, n, (hsl, flags, grain, halo),
                " ".join("%08X" % (sum(struct.unpack("<757I", x["used"])) & 0xFFFFFFFF) for x in got), [x["result"][0] for x in got], [x["buffers"] for x in got], "; ".join(bad)), flush=True)  # fmt: skip
            run.lab.process.kill()
    sys.exit(bool(failed))


def extra(image: Path, work: Path) -> int:
    """The glow on a made-up picture, [Current] with a variant chosen, a value that is no variant, and the log of variant 19."""
    failed = 0

    def check(name: str, ok: bool, note: object = "") -> None:
        nonlocal failed
        failed += not ok
        print("%-4s %s %s" % ("ok" if ok else "FAIL", name, note), flush=True)

    run = L.Run(image, work, {}, (100, 100), True)
    # SWAPS in the code: {address, the word for the development, Olympus's word}
    code = run.peek(0x7E9BA8A4, 2900)
    glow = struct.unpack_from("<I", code, code.index(struct.pack("<I", P.SOFT + 0x20)) + 4)[0]
    state, size = 0x7E4F8700, 0x7E4F8780
    rng = np.random.default_rng(1)
    pixels = rng.integers(0, 256, (120 * 160 * 2,), dtype=np.uint8)
    at = 0x60700000  # this run only: memory of the picture heap
    for a, new in ((at, pixels.tobytes()), (state + 24, struct.pack("<I", at)), (state + 32, struct.pack("<I", size)),
                   (size, struct.pack("<HH", 160, 120)), (P.SYMS["EDIT"], bytes([0, 0, 0, P.HALO | P.TINT]))):  # fmt: skip
        run.lab.ask("poke", at=a, bytes=list(new))
    out = run.lab.ask("piece", at=glow, to=P.ENLARGE, regs={4: 0x1111, 5: state, 2: 7, 3: 8, 6: 9, 7: 10})
    s = np.maximum(pixels.reshape(-1, 4)[:, [0, 2]].astype(int) - P.THRESHOLD, 0).sum(1)
    want = np.stack([s, 128 - (7 * s >> 4), s, 128 + (3 * s >> 2)], 1).astype(np.uint8)
    got = np.frombuffer(run.peek(at, len(pixels)), np.uint8).reshape(-1, 4)
    check("the glow of a random picture is the formula's", bool((got == want).all()), "%d of %d pairs differ %s" % ((got != want).any(1).sum(), len(want), [x[(got != want).any(1)][:3].tolist() for x in (pixels.reshape(-1, 4), got, want)]))
    check("it gives Olympus's next pass its registers", out[2:8] == [7, 8, 0x1111, state, 9, 10], out)

    for row, n, name in ((0, 2, "[Current] with variant 2"), (1, 60, "Custom1 with setting 293 at its default, 60")):
        run = L.Run(image, work, {}, (100, 100), True)
        run.lab.ask("put", values={VARIANT: n})
        x = run.develop(row)
        check(name + ": the stock table", all(y["at"] != P.RAM for y in x), hex(x[0]["at"]))

    sets = []
    for mode, n in ((2, 0), (102, 20)):
        run = L.Run(image, work, {}, (mode, mode), mode == 102)
        run.lab.ask("put", values={VARIANT: n})
        table = run.develop(1, save=False)[0]["table"]
        block = run.peek(L.STAGE_BLOCK, 884)  # 884: the addresses of the table's parts
        chroma = run.peek(L.HARDWARE + 0x1200, 0x156)  # 0x156: the slope after the last point, at 255, which the pack leaves out
        sets.append((table, block, chroma, run.peek(L.HARDWARE + 0x2000, 0xE000)))
    check("the entry with Natural's values and variant 20: the settings are Natural's", sets[0] == sets[1], [a == b for a, b in zip(*sets)])

    from epm2mod import camrun
    from feature_checks import log_on
    from featurelab import event_words

    run = L.Run(image, work, {}, (2, 2))
    lab = run.lab
    lab.texts = lab.ask("texts")
    lab.ask("put", values={VARIANT: 19})
    lab.live_view()
    log_on(lab)
    for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)):
        lab.key(key, wait)
    rings = camrun.Rings(lab.log_link(), event_words(P.BUILD))
    for _ in range((1 - lab.ask("get", id=P.SYMS["ROW"])) % 4):
        lab.key("DOWN")
    for step, ms in (("preview", 8000), ("JPEG", 15000)):
        lab.key("OK", ms)
        seen = [r for r in rings.poll() if r["event"].startswith("raw_probe")]
        names = [r["event"][10:] for r in seen]
        chain = ["add", "glow", "add"] if step == "preview" else []
        check("the log of the " + step, names == ["start", "table", *chain, "end"])
        for r in seen:
            print("       ", r["event"], r["args"])
    return failed


def develop(run: L.Run) -> list[dict]:
    """As labcheck's, with the passes of the art effects and the table while the development runs."""
    while run.cursor > 1:
        run.lab.key("UP")
        run.cursor -= 1
    out = []
    for ms in (8000, 15000):
        run.lab.ask("events")
        run.lab.key("OK", ms)
        events = run.lab.ask("events")
        block = run.peek(L.STAGE_BLOCK, 0x400)
        at = struct.unpack_from("<I", block, 884)[0] - 336
        out.append({
            "used": run.peek(at, L.T.TABLE_BYTES), "curves": run.peek(L.HARDWARE + 0x6400, 0x1400),
            "result": [e[1] for e in events if e[0] == "result"],
            "buffers": tuple(sum(e[0] == what for e in events) for what in ("new", "free")),
            "chain": [e for e in events if e[0] in PASSES.values() or e[0] == "ADD"],
        })  # fmt: skip
    return out


if __name__ == "__main__":
    main()
