"""The camera's shell over USB, for developers: run allow-listed shell lines on an E-PM2 and read their answers.

The camera must be in USB mode Storage. The factory PTP responder (ADJ) answers there inside the Olympus SCSI
wrapper (vendor commands 0xC0-0xC4 in mass-storage CBWs, as libgphoto2's ``olympus-wrap.c``): op 0x902B sub-op 15
runs one shell line with its console text captured (at most 16,383 bytes), op 0x902A sub-op 47 reads the text back.
Camera-tested 2026-12-07 (the notes of the sdk-api experiment, sections 7 and 9).

Three guards, all applied before anything is sent:

1. ``NEVER``: lines that are refused whatever the allow-list says (checked first).
2. The allow-list (the manifest's ``cam_allow``): the lines that ran in the emulator's boot lab, as patterns with placeholders
   (``PLACEHOLDERS``); setting values only from the lab or read from this camera earlier in the run; ``file
   memdump`` only as one fixed file in the card root, once, inside block 0's RAM, or as a screen grab's files
   (``GRAB_FILE``), each once, with the one address and length the allow-list gives its part.
3. ``Session``: only OpenSession, CloseSession, 0x902B sub-op 15 flag 1 and 0x902A sub-op 47.

The USB backend (pyusb with a bundled libusb) is the optional dependency group ``usb``.
"""

from __future__ import annotations

import contextlib
import errno
import os
import re
import signal
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .errors import Epm2ModError, UnavailableError

#: The camera in USB mode Storage: Olympus's vendor id, the product id of USB connection types 0 and 5.
VID, PID = 0x07B4, 0x012E
#: The camera in USB mode MTP (connection type 4; camera 2026-12-13).
MTP_PID = 0x012F
#: An OpenSession answer: a session is open already (PTP 0x201E). Use it on both links: a client that exits
#: without CloseSession leaves one open (Storage: camera task 047, 2026-12-18).
SESSION_OPEN = 0x201E
#: The four PTP operations that may be sent.
OPEN, CLOSE, SHELL, READBACK = 0x1002, 0x1003, 0x902B, 0x902A
#: Reads camera memory; its caller always gives the length as the limit.
PEEK = 0x9484
#: GetObject, a whole file in one transaction, which no link sends (``refuse_whole_file``).
GET_OBJECT = 0x1009
#: The capture block that op 0x902A sub-op 47 reads back (16 KiB).
CAPTURE = 16384
#: The longest shell line that op 0x902B copies.
LINE_MAX = 127
#: The one card file that ``file memdump`` may write, in the card's root.
DUMP_FILE = "EPM2MEM.BIN"
#: The card files of a screen grab, in the card's root: grab 1 to 9, part A to I. The allow-list holds each part's
#: one address and length (the display planes, their palettes, the play buffer table, the menu picture's buffer,
#: the two video pages, the word that names the shown page, the picture directory, the memory table, and the
#: buffers of the area HIGH_ISO, which playback shows).
GRAB_FILE = r"EPM2S[1-9][A-I]\.BIN"
#: Never sent, whatever the allow-list says: each pattern and why it is dangerous. They cover data loss, flash and
#: adjustment writes, raw memory writes, power off, the S_SHELL pass-through, and card writes other than the one
#: memdump form.
NEVER = {
    r"^file (memload|mount|umount|format|rm|rmdir|mkdir|chmod|perf|chdev)\b": "memload copies a card file into "
    "any RAM address with no check; the others format the card, remove or change files and folders, unmount the "
    "card or switch the medium",
    rf"^file memdump(?! {re.escape(DUMP_FILE)} [0-9a-f]{{8}} \d{{1,4}}\Z)(?! {GRAB_FILE} [0-9a-f]{{8}} \d{{3,7}}\Z)": "memdump "
    "writes a card file and replaces a file of the same name; only the forms of the allow-list are sent",
    r"^(rec (write|dump)|play (yc|load))\b": "rec writes memory or image data to card files; play decodes or loads "
    "a picture into raw memory addresses",
    r"^sdk api (F07|F10|N10|O14|B12|B13|B19|B20|G01|J05|i0[12]|j01|k0[12]|l09|l1[01]|A0[12]|q)": "F07 formats "
    "the card, F10, N10 and O14 erase pictures, B12 and B13 reset the settings, B19 and B20 overwrite a Myset, "
    "G01 runs pixel mapping, J05 calibrates the level, i01 and i02 run a self adjustment, j01 starts the life "
    "test, k01 and k02 store or erase a BASIC script in flash, l09 clears the damage record, l10 and l11 update "
    "the firmware, A01 never gives the shell back, A02 powers off, the q group drives tasks, timers and raw "
    "memory copies",
    r"^prm (setval|setstr|set_def|clear|psave(?! 8\Z)|pload|erase|fmem)": "writes, clears, erases or reloads the "
    "parameter stores; some of them are kept in flash (only `prm psave 8`, the power-off save of the MODE bank, is allowed)",
    r"^flash": "reads and writes the flash memory that holds the firmware and the stored settings",
    r"^:": "a bare colon switches the console to the S_SHELL pass-through, outside the guarded shell",
    r"^(bas|shell|pwr off|pwr standby)\b": "bas stores BASIC programs in flash; shell enters the memory monitor "
    "and does not give the prompt back; pwr off and pwr standby stop the camera",
    r"^mcon if (standard_reset|full_reset|save_|clear_)": "resets all settings, or writes or clears a Myset bank",
    r"^(app key (zu|q)|ui key skey 10 [01]|app evstat 20[01]00(0a|87))\Z": "playback through app key q or evstat "
    "faulted the lab, so the next line got no prompt; magnify (key 10) after playback stopped the lab's shell (the "
    "playback key's own two lines, ui key skey 135 0 and 1, are an allow-list entry with their camera record)",
}
#: When the camera stops answering (pyusb raises an OSError on a timeout or a lost device), do this.
HUNG = "the camera did not answer in time: pull the USB cable and switch the camera off and on"
#: When the USB transfer failed for another reason (pyusb's USBError), do this.
USB_FAILED = (
    "the USB transfer failed ({}): pull the USB cable and switch the camera off and on"
)
#: When a script's line hung, add this to ``HUNG``.
HUNG_SCRIPT = (
    "; the last > LINE in the transcript is the cause: take it out of the script"
)
#: When the camera's answers stop making sense (a status block of another command, a short answer), do this.
RESET = (
    "pull the USB cable and switch the camera off and on; if the computer mounted the card's disk, eject it; "
    "then run again"
)
#: When the computer does not give up the camera's interface, do this.
NO_INTERFACE = (
    "eject the card's disk, unplug and plug in the USB cable, then run again (on macOS with sudo, after "
    "'uv sync --extra usb' in the checkout: sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera ...)"
)
#: When another program holds the camera in USB mode MTP (Linux), do this.
MTP_TAKEN = "another program holds the camera (a file manager, gphoto2 or gvfs): close it, then run again"
#: When the USB backend is missing or macOS needs root, set up this way: no root-owned files in the checkout.
SETUP = (
    "run 'uv sync --extra usb' in the checkout without sudo, then the command with 'uv run --no-sync' "
    "(on macOS 'sudo env PYTHONDONTWRITEBYTECODE=1 uv run --no-sync epm2mod camera ...')"
)
#: A shell variable in a script: ``{NAME}``, a name that starts with a letter or ``_`` (``{8}`` is a quantifier).
NAME = r"\{([A-Za-z_]\w*)\}"
#: The steps of a script.
VERBS = ("send", "expect", "save", "recall", "wait", "until")
#: Exit statuses of ``run_script``: passed, an expect or until failed, a line refused during the run.
PASSED, FAILED, REFUSED = 0, 1, 2


