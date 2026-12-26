"""Mysets by Lens with two real lenses: the script does and judges every step, and a person changes the lens when the
terminal says so (experiments/2026-12-26-lens-myset/NOTES.md, section 7). It is no regression case.

    uv run pytest tests/on_request/test_lens_swaps.py -m e2e --build NAME --sha256 HEX

What each step's log must say is in tests/lensjudge.py. A step whose log lost a record has no verdict, and then the run
does not pass. The links are taken away at the end, also after an error, Ctrl-C or a lost cable.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator

import envs
import lensjudge as judge
import webcamlab as web
from envs import tell
from featurecases import CameraCase, NotRun, camera
from cameralab import UNCACHED
from featurelab import DIALS
from lensjudge import MYSET1, STORE, STORED, Record, Verdict

from epm2mod import cammovie, camprim, camrecipes, camrun, eventlog
from epm2mod.errors import UnavailableError

#: The camera's lens (gen/myset/lens.s), and the live view's badge (data-model block, byte).
PRESENT, MODEL = 0x604F651E, 0x604F67B0
BADGE = (37, 6)
#: Settings: exposure compensation, ISO, Mysets by Lens, Mysets for iAUTO, Sleep (6 = 1 minute, as Olympus sets it), and
#: the Myset that is on.
EV, ISO, ROW, IAUTO, SLEEP, MYSET_ON = 2, 6, 37, 442, 32, 41
#: What only the first Myset has, what only the second has, and the settings outside.
VALUES: tuple[dict[int, int], ...] = ({EV: 170, ISO: 0}, {EV: 0, ISO: 1536})
OUTSIDE = {EV: 0, ISO: 0}
#: How long the script waits for a person, and after a step for what must not happen (s).
PERSON, SETTLE = 900.0, 2.0
#: The menu texts of the feature by id (gen/myset/mkspec_lens.py).
TEXTS = {1808: "Mysets by Lens", 1809: "Link Lens"}
#: What a person does when the cable is lost and the links are still on the camera.
PLUG_IN = (
    "The camera does not answer, and it still has the links of this run. Plug the cable in and switch the camera on. If it "
    "asks for the USB mode, choose MTP."
)


class Swaps:
    """The camera, the two Mysets of the run, and what the log said since the last step."""

    def __init__(self, c: CameraCase, mysets: tuple[int, int], store: bytes) -> None:
        self.c, self.lab, self.mysets, self.store = c, c.lab, mysets, store
        self.since, self.lost = 0, 0
        #: the steps with no verdict, and why
        self.unclear: list[str] = []

    def mark(self) -> None:
        """A step begins here."""
        self.c.log("")
        self.since, self.lost = len(self.c.records), self.c.rings.lost

    def records(self) -> list[Record]:
        """The records since the step began."""
        self.c.log("")
        return self.c.records[self.since :]

    def step(
        self,
        name: str,
        says: Callable[[list[Record]], Verdict],
        got: Callable[[], Record],
        want: Record,
    ) -> None:
        """Judge the step by its log and by what the camera reads now; no verdict when the log lost a record."""

        def right() -> bool:
            return all(says(self.records()).values()) and got() == want

        self.lab.until(right)
        self.lab.wait(SETTLE)
        records = self.records()
        self.evidence(name, records)
        if lost := self.c.rings.lost - self.lost:
            self.unclear.append(f"{name}: the log lost {lost} records")
            return
        said = says(records)
        self.c.measure(name, said | got(), dict.fromkeys(said, True) | want)

    def evidence(self, name: str, records: list[Record]) -> None:
        """Keep the step's records: they answer the open questions of the notes."""
        self.c.notes[name] = [
            {k: r[k] for k in ("time_us", "event", "args")}
            for r in judge.ordered(records)
        ]

    def dial(self, which: int) -> int:
        """The mode dial's state of Myset ``which`` (0, 1) of the run."""
        return MYSET1 + self.mysets[which] - 1

    def reads(self) -> Record:
        """What the camera has now: the mode, the settings and the badge."""
        badge = self.lab.block(BADGE[0])
        return {
            "mode dial": self.lab.dial(),
            "settings": {i: self.lab.ask("get", id=i) for i in OUTSIDE},
            "badge": badge[BADGE[1]] if badge else None,
        }

    def myset(self, which: int) -> Record:
        """What ``reads`` gives with Myset ``which`` on."""
        return {
            "mode dial": self.dial(which),
            "settings": VALUES[which],
            "badge": self.mysets[which] + 1,
        }

    def linked(self) -> Record:
        """``reads``, and the row and the links."""
        links = judge.links(self.lab.peek(STORE, STORED))
        return {
            **self.reads(),
            "Mysets by Lens": self.lab.ask("get", id=ROW),
            "links": {n: hex(lens) for n, lens in enumerate(links, 1) if lens},
        }

    def lens(self) -> int:
        """The model of the lens on the camera, or 0."""
        attached = self.lab.word(PRESENT) & 0xFFFF
        return self.lab.word(MODEL) if attached else 0

    def swap(self, name: str, text: str, right: Callable[[int], bool]) -> None:
        """A person changes the lens; go on when the lens was off and the right one is on. What the camera's memory said
        meanwhile goes into the notes: compared with the lens_report records, it shows whether the camera takes a lens
        event only after the next lens is on."""
        tell(text)
        seen: list[tuple[float, int]] = []
        start = self.lab.clock()

        def back() -> bool:
            lens = self.lens()
            if not seen or seen[-1][1] != lens:
                seen.append((round(self.lab.clock() - start, 2), lens))
            off = any(x == 0 for _, x in seen) or any(
                judge.reported(r) == 0 for r in self.records()
            )
            return off and right(lens)

        done = self.lab.until(back, PERSON)
        self.c.notes[f"{name}: the lens in memory (s, model)"] = [
            (t, hex(x)) for t, x in seen
        ]
        if not done:
            raise NotRun(f"no lens as asked in {PERSON:.0f} s after: {text}")

    def leave(self) -> None:
        """P on the mode screen, with the settings outside."""
        self.lab.live_view()
        self.lab.mode("P")
        self.lab.live_view()
        self.lab.ask("put", values=OUTSIDE)

    def choose(self, *rows: str, choose: str) -> None:
        """A value in Shooting Menu 1, Reset/Myset; then live view."""
        self.lab.menu("Shooting Menu 1", "Reset/Myset", *rows, choose=choose)

    @contextlib.contextmanager
    def away(self) -> Iterator[Record]:
        """The camera leaves the cable and comes back. The step then has the records since its first new start. Gives the
        last record from before."""
        self.c.log("")
        last = next((r for r in self.c.records[::-1] if r["cpu"] == 0), {})
        with self.c.released():
            yield last
        found, ends, _ = camrun.read_log(self.c.env.link, self.c.env.words)
        found = [r for r in found if r["cpu"] == 0]
        # the ring goes on after a start, or begins again when its memory was lost
        goes_on = any(same(r, last) for r in found)
        boots = [
            r["seq"]
            for r in found
            if r["event"] == "boot" and not (goes_on and r["seq"] <= last["seq"])
        ]
        self.since = len(self.c.records)
        self.c.records += [r for r in found if boots and r["seq"] >= boots[0]]
        self.c.rings.seen = list(ends)
        self.lost = self.c.rings.lost

    def started(self, name: str) -> bool:
        """The log has the record of the new start; without it the step has no verdict."""
        new = any(r["event"] == "boot" for r in self.records())
        if not new:
            self.unclear.append(f"{name}: the log has no record of a new start")
        return new


