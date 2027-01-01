"""Develop with edits in the emulator and compare what the firmware prepares for the image engine with Python copies.

    uv run python experiments/2026-12-30-raw-edit-colors/scripts/devcheck.py IMAGE.BIN BASE.BIN WORK CASE...

BASE.BIN: the build without the edits, natural-regions-1. WORK: a scratch folder outside the repository, one for each run at a time. CASE: a Picture
Mode (2 Natural, 100 the film simulation in ART 1, 101 to 111 Olympus's filters), with :adobe for Adobe RGB, 100:regions for one that keeps
the color regions of Natural, or `glow`. The image
hardware does not run, so nothing here shows a picture.
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "2026-12-30-raw-edit-hsl" / "scripts")]
import arcs  # noqa: E402  isort:skip
import labcheck as L  # noqa: E402  (it adds the emulator's folder to the path)
import camera_run  # noqa: E402  isort:skip
import emuenv  # noqa: E402  isort:skip
import probecheck as Q  # noqa: E402  isort:skip

SYM = {
    k: int(v, 16)
    for k, v in json.loads((ROOT / "data/specs/raw-edit-colors.json").read_text())[
        "_symbols"
    ].items()
}
COLOR_SPACE = 519  # of Custom1
REGIONS = 0x7E4D4091  # not 0: the film simulation in ART 1 keeps the color regions of Natural (gen/natural-regions)
I_ENHANCE, SOFT_FOCUS, DRAMATIC = 7, 101, 109
GRAIN, GLOW = Q.GRAIN, Q.GLOW


def glow(y: np.ndarray) -> np.ndarray:
    """The small picture that GLOW makes from the brightness of the small picture, height x width x 4."""
    top = int(y.max())
    source = np.clip(2 * (y.astype(int) - max(150, 3 * top >> 2)), 0, 160)
    s = source << 8
    for axis in (1, 0):
        s = np.moveaxis(s, axis, 0).copy()
        for order in (range(len(s)), range(len(s) - 1, -1, -1)):
            last = np.zeros_like(s[0])
            for i in order:
                last = last + (s[i] - last >> 1)
                s[i] = last
        s = np.moveaxis(s, 0, axis)
    g = np.clip(3 * ((s >> 8) - source), 0, 160)
    return np.stack([g, 128 - (7 * g >> 4), 128 + (3 * g >> 2), 0 * g], 2).astype(
        np.uint8
    )


def check_glow(image: Path, work: Path) -> int:
    """GLOW on made-up pictures: noise, a bright square, a dark picture."""
    run = L.Run(image, work, {}, (100, 100), True)
    rng = np.random.default_rng(1)
    square = np.full((120, 160), 60, np.uint8)
    square[40:70, 50:90] = 240
    cases = {
        "noise": rng.integers(0, 256, (120, 160), np.uint8),
        "square": square,
        "dark": rng.integers(0, 151, (90, 160), np.uint8),
    }
    at, state, size, failed = 0x60700000, 0x7E4F8F40, 0x7E4F8FA0, 0
    for name, y in cases.items():
        h, w = y.shape
        pixels = rng.integers(0, 256, (h, w, 4), np.uint8)
        pixels[..., 0] = y
        for a, new in (
            (at, pixels.tobytes()),
            (state + 24, struct.pack("<I", at)),
            (state + 32, struct.pack("<I", size)),
            (size, struct.pack("<HH", w, h)),
        ):
            run.lab.ask("poke", at=a, bytes=list(new))
        out = run.lab.ask(
            "piece",
            at=SYM["GLOW"],
            to=Q.P.ENLARGE,
            regs={4: 0x1111, 5: state, 2: 7, 3: 8, 6: 9, 7: 10},
        )
        got, want = np.frombuffer(run.peek(at, pixels.size), np.uint8).reshape(
            h, w, 4
        ), glow(y)
        ok = bool((got == want).all()) and out[2:8] == [7, 8, 0x1111, state, 9, 10]
        failed += not ok
        print(
            "ok  " if ok else "FAIL",
            "glow",
            name,
            "%d pixels differ, brightest %d"
            % ((got != want).any(2).sum(), got[..., 0].max()),
            out[:8],
            flush=True,
        )
    return failed


def words(lab: L.Run) -> bytes:
    """The words that a development changes: the 33 descriptors and the pass tables."""
    return b"".join(
        lab.peek(a, n)
        for a, n in (
            (Q.P.STANDARD, 52 * 32),
            (Q.P.FILM, 52),
            (Q.P.STAR, 16),
            (Q.P.SOFT, 84),
        )
    )


def weight(event: list) -> int:
    """The weight of an adder event."""
    return (event[5] >> 16) - (event[5] >> 31 << 16)


def opened(image: Path, work: Path, mode: int, adobe: bool, regions: bool) -> L.Run:
    run = L.Run(image, work, {}, (mode, 1), mode == 100)
    if adobe:
        run.lab.ask("put", values={COLOR_SPACE: 1})
    if regions:
        run.lab.ask("poke", at=REGIONS, bytes=[1])
    for at, name in Q.PASSES.items():
        run.lab.ask("watch", at=at, name=name)
    for at, name in (
        (0x7E722610, "ADD"),
        (Q.BACK, "result"),
        (0x7E7293DE, "new"),
        (0x7E7294D2, "free"),
    ):
        run.lab.ask("watch", at=at, name=name)
    return run


def main() -> None:
    image, base, work = (Path(a) for a in sys.argv[1:4])
    states = {}
    command = emuenv.tool_command
    for name, build in (("base", base), ("edit", image)):
        folder = states[name] = work / name
        photos = folder / "card" / "DCIM" / "100OLYMP"
        photos.mkdir(parents=True, exist_ok=True)
        shutil.copy(L.RAW, photos)
        (folder / "card" / "EPM2LOOK.BIN").write_bytes(camera_run.look_pack())
        subprocess.run(
            [
                str(ROOT / "emulator" / "mkstate"),
                str(build),
                str(folder / "p.json"),
                "p",
            ],
            check=True,
            capture_output=True,
        )
    copy = str(Q.server(work))
    emuenv.tool_command = lambda tool, args=(): command(
        copy if tool == "lab-serve.mjs" else tool, args
    )
    failed = 0
    colors = [
        np.zeros((8, 3), int),
        np.random.default_rng(5).integers(-7, 8, (8, 3)),  # replaces the regions
        np.array([[0, 0, -7 * (c == 5)] for c in range(8)]),  # blue alone keeps them
    ]
    for item in sys.argv[4:]:
        if item == "glow":
            failed += check_glow(image, states["edit"])
            continue
        mode, adobe = int(item.split(":")[0]), item.endswith("adobe")
        regions = item.endswith("regions")
        run = opened(base, states["base"], mode, adobe, regions)
        stock = Q.develop(run)
        run.lab.process.kill()
        own = [e[0] for e in stock[0]["chain"]]
        for name, color, grain, halo in (
            ("zero", 0, 0, 0),
            ("color", 1, 0, 0),
            ("blue", 2, 0, 0),
            ("grain", 0, 5, 0),
            ("halation", 0, 0, 7),
            ("all", 1, 7, 3),
        ):
            run = opened(image, states["edit"], mode, adobe, regions)
            before = words(run)
            natural = run.peek(run.word(Q.P.STANDARD), L.T.TABLE_BYTES)
            run.lab.ask(
                "put", values={293: 0}
            )  # not the first use after a reset, which clears the values
            run.values(1, [*colors[color].ravel(), grain, halo])
            got = Q.develop(run)
            bad = []
            edited = color and mode not in (I_ENHANCE, DRAMATIC)
            for x, y, preview in zip(got, stock, (True, False)):
                want = y["used"]
                if (
                    edited
                ):  # a film simulation has no regions of its own, and two filters have others than Natural
                    kept = (mode != 100 or regions) and int.from_bytes(
                        want[L.T.MASK_AT :][:2], "little"
                    ) | 8 == arcs.NATURAL_MASK
                    want = arcs.table(colors[color], want if kept else None)[0]
                # the passes of a preview have a color stage of their own, which always takes the first table
                # (with i-Enhance the lab does not reach the last stage of the JPEG, so its table is seen there too)
                passes = (
                    natural
                    if (grain or halo) and (preview or mode == I_ENHANCE) and not edited
                    else want
                )
                if x["used"] not in (want, passes):
                    bad.append("table")
                if edited and not L.in_hardware(x["curves"], want):
                    bad.append("curves")
                if x["result"] != y["result"]:
                    bad.append("result %s, stock %s" % (x["result"], y["result"]))
                chain = [e[0] for e in x["chain"]]
                if not (grain or halo) and chain != [e[0] for e in y["chain"]]:
                    bad.append("passes %s" % chain)
                g, s = 12 * grain, 85 if halo else 0  # the layer of Mist High, 256 - 171
                weights = (
                    []
                    if not preview
                    else [weight(e) for e in y["chain"] if e[0] == "ADD"]
                )  # an Olympus filter's own come first
                weights += [
                    w
                    for on, ws in ((grain, (g, -g)), (halo, (s,)))
                    if on and preview
                    for w in ws
                ]
                seen = [weight(e) for e in x["chain"] if e[0] == "ADD"]
                if (
                    mode == SOFT_FOCUS and preview and (grain or halo)
                ):  # its own passes run after the grain, and the halation takes their place
                    weights = [w for w in weights[1:] if grain or w == s] + (
                        [] if halo else weights[:1]
                    )
                    if halo and "s4 stock" in chain:
                        bad.append("the filter's own passes run too")
                elif chain[: len(own)] != (own if preview else []):
                    bad.append("passes %s" % chain)
                if (grain or halo) and seen != weights:
                    bad.append("weights %s passes %s" % (seen, chain))
                if any("ERROR" in c for c in chain):
                    bad.append("passes %s" % chain)
                if x["buffers"][0] != x["buffers"][1]:
                    bad.append("%d buffers taken, %d given back" % x["buffers"])
            if words(run) != before:
                bad.append("the words are not back")
            failed += bool(bad)
            print(
                "ok  " if not bad else "FAIL",
                item,
                name,
                [x["result"][:1] for x in got],
                [x["buffers"] for x in got],
                "; ".join(bad),
                "" if name != "zero" else "stock passes %s" % own,
                flush=True,
            )
            run.lab.process.kill()
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
