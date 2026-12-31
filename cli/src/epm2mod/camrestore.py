"""Put a camera back to the settings of a snapshot (``epm2mod camera restore``, the camera test suite).

What the camera keeps (V code and V lab 2026-12-25, the notes of the camera-restore experiment):

- The settings table: each info id's current value, its stored value, and for ids 0 to 700 two bank copies, from which
  a change of the shooting mode loads the stored value (bank 0 for P, A, S, M; bank 1 for ART, SCN, movie).
- The mode dial's state (parameter tag 0x9954), which the camera starts in. The table does not hold it.
- The Mysets (tag 0x85D4): 9 blocks of 1,402 values. Settings 1000 to 1007 only say whether a Myset was saved.

Each write here is a plain store in RAM: it changes no other value and does no action. ``prm psave 8`` then saves the
store that holds all three to flash, as the camera does at power-off. The links of Mysets by Lens are in the other store,
which ``prm psave 4`` saves.
"""

from __future__ import annotations

import base64
import csv
import re
import struct
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import camprim, camrecipes, camrun, camshell
from .cammovie import firmware_label
from .camlink import Transport
from .camrecipes import Cam
from .errors import Epm2ModError, UnavailableError

#: The parameter store's index in the uncached view: {u16 tag, u16 count, u32 address} by tag >> 4.
TAGS = 0xA03A0E38
#: The Mysets' tag and its count of 32-bit values.
MYSETS, MYSET_VALUES = 0x85D4, 12618
#: The settings that say whether bank 1 to 8 holds a saved Myset (Myset n: banks n and n + 4).
FLAGS = range(1000, 1008)
#: Mysets by Lens (1 = On), and what to say when a snapshot has no links.
MYSETS_BY_LENS = 37
LINKS_LEFT_OUT = (
    "this snapshot does not hold which lens is linked to which Myset (only USB mode MTP reads that), and a restore of it "
    "does not change the links: check them in Shooting Menu 1, Reset/Myset"
)
#: Where the links are (gen/myset/lens.s: 11 words, the signature last). No tag covers them, so a restore writes them
#: through the last tag of the same store, {tag, count, address}, with an index past its two values: ``prm setval`` has
#: no bounds check (V code and V lab 2026-12-30).
LINKS, LINKS_AT, LINKS_SIZE = "the lenses linked to the Mysets", 0x60404400, 44
LINKS_TAG = (0xE014, 2, 0x603F74B0)
SAVE_LINKS = "prm psave 4"
#: The last setting with a stored value and bank copies.
LAST_STORED = 700
#: The mode dial's states of P, A, S and M, one column of the mode screen from top to bottom, and how many presses of
#: right lead to that column from the other places: ART, iAUTO, SCN, movie.
P, M = 1, 4
TO_COLUMN = {51: 4, 49: 3, 42: 2, 10: 1}
#: The mode dial's states with Myset1 to Myset4 on. MENU and OK alone leave one, for the shooting mode from before it.
IN_A_MYSET = range(53, 57)
#: The GUI state of live view in movie mode. MENU opens the mode screen there too.
MOVIE_LIVE_VIEW = 0x5300
#: The wait after MENU and after OK on the mode screen (s), as the release scripts have it.
MODE_WAIT = 2.0
#: How the line of a setting that is not back starts.
LEFT = "NOT back"
#: The lines of an ordinary restore: a setting, and a value in a Myset.
ORDINARY = re.compile(rf"app Set_Camera|prm setval [0-9a-f]{{4}}{MYSETS:04x} ")
#: The line that writes the mode dial's state.
DIAL = "prm setval 9954 "
#: The settings that follow the shooting mode, with the aperture and the shutter time of S, A and M: the mode screen's keys
#: write them, and a value of another mode written before the keys would stay in the bank copy (V lab 2026-12-25).
MODE_IDS = frozenset({3, 4, 24, 26, 43, 108, 109})
#: The aperture (3) and the shutter time (4), and the mode dial's states of the modes in which the user sets them.
OWN_MODES = {3: (2, 4), 4: (3, 4)}
#: How often the table is read and written again when a value does not hold.
ROUNDS = 3