def query_patterns(data: dict[str, Any]) -> list[str]:
    """Return a pattern per ``sdk api`` query: its name, then nothing or one of the arguments that ran in the lab."""
    args: dict[str, list[str]] = data.get("sdk_query_args", {})
    return [
        (
            name + "(?: (?:%s))?" % "|".join(map(re.escape, args[name]))
            if name in args
            else name
        )
        for name in data["sdk_queries"]
    ]


def placeholders(data: dict[str, Any]) -> dict[str, str]:
    """Return the regular expression of each placeholder that the allow-list's lines use."""
    keys = [int(key) for key in data["keys"]]
    # A value that is written has one spelling (no leading zeros), so the guard reads it as the camera does.
    return {
        "<n>": r"\d{1,5}",
        "<num>": r"(?:3505|0x0db1)",
        "<bit>": r"[01]",
        "<word>": r"[A-Za-z0-9_.-]{1,32}",
        "<lba>": r"\d{1,10}",
        "<memaddr>": r"[0-9a-f]{8}",
        "<grab>": r"[1-9]",
        "<memlen>": "(?:%s)" % "|".join(map(str, data["memdump"]["lengths"])),
        "<sector>": r"[0-7]",
        "<info>": "(?:%s)" % "|".join(map(str, data["info_ids"])),
        "<query>": "(?:%s)" % "|".join(query_patterns(data)),
        "<keyword>": "(?:%s)"
        % "|".join(f"{0x02000000 | s | k:x}" for k in keys for s in (0, 0x10000)),
        "<skey>": "(?:%s)" % "|".join(str(k) for k in keys),
        # 32 bits, signed (the firmware prints value:%d; the camera reported -85 for setting 2): up to 10 digits
        # and a minus sign. The guard still checks the value itself.
        "<setting>": "(?:%s) (?:0|-?[1-9]\\d{0,9})"
        % "|".join(k for k, v in data["settings"].items() if "values" in v),
    }


@dataclass(frozen=True)
class AllowList:
    """The lines that may be sent, the setting values the lab showed, the setting names and the memdump limits."""

    patterns: tuple[re.Pattern[str], ...]
    values: dict[int, frozenset[int]]
    names: dict[int, str]
    dump_range: tuple[int, int]
    dump_max: int

    @classmethod
    def load(cls, data: dict[str, Any]) -> AllowList:
        """Return the allow-list of the data file's contents ``data``."""
        subs = placeholders(data)
        patterns = []
        for entry in data["lines"]:
            rx = re.escape(entry["line"])
            for name, sub in subs.items():
                rx = rx.replace(re.escape(name), sub)
            patterns.append(re.compile(rx + r"\Z"))
        settings = data["settings"]
        dump = data["memdump"]
        return cls(
            tuple(patterns),
            {
                int(k): frozenset(v["values"])
                for k, v in settings.items()
                if "values" in v
            },
            {int(k): v["name"] for k, v in settings.items()},
            (int(dump["start"], 16), int(dump["end"], 16)),
            int(dump["max"]),
        )


