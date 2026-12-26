"""Mysets by Lens with two real lenses: the script does and judges every step, and a person changes the lens when the
terminal says so (experiments/2026-12-26-lens-myset/NOTES.md, section 7). It is no regression case.

    uv run pytest tests/on_request/test_lens_swaps.py -m e2e --build NAME --sha256 HEX
"""

from __future__ import annotations

import contextlib
import time
from typing import Any

import envs
import webcamlab as web
from envs import tell
from featurecases import CameraCase, NotRun, camera
from cameralab import UNCACHED
from featurelab import DIALS

from epm2mod import cammovie, camprim, camrecipes, camrun, eventlog
from epm2mod.errors import UnavailableError

Record = dict[str, Any]
#: The camera's lens and the store of the links (gen/myset/lens.s), and the live view's badge (data-model block, byte).
PRESENT, MODEL, STORE, STORED = 0x604F651E, 0x604F67B0, 0x60404400, 44
BADGE = (37, 6)
#: Settings: exposure compensation, ISO, Mysets by Lens, Mysets for iAUTO, Sleep (6 = 1 minute, as Olympus sets it), and
#: the Myset that is on.
EV, ISO, ROW, IAUTO, SLEEP, MYSET_ON = 2, 6, 37, 442, 32, 41
#: What only the first Myset has, what only the second has, and the settings outside.
VALUES: tuple[dict[int, int], ...] = ({EV: 170, ISO: 0}, {EV: 0, ISO: 1536})
OUTSIDE = {EV: 0, ISO: 0}
#: What the rule did (myset_lens, at.what).
NEW, NO_LINK, ASKED = "nothing new", "no link", "Myset asked for"
#: The records that a step keeps as evidence: they answer the open questions of the notes.
KEPT = ("lens_report", "myset_lens", "myset_mode", "gui_state")
#: How long the script waits for a person (s).
PERSON = 900.0
#: The mode dial's state of Myset1, and the menu texts of the feature by id (gen/myset/mkspec_lens.py).
MYSET1_DIAL, TEXTS = 53, {1808: "Mysets by Lens", 1809: "Link Lens"}


class Swaps:
    """The camera, the two Mysets of the run, and what the log said since the last step."""

    def __init__(self, c: CameraCase, mysets: tuple[int, int]) -> None:
        self.c, self.lab, self.mysets = c, c.lab, mysets
        self.since = 0

    def mark(self) -> None:
        """A step begins here."""
        self.c.log("")
        self.since = len(self.c.records)

    def seen(self, event: str) -> list[Record]:
        """The records of an event since ``mark``."""
        self.c.log("")
        return [r for r in self.c.records[self.since :] if r["event"] == event]

    def rule(self) -> list[str]:
        """What the lens rule did since ``mark``, without its runs that found nothing new."""
        did = [str(r["args"]["at"]["what"]) for r in self.seen("myset_lens")]
        return [w for w in did if w != NEW]

    def lens(self) -> int:
        """The model of the lens on the camera, or 0."""
        attached = self.lab.word(PRESENT) & 0xFFFF
        return self.lab.word(MODEL) if attached else 0

    def swap(self, text: str) -> None:
        """A person changes the lens; go on when the camera reports one."""
        tell(text)

        def attached() -> bool:
            return any(r["args"]["state"]["attached"] for r in self.seen("lens_report"))

        if not self.lab.until(attached, PERSON):
            raise NotRun(f"no lens attached in {PERSON:.0f} s after: {text}")

    def leave(self) -> None:
        """P on the mode screen, with the settings outside."""
        self.lab.mode("P")
        self.lab.live_view()
        self.lab.ask("put", values=OUTSIDE)

    def choose(self, *rows: str, choose: str) -> None:
        """A value in Shooting Menu 1, Reset/Myset; then live view."""
        self.lab.menu("Shooting Menu 1", "Reset/Myset", *rows, choose=choose)

    def is_on(self, step: str, which: int, asked: bool = True) -> None:
        """Myset ``which`` (0, 1) of the run is on: the mode, the settings that only it has, the badge; and when the lens rule
        ``asked`` for it in this step, its request and the finished mode change."""
        n = self.mysets[which]
        want: Record = {
            "mode dial": MYSET1_DIAL + n - 1,
            "settings": VALUES[which],
            "badge": n + 1,
        }
        if asked:
            want |= {"asked for by the lens rule": True, "mode change finished": True}

        def now() -> Record:
            badge = self.lab.block(BADGE[0])
            got: Record = {
                "mode dial": self.lab.dial(),
                "settings": {i: self.lab.ask("get", id=i) for i in OUTSIDE},
                "badge": badge[BADGE[1]] if badge else None,
            }
            if asked:
                done = [r["args"]["mode"]["dial"] for r in self.seen("myset_mode")]
                got["asked for by the lens rule"] = ASKED in self.rule()
                got["mode change finished"] = want["mode dial"] in done
            return got

        self.lab.until(lambda: now() == want)
        self.c.measure(step, now(), want)
        self.note(step)

    def is_p(self, step: str) -> None:
        """No Myset is on, and the lens rule ran and asked for none in this step."""
        self.lab.wait(3)
        ran = bool(self.seen("myset_lens"))
        got = {"mode dial": self.lab.dial(), "ran": ran, "asked": ASKED in self.rule()}
        want = {"mode dial": DIALS["P"], "ran": True, "asked": False}
        self.c.measure(step, got, want)
        self.note(step)

    def note(self, step: str) -> None:
        """What the log says about the step: the answers to the open questions of the notes."""
        self.c.notes[step] = [
            {k: r[k] for k in ("time_us", "event", "args")}
            for r in self.c.records[self.since :]
            if r["event"] in KEPT
        ]

    @contextlib.contextmanager
    def away(self) -> Any:
        """The camera leaves the cable and comes back; the step then has the records of its new start."""
        self.c.log("")
        with self.c.released():
            yield
        self.since = len(self.c.records)
        # a new start can clear the ring or go on in it, so its own boot record says where it begins
        found, ends, _ = camrun.read_log(self.c.env.link, self.c.env.words)
        boots = [r["seq"] for r in found if r["event"] == "boot"]
        self.c.records += [
            r for r in found if r["cpu"] == 0 and r["seq"] >= max(boots, default=0)
        ]
        self.c.rings.seen = list(ends)