@dataclass(frozen=True)
class Change:
    """One value to write back: what it is, the setting id (None for the dial and a Myset's value), the shell line."""

    what: str
    info: int | None
    now: int
    want: int
    line: str

    @property
    def where(self) -> str:
        """What a report adds to the values when they are not the ones that the user sees."""
        copy = self.line.startswith("mcon ")
        return " in the camera's copy for another shooting mode" if copy else ""


@dataclass
class Result:
    """What a restore did: a line for each setting that is back and that is not, and what the camera sets by itself."""

    back: list[str] = field(default_factory=list)
    left: list[str] = field(default_factory=list)
    held: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        """Return a line per setting: what is back, what the camera sets by itself, and what is ``LEFT``."""
        titles = (
            ("back", self.back),
            ("set by the camera itself", self.moved),
            ("held, would send", self.held),
            (LEFT, self.left),
        )
        return [f"{title}: {line}" for title, lines in titles for line in lines]


def state_ids(path: Path) -> dict[int, str]:
    """Return the settings of the table ``cam_restore`` that the camera changes by itself, each with the reason."""
    with open(path, newline="") as fh:
        rows = csv.DictReader(fh, delimiter="\t")
        return {int(r["id"]): r["why"] for r in rows if r["class"] == "state"}


def read_mysets(link: Transport) -> str:
    """Return the values of all Mysets, packed (``unpack``).

    Raises:
        UnavailableError: the camera has no memory read, or its store is not where this firmware has it.
    """
    entry = camprim.peek(link, TAGS + 8 * (MYSETS >> 4), 8)
    tag, count, address = struct.unpack("<HHI", entry)
    if (tag, count) != (MYSETS, MYSET_VALUES):
        raise UnavailableError(
            "the firmware's settings store is not where it was expected"
        )
    raw = camprim.peek(link, address + 0x40000000, 4 * MYSET_VALUES)
    return base64.b64encode(zlib.compress(raw)).decode()


def read_links(link: Transport) -> str | None:
    """Return the memory of the links of Mysets by Lens in hex; None when ``LINKS_TAG`` is not where this firmware has it,
    so that no restore writes there.
    """
    entry = camprim.peek(link, TAGS + 8 * (LINKS_TAG[0] >> 4), 8)
    if struct.unpack("<HHI", entry) != LINKS_TAG:
        return None
    return camprim.peek(link, LINKS_AT + 0x40000000, LINKS_SIZE).hex()


def unpack(mysets: str) -> tuple[int, ...]:
    """Return the values that ``read_mysets`` packed."""
    raw = zlib.decompress(base64.b64decode(mysets))
    return struct.unpack(f"<{MYSET_VALUES}I", raw)


def take(link: Transport, mode: str) -> dict[str, Any]:
    """Return the camera's snapshot, with all that ``restore`` needs. ``mode`` is the link's USB mode: only MTP reads
    the Mysets' values, the links to lenses and the build label (``mysets``, ``links`` and ``label`` are None in USB mode
    Storage).
    """
    return _complete(link, mode, camshell.take_snapshot(link.shell, link.guard.allow))


def read(link: Transport, mode: str) -> dict[str, Any]:
    """Return the parts of ``take`` that a restore compares. It leaves out the battery lines: a restore reads often, and
    ``pwr vbat`` can latch the camera's battery level at 1 (camera run 020, 2026-12-15).
    """
    lines = ("app tool getmodeinfo", "prm getval 9954", "sdk api E01")
    document = camshell.snapshot({line: camprim.shell(link, line) for line in lines})
    del document["answers"]
    return _complete(link, mode, document)


def _complete(link: Transport, mode: str, document: dict[str, Any]) -> dict[str, Any]:
    """Add to a snapshot what no shell line answers: the serial, the build label, the Mysets and their links."""
    document["serial"] = camprim.camera_serial(link)
    document["label"] = document["mysets"] = document["links"] = None
    if mode == "mtp":
        document["label"] = firmware_label(link.peek)
        document["mysets"] = read_mysets(link)
        document["links"] = read_links(link)
    return document