class Guard:
    """Decide whether a shell line may be sent, and follow what the lines sent so far changed.

    It keeps the shell's folder (``file cd``), the number of memdumps, and the setting values that this camera
    answered to ``app Get_CameraInfo``, ``app Get_CameraUserInfo`` or ``app tool getmodeinfo`` (columns 1 and 2),
    which a later Set of the same store may restore. This state is per run: two runs in one camera boot can each
    write a memdump.
    """

    def __init__(self, allow: AllowList, may_grab: bool = False) -> None:
        """Start a run: folder unknown, no memdump, no values read.

        ``may_grab`` is True where a screen grab may be written: a card runner script, and a link in USB mode MTP,
        where the camera keeps its card and shows its own screens (the menu opened over the cable, camera 2026-12-14).
        Not in USB mode Storage: there the screen shows the USB screen and the computer may have the card mounted.
        """
        self.allow = allow
        self.may_grab = may_grab
        self.seen: dict[tuple[str, int], set[int]] = {}
        self.folder: str | None = None
        self.dumps = 0
        self.grabs: set[str] = set()
        #: Whole lines that ``camrestore`` sends now: each writes back one value of a snapshot of this very camera.
        #: They go before ``NEVER`` and the allow-list, because each is one exact line, not a pattern.
        self.granted: frozenset[str] = frozenset()

    def check(self, line: str) -> str | None:
        """Return None if ``line`` may be sent now, else why it is refused."""
        if len(line) > LINE_MAX or not line.isascii() or not line.isprintable():
            return f"longer than {LINE_MAX} characters or not printable ASCII"
        if line in self.granted:
            return None
        if any(re.search(rule, line) for rule in NEVER):
            return "on the never-send list"
        if not any(p.match(line) for p in self.allow.patterns):
            return "not in the allow-list"
        setting = re.fullmatch(r"app Set_Camera(User)?Info (\d+) (-?\d+)", line)
        if setting:
            store, info, value = setting[1] or "", int(setting[2]), int(setting[3])
            known = self.allow.values.get(info, frozenset()) | self.seen.get(
                (store, info), set()
            )
            if value not in known:
                return f"value {value} for info {info} was neither seen in the lab nor read from this camera"
        dump = re.fullmatch(r"file memdump (\S+) ([0-9a-f]{8}) (\d+)", line)
        if (
            dump
        ):  # the allow-list and NEVER hold the file name to DUMP_FILE or a grab file with its one range
            name, start, size = dump[1], int(dump[2], 16), int(dump[3])
            low, high = self.allow.dump_range
            if self.folder != "/":
                return "memdump writes into the shell's folder: send `file cd /` first"
            if name != DUMP_FILE:
                if not self.may_grab:
                    return "a screen grab is written by a card runner script or over MTP only, not in USB mode Storage"
                return f"{name} is written once per run" if name in self.grabs else None
            if self.dumps:
                return "one memdump per run"
            if not (
                0 < size <= self.allow.dump_max
                and low <= start
                and start + size <= high
            ):
                return f"memdump outside 0x{low:X}-0x{high:X} or longer than {self.allow.dump_max} bytes"
        return None

    def new_run(self) -> None:
        """Start the next run on the same link: its memdump and screen grabs are counted afresh."""
        self.dumps = 0
        self.grabs = set()

    def learn_template(self, template: str) -> None:
        """Note a line with ``{NAME}`` that the pre-check cannot fill: assume the worst it may do."""
        if template.startswith("file cd "):
            self.folder = None
        if template.startswith("file memdump "):
            self.dumps += 1

    def learn(self, line: str, answer: str = "") -> None:
        """Note a line that was sent (and its answer)."""
        folder = re.fullmatch(r"file cd (\S+)", line)
        if folder:  # after an error status the folder is unknown
            failed = re.search(r"status = 0x(?!0000)", answer)
            self.folder = None if failed else folder[1]
        grab = re.fullmatch(rf"file memdump ({GRAB_FILE}) .*", line)
        if grab:
            self.grabs.add(grab[1])
        elif line.startswith("file memdump "):
            self.dumps += 1
        # the table of every id's current and stored value, read from this camera
        if line == "app tool getmodeinfo":
            for row in re.finditer(r"^@D(\d+),(-?\d+),(-?\d+)", answer, re.M):
                self.seen.setdefault(("", int(row[1])), set()).add(int(row[2]))
                self.seen.setdefault(("User", int(row[1])), set()).add(int(row[3]))
        read = re.fullmatch(r"(?:app|mcon) Get_Camera(User)?Info (\d+)", line)
        value = re.search(r"value:(-?\d+)", answer)
        if read and value:
            key = (read[1] or "", int(read[2]))
            self.seen.setdefault(key, set()).add(int(value[1]))


@dataclass(frozen=True)
class Step:
    """One step of a script: its line number, verb and the rest of the line (verb ``#`` for a comment)."""

    number: int
    verb: str
    rest: str


def split_until(rest: str) -> tuple[str, str, str] | None:
    """Return the seconds, the regular expression and the line of an ``until`` step, or None if it is not one."""
    match = re.fullmatch(r"(\d{1,3}) /(.+)/ (.+)", rest)
    return (match[1], match[2], match[3]) if match else None


def _regex_error(rx: str, group: bool = False) -> str | None:
    """Return why ``rx`` is not a regular expression (with a group 1 if ``group``), or None if it is one."""
    try:
        groups = re.compile(rx).groups
    except re.error as error:
        return f"/{rx}/ is not a regular expression ({error})"
    return f"/{rx}/ has no group ( ) to save" if group and not groups else None


def parse_script(text: str) -> list[Step]:
    """Return the steps of a script.

    Raises:
        Epm2ModError: on a step that is not ``send``, ``expect``, ``save``, ``wait``, ``until`` or a comment, a
            ``save`` without a group, a regular expression that does not compile, or a ``{NAME}`` that no earlier
            ``save`` sets (a wrong input: exit status 7).
    """
    steps: list[Step] = []
    saved: set[str] = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            steps.append(Step(number, "#", line))
            continue
        verb, _, rest = line.partition(" ")
        bad = verb not in VERBS or not rest
        bad = bad or (verb == "save" and not re.fullmatch(r"[A-Za-z_]\w* .+", rest))
        bad = bad or (verb == "recall" and not re.fullmatch(r"[A-Za-z_]\w*", rest))
        bad = bad or (
            verb == "wait"
            and not (re.fullmatch(r"\d+(\.\d+)?", rest) and float(rest) <= 60)
        )
        bad = bad or (verb == "until" and not split_until(rest))
        if bad:
            raise Epm2ModError(
                f"line {number}: {line!r} is not one of: send LINE, expect REGEX, save NAME REGEX, "
                "recall NAME, wait SECONDS (at most 60), until SECONDS /REGEX/ LINE"
            )
        unset = sorted(set(re.findall(NAME, rest)) - saved)
        if unset and verb != "wait":
            raise Epm2ModError(
                f"line {number}: {', '.join('{%s}' % n for n in unset)} is not set by an earlier save step"
            )
        regex = {
            "save": rest.partition(" ")[2],
            "expect": rest,
            "until": (split_until(rest) or ("", "", ""))[1],
        }.get(verb)
        why = None if regex is None else _regex_error(regex, group=verb == "save")
        if why:
            raise Epm2ModError(f"line {number}: {why}")
        if verb == "save":
            saved.add(rest.partition(" ")[0])
        if verb == "recall":
            saved.add(rest)
        steps.append(Step(number, verb, rest))
    return steps


def sent_lines(steps: Iterable[Step]) -> list[tuple[int, str]]:
    """Return (line number, shell line) for each line a script sends, ``{NAME}`` not filled in."""
    out = []
    for step in steps:
        if step.verb == "send":
            out.append((step.number, step.rest))
        elif step.verb == "until":
            out.append((step.number, split_until(step.rest)[2]))  # type: ignore[index]
    return out