def same(a: Record, b: Record) -> bool:
    """One record of the log, read twice."""
    return all(a.get(k) == b.get(k) for k in ("cpu", "seq", "time_us", "event", "args"))


def free_mysets(c: CameraCase) -> tuple[int, int]:
    """Two Mysets with no data."""
    free = [n for n in range(1, 5) if not c.lab.ask("get", id=999 + n)]
    c.require("two Mysets with no data", len(free) >= 2, free)
    return free[0], free[1]


def begin(c: CameraCase) -> Swaps:
    """Two Mysets with their own settings, no link, P."""
    store = c.lab.peek(STORE, STORED)
    works, _ = judge.left(b"", store)
    c.require("no lens linked to a Myset", judge.empty(store), works or store.hex())
    for number, text in TEXTS.items():
        c.lab.texts += [""] * (number + 1 - len(c.lab.texts))
        c.lab.texts[number] = text
    sleep = c.lab.ask("get", id=SLEEP)
    c.require("Custom Menu, Utility, Sleep: 1min", sleep == 6, sleep)
    s = Swaps(c, free_mysets(c), store)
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


# ---- the end


def take_links_away(s: Swaps) -> None:
    """Reset takes the link and the data of the run's Mysets away."""
    camrun.to_live_view(s.c.env.link, s.lab.wait, camrun.PACE)
    s.leave()
    links = judge.links(s.lab.peek(STORE, STORED))
    for n in s.mysets:
        if links[n - 1] or s.lab.ask("get", id=999 + n):
            s.choose(f"Myset{n}", choose="Reset")


def reconnect(s: Swaps) -> None:
    """A person brings the camera back to the cable, and the case uses the new link."""
    env = s.c.env.env
    with contextlib.suppress(Exception):  # the link may be gone already
        env.link.close()
    env.link = None
    tell(PLUG_IN)
    back_with(env, None)
    env.link = env.opener("mtp")
    env.cam.link = env.link
    camrecipes.start_shooting(env.cam)
    s.c.env.link = s.lab.link = env.link
    s.c.rings = camrun.Rings(env.link, s.c.env.words)