def saved_mysets(snapshot: Mapping[str, Any]) -> list[int]:
    """Return the numbers of the Mysets that the snapshot's flags show as saved."""
    table = snapshot["settings"]
    return [
        n
        for n in range(1, 5)
        if any(table.get(str(i), [0])[0] for i in (999 + n, 1003 + n))
    ]


def lacks_links(snapshot: Mapping[str, Any]) -> bool:
    """Return whether Mysets by Lens is On in the snapshot, and its links are not in it."""
    on = snapshot["settings"].get(str(MYSETS_BY_LENS), [0])[0] == 1
    return bool(on and not snapshot.get("links"))


def kept_blocks(snapshot: Mapping[str, Any]) -> set[int]:
    """Return the blocks of the Mysets' values that hold something of the owner's: a saved Myset's two, and block 0,
    the settings outside, while a Myset is on. The camera reads no other block."""
    table = snapshot["settings"]
    saved = {i - 999 for i in FLAGS if table.get(str(i), [0])[0]}
    on = table.get("41", [0])[0] or (snapshot.get("dial") or 0) in range(53, 57)
    return saved | ({0} if on else set())


def check_same(saved: Mapping[str, Any], now: Mapping[str, Any]) -> None:
    """Refuse a snapshot that is not of this camera with these settings.

    Raises:
        Epm2ModError: the reason; nothing was written.
    """
    if not saved.get("serial"):
        raise Epm2ModError(
            "the snapshot does not name its camera: only a snapshot with a serial can be restored"
        )
    if saved["serial"] != now.get("serial"):
        raise Epm2ModError(
            f"the snapshot is of the camera {saved['serial']}, and this is {now.get('serial') or 'unknown'}"
        )
    if set(saved["settings"]) != set(now["settings"]):
        raise Epm2ModError(
            "the firmware on the camera has other settings than the snapshot"
        )


def changes(
    saved: Mapping[str, Any], now: Mapping[str, Any], names: Mapping[int, str]
) -> list[Change]:
    """Return what differs from the snapshot, in the order to write it: a Myset's flag after its values, so that a
    restore that stops halfway leaves no Myset that looks saved and is not. The mode dial comes last.
    """
    out: list[Change] = []
    kept, have = saved.get("mysets"), now.get("mysets")
    if kept and have and kept != have:
        blocks = kept_blocks(saved)
        for i, (want, value) in enumerate(zip(unpack(kept), unpack(have))):
            block = i // (2 * (LAST_STORED + 1))
            if want != value and block in blocks:
                what = (
                    f"Myset{(block - 1) % 4 + 1}'s settings"
                    if block
                    else "the settings outside a Myset"
                )
                out.append(
                    Change(
                        what,
                        None,
                        value,
                        want,
                        f"prm setval {i:04x}{MYSETS:04x} {want:x}",
                    )
                )
    if saved.get("links") and now.get("links"):
        if camshell.linked(saved) != camshell.linked(now):
            words = [
                struct.unpack("<11I", bytes.fromhex(x["links"])) for x in (saved, now)
            ]
            first = (LINKS_AT - LINKS_TAG[2]) // 4
            out += [
                Change(
                    LINKS,
                    None,
                    value,
                    want,
                    f"prm setval {first + i:04x}{LINKS_TAG[0]:04x} {want:x}",
                )
                for i, (want, value) in enumerate(zip(*words))
                if want != value
            ]
    for key in sorted(saved["settings"], key=int):
        info, wants, values = int(key), saved["settings"][key], now["settings"][key]
        what = setting_name(info, names)
        lines = [f"app Set_CameraInfo {info} "]
        if info <= LAST_STORED:
            banks = [f"mcon Set_CameraBankInfo {info} {bank} " for bank in (0, 1)]
            lines += [f"app Set_CameraUserInfo {info} ", *banks]
        for line, want, value in list(zip(lines, wants, values))[::-1]:
            if want != value:
                out.append(Change(what, info, value, want, f"{line}{want}"))
    dial, dial_now = dial_of(saved), now.get("dial")
    if dial is not None and dial_now is not None and dial != dial_now:
        out.append(
            Change(
                "the shooting mode (mode dial)",
                None,
                dial_now,
                dial,
                f"{DIAL}{dial:x}",
            )
        )
    return out