def refusals(
    steps: Sequence[Step],
    allow: AllowList,
    store: dict[str, dict[str, str]] | None = None,
) -> list[str]:
    """Return why each line of a script would be refused, in order (an empty list: all may be sent).

    A ``{NAME}`` that a ``recall`` reads from ``store`` is filled in, and the line is checked in full. A line with a
    ``{NAME}`` whose value is known only at run time is checked against the never-send list, refused if no allowed
    value makes it a line of the allow-list, and assumed to do the worst a line of its form may do (change the
    folder, write the memdump); it is checked in full when it is filled in.
    """
    guard, found = Guard(allow), []
    env: dict[str, str] = {}
    # Any value that the allow-list's lines may hold in place of a name whose value is not known yet.
    anything = {"0", "1"} | {str(v) for vs in allow.values.values() for v in vs}
    for step in steps:
        if step.verb == "recall" and step.rest in (store or {}):
            kept = (store or {})[step.rest]
            env[step.rest] = kept["value"]
            guard.learn(kept["read"], f"value:{kept['value']}")
        elif step.verb == "save":
            env.pop(step.rest.partition(" ")[0], None)
        if step.verb not in ("send", "until"):
            continue
        line = step.rest if step.verb == "send" else split_until(step.rest)[2]  # type: ignore[index]
        line = re.sub(NAME, lambda m: env.get(m[1], m[0]), line)
        why = None
        if step.verb == "until" and line.startswith("file memdump"):
            why = "until repeats its line, and memdump is sent once per run"
        elif re.search(NAME, line):
            if any(re.search(rule, line) for rule in NEVER):
                why = "on the never-send list"
            elif not any(
                p.match(re.sub(NAME, value, line))
                for value in anything
                for p in allow.patterns
            ):
                why = "not in the allow-list for any value of its {NAME}"
            guard.learn_template(line)
        else:
            why = guard.check(line)
        if why:
            found.append(f"line {step.number} {line!r}: {why}")
        else:
            guard.learn(line)
    return found


def run_script(
    steps: Sequence[Step],
    guard: Guard,
    shell: Callable[[str], str],
    say: Callable[[str], None],
    sleep: Callable[[float], None] = time.sleep,
    store: dict[str, dict[str, str]] | None = None,
    camera: str = "",
) -> int:
    """Run a script's steps; ``shell(line)`` returns the camera's answer. Return ``PASSED``, ``FAILED`` or ``REFUSED``.

    ``store`` keeps saved values from one run to the next: each ``save`` writes its value and the line it was read
    from into it, and ``recall NAME`` reads the value that an earlier run saved. When that line was a setting read, the
    guard learns the value as read from this camera, so a later Set may write it back (a release test puts the
    settings of the camera's owner back this way). ``camera`` is the connected camera's serial, "" when not known: a
    value that is known to come from another camera is not recalled.
    """
    env: dict[str, str] = {}
    last, sent = "", ""

    def fill(text: str, regex: bool = False) -> str:
        """Return ``text`` with each ``{NAME}`` replaced by its saved value (escaped in a regular expression)."""
        return re.sub(
            NAME, lambda m: re.escape(env[m[1]]) if regex else env[m[1]], text
        )

    def send(line: str) -> str | None:
        """Send one line if the guard allows it; return its answer, or None if refused."""
        why = guard.check(line)
        if why:
            say(f"REFUSED {line!r}: {why}")
            return None
        answer = shell(line)
        guard.learn(line, answer)
        return answer

    for step in steps:
        if step.verb == "#":
            say(step.rest)
        elif step.verb == "send":
            line = fill(step.rest)
            say(f"> {line}")
            got = send(line)
            if got is None:
                return REFUSED
            last, sent = got, line
            say(last.rstrip())
        elif step.verb == "expect":
            ok = re.search(fill(step.rest, regex=True), last) is not None
            say(f"  expect /{step.rest}/: {'ok' if ok else 'FAILED'}")
            if not ok:
                return FAILED
        elif step.verb == "save":
            name, rx = step.rest.split(" ", 1)
            match = re.search(fill(rx, regex=True), last)
            if not match:
                say(f"  save {name}: /{rx}/ not found: FAILED")
                return FAILED
            env[name] = match[1]
            if store is not None:
                store[name] = {"value": match[1], "read": sent, "camera": camera}
            say(f"  save {name} = {match[1]}")
        elif step.verb == "recall":
            kept = (store or {}).get(step.rest)
            if kept is None:
                say(f"  recall {step.rest}: no earlier run saved it: FAILED")
                return FAILED
            if camera and kept.get("camera") and kept["camera"] != camera:
                say(f"  recall {step.rest}: saved from another camera: FAILED")
                return FAILED
            env[step.rest] = kept["value"]
            guard.learn(kept["read"], f"value:{kept['value']}")
            say(f"  recall {step.rest} = {kept['value']}")
        elif step.verb == "wait":
            sleep(float(step.rest))
        else:  # until SECONDS /REGEX/ LINE
            secs, rx, line = split_until(step.rest)  # type: ignore[misc]
            rx, line, end = (
                fill(rx, regex=True),
                fill(line),
                time.monotonic() + int(secs),
            )
            say(f"> {line}")  # before the first send: a hang leaves it as the last line
            while True:
                got = send(line)
                if got is None:
                    return REFUSED
                last, sent = got, line
                if re.search(rx, last):
                    say(f"{last.rstrip()}\n  until /{rx}/: ok")
                    break
                if time.monotonic() > end:
                    say(f"{last.rstrip()}\n  until /{rx}/: FAILED after {secs} s")
                    return FAILED
                sleep(0.5)
    return PASSED


#: The signals that stop a run: Ctrl-C, and SIGTERM when a window or a service manager closes the command.
STOPS = (signal.SIGINT, signal.SIGTERM)


