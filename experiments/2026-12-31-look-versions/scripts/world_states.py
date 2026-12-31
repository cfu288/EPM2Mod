"""What the ART menu shows after each step that a user does or leaves out (table A of the notes), in the emulator.

    PYTHONPATH=cli/src:cli/tests python world_states.py WORKDIR NAME=IMAGE...        exit status 1 when a cell differs from the table

NAME `olympus` is Olympus's firmware; `old:NAME` is a release that a user updates from; the others are updated to. An update is
emulated as a start of the other image with the settings that the first one saved: the update program itself does not run here.
`names` reads the 12 names as Camera.looks does. `flash` is what a start finds when the battery was taken out."""
import dataclasses, sys
from pathlib import Path
import pack_versions as P
from featurelab import Lab
from feature_checks import UTILITY, show_custom_menu
from epm2mod.camera import ART_TEXTS, TEXT_TABLE
from epm2mod.looks import lookfile, records
from epm2mod.paths import RepoPaths

known, newest = records.load(RepoPaths(P.ROOT)), records.released(RepoPaths(P.ROOT))[-1]
FILMS = ("portra-400", "gold-200", "superia-400", "superia-reala", "natura-1600", "kodachrome", "ektachrome", "velvia-50", "vision3-500t", "fp-100c", "tri-x", "double-x")
defaults = records.looks_of_choices(known, [f"ART{n}={f}" for n, f in enumerate(FILMS, 1)], newest)
own = [dataclasses.replace(defaults[0], name="My LUT", gain=defaults[0].gain + 9, revision=0), dataclasses.replace(defaults[4], slot=4, revision=0)]
newer = [dataclasses.replace(x, revision=2, natural_regions=True) for x in defaults]  # written for a firmware with look level 2
PACKS = {"defaults": defaults, "own": own, "newer": newer, "few": defaults[:2]}
OLYMPUS = []  # read from Olympus's firmware
shows = lambda looks: [next((x.name for x in looks if x.slot == n), OLYMPUS[n]) for n in range(12)]


def names(lab):
    word = lambda at: int.from_bytes(lab.peek(at, 4), "little"); table = word(TEXT_TABLE)
    return [lab.peek(word(table + 4 * i), 80).decode("utf-16-le", "replace").split("\0")[0].strip() for i in ART_TEXTS.values()]


def main(work, *images):
    work = Path(work).resolve(); work.mkdir(parents=True, exist_ok=True); bad = 0; cards = {}; n = iter(range(10 ** 6))
    images = {k: str(Path(v).resolve()) for k, v in (x.split("=") for x in images)}; stock = images.pop("olympus"); old = {k[4:]: v for k, v in images.items() if k.startswith("old:")}; new = {k: v for k, v in images.items() if ":" not in k}
    for name, looks in PACKS.items(): cards[name] = work / name; cards[name].mkdir(exist_ok=True); (cards[name] / "EPM2LOOK.BIN").write_bytes(lookfile.pack(looks))

    def off(lab, flash=False):
        at = work / f"{next(n)}.json"; lab.flash_state(at) if flash else lab.ask("off", file=str(at)); return str(at)

    def start(image, state=None, card=None):
        """The camera switched on; the memory of the 12 entries of a stored pack has to be the same on every build."""
        lab = Lab(Path(image), state=state, card=str(cards[card]) if card else None); lab.texts = lab.ask("texts"); return lab

    def load(lab): show_custom_menu(lab); lab.texts = lab.ask("texts"); lab.menu("Custom Menu", UTILITY, "Load Looks", choose="Load"); lab.ask("run", ms=2500)

    def check(lab, looks, *what):
        nonlocal bad
        got = names(lab); ok = got == shows(looks); bad += not ok; print("ok  " if ok else "FAIL", *what, "|", "as Olympus's" if got == OLYMPUS else ", ".join(got), flush=True)

    with Lab(Path(stock)) as lab:
        lab.ask("load", table=lab.table()); lab.ask("load", table={1009: [1]}, dial=1); lab.ask("state", file=str(work / "english.json"))
    with start(stock, str(work / "english.json")) as lab: OLYMPUS[:] = names(lab); check(lab, [], "olympus, fresh:", ", ".join(OLYMPUS)); olympus = off(lab)

    def same_memory(lab, pack, *what):
        nonlocal bad
        got = P.entries(lab); ok = memory.setdefault(pack, got) == got; bad += not ok; print("ok  " if ok else "FAIL", *what, "| memory of the 12 entries:", got, flush=True)
    stored, memory = {}, {}
    for name, image in old.items():
        with start(image, olympus) as lab: check(lab, [], name, "installed on olympus, nothing loaded"); stored[name, "nothing"] = off(lab)
        for pack in ("defaults", "own", "newer"):
            with start(image, stored[name, "nothing"], pack) as lab:
                check(lab, [], name, f"pack {pack} on the card, not loaded"); load(lab); check(lab, PACKS[pack], name, f"pack {pack} loaded")
                if pack == "defaults":
                    battery = off(lab, flash=True)
                stored[name, pack] = off(lab)
        for pack in ("defaults", "own", "newer"):
            with start(image, stored[name, pack]) as lab: same_memory(lab, "defaults" if pack == "newer" else pack, name, "started with pack", pack)
        with start(image, battery) as lab: check(lab, PACKS["defaults"], name, "battery out right after Load Looks")
    for to, image in new.items():
        with start(image, olympus, "defaults") as lab:
            check(lab, [], to, "installed on olympus, defaults on the card, not loaded"); load(lab); check(lab, defaults, to, "then loaded"); back = off(lab)
        with start(stock, back) as lab: check(lab, [], "olympus restored after", to); again = off(lab)
        with start(image, again) as lab: check(lab, defaults, to, "installed again after olympus, nothing loaded")
        for name in old:
            for had, looks in (("nothing", []), ("defaults", defaults), ("own", own), ("newer", newer)):
                with start(image, stored[name, had], "few") as lab:
                    check(lab, looks, name, "with", had, "updated to", to + ", another pack on the card, not loaded")
                    if had in ("defaults", "own"): same_memory(lab, had, "  the same")
                    load(lab); check(lab, PACKS["few"], "  then loaded: every entry is replaced")
        for name, image_of_old in old.items():
            with start(image, stored[name, "newer"]) as lab: later = off(lab)
            with start(image_of_old, later) as lab: check(lab, newer, to, "with newer went back to", name); same_memory(lab, "defaults", "  the same")
    return bool(bad)


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