def leave_no_link(s: Swaps) -> None:
    """The camera has no link again, also when the run stopped halfway, and the terminal says what the store still has."""
    after = None
    try:
        for again in (False, True):
            try:
                if again:
                    reconnect(s)
                take_links_away(s)
                after = s.lab.peek(STORE, STORED)
                break
            except Exception as error:  # a lost cable, or a screen that no key left
                s.c.notes["the end, try " + "12"[again]] = repr(error)
    finally:  # also after a second Ctrl-C
        if after is None:
            a, b = s.mysets
            idle: list[str] = []
            works = [
                f"unknown, the camera did not answer. Shooting Menu 1, Reset/Myset, Myset{a} and Myset{b}: Reset takes "
                "the link away"
            ]
        else:
            works, idle = judge.left(s.store, after)
        for line in works + idle:
            tell(f"Left on the camera: {line}.")
        s.c.notes["the store before and after"] = [s.store.hex(), after and after.hex()]
        s.c.notes["left on the camera"] = works + idle
        s.c.measure("links left on the camera", works, [])


# ---- steps with a start


def restart(env: envs.CameraEnv) -> None:
    """The camera saves its settings and starts again, with the cable in."""
    cam = camrecipes.Cam(env.opener("mtp"), say=env.said.append)
    camrecipes.start_shooting(cam)
    link = camrecipes.restart_camera(cam, "mtp", env.opener)
    assert link is not None
    camprim.live(link, 0x200)
    link.close()


def back_with(env: envs.CameraEnv, lens: int | None) -> None:
    """Wait until the camera is on the cable again, with this lens attached (None: any, or none)."""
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
        if lens is None or (any(data) and int.from_bytes(model, "little") == lens):
            return
    raise NotRun(f"the camera did not come back as asked in {PERSON:.0f} s")


def restarts(s: Swaps, first: int) -> None:
    """Three starts with the same lens, in P."""
    for n in range(1, 4):
        with s.away():
            restart(s.c.env.env)
        name = f"7. start {n} with the same lens"
        if s.started(name):
            p = {"mode dial": DIALS["P"], "settings": OUTSIDE, "badge": 0}
            s.step(name, lambda log: judge.same_start(log, first), s.reads, p)


def other_start(s: Swaps, second: int) -> None:
    """The second lens goes on while the camera is off."""
    with s.away():
        tell(
            "Switch the camera off, attach the SECOND lens, and switch it on. If it asks for the USB mode, choose MTP."
        )
        back_with(s.c.env.env, second)
    name = "8. a start with the second lens"
    if s.started(name):
        says = lambda log: judge.other_start(log, second, s.dial(1))  # noqa: E731
        s.step(name, says, s.reads, s.myset(1))


# ---- the movie


def movie_swap(s: Swaps, first: int) -> None:
    """The first lens goes on while a movie records."""
    link, cam = s.c.env.link, s.c.env.cam
    before = web.movies(link)
    recorder = cammovie.MovieRecorder(link, cam)
    s.mark()
    recorder._press_start("start (a lens change in a movie)")
    try:
        text = "While the movie records: take the lens off and attach the FIRST lens again."
        s.swap("6. movie", text, lambda lens: lens == first)
        s.lab.wait(SETTLE)  # a request that does not wait for the end comes now
    finally:
        if recorder.running():
            recorder._press("stop (a lens change in a movie)")
    if not s.lab.until(lambda: camprim.gui_state(link) >> 8 != 0x53, 15):
        recorder._back_to_live()  # the shot screen 0x5302 can wait for one more press
    name = "6. a lens change in a movie"
    says = lambda log: judge.movie(log, first, s.dial(0))  # noqa: E731
    s.step(name, says, s.reads, s.myset(0))
    if (at := judge.ended(s.records())) is not None:
        s.c.notes["6. the recording"] = {
            "ended at (µs)": at[0],
            "the lens was back before that": at[1],
        }
    s.lab.until(lambda: len(web.movies(link)) > len(before), 30)
    camrecipes.wait_card_idle(cam, 30.0)
    made = {n: x for n, x in web.movies(link).items() if n not in before}
    for file, (handle, size) in made.items():
        copy = envs.evidence_path(envs.REPORTS / "cases", file)
        envs.keep_and_delete(link, handle, size, copy)
    s.c.measure("6. movie files", len(made), 1)


# ---- sleep