@contextlib.contextmanager
def deferred_signals() -> Iterator[None]:
    """Hold Ctrl-C and SIGTERM until the block ends, then deliver them.

    A PTP transaction that a signal cuts in half leaves the camera waiting for the rest: it stopped answering
    (camera, 2026-12-11). Only the main thread receives signals; elsewhere the block runs as it is.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    held: list[int] = []
    old = {sig: signal.getsignal(sig) for sig in STOPS}

    def hold(signum: int, _frame: object) -> None:
        """Keep the signal for later."""
        held.append(signum)

    for sig in STOPS:
        signal.signal(sig, hold)
    try:
        yield
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
        for signum in dict.fromkeys(held):
            signal.raise_signal(signum)


class Endpoint(Protocol):
    """A bulk endpoint, as pyusb gives it."""

    def write(self, data: bytes) -> int:
        """Write ``data``; return the count written."""

    def read(self, size: int, timeout: int = ...) -> Any:
        """Read up to ``size`` bytes."""


def refuse_whole_file(code: int) -> None:
    """Refuse GetObject on every link: a 15 MB ORF through the Mac helper ran into its 15 s limit and hung the camera's
    USB until a power cycle (camera 2026-12-25).

    Raises:
        PermissionError: for GetObject; nothing is sent.
    """
    if code == GET_OBJECT:
        raise PermissionError(
            "GetObject (0x1009) is never sent, a large file hangs the camera's USB: read the file in pieces with "
            "camprim.read_object"
        )


class Wrap:
    """PTP inside the Olympus mass-storage wrapper: a bulk-only CBW with vendor CDB 0xC0+n, the data, then a CSW."""

    def __init__(self, out: Endpoint, inn: Endpoint) -> None:
        """Use the bulk OUT and IN endpoints of the camera's mass-storage interface."""
        self.out, self.inn, self.tag, self.tid = out, inn, 0x42424242, 0

    def scsi(
        self, n: int, to_device: bool, data: bytes = b"", length: int = 0
    ) -> bytes:
        """Send vendor command 0xC0+n with ``data`` to the camera, or read ``length`` bytes from it.

        Raises:
            UnavailableError: if the camera's status block says it refused the command, the camera does not
                answer in time (``HUNG``), or the transfer fails (``USB_FAILED``).
        """
        try:
            return self._scsi(n, to_device, data, length)
        except OSError as error:
            timeout = isinstance(error, TimeoutError) or error.errno in (
                errno.ETIMEDOUT,
                60,  # macOS
                110,  # Linux
            )
            raise UnavailableError(
                HUNG if timeout else USB_FAILED.format(error)
            ) from None

    def _scsi(self, n: int, to_device: bool, data: bytes, length: int) -> bytes:
        """Make the transfers of ``scsi``; the endpoints raise OSError when the camera does not answer."""
        size = len(data) if to_device else length
        cdb = bytes([0xC0 | n]) + bytes(8) + struct.pack("<I", size) + bytes(3)
        tag = self.tag
        cbw = b"USBC" + struct.pack(
            "<IIBBB", tag, size, 0 if to_device else 0x80, 0, 12
        )
        self.tag += 1
        self.out.write(cbw + cdb)
        got = b""
        if to_device and data:
            self.out.write(data)
        elif not to_device and size:
            got = bytes(self.inn.read(size, timeout=5000))
        csw = bytes(self.inn.read(13, timeout=5000))
        if len(csw) != 13 or csw[:4] != b"USBS" or csw[12] != 0:
            raise UnavailableError(
                f"SCSI 0x{0xC0 | n:02X}: the camera refused the command (status {csw.hex()}): {RESET}"
            )
        if csw[4:8] != struct.pack("<I", tag):  # the camera echoes the tag (NOTES 20)
            raise UnavailableError(
                f"SCSI 0x{0xC0 | n:02X}: the status block has the tag of another command ({csw.hex()}): {RESET}"
            )
        return got

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
        limit: int = CAPTURE,
    ) -> tuple[int, list[int], bytes]:
        """Make one PTP transaction; return the response code, the response parameters and the data received.

        Ctrl-C waits until the transaction is complete (``deferred_signals``).

        Raises:
            UnavailableError: as ``scsi``, when an answer is shorter than its header (``RESET``), and when the data
                phase announces more than ``limit`` bytes.
        """
        refuse_whole_file(code)
        try:
            with deferred_signals():
                return self._request(code, params, send, receive, limit)
        except struct.error:
            raise UnavailableError(f"a PTP answer was too short: {RESET}") from None

    def _request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None,
        receive: bool,
        limit: int,
    ) -> tuple[int, list[int], bytes]:
        """Make the transfers of ``request``; ``struct`` raises struct.error on a short answer."""
        head = struct.pack("<IHHI", 12 + 4 * len(params), 1, code, self.tid)
        self.scsi(0, True, head + b"".join(struct.pack("<I", p) for p in params))
        data = b""
        if send is not None:
            self.scsi(
                1, True, struct.pack("<IHHI", 12 + len(send), 2, code, self.tid) + send
            )
        if receive:
            size = struct.unpack_from("<I", self.scsi(4, False, length=64), 12)[0]
            if size > limit + 12:  # the data and the data phase's header
                raise UnavailableError(f"a data length of {size} bytes: {RESET}")
            data = self.scsi(2, False, length=size)[12:]
        response = self.scsi(3, False, length=64)
        length, _, rcode, _ = struct.unpack_from("<IHHI", response)
        count = max(0, (length - 12) // 4)
        rparams = [
            struct.unpack_from("<I", response, 12 + 4 * i)[0] for i in range(count)
        ]
        self.tid += 1
        return rcode, rparams, data


def _timed_out(error: OSError) -> bool:
    """Whether a USB transfer failed because nothing came in time (macOS 60, Linux 110)."""
    return isinstance(error, TimeoutError) or error.errno in (errno.ETIMEDOUT, 60, 110)


def _link_error(error: OSError) -> UnavailableError:
    """The error for a failed USB transfer: ``HUNG`` on a timeout, else ``USB_FAILED``."""
    return UnavailableError(HUNG if _timed_out(error) else USB_FAILED.format(error))


class EventDrain:
    """Read the camera's event endpoint (interrupt IN) in a thread for as long as the link is open, and keep what came.

    Why: the camera's USB task posts each event (objsync's ObjectAdded, one per new file) to the PC_EVENT task's queue,
    and that task sends it on the interrupt endpoint (the USB live view notes of 2026-12-11, MTP objects, section 2).
    Inferred, not yet camera-tested: a computer that never reads the endpoint leaves that send waiting and the queue
    fills, which stops the USB task. On Linux nothing read it, and after the objsync of the 13 JPEGs of a LUT check's
    develop the shell stopped answering until a USB port reset (runs 9 and 10, 2026-12-14). macOS's ImageCaptureCore
    reads it, and objsync worked there (2 photos, the tether POC).
    """

    def __init__(self, endpoint: Endpoint, size: int = 64, wait_ms: int = 200) -> None:
        """Start reading ``endpoint`` in pieces of ``size`` bytes, each read waiting at most ``wait_ms``."""
        self.endpoint, self.size, self.wait_ms = endpoint, size, wait_ms
        self.heard = bytearray()
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.thread = threading.Thread(
            target=self._read, name="camera events", daemon=True
        )
        self.thread.start()

    def _read(self) -> None:
        """Read until ``close``; a read that times out or fails is tried again (the link reports its own faults)."""
        while not self.done.is_set():
            try:
                data = bytes(self.endpoint.read(self.size, timeout=self.wait_ms))
            except (
                OSError
            ):  # pyusb's USBTimeoutError when no event came, or a link that is going away
                self.done.wait(self.wait_ms / 1000)
                continue
            with self.lock:
                self.heard += data

    def take(self) -> bytes:
        """Return the event containers heard since the last call, one after another."""
        with self.lock:
            out = bytes(self.heard)
            self.heard.clear()
        return out

    def close(self) -> None:
        """Stop reading (within one read's wait)."""
        self.done.set()
        self.thread.join(timeout=2 * self.wait_ms / 1000 + 1)


#: The most bytes that one USB request on Linux takes. libusb splits a longer read into several requests, and a short answer
#: then cancels the rest.
ONE_REQUEST = 16384


class BulkWrap:
    """PTP on the bulk endpoints of the camera's still-image interface (USB mode MTP): containers, no wrapper."""

    def __init__(
        self, out: Endpoint, inn: Endpoint, drain: EventDrain | None = None
    ) -> None:
        """Use the bulk OUT and IN endpoints of the camera's still-image interface, and ``drain`` for its events."""
        self.out, self.inn, self.tid, self.drain = out, inn, 0, drain

    def events(self) -> bytes:
        """Return the event containers the camera sent since the last call (empty without a drain)."""
        return self.drain.take() if self.drain else b""

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
        limit: int = CAPTURE,
    ) -> tuple[int, list[int], bytes]:
        """Make one PTP transaction, as ``Wrap.request``.

        Raises:
            UnavailableError: as ``Wrap.request``.
        """
        refuse_whole_file(code)
        try:
            with deferred_signals():
                return self._request(code, params, send, receive, limit)
        except struct.error:
            raise UnavailableError(f"a PTP answer was too short: {RESET}") from None
        except OSError as error:  # pyusb's USBError
            raise _link_error(error) from None

    def _container(self, limit: int, first: int = 0) -> bytes:
        """Read one container from the camera: its header gives its length. ``first``: the size of the first read, when an
        answer can be much shorter than ``limit``."""
        got, late = b"", False
        while not got:  # a zero-length packet ends a data phase of whole packets
            try:
                got = bytes(self.inn.read(first or limit + 512, timeout=5000))
            except OSError as error:
                # an answer that came late showed at the next read (camera task 106): read once more
                if late or not _timed_out(error):
                    raise
                late = True
        size = struct.unpack_from("<I", got)[0]
        if size > limit + 12:
            raise UnavailableError(f"a data length of {size} bytes: {RESET}")
        while len(got) < size:
            got += bytes(self.inn.read(size - len(got) + 512, timeout=5000))
        return got

    def _request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None,
        receive: bool,
        limit: int,
    ) -> tuple[int, list[int], bytes]:
        """Make the transfers of ``request``."""
        tid = self.tid
        self.tid += 1  # also when this call fails: its late answer then has another number than the next call's
        head = struct.pack("<IHHI", 12 + 4 * len(params), 1, code, tid)
        self.out.write(head + b"".join(struct.pack("<I", p) for p in params))
        if send is not None:
            self.out.write(struct.pack("<IHHI", 12 + len(send), 2, code, tid) + send)
        data = b""
        # a peek's limit is its length. The Raspberry Pi lost the short answer to a read of 1 MiB in three runs (106, 109, 115)
        first = 0 if code == PEEK else min(limit + 512, ONE_REQUEST)
        answer = self._container(limit, first)
        while struct.unpack_from("<I", answer, 8)[0] < tid:  # of an earlier call
            answer = self._container(limit, first)
        if (
            struct.unpack_from("<H", answer, 4)[0] == 2
        ):  # a data container, then the response
            data, answer = answer[12:], self._container(64)
        length, _, rcode, _ = struct.unpack_from("<IHHI", answer)
        count = max(0, (length - 12) // 4)
        rparams = [
            struct.unpack_from("<I", answer, 12 + 4 * i)[0] for i in range(count)
        ]
        return rcode, rparams, data


class PtpLink(Protocol):
    """What a session sends its transactions through: ``Wrap`` (USB mode Storage), or the macOS MTP helper's wrap."""

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
        limit: int = CAPTURE,
    ) -> tuple[int, list[int], bytes]:
        """Make one PTP transaction; return the response code, its parameters and the data received."""


