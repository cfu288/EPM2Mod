"""The flag of Natural's 12-region table through Load Looks, an old look pack, a start without a card and a restore, on the running firmware.

    PYTHONPATH=cli/src:cli/tests python flag_life.py BUILD WORKDIR        in the emulator. Exit status 1 on a mismatch

For each step it reads the flag byte of ART 1, 2 and 3 and the handlers that say whether the entry holds a film simulation."""
import dataclasses, struct, sys
from pathlib import Path
from fanout import Profile
from featurecases import Bench
from featurelab import Lab
from feature_checks import UTILITY, show_custom_menu
from epm2mod.looks import lookfile

CODES, FLAG, BLOCK = {1: 79, 2: 75, 3: 71}, 0x7E4D4091, 0x3200


def film(slot, on):
    line = tuple(range(1024)); x = [0, 28, 58, 88, 108, 128, 148, 168, 198, 228] + [255] * 6; c = bytes([*x, *x, *[0] * 4, *[128] * 13, *x, *x, *[0] * 4, *[128] * 12])
    return lookfile.ColourLook(slot, f"TEST {slot + 1}{' N' if on else ''}", 282, (0,) * 6, (0,) * 6, (256, 0, 0, 0, 256, 0, 0, 0, 256), c, (line,) * 3, on)


def card(folder, looks): folder.mkdir(parents=True, exist_ok=True); (folder / "EPM2LOOK.BIN").write_bytes(lookfile.pack(looks)); return str(folder)


def state(lab):
    """{ART number: (holds a film simulation, the flag byte)}"""
    word = lambda at: struct.unpack("<I", lab.peek(at, 4))[0]
    return {n: (word(0x7E78C514 + 4 * (c - 69)) >= 0x7E600000, lab.peek(FLAG + BLOCK * (n - 1), 1)[0]) for n, c in CODES.items() if n != 2} | {2: (True, lab.peek(FLAG + BLOCK, 1)[0])}


def load(lab): show_custom_menu(lab); lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load"); lab.ask("run", ms=2500)


def main(build, work):
    work = Path(work); work.mkdir(parents=True, exist_ok=True); bad = 0; bench = Bench(build, work / "bench")
    first, old, same = card(work / "new", [film(0, True), film(1, True), film(2, False)]), card(work / "old", [film(1, False), film(2, False)]), card(work / "same", [film(0, False), film(1, True)])

    def step(what, want):
        nonlocal bad
        got = state(lab); keeps = {n: h and bool(f) for n, (h, f) in got.items()}; ok = keeps == want; bad += not ok; print("ok  " if ok else "FAIL", what, "| holds a film simulation, flag:", dict(sorted(got.items())), "| keeps Natural's table:", dict(sorted(keeps.items())))
    with Lab(bench.image, bench.texts, state=bench.state(Profile("english", {1009: [1]})), card=first) as lab:
        step("before Load Looks", {1: False, 2: False, 3: False}); load(lab); step("pack with the flag on ART 1 and 2, not on 3", {1: True, 2: True, 3: False})
        lab.restart(work / "a.json", card=None); step("start without the card", {1: True, 2: True, 3: False})
        lab.restart(work / "b.json", card=old); load(lab); step("old pack: ART 1 is Olympus's filter again, ART 2 without the flag", {1: False, 2: False, 3: False})
        lab.restart(work / "c.json", card=None); step("start without the card after it", {1: False, 2: False, 3: False})
        lab.restart(work / "d.json", card=first); load(lab); step("the first pack again", {1: True, 2: True, 3: False})
        assert state(lab)[1] == (True, 1)
        lab.restart(work / "e.json", card=same); load(lab); step("old pack with a film simulation in ART 1: byte 161 is 0", {1: False, 2: True, 3: False})
        got = state(lab)[1]; bad += got != (True, 0); print("ok  " if got == (True, 0) else "FAIL", "ART 1 holds a film simulation and its flag byte is 0:", got)
        lab.restart(work / "f.json", card=first); load(lab); step("the first pack again", {1: True, 2: True, 3: False})
        lab.restart(work / "g.json", card=old); load(lab); step("old pack with no record for ART 1", {1: False, 2: False, 3: False})
        lab.restart(work / "h.json", card=None); step("start without the card after it", {1: False, 2: False, 3: False})
    return bool(bad)


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
