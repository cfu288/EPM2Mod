"""Run GLOW of a build alone in the emulator and compare each byte with mist.py.

    uv run python experiments/2026-12-31-raw-edit-aspect-date/scripts/mist_check.py IMAGE.BIN WORK

WORK: a scratch folder outside the repository. The camera opens its picture memory only for a development, so two stubs take the place of the
calls that take and give back a picture. In the last case there is no memory. devcheck.py counts the pictures of whole developments.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "2026-12-30-raw-edit-colors" / "scripts")]
import devcheck as D  # noqa: E402  isort:skip
import mist as M  # noqa: E402  isort:skip

SMALL, REQUEST, STATE, SIZE = 0x60700000, 0x7E4F8E00, 0x7E4F8F40, 0x7E4F8FA0
TAKE_PICTURE, FREE_PICTURE, AREA = 0x7E7293DE, 0x7E7294D2, 0x60800000
KIND = 2  # of the picture memory, as in a development of a photo


def main() -> int:
    image, work = Path(sys.argv[1]), Path(sys.argv[2])
    photos = work / "card" / "DCIM" / "100OLYMP"
    photos.mkdir(parents=True, exist_ok=True)
    shutil.copy(D.L.RAW, photos)
    (work / "card" / "EPM2LOOK.BIN").write_bytes(D.camera_run.look_pack())
    subprocess.run([str(D.ROOT / "emulator" / "mkstate"), str(image), str(work / "p.json"), "p"], check=True, capture_output=True)
    server, command = str(D.Q.server(work)), D.emuenv.tool_command
    D.emuenv.tool_command = lambda tool, args=(): command(server if tool == "lab-serve.mjs" else tool, args)
    run = D.L.Run(image, work, {}, (100, 100), True)
    rng = np.random.default_rng(1)
    cases = {
        "night": M.shrink(M.camera(M.night())),
        "day": M.shrink(M.camera(M.day())),
        "noise": rng.integers(0, 256, (120, 160, 3)),
        "all white": np.full((108, 160, 3), (255, 128, 128)),
        "dark": rng.integers(0, 90, (80, 160, 3)) + [0, 80, 80],
        "strongest colors": rng.choice([0, 255], (120, 160, 3)),
        "many small lamps": np.where(rng.random((120, 160, 1)) < 0.02, rng.integers(0, 256, (120, 160, 3)), (20, 128, 128)),
        "night, 60 mm": M.shrink(M.camera(M.night())),
        "night, 150 mm": M.shrink(M.camera(M.night())),
        "no memory": M.shrink(M.camera(M.night())),
    }
    # mov AREA,d0; mov d0,(a0); clr d0; ret [d2,d3,a2,a3],32 and ret [d2,d3],12
    run.lab.ask("poke", at=TAKE_PICTURE, bytes=[0xFC, 0xCC, *struct.pack("<I", AREA), 0x60, 0, 0xDF, 0xF0, 0x20])
    run.lab.ask("poke", at=FREE_PICTURE, bytes=[0xDF, 0xC0, 0x0C])
    failed = 0
    for name, small in cases.items():
        focal = int(name.split()[1]) if name.endswith("mm") else 0
        row = D.SYM["MIST"] + M.G.ROW * M.G.ROWS.index(M.G.row(focal))
        run.lab.ask("poke", at=D.SYM["MIST_AT"], bytes=list(struct.pack("<I", row)))  # MIST_ROW does it in a development
        run.lab.ask("poke", at=D.SYM["WEIGHTS"] + 2, bytes=list(struct.pack("<H", M.G.FULL)))
        h, w, _ = small.shape
        pixels = np.concatenate([small, np.zeros((h, w, 1), int)], 2).astype(np.uint8)
        want = np.concatenate([M.mist(small, focal)[0], np.zeros((h, w, 1), int)], 2)
        if name == "no memory":
            want[:] = (0, 128, 128, 0)
            run.lab.ask("poke", at=TAKE_PICTURE, bytes=[0x80, 1, 0xDF, 0xF0, 0x20])  # mov 1,d0; ret [d2,d3,a2,a3],32
        for at, new in (
            (SMALL, pixels.tobytes()), (REQUEST, struct.pack("<HH", 1, KIND)), (STATE + 24, struct.pack("<I", SMALL)),
            (STATE + 32, struct.pack("<I", SIZE)), (SIZE, struct.pack("<HH", w, h)),
        ):  # fmt: skip
            run.lab.ask("poke", at=at, bytes=list(new))
        out = run.lab.ask("piece", at=D.SYM["GLOW"], to=D.Q.P.ENLARGE, regs={4: REQUEST, 5: STATE, 2: 7, 3: 8, 6: 9, 7: 10}, most=200_000_000)
        got = np.frombuffer(run.peek(SMALL, pixels.size), np.uint8).reshape(h, w, 4)
        photo = struct.unpack("<H", run.peek(D.SYM["WEIGHTS"] + 2, 2))[0]  # without a layer the photo stays as it is
        ok = photo == (256 if name == "no memory" else M.G.FULL) and bool((got == want).all()) and out[2:8] == [7, 8, REQUEST, STATE, 9, 10]
        failed += not ok
        print("ok  " if ok else "FAIL", name, int((got != want).any(2).sum()), "pixels differ, brightest", got[..., 0].max(), run.lab.ask("insns"), "instructions", flush=True)
    return failed


if __name__ == "__main__":
    sys.exit(main())