class Session:
    """One ADJ session: ``request`` sends only the operations in ``OPS``, with exactly these parameters."""

    OPS: dict[int, tuple[int, ...] | None] = {
        OPEN: None,
        CLOSE: None,
        SHELL: (15, 1),
        READBACK: (47,),
    }

    def __init__(self, wrap: PtpLink) -> None:
        """Use ``wrap`` for the transport (``Wrap``, or another link with its ``request``)."""
        self.wrap = wrap

    def request(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        receive: bool = False,
    ) -> tuple[int, list[int], bytes]:
        """Send one PTP operation after checking it against ``OPS``.

        Raises:
            PermissionError: for any other operation or parameters (a bug: nothing is sent).
        """
        if code not in self.OPS or (
            self.OPS[code] is not None and tuple(params) != self.OPS[code]
        ):
            raise PermissionError(
                f"op 0x{code:04X} params {list(params)} is not allowed"
            )
        return self.wrap.request(code, params, send=send, receive=receive)

    def run(self, line: str) -> str:
        """Run one shell line; return its captured console text.

        Raises:
            UnavailableError: if the camera does not answer 0x2001 (OK) with result 0, after the text is read back:
                the read-back frees the capture block (NOTES 4.2), and the message holds the text.
        """
        code, params, _ = self.request(SHELL, [15, 1], send=line.encode("ascii"))
        back, _, data = self.request(READBACK, [47], receive=True)
        text = data.rstrip(b"\0").decode("latin-1")
        if code != 0x2001 or (params and params[0] != 0):
            raise UnavailableError(
                f"0x902B/15 {line!r}: response 0x{code:04X} {params}; its text: {text.rstrip()!r}"
            )
        if back != 0x2001:
            raise UnavailableError(f"0x902A/47: response 0x{back:04X}")
        return text