def free_mysets(c: CameraCase) -> tuple[int, int]:
    """Two Mysets with no data."""
    free = [n for n in range(1, 5) if not c.lab.ask("get", id=999 + n)]
    c.require("two Mysets with no data", len(free) >= 2, free)
    return free[0], free[1]


def begin(c: CameraCase) -> Swaps:
    """Two Mysets with their own settings, no link, P."""
    for number, text in TEXTS.items():
        c.lab.texts += [""] * (number + 1 - len(c.lab.texts))
        c.lab.texts[number] = text
    links = c.lab.peek(STORE, STORED)
    models = [links[8 * n : 8 * n + 4] for n in range(4)]
    empty = links[40:] != b"MLN1" or not any(map(any, models))
    c.require("no lens linked to a Myset", empty, links.hex())
    sleep = c.lab.ask("get", id=SLEEP)
    c.require("Custom Menu, Utility, Sleep: 1min", sleep == 6, sleep)
    s = Swaps(c, free_mysets(c))
    c.require("a lens attached", bool(s.lens()), hex(s.lens()))
    c.start({IAUTO: 0, **OUTSIDE})
    c.wrote |= {ROW, MYSET_ON}
    if c.lab.ask("get", id=ROW):  # the cable may not write this setting
        s.choose("Mysets by Lens", choose="Off")
    for n, value in zip(s.mysets, VALUES):
        c.wrote |= {999 + n, 1003 + n}
        c.put(value)
        s.choose(f"Myset{n}", choose="Set")
    c.put(OUTSIDE)
    return s


def end(s: Swaps) -> None:
    """The camera has no link again: Reset takes the link and the data away."""
    s.leave()
    for n in s.mysets:
        s.choose(f"Myset{n}", choose="Reset")
    left = [s.lab.word(STORE + 8 * n) for n in range(4)]
    s.c.measure("lenses linked on the camera", left, [0] * 4)


def restart(env: envs.CameraEnv) -> None:
    """The camera saves its settings and starts again, with the cable in."""
    cam = camrecipes.Cam(env.opener("mtp"), say=env.said.append)
    camrecipes.start_shooting(cam)
    link = camrecipes.restart_camera(cam, "mtp", env.opener)
    assert link is not None
    camprim.live(link, 0x200)
    link.close()


def back_with(env: envs.CameraEnv, lens: int) -> None:
    """Wait until the camera is on the cable again, with this lens attached."""
    end = time.monotonic() + PERSON
    while time.monotonic() < end:
        time.sleep(3)
        try:
            link = env.opener("mtp")
        except UnavailableError:
            continue  # it is off, or not on the cable yet
        try:
            data = camprim.peek(link, PRESENT + UNCACHED, 2)
            model = camprim.peek(link, MODEL + UNCACHED, 4)
        except UnavailableError:
            continue  # it goes off now
        finally:
            link.close()
        if any(data) and int.from_bytes(model, "little") == lens:
            return
    raise NotRun(f"the camera did not come back with that lens in {PERSON:.0f} s")


def restarts(s: Swaps) -> None:
    """Three starts with the same lens, in P."""
    for n in range(1, 4):
        with s.away():
            restart(s.c.env.env)
        s.is_p(f"start {n} with the same lens: no Myset")


