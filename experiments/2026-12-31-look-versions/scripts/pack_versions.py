"""What each released firmware does with a look pack that has revisions, and what a firmware update does to the stored pack.

    PYTHONPATH=cli/src:cli/tests python pack_versions.py WORKDIR BUILD...        in the emulator. Exit status 1 on a mismatch

Per build: an old pack (byte 162 is 0), the same pack with a revision, one that also asks for Natural's color table (byte 161),
and one of format version 2. It compares the memory of the 12 ART entries that Load Looks fills. Then each build but the last is
updated to each later one: the camera goes off with the pack stored and starts with the other image, without a card."""
import dataclasses, hashlib, itertools, json, struct, sys, zlib
from pathlib import Path
import featurecases
from fanout import Profile
from featurecases import Bench
from featurelab import Lab
from feature_checks import UTILITY, show_custom_menu
from epm2mod.looks import lookfile, records
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]
ENTRIES, SIZE, FLAG = 0x7E4D1000, 0x3200, 0x3091  # the entries' blocks (ops of card-looks-*.json, _ram) and byte 161's place in one
CHOICES = ["ART1=velvia", "ART2=portra-400", "ART3=double-x", "ART12=c200"]

featurecases.event_words = lambda build: None  # the first releases have no card runner, and this reads no log


def packs():
    known = records.load(RepoPaths(ROOT)); newest = records.released(RepoPaths(ROOT))[-1]; new = records.looks_of_choices(known, CHOICES, newest)
    old = [dataclasses.replace(x, revision=0) for x in new]; two = bytearray(lookfile.pack(new)); two[4] = 2; struct.pack_into("<I", two, 12, zlib.crc32(bytes(two[16:])))
    return {"old": lookfile.pack(old), "revision": lookfile.pack([dataclasses.replace(x, revision=n) for x, n in zip(new, (1, 2, 200, 255))]), "table": lookfile.pack([dataclasses.replace(x, revision=2, natural_regions=True) for x in new]),
            "format 2": bytes(two), "other": lookfile.pack(records.looks_of_choices(known, ["ART1=tri-x", "ART5=velvia"], newest))}


def entries(lab, ignore_flag=False):
    """A hash of the 12 entries' memory; the names that the ART menu has."""
    data = bytearray(b"".join(lab.peek(ENTRIES + at, 0x1000) for at in range(0, 12 * SIZE, 0x1000)))
    if ignore_flag:
        for at in range(FLAG, len(data), SIZE): data[at] = 0
    return hashlib.sha256(data).hexdigest()[:12]


def load(lab, folder):
    lab.restart(folder.parent / "s.json", card=str(folder)); show_custom_menu(lab); lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load"); lab.ask("run", ms=2500)
    lab.restart(folder.parent / "s.json", card=None)  # an entry that the new pack leaves out keeps the old bytes, unused, until the next start


def main(work, *builds):
    work = Path(work).resolve(); work.mkdir(parents=True, exist_ok=True); bad = 0; stored = {}; cards = {}
    for name, data in packs().items(): cards[name] = work / name.replace(" ", "-"); cards[name].mkdir(exist_ok=True); (cards[name] / "EPM2LOOK.BIN").write_bytes(data)

    def check(ok, *what):
        nonlocal bad
        bad += not ok; print("ok  " if ok else "FAIL", *what, flush=True)
    benches = {b: Bench(b, work / b) for b in builds}
    for build, bench in benches.items():
        with Lab(bench.image, bench.texts, state=bench.state(Profile("english", {1009: [1]}))) as lab:
            empty = entries(lab); load(lab, cards["old"]); old = entries(lab); names = {"Velvia", "Portra 400", "Double-X", "C200"}
            check(old != empty and names <= set(lab.ask("texts")), build, "| old pack loads:", old, "before:", empty)
            load(lab, cards["other"]); check(entries(lab) != old, build, "| another pack changes the entries:", entries(lab))
            load(lab, cards["revision"]); check(entries(lab) == old, build, "| the same pack with revisions gives the same entries:", entries(lab))
            load(lab, cards["table"]); got = entries(lab); check(entries(lab, True) == old if got != old else True, build, "| with Natural's table on:", got, "(the same entries)" if got == old else "(only byte 161's place differs)")
            load(lab, cards["old"]); load(lab, cards["format 2"]); check(entries(lab) == old, build, "| format version 2 changes nothing:", entries(lab)); print("     texts with 'file':", [t for t in lab.ask("texts") if "file" in t.lower()][:6])
            lab.restart(work / f"{build}.json", card=None); check(entries(lab) == old, build, "| start without the card:", entries(lab))
            lab.restart(work / f"{build}.json", card=None); stored[build] = old
            for later in builds[builds.index(build) + 1:]:
                other = benches[later]; lab.ask("off", file=str(work / f"{build}-off.json"))
                with Lab(other.image, other.texts, state=str(work / f"{build}-off.json")) as after:
                    check(entries(after) == old and names <= set(after.ask("texts")), build, "updated to", later, "| the stored pack is still in the ART menu:", entries(after))
                lab.ask("boot", **lab.start); lab.started()
    return bool(bad)


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