def reset_bulk(dev: Any, number: int, endpoints: Sequence[Any]) -> None:
    """Send the mass-storage class reset to interface ``number`` and clear both bulk endpoints.

    A status block left in the camera's queue by an earlier command (a run that ended early, or a reply of another
    size than asked) is then dropped, so the next command reads its own status. Without it every later command
    of the session reads one status behind and fails with the tag of another command, until a power cycle.
    The camera may stall the class request; the endpoints are cleared anyway.
    """
    with contextlib.suppress(OSError):
        dev.ctrl_transfer(
            0x21, 0xFF, 0, number, None
        )  # Bulk-Only Mass Storage Reset (USB MSC BBB 3.1)
    for endpoint in endpoints:
        with contextlib.suppress(OSError):
            dev.clear_halt(endpoint)


def open_camera(mtp: bool = False) -> tuple[Session, Callable[[], None]]:
    """Find the camera, take its mass-storage interface and open an ADJ session; return it and its closer.

    With ``mtp`` take the still-image interface of a camera in USB mode MTP instead (Linux; on macOS use
    ``macptp.open_mtp``, which needs no root). Any failure after the camera is found gives the interface and the
    card's disk back before it raises.

    Raises:
        UnavailableError: without the ``usb`` dependency group, without root on macOS, with no camera in that USB
            mode, when the computer does not give up the interface, or when the camera does not open a session.
    """
    if sys.platform == "darwin" and os.geteuid() != 0 and not mtp:
        raise UnavailableError(
            f"macOS gives the camera's mass-storage interface only to root: eject the card's disk, then {SETUP}"
        )
    try:
        import usb.core
        import usb.util
        import libusb_package
    except ImportError as error:
        raise UnavailableError(
            f"the USB backend is not installed ({error.name}): {SETUP}"
        ) from None
    backend = libusb_package.get_libusb1_backend()
    dev = usb.core.find(
        idVendor=VID, idProduct=MTP_PID if mtp else PID, backend=backend
    )
    if dev is None:
        raise UnavailableError(
            f"no camera 07b4:{MTP_PID if mtp else PID:04x}: connect it, switch it on and choose "
            f"{'MTP' if mtp else 'Storage'} on its USB screen"
        )
    taken: list[int] = []
    detached: list[int] = []
    drains: list[EventDrain] = []

    def release() -> None:
        """Give the interface (the card's disk) back to the computer; after a hang keep the error that says what to do."""
        for drain in drains:
            drain.close()
        for number in taken:
            with contextlib.suppress(OSError):
                usb.util.release_interface(dev, number)
        for number in detached:
            # When libusb cannot re-attach, unplug the cable to give the disk back.
            with contextlib.suppress(Exception):
                dev.attach_kernel_driver(number)
        usb.util.dispose_resources(dev)

    try:
        try:
            intf = dev.get_active_configuration()[(0, 0)]
            number = intf.bInterfaceNumber
            if dev.is_kernel_driver_active(number):
                dev.detach_kernel_driver(number)
                detached.append(number)
            usb.util.claim_interface(dev, number)
            taken.append(number)
        except OSError as error:  # pyusb's USBError
            raise UnavailableError(
                f"the camera's USB interface: {error}: {MTP_TAKEN if mtp else NO_INTERFACE}"
            ) from None
        if (
            mtp
        ):  # the still-image interface also has an interrupt IN endpoint, for events
            bulk = [
                e
                for e in intf
                if usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK
            ]
            eps = {usb.util.endpoint_direction(e.bEndpointAddress): e for e in bulk}
            # a stall that an earlier link left (both bulk endpoints halted, e2e run 2) fails OpenSession: clear it
            for endpoint in bulk:
                with contextlib.suppress(OSError):
                    dev.clear_halt(endpoint)
            interrupt = [
                e
                for e in intf
                if usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_INTR
            ]
            if interrupt:
                drain = EventDrain(interrupt[0], interrupt[0].wMaxPacketSize)
                drains.append(drain)
            link: PtpLink = BulkWrap(
                eps[usb.util.ENDPOINT_OUT],
                eps[usb.util.ENDPOINT_IN],
                drain if interrupt else None,
            )
        else:
            eps = {usb.util.endpoint_direction(e.bEndpointAddress): e for e in intf}
            reset_bulk(dev, number, list(eps.values()))
            link = Wrap(eps[usb.util.ENDPOINT_OUT], eps[usb.util.ENDPOINT_IN])
        session = Session(link)
        code, _, _ = session.request(OPEN, [1])
        if code not in (0x2001, SESSION_OPEN):
            advice = (
                ": the computer still has the card's disk mounted: eject it and run again"
                if code == 0xA000
                else ""
            )
            raise UnavailableError(f"OpenSession: response 0x{code:04X}{advice}")
    except BaseException:
        release()
        raise

    def close() -> None:
        """Close the session and give the interface back. In MTP the session stays open, as macOS leaves it: CloseSession turns
        live view black, with the icons on (camera task 104). The next link gets ``SESSION_OPEN``.
        """
        try:
            # When the camera hung it does not close; the cable must come out anyway.
            if not mtp:
                with contextlib.suppress(UnavailableError):
                    session.request(CLOSE, [])
        finally:
            release()

    return session, close