def movie_swap(s: Swaps) -> None:
    """The first lens goes on while a movie records."""
    link, cam = s.c.env.link, s.c.env.cam
    before = web.movies(link)
    recorder = cammovie.MovieRecorder(link, cam)
    recorder._press_start("start (a lens change in a movie)")
    s.swap(
        "While the movie records: take the lens off and attach the FIRST lens again."
    )
    s.c.measure("no Myset before the movie ends", ASKED in s.rule(), False)
    s.c.notes["the lens change ended the movie"] = not recorder.running()
    if recorder.running():
        recorder._press("stop (a lens change in a movie)")
    s.is_on("after the movie: the first lens's Myset", 0)
    s.lab.until(lambda: len(web.movies(link)) > len(before), 30)
    camrecipes.wait_card_idle(cam, 30.0)
    for name, (handle, size) in web.movies(link).items():
        if name not in before:
            copy = envs.evidence_path(envs.REPORTS / "cases", name)
            envs.keep_and_delete(link, handle, size, copy)


@camera("Mysets by Lens", seconds=900, uses=("mysets",), movie=True)
def test_two_lenses(c: CameraCase) -> None:
    """I change between two lenses in live view, in a movie and while the camera is off, and each brings its Myset."""
    s = begin(c)
    first = s.lens()
    s.mark()
    s.choose(f"Myset{s.mysets[0]}", choose="Link Lens")
    s.is_on("Link Lens: the attached lens's Myset", 0)

    s.leave()
    s.choose("Mysets by Lens", choose="Off")
    s.mark()
    s.choose("Mysets by Lens", choose="On")
    s.is_on("Off, then On, with the same lens", 0)

    s.leave()
    s.mark()
    s.swap("Take the lens off, wait 2 seconds, and attach the SAME lens again.")
    s.is_on("the same lens off and on again", 0)

    s.mark()
    s.swap("Take the lens off and attach the SECOND lens.")
    second = s.lens()
    c.require("another lens", second not in (0, first), hex(second))
    s.lab.until(lambda: NO_LINK in s.rule())
    c.measure("a lens with no link: the rule", NO_LINK in s.rule(), True)
    s.is_on("a lens with no link: the Myset stays on", 0, asked=False)
    s.mark()
    s.choose(f"Myset{s.mysets[1]}", choose="Link Lens")
    s.is_on("Link Lens: the second lens's Myset", 1)

    s.leave()
    s.mark()
    movie_swap(s)

    s.leave()
    restarts(s)

    with s.away():
        tell(
            "Switch the camera off, attach the SECOND lens, and switch it on. If it asks for the USB mode, choose MTP."
        )
        back_with(c.env.env, second)
    s.is_on("another lens at the start", 1)

    s.leave()
    asleep(s, first, second)
    end(s)


def asleep(s: Swaps, first: int, second: int) -> None:
    """Sleep and wake without the cable. The camera writes its log to the card then, and the script reads it there."""
    with s.away():
        tell(
            "Pull the cable out, and switch the camera on. Then:\n"
            "1. Wait until the camera sleeps (1 minute), and half-press the shutter button to wake it.\n"
            "2. Wait until it sleeps again. Attach the FIRST lens, and half-press the shutter button.\n"
            "3. Wait 5 seconds, switch the camera off, and plug the cable in. If it asks for the USB mode, choose MTP."
        )
        back_with(s.c.env.env, first)
    log = list(
        eventlog.decode(envs.card_file(s.c.env.link, "EPM2LOG.BIN"), s.c.env.words)
    )
    last = max(r["session"] for r in log if "session" in r)
    records = [r for r in log if r.get("session") == last]
    s.c.notes["sleep: the log"] = [
        {k: r[k] for k in ("time_us", "event", "args")}
        for r in records
        if r["event"] in KEPT
    ]
    got = sleep_steps(records, first, second)
    s.c.measure("sleep", got, dict.fromkeys(got, True))
    s.is_on("after sleep and a new start: the first lens's Myset", 0, asked=False)


def sleep_steps(records: list[Record], first: int, second: int) -> dict[str, bool]:
    """Judge the log of the run without the cable: ``second`` is on at the start and through one sleep, and ``first`` goes
    on in the next sleep. ``records``: of that start only."""
    asleep = [i for i, r in enumerate(records) if _gui(r) >> 12 == 2]
    woke = [
        i
        for i, r in enumerate(records)
        if _gui(r) >> 12 == 5 and any(j < i for j in asleep)
    ]
    rule = [
        (i, int(str(r["args"]["lens"]), 0), r["args"]["at"]["what"])
        for i, r in enumerate(records)
        if r["event"] == "myset_lens"
    ]
    asked = [(i, lens) for i, lens, what in rule if what == ASKED]
    done = [i for i, r in enumerate(records) if r["event"] == "myset_mode"]
    return {
        "the camera slept twice": len(woke) >= 2,
        "the same lens after sleep brings no Myset": all(x != second for _, x in asked),
        "the other lens after sleep brings its Myset": any(
            x == first and any(j > i for j in done) for i, x in asked
        ),
    }


def _gui(record: Record) -> int:
    """The new GUI state of a gui_state record, else 0."""
    if record["event"] != "gui_state":
        return 0
    return int(str(record["args"]["state"]), 0)
