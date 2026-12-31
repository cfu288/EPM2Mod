"""The Debug Log's film_regions records of an ART BKT development in the emulator: ART 1 keeps Natural's table, ART 2 does not.

    PYTHONPATH=cli/src:cli/tests:cli/tests/features python develop_event.py BUILD WORKDIR        exit status 1 when a record is missing or wrong"""
import sys
from pathlib import Path
import flag_life as F
from fanout import Profile
from featurecases import Bench
from featurelab import Lab
from epm2mod import camrun
from feature_checks import log_on
import test_raw_art_bkt as A


def main(build, work):
    work = Path(work); work.mkdir(parents=True, exist_ok=True); bench = Bench(build, work / "bench"); p = Profile("english", {1009: [1]}); looks = F.card(work / "looks", [F.film(0, True), F.film(1, False)])
    with Lab(bench.image, bench.texts, state=bench.state(p), card=looks) as lab:
        lab.words = bench.words; F.load(lab); lab.restart(work / "a.json", card=str(bench.card("raw"))); A.with_entries(414, 415)(lab, p)
        lab.live_view(); log_on(lab)          # not from the start: with the Debug Log On from the start the lab develops nothing
        for key, wait in (("PLAY", 1500), ("OK", 900), ("OK", 1500)): lab.key(key, wait)
        for _ in range((A.ART_BKT - lab.ask("get", id=A.CURSOR)) % 4): lab.key("DOWN")
        rings = camrun.Rings(lab.log_link(), lab.words); made = A.develop(lab)
        records = rings.poll(); print("records:", sorted({r["event"] for r in records}), "lost", rings.lost); got = sorted({(int(r["args"]["code"]), int(r["args"]["natural"])) for r in records if r["event"] == "film_regions"})
    ok = got == [(75, 0), (79, 1)]; print("ok  " if ok else "FAIL", made, "JPEGs, film_regions (code, natural):", got); return not ok


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