#: The lines of a snapshot, in order: battery, counters, lens and adapter, settings, mode dial (tag 0x9954), clock.
SNAPSHOT_LINES = (
    "pwr vbat",
    "pwr level",
    "pwr tmp",
    "sdk api l06",
    "lens confdata lens",
    "lens confdata adapter",
    "app tool getmodeinfo",
    "prm getval 9954",
    "sdk api E01",
)


def parse_settings(text: str) -> dict[str, list[int]]:
    """Return the info ids of an ``app tool getmodeinfo`` answer (``@D<id>,<current>,<stored>,...``) and their values."""
    return {
        m[1]: [int(v) for v in m[2].split(",")]
        for m in re.finditer(r"^@D(\d+),(-?\d+(?:,-?\d+)*)\s*$", text, re.M)
    }


def parse_counters(text: str) -> dict[str, int]:
    """Return the maintenance counters of an ``sdk api l06`` answer (RELEASE is the shutter count)."""
    return {
        m[1]: int(m[2], 16)
        for m in re.finditer(r"API_MAINTENANCE_(\w+)\s+0x([0-9A-Fa-f]+)", text)
    }


def parse_fields(text: str) -> dict[str, str]:
    """Return the ``name : value`` and ``name = value`` lines of an answer (``pwr``, ``lens confdata``)."""
    return {
        m[1].strip(): m[2].strip()
        for m in re.finditer(r"^\s*([A-Za-z_][\w ]*?)\s*[:=][ \t]*(.*)$", text, re.M)
    }


def parse_dial(text: str) -> int | None:
    """Return the stored mode dial state of a ``prm getval 9954`` answer (1 P, 2 A, 3 S, 4 M), None when it has none."""
    match = re.search(r"\[0\] = ([0-9A-Fa-f]{8})", text)
    return int(match[1], 16) if match else None


def parse_clock(text: str) -> str | None:
    """Return the date and time of an ``sdk api E01`` answer, None when the clock is not set."""
    match = re.search(r"\d{4}/\d\d/\d\d \d\d:\d\d:\d\d", text)
    return match[0] if match and not match[0].startswith("0000") else None


def snapshot(answers: dict[str, str]) -> dict[str, Any]:
    """Return the snapshot document of the answers to ``SNAPSHOT_LINES``.

    Battery values are the camera's hex words as printed (``vbat16``, ``Level``, ``tmp``); ``answers`` keeps
    every answer as text.

    Raises:
        UnavailableError: if the settings table does not end with ``@E``.
    """
    table = answers.get("app tool getmodeinfo", "")
    if not re.search(r"^@E\s*$", table, re.M):
        raise UnavailableError(
            "the answer to 'app tool getmodeinfo' ends before @E (cut or incomplete): no snapshot written, run again"
        )
    battery: dict[str, str] = {}
    for line in ("pwr vbat", "pwr level", "pwr tmp"):
        battery.update(parse_fields(answers.get(line, "")))
    return {
        "settings": parse_settings(answers.get("app tool getmodeinfo", "")),
        "counters": parse_counters(answers.get("sdk api l06", "")),
        "battery": battery,
        "lens": parse_fields(answers.get("lens confdata lens", "")),
        "adapter": parse_fields(answers.get("lens confdata adapter", "")),
        "dial": parse_dial(answers.get("prm getval 9954", "")),
        "clock": parse_clock(answers.get("sdk api E01", "")),
        "answers": answers,
    }


def take_snapshot(
    shell: Callable[[str], str], allow: AllowList, check_only: bool = False
) -> dict[str, Any]:
    """Send ``SNAPSHOT_LINES`` through the guard and return the snapshot; with ``check_only`` only check the lines.

    Raises:
        Epm2ModError: if the guard refuses one of the lines (exit status 7; nothing more is sent).
    """
    guard, answers = Guard(allow), {}
    for line in SNAPSHOT_LINES:
        why = guard.check(line)
        if why:
            raise Epm2ModError(f"{line!r}: {why}")
        if check_only:
            guard.learn(line)
            continue
        answers[line] = shell(line)
        guard.learn(line, answers[line])
    return {} if check_only else snapshot(answers)


def linked(snapshot: Mapping[str, Any]) -> dict[int, str]:
    """Return the links of Mysets by Lens in a snapshot: Myset -> the lens model and its focal lengths, 16 hex digits.

    The camera ignores all of it without the signature MLN1 at the end, and a link whose model is 0: Unlink Lens leaves the
    focal lengths there (gen/myset/lens.s).
    """
    links = snapshot.get("links") or ""
    if not links.endswith(b"MLN1".hex()):
        return {}
    found = {n: links[16 * (n - 1) : 16 * n] for n in range(1, 5)}
    return {n: link for n, link in found.items() if link[:8] != "0" * 8}


def diff(a: dict[str, Any], b: dict[str, Any], names: dict[int, str]) -> list[str]:
    """Return a line for each setting, counter, battery, lens or adapter value that differs from ``a`` to ``b``."""

    def show(values: list[int] | None) -> str:
        """Return a setting's values as the snapshot holds them, or ``-`` if it is missing."""
        return "-" if values is None else ",".join(map(str, values))

    out = []
    settings_a, settings_b = a.get("settings", {}), b.get("settings", {})
    for key in sorted(set(settings_a) | set(settings_b), key=int):
        old, new = settings_a.get(key), settings_b.get(key)
        if old != new:
            name = f" ({names[int(key)]})" if int(key) in names else ""
            out.append(f"setting {key}{name}: {show(old)} -> {show(new)}")
    for part in ("counters", "battery", "lens", "adapter"):
        part_a, part_b = a.get(part, {}), b.get(part, {})
        for key in sorted(set(part_a) | set(part_b)):
            if part_a.get(key) != part_b.get(key):
                out.append(
                    f"{part}.{key}: {part_a.get(key, '-')} -> {part_b.get(key, '-')}"
                )
    if "dial" in a and "dial" in b and a["dial"] != b["dial"]:
        out.append(f"mode dial: {a['dial']} -> {b['dial']}")
    kept_a, kept_b = a.get("mysets"), b.get("mysets")
    if kept_a and kept_b and kept_a != kept_b:
        out.append("the settings inside the Mysets differ")
    if a.get("links") and b.get("links") and linked(a) != linked(b):
        out.append("the lenses linked to the Mysets differ")
    return out