def dial_of(snapshot: Mapping[str, Any]) -> int | None:
    """Return the mode dial's state. A snapshot from before 2026-12-25 has none: in P, A, S and M its settings say it
    (26 is 3 to 6, with 109 = 0, which ART and the scenes change, and 41 = 0, no Myset on: V lab); else None.
    """
    if snapshot.get("dial") is not None:
        return int(snapshot["dial"])
    mode, group, myset = (
        snapshot["settings"].get(i, [None])[0] for i in ("26", "109", "41")
    )
    return mode - 2 if mode in (3, 4, 5, 6) and group == myset == 0 else None


def setting_name(info: int, names: Mapping[int, str]) -> str:
    """Return ``ISO (setting 6)``, or ``setting 13`` when the project has no name for it."""
    name = re.split(r" \(|: |; ", names.get(info, ""))[0]
    return (
        f"setting {info}"
        if not name or name.startswith("setting ")
        else f"{name} (setting {info})"
    )


def blocked(saved: Mapping[str, Any], now: Mapping[str, Any]) -> dict[int, str]:
    """Return the Myset flags that must not be written, each with the reason: a saved Myset whose values the snapshot
    does not hold is not made up."""
    if saved.get("mysets") and now.get("mysets"):
        return {}
    why = "save this Myset again on the camera: the snapshot, or this connection, does not hold its settings (use USB mode MTP)"
    table, have = saved["settings"], now["settings"]
    return {i: why for i in FLAGS if table.get(str(i), [0])[0] and not have[str(i)][0]}


def choose_mode(cam: Cam, dial: int) -> None:
    """Choose the shooting mode P, A, S or M (``dial`` 1 to 4) by keys on the mode screen, over USB mode MTP.

    Raises:
        CameraStateError: the camera did not come to live view, or is not in that mode after the keys.
        UnavailableError: the link failed.
    """
    key = camprim.Key

    def dial_now() -> int:
        """The mode dial's state."""
        return camshell.parse_dial(camprim.prm_getval_dial(cam.link)) or 0

    def press(*keys: camprim.Key) -> None:
        """Press the keys from live view, and wait for the camera to be in live view again."""
        if (state := camprim.gui_state(cam.link)) != MOVIE_LIVE_VIEW:
            state, _ = camrun.to_live_view(cam.link, cam.wait, camrun.PACE)
        if state not in (camrun.STILL_LIVE_VIEW, MOVIE_LIVE_VIEW):
            raise camrecipes.NotInLiveView(
                f"no live view for the mode screen's keys (GUI state 0x{state:04X})",
                {"gui": state},
                "choose the shooting mode on the camera",
            )
        for one in keys:
            camrecipes.press_key(cam.link, one, cam.wait)
            cam.wait(camrun.PACE)
            if one == key.MENU:
                cam.wait(MODE_WAIT)
        waited = 0.0
        while dial_now() == now and waited < MODE_WAIT:
            cam.wait(camrun.POLL)
            waited += camrun.POLL
        cam.wait(MODE_WAIT)
        camrun.to_live_view(cam.link, cam.wait, camrun.PACE)

    # out of a Myset, to P, to the wanted mode, and one more try
    for _ in range(4):
        now = dial_now()
        if now == dial:
            return
        if P <= now <= M:
            arrow = key.DOWN if now < dial else key.UP
            press(key.MENU, *[arrow] * abs(dial - now), key.OK)
        elif now in IN_A_MYSET:
            press(key.MENU, key.OK)
        else:
            press(key.MENU, *[key.RIGHT] * TO_COLUMN.get(now, 0), key.OK)
    if dial_now() != dial:
        raise camrecipes.CameraStateError(
            f"the mode dial's state is {dial_now()}, not {dial}, after the mode screen's keys",
            {"dial": dial_now()},
            "choose the shooting mode on the camera",
        )