def asleep(s: Swaps, first: int, second: int) -> None:
    """Sleep and wake without the cable. The camera writes its log to the card then, and the script reads it there."""
    with s.away() as last:
        tell(
            "Pull the cable out, and switch the camera on. Then:\n"
            "1. Wait until the camera sleeps (1 minute), and half-press the shutter button to wake it.\n"
            "2. Wait until it sleeps again. Attach the FIRST lens, and half-press the shutter button.\n"
            "3. Wait 5 seconds, switch the camera off, and plug the cable in. If it asks for the USB mode, choose MTP."
        )
        back_with(s.c.env.env, first)
    name = "9. sleep and wake"
    file = envs.card_file(s.c.env.link, "EPM2LOG.BIN")
    log, why = one_start(list(eventlog.decode(file, s.c.env.words)), last)
    s.evidence(name, log)
    if why:
        s.unclear.append(f"{name}: {why}")
    else:
        said = judge.sleeps(log, second, first, s.dial(0))
        s.c.measure(name, said, dict.fromkeys(said, True))
    # one more start came after it, so this says only that the Myset stayed on
    s.step("9. after one more start", lambda _: {}, s.reads, s.myset(0))


def one_start(log: list[Record], last: Record) -> tuple[list[Record], str]:
    """The records of the start in which the camera slept, from a whole log file; and why they give no verdict, or "".
    ``last``: a record from before the cable was pulled out."""
    known = next((i for i, r in enumerate(log) if "event" in r and same(r, last)), None)
    if known is None:
        return [], "the card's log does not reach back to the step before"
    after = log[known + 1 :]
    slept = [
        r["session"] for r in after if "event" in r and judge.gui(r) == judge.ASLEEP
    ]
    if not slept:
        return [r for r in after if "event" in r], ""
    of = [i for i, r in enumerate(after) if r.get("session") == slept[-1]]
    lost = [
        r
        for r in after[: of[-1] + 1]
        if r.get("marker") in ("gap", "damaged", "truncated", "garbage")
        and r.get("cpu", 0) == 0
    ]
    why = f"the card's log lost records: {lost}" if lost else ""
    return [after[i] for i in of if "event" in after[i]], why


# ---- the run


def nine_steps(s: Swaps) -> None:
    """The nine steps."""
    first = s.lens()
    s.mark()
    s.choose(f"Myset{s.mysets[0]}", choose="Link Lens")
    linked = {"Mysets by Lens": 1, "links": {s.mysets[0]: hex(first)}}
    says = lambda log: judge.link(log, first, s.dial(0))  # noqa: E731
    s.step("1. Link Lens", says, s.linked, s.myset(0) | linked)

    s.leave()
    s.mark()
    s.choose("Mysets by Lens", choose="Off")
    p = {"mode dial": DIALS["P"], "settings": OUTSIDE, "badge": 0}
    off = p | linked | {"Mysets by Lens": 0}
    s.step("2. Mysets by Lens: Off", judge.row_off, s.linked, off)
    s.mark()
    s.choose("Mysets by Lens", choose="On")
    says = lambda log: judge.row_on(log, first, s.dial(0))  # noqa: E731
    s.step("2. Mysets by Lens: On", says, s.linked, s.myset(0) | linked)

    s.leave()
    s.mark()
    text = "Take the lens off, wait 2 seconds, and attach the SAME lens again."
    s.swap("3. the same lens", text, lambda lens: lens == first)
    says = lambda log: judge.reattached(log, first, s.dial(0))  # noqa: E731
    s.step("3. the same lens off and on", says, s.reads, s.myset(0))

    s.lab.ask("put", values=OUTSIDE)  # the Myset loaded again would undo this
    s.mark()
    text = "Take the lens off and attach the SECOND lens."
    s.swap("4. the second lens", text, lambda lens: lens not in (0, first))
    second = s.lens()
    says = lambda log: judge.unlinked(log, second)  # noqa: E731
    kept = s.myset(0) | {"settings": OUTSIDE}
    s.step("4. a lens with no link", says, s.reads, kept)

    s.mark()
    s.choose(f"Myset{s.mysets[1]}", choose="Link Lens")
    linked["links"] = {s.mysets[0]: hex(first), s.mysets[1]: hex(second)}
    says = lambda log: judge.link(log, second, s.dial(1))  # noqa: E731
    s.step("5. Link Lens, the second lens", says, s.linked, s.myset(1) | linked)

    s.leave()
    movie_swap(s, first)
    s.leave()
    restarts(s, first)
    other_start(s, second)
    s.leave()
    asleep(s, first, second)


@camera("Mysets by Lens", seconds=900, uses=("mysets",), movie=True)
def test_two_lenses(c: CameraCase) -> None:
    """I change between two lenses in live view, in a movie and while the camera is off, and each brings its Myset."""
    s = begin(c)
    try:
        nine_steps(s)
    finally:
        leave_no_link(s)
    if s.unclear:
        c.notes["no verdict"] = s.unclear
        if all(m["measured"] == m["expected"] for m in c.measures):
            raise NotRun(f"no verdict: {'; '.join(s.unclear)}")
        c.measure("steps with no verdict", s.unclear, [])