def write_back(
    link: Transport,
    saved: Mapping[str, Any],
    mode: str,
    skip: frozenset[int] = frozenset(),
    ordinary: bool = False,
) -> dict[str, Any]:
    """Write each value that differs from the snapshot, until a new reading shows none (at most ``ROUNDS`` times);
    return the last reading. Not written: ``blocked`` and the settings in ``skip``.

    Raises:
        Epm2ModError: ``check_same``; nothing was written.
        UnavailableError: the link failed. Run the restore again: it starts from what the camera then holds.
    """
    now = read(link, mode)
    check_same(saved, now)
    for _ in range(ROUNDS):
        hold = blocked(saved, now).keys() | skip
        todo = [c for c in changes(saved, now, {}) if c.info not in hold]
        if ordinary:
            todo = [c for c in todo if ORDINARY.match(c.line)]
        if not todo:
            break
        # only these lines, each with a value that the snapshot of this camera holds
        link.guard.granted = frozenset(c.line for c in todo)
        try:
            for change in todo:
                camprim.shell(link, change.line)
        finally:
            link.guard.granted = frozenset()
        now = read(link, mode)
    return now


def other_modes(
    saved: Mapping[str, Any], now: Mapping[str, Any], dial: int | None
) -> dict[int, tuple[int, int]]:
    """Return the aperture of A and M and the shutter time of S and M when they differ from the snapshot and its own
    mode does not use them: setting -> the mode dial's state to write it in, and the value. Bank 1 holds them, and the
    camera saves the stored value there when it leaves such a mode (V lab 2026-12-25).
    """
    out = {}
    for info, modes in OWN_MODES.items():
        rows = [t["settings"].get(str(info), [0] * 4) for t in (saved, now)]
        if rows[0][3] != rows[1][3] and dial not in modes:
            out[info] = (modes[0], rows[0][3])
    return out


def _put(link: Transport, info: int, value: int) -> None:
    """Write a value of the snapshot as the current and the stored value."""
    lines = [f"app Set_Camera{store}Info {info} {value}" for store in ("User", "")]
    link.guard.granted = frozenset(lines)
    try:
        for line in lines:
            camprim.shell(link, line)
    finally:
        link.guard.granted = frozenset()


def save(link: Transport) -> None:
    """Save the settings to flash, as the camera does at power-off.

    Raises:
        UnavailableError: the camera did not answer that it saved them.
    """
    answer = camprim.prm_psave_mode(link)
    if "status=0000" not in answer:
        raise UnavailableError(
            f"the camera did not save its settings (prm psave 8 answered {answer.strip()!r})"
        )


def _save_links(link: Transport) -> None:
    """Save the store with the links to flash: a restart over USB does not (``save`` saves the other store)."""
    link.guard.granted = frozenset({SAVE_LINKS})
    try:
        answer = camprim.shell(link, SAVE_LINKS)
    finally:
        link.guard.granted = frozenset()
    if "status=0000" not in answer:
        raise UnavailableError(
            f"the camera did not save the links to lenses ({SAVE_LINKS} answered {answer.strip()!r})"
        )


def restore(
    cam: Cam,
    saved: Mapping[str, Any],
    mode: str,
    states: Mapping[int, str],
    opener: Callable[[str], Any] | None = None,
    ordinary: bool = False,
) -> Result:
    """Put the camera back to the snapshot ``saved`` and save it in the camera.

    When the mode dial's state changes and there is an ``opener`` (``camlink.connect``), the camera restarts once
    with the cable in, because it reads that state only at its start. ``cam.link`` is then the new link.

    ``ordinary`` sends only the lines of ``ORDINARY``, and chooses the shooting mode by keys, with no restart.
    What only the other lines can write is in ``Result.held``, each with its line.

    Raises:
        Epm2ModError: ``check_same``; nothing was written.
        UnavailableError: the link failed or the camera did not save. Run the restore again.
    """
    before = read(cam.link, mode)
    check_same(saved, before)
    names = cam.link.guard.allow.names
    first = changes(saved, before, names)
    after = before
    if first:
        skip: frozenset[int] = frozenset()
        if ordinary:
            dial = dial_of(saved)
            away = other_modes(saved, before, dial)
            if dial is not None and (away or dial != before["dial"]):
                # a mode change saves the stored values of the mode it leaves and loads the other mode's: write before it, too
                write_back(cam.link, saved, mode, MODE_IDS, ordinary)
                try:
                    for info, (place, value) in away.items():
                        choose_mode(cam, place)
                        _put(cam.link, info, value)
                    choose_mode(cam, dial)
                except camrecipes.CameraStateError as error:
                    cam.say(f"restore: {error}")
                    skip = MODE_IDS  # they follow the mode, which the report names
        elif opener and any(c.line.startswith(DIAL) for c in first):
            # the camera must come back in this USB mode, so USB Mode goes back after the restart
            write_back(cam.link, saved, mode, frozenset({camrecipes.USB_MODE}))
            for stored in (True, False):
                camprim.set_setting(
                    cam.link,
                    camrecipes.USB_MODE,
                    camrecipes.USB_CLASSES[mode][0],
                    stored,
                )
            link = camrecipes.restart_camera(cam, mode, opener)
            assert link is not None
            cam.link = link
        write_back(cam.link, saved, mode, skip, ordinary)
        if not ordinary and any(c.what == LINKS for c in first):
            _save_links(cam.link)
        save(cam.link)
        after = read(cam.link, mode)
    result = report(saved, first, after, names, states)
    if ordinary:
        rest = changes(saved, after, names)
        sent = [c for c in rest if ORDINARY.match(c.line) or c.line.startswith(DIAL)]
        lines = {c.what for c in sent}
        result.held = [f"{c.what}: {c.line}" for c in rest if c not in sent]
        held = tuple(f"{c.what}: " for c in rest if c.what not in lines)
        result.left = [x for x in result.left if not held or not x.startswith(held)]
    return result


def report(
    saved: Mapping[str, Any],
    first: list[Change],
    after: Mapping[str, Any],
    names: Mapping[int, str],
    states: Mapping[int, str],
) -> Result:
    """Compare the reading ``after`` a restore with the snapshot, by name."""
    result = Result()
    why = blocked(saved, after)
    left = {c.what: c for c in changes(saved, after, names)}
    for what, c in left.items():
        text = f"{what}: {c.now}, was {c.want}{c.where}"
        if c.info is not None and c.info in states:
            result.moved.append(f"{text} ({states[c.info]})")
        else:
            result.left.append(
                f"{text}. "
                + (why.get(c.info or 0) or "The camera did not keep the value")
            )
    for what in dict.fromkeys(c.what for c in first):
        if what not in left:
            parts = [c for c in first if c.what == what]
            values = (
                f"{parts[-1].now} -> {parts[-1].want}{parts[-1].where}"
                if parts[0].info is not None or len(parts) == 1
                else ""
            )
            result.back.append(f"{what}: {values}".removesuffix(": "))
    if saved_mysets(saved) and not (saved.get("mysets") and after.get("mysets")):
        numbers = ", ".join(f"Myset{n}" for n in saved_mysets(saved))
        result.left.append(
            f"{numbers}: the settings inside were not compared, because only a snapshot and a restore in USB mode MTP read them"
        )
    if camshell.linked(saved) and not after.get("links"):
        result.left.append(
            f"{LINKS}: not compared, because only a restore in USB mode MTP reads them"
        )
    if saved.get("clock") and not after.get("clock"):
        result.left.append("the clock is not set: set the date and time on the camera")
    return result
