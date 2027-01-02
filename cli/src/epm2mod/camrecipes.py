"""Layer 2 of the camera API: the rules of when a primitive may be sent, each with its camera record.

A recipe takes a ``Cam``. It reads the state it needs through layer 1 (``camprim``), then acts, or raises a
``CameraStateError`` subclass that holds the words read and what to do; nothing is sent then. Every wait is bounded
and uses ``Cam.wait`` and ``Cam.clock``, so a test runs it without real time.
"""

from __future__ import annotations

import contextlib
import math
import re
import struct
import time
from collections.abc import Callable, Container, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from . import camlink, camprim
from .camlink import BUILD, NOT_SUPPORTED, OK, OPEN_ONLY, StartError, Transport
from .camprim import Key
from .camshell import deferred_signals
from .errors import UnavailableError


@dataclass
class Cam:
    """What a recipe uses: the link, where it says what it did, how it waits and its clock."""

    link: Transport
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


class CameraStateError(StartError):
    """A recipe refused to send: the camera's state, read by peek, does not allow the command now. Nothing was sent.

    ``read`` holds the words read (name and value), ``todo`` what to do.
    """

    def __init__(self, what: str, read: Mapping[str, int], todo: str) -> None:
        """One message: what failed, the words read, what to do."""
        words = ", ".join(f"{name} 0x{value:X}" for name, value in read.items())
        super().__init__(f"{what} ({words}): {todo}")
        self.read, self.todo = dict(read), todo


class CardBusy(CameraStateError):
    """The camera still writes to the card (the media-writing flag read 1): only peeks may go now."""


class NotInLiveView(CameraStateError):
    """The GUI state is not a shooting screen (``LIVE_VIEW_STATES``): no photo."""


#: The shooting screens' GUI states: 0x5000 at start-up, 0x51xx still live view, 0x5300 live view while shooting for
#: the computer, 0x5302 after a shot (camera MTP runs 2026-12-12).
LIVE_VIEW_STATES = range(0x5000, 0x6000)
#: How often a wait reads the camera (s).
POLL = 0.05
#: How many reads of 0 in a row, ``POLL`` s apart, mean the card is idle. A photo's flag read 1 from +0.014 s to
#: +1.255 s after its full press (camera mflag1, 2026-12-12); the length of the debounce is inferred.
CLEAR_READS = 2
#: The longest wait for an idle card (s): a photo's save took 4 to 8 s (GUI state 0x5302, camera MTP runs
#: 2026-12-12).
CARD_WAIT = 15.0
#: The longest wait for live view after live 1 (s): the GUI sat in state 0x0002 for about 1 s before 0x5300, and a
#: photo sent then was refused (camera 2026-12-14, ``camera tether --shoot 1``).
LIVE_WAIT = 10.0
#: The camera's "One Moment" screen: it waits for the computer's OpenSession, and it ignores live 1 (firmware: the event
#: table 0x7EEDAD70 has no entry for live's events in this state).
ONE_MOMENT = 0x6003
#: The longest wait for the camera to leave ``ONE_MOMENT`` (s), once before and once after a new session.
CONNECT_WAIT = 5.0
#: The time between the key levels of a photo (s), as in the photos during ``camera live`` (camera 2026-12-12).
KEY_GAP = 0.25
#: A photo: half press, full press, full release, half release.
PHOTO: tuple[tuple[Key, int], ...] = (
    (Key.SHUTTER_HALF, 0),
    (Key.SHUTTER_FULL, 0),
    (Key.SHUTTER_FULL, 1),
    (Key.SHUTTER_HALF, 1),
)


def wait_card_idle(cam: Cam, timeout: float = CARD_WAIT) -> bool:
    """Wait until the camera is not writing to the card: ``CLEAR_READS`` reads of 0 in a row.

    Only peeks are sent while it waits. Call it before anything that reads the card or runs a long command on the
    camera after a photo.

    Args:
        cam: The recipe context.
        timeout: The longest wait, in seconds.

    Returns:
        True when the card is idle; False after ``timeout`` (then the caller sends nothing).

    Raises:
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> wait_card_idle(cam)
        True

    Camera:
        ``camprim.MEDIA_WRITING``; camera mflag1 2026-12-12. objsync sent while the flag was 1 froze the camera
        (camera log 2026-12-12-usb-tools-6 on feat/usb-live-view).
    """
    start, clear = cam.clock(), 0
    while True:
        clear = 0 if camprim.media_writing(cam.link) else clear + 1
        if clear >= CLEAR_READS:
            return True
        if cam.clock() - start >= timeout:
            return False
        cam.wait(POLL)


def take_photo(cam: Cam) -> None:
    """Take a photo as the shutter button does; the camera saves it to the card as usual.

    Args:
        cam: The recipe context; over MTP, live must hold our session and the camera shoot (live 1).

    Raises:
        NotInLiveView: the camera does not show a shooting screen; no key was sent.
        PermissionError: the allow-list refused a line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.

    Example:
        >>> take_photo(cam)

    Camera:
        ``ui key skey`` 256 and 257, 0.25 s apart: photos during ``camera live`` (camera 2026-12-12; POC tether runs
        2 and 3, 2026-12-13).
    """
    state = camprim.gui_state(cam.link)
    if state not in LIVE_VIEW_STATES:
        raise NotInLiveView(
            "photo: not taken, the camera does not show live view",
            {"GUI state": state},
            "close the menu or the playback screen on the camera, then try again",
        )
    with deferred_signals():  # a half-sent photo leaves the shutter held
        for i, (key, level) in enumerate(PHOTO):
            if i:
                cam.wait(KEY_GAP)
            camprim.ui_key(cam.link, key, 0 if level == 0 else 1)


class SettingNotSet(CameraStateError):
    """A setting read back another value than the one written."""


#: The settings the recipes change: image quality (1 LN), RAW with the JPEG (1 On) and Debug Log (1 On). The camera
#: read 22 = 1 with 10 = 1 and wrote LN+RAW (guide-shots run 1, 2026-12-11); 447 = 1 turns the Debug Log On (lab
#: 2026-12-07, myset-panel-11 on the camera).
QUALITY, RAW_WITH_JPEG, DEBUG_LOG = 10, 22, 447
RAW_AND_JPEG = {QUALITY: 1, RAW_WITH_JPEG: 1}
#: Monitor brightness, -7 to +7 (user info 31; lab 2026-12-13, the Setup Menu's monitor adjustment). A webcam
#: session sets it to its lowest to save battery, and the user's value comes back at the end.
MONITOR_BRIGHTNESS = 31
#: Rec View, the picture shown after each shot (user info 19, tenths of a second; 0 Off, 255 Auto; lab 2026-12-13,
#: the Setup Menu's Rec View). A webcam session sets it Off so a photo goes back to live view at once.
REC_VIEW, REC_VIEW_OFF = 19, 0
DIM_MONITOR = {MONITOR_BRIGHTNESS: -7}


def write_setting(cam: Cam, info: int, value: int) -> None:
    """Write a setting as a menu change does (stored value, then current value) and read both back.

    Args:
        cam: The recipe context; over MTP, live must hold our session.
        info: The setting's info id.
        value: A value the allow-list lists for it, or one this camera answered earlier on this link.

    Raises:
        SettingNotSet: a value read back differs; the setting may be half written.
        PermissionError: the allow-list refused the value; nothing was sent.
        ReplyError: an answer holds no value.
        UnavailableError: the link failed.

    Example:
        >>> write_setting(cam, DEBUG_LOG, 1)

    Camera:
        ``app Set_CameraUserInfo``, then ``app Set_CameraInfo``, then both Gets: the release runs' arm scripts.
    """
    camprim.set_setting(cam.link, info, value, stored=True)
    camprim.set_setting(cam.link, info, value, stored=False)
    got = {
        "stored": camprim.get_setting(cam.link, info, stored=True),
        "current": camprim.get_setting(cam.link, info, stored=False),
    }
    if set(got.values()) != {value}:
        raise SettingNotSet(
            f"setting {info}: wrote {value}", got, "set it on the camera's menu"
        )


@dataclass
class Restore:
    """One setting that ``settings_for`` wrote back: its saved (stored, current) values, the values read back after
    the write, or None when the write or the read failed, and the error."""

    info: int
    saved: tuple[int, int]
    read_back: tuple[int, int] | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        """The values read back are the saved ones."""
        return self.read_back == self.saved


@contextlib.contextmanager
def settings_for(cam: Cam, values: Mapping[int, int]) -> Iterator[list[Restore]]:
    """Set ``values`` for the block, then write back what the camera held before, even when the block fails, and
    read each one back.

    The old values are read first, so the allow-list lets them be written back, also over a new link when the
    block reconnected (camera run T2, 2026-12-13: a restore after a reconnect was refused before this). The block gets a list that holds,
    after it, one ``Restore`` per setting written back; a failed restore is said and recorded there, not raised over
    the block's own error.

    Args:
        cam: The recipe context; over MTP, live must hold our session.
        values: Info id to value.

    Returns:
        The list of ``Restore`` (filled when the block ends).

    Raises:
        SettingNotSet: a value read back differs (then the values set so far are written back).
        PermissionError: the allow-list refused a value; nothing more was sent.
        ReplyError: an answer holds no value.
        UnavailableError: the link failed.

    Example:
        >>> with settings_for(cam, {DEBUG_LOG: 1}) as restored:
        ...     take_photo(cam)
        >>> all(r.ok for r in restored)
        True

    Camera:
        As ``write_setting``. A restore right after the reads in the same Storage connection once stopped with a
        stale status tag (camera 2026-12-11); over MTP it has not run yet.
    """
    old = {
        info: (
            camprim.get_setting(cam.link, info, stored=True),
            camprim.get_setting(cam.link, info, stored=False),
        )
        for info in values
    }
    done: list[int] = []
    restored: list[Restore] = []
    try:
        for info, value in values.items():
            done.append(info)
            if old[info] != (value, value):
                write_setting(cam, info, value)
        yield restored
    finally:
        for info in reversed(done):
            restored.append(write_back(cam, info, old[info]))


def write_back(cam: Cam, info: int, saved: tuple[int, int]) -> Restore:
    """Write the (stored, current) values ``saved``, read from this camera before, back into setting ``info``, read
    them back and say the result; a failure is said and recorded in the result, not raised.
    """
    entry = Restore(info, saved)
    stored, current = saved
    # The link may be a new one: its guard never saw these values, though this run read them from this camera
    # (``saved``), which is what the allow-list's rule asks.
    cam.link.guard.learn(f"app Get_CameraUserInfo {info}", f"value:{stored}")
    cam.link.guard.learn(f"app Get_CameraInfo {info}", f"value:{current}")
    try:
        camprim.set_setting(cam.link, info, stored, stored=True)
        camprim.set_setting(cam.link, info, current, stored=False)
        entry.read_back = (
            camprim.get_setting(cam.link, info, stored=True),
            camprim.get_setting(cam.link, info, stored=False),
        )
    except (UnavailableError, PermissionError) as error:
        entry.error = str(error)
    if entry.ok:
        cam.say(
            f"setting {info} written back to {stored} (stored) and {current} (current)"
        )
    else:
        cam.say(
            f"setting {info} not written back to {stored} ({entry.error or entry.read_back}): set it on "
            "the camera's menu"
        )
    return entry


def open_session(cam: Cam) -> None:
    """Open our session without shooting (live 3), so the shell answers over MTP while the camera stays as it is.

    Args:
        cam: The recipe context.

    Raises:
        StartError: the camera did not answer 0x2001 (a firmware before usb-tools-6).
        UnavailableError: the link failed.

    Example:
        >>> open_session(cam)

    Camera:
        live 3, usb-tools-6 (lab: live_on set, no status 50, the write switch as it was).
    """
    answer = camprim.live(cam.link, OPEN_ONLY)
    if answer != OK:
        raise StartError(
            f"live 3 answered 0x{answer:04X}, so the camera's shell stays closed over MTP: flash usb-tools-6"
        )


#: The battery task's words (uncached view of 0x60503A38): +2 the level word that ``pwr level`` prints (getter
#: 0x7E53A340), +4 the power source (0x100 AC, 0x200 or 0x400 battery), +0xC the task's own read of A/D channel 13 >> 2,
#: which ``pwr tmp`` prints whole (stored by 0x7E53918F through 0x7E53A391). Camera e2e run 2, 2026-12-15: level 0x64,
#: then 0x01 after the latch; source 0x200; channel 13 0x7E-0x80 while ``pwr tmp`` read 0x1F9-0x1FB.
POWER_WORDS = 0xA0503A38


@dataclass(frozen=True)
class Power:
    """What the battery task keeps in RAM, read by peek, so the read cannot race the task (``read_power``)."""

    level: int
    source: int
    #: Channel 13 (the body thermistor ``pwr tmp`` reads) >> 2, as the task last read it.
    ch13: int


def read_power(cam: Cam) -> Power:
    """Peek the battery task's level word, power source and its last channel-13 reading.

    The shell's ``pwr vbat`` and ``pwr tmp`` call bchk_ad_read without the semaphore 5 that every stock caller holds
    (0x7E539B8A, 0x7E539BCD; the stock check takes it in 0x7E53A2E9), so during a session the voltage and the body
    temperature come from here. The task keeps no copy of the battery voltage.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> read_power(cam)
        Power(level=100, source=512, ch13=127)
    """
    words = camprim.peek(cam.link, POWER_WORDS, 16)
    level, source = struct.unpack_from("<HH", words, 2)
    (ch13,) = struct.unpack_from("<H", words, 0xC)
    return Power(level, source, ch13)


@dataclass(frozen=True)
class Battery:
    """The battery as the camera reports it: the level in % (coarse: 100 for a whole 1,608 s run, camera recend2
    2026-12-13) and the raw voltage readings vbat16 and vbat8 (ADC counts, not volts; no discharge curve yet).
    """

    level: int
    vbat16: int
    vbat8: int


def read_battery(cam: Cam) -> Battery:
    """Read the battery level and the raw voltage (``pwr level``, ``pwr vbat``).

    Args:
        cam: The recipe context; over MTP, live must hold our session.

    Returns:
        The level in % and the raw readings.

    Raises:
        ReplyError: an answer lacks its field (a line that is not ``name : hex`` is skipped).
        UnavailableError: the link failed.

    Example:
        >>> read_battery(cam)
        Battery(level=100, vbat16=735, vbat8=183)

    Camera:
        2026-12-13 over MTP: level 0x64, vbat16 0x2DF, vbat8 0xB7.
    """
    # _hex_fields skips a line another task printed into the answer, such as the accelerometer driver's
    # "ACC:I2C NG? LIFE: 00000009" (string 0x7E4C41B7, printed by 0x7E458938; Mac run 021, 2026-12-15)
    fields = {
        **_hex_fields(camprim.pwr_level(cam.link)),
        **_hex_fields(camprim.pwr_vbat(cam.link)),
    }
    try:
        return Battery(fields["level"], fields["vbat16"], fields["vbat8"])
    except KeyError as missing:
        raise camprim.ReplyError(f"no {missing} in the battery answers") from None


@dataclass(frozen=True)
class Temperature:
    """The camera's temperatures: the body thermistor (``pwr tmp``), the image sensor's raw reading and level with
    this body's thresholds (``per ccdtemp``), and the firmware's state (``sdk api A27``). Raw readings fall as the
    camera warms (an NTC); the sensor's level is 3 (the camera switches off) at or below ``lock``, 2 at or below ``warn``.
    """

    body: int
    sensor: int
    level: int
    state: str
    lock: int
    warn: int
    attention: int

    @property
    def body_celsius(self) -> float:
        """The body thermistor in degrees, by a model that is inferred (a 10 kOhm NTC, B 3435, under a 10 kOhm
        pull-up, 10-bit ADC) until one reading at a known room temperature checks it."""
        adc = min(max(self.body, 1), 1022)
        resistance = 10_000 * adc / (1024 - adc)
        return round(
            1 / (1 / 298.15 + math.log(resistance / 10_000) / 3435) - 273.15, 1
        )

    def line(self) -> str:
        """One short log line."""
        return (
            f"body 0x{self.body:X} ({self.body_celsius} C, inferred), sensor 0x{self.sensor:X} level {self.level} "
            f"(warn 0x{self.warn:X}, lock 0x{self.lock:X}), state {self.state}"
        )


def _hex_fields(text: str) -> dict[str, int]:
    """The ``name : 0000ABCD`` lines of an answer, by their name in lower case."""
    fields = {}
    for line in text.splitlines():
        name, _, value = line.partition(":")
        if re.fullmatch(r"\s*[0-9A-Fa-f]{1,8}\s*", value):
            fields[name.strip().lower()] = int(value, 16)
    return fields


def read_temperature(
    cam: Cam, thresholds: tuple[int, int, int] | None = None
) -> Temperature:
    """Read the body thermistor, the image sensor and the firmware's temperature state.

    Args:
        cam: The recipe context; over MTP, live must hold our session.
        thresholds: (lock, warn, attention) read earlier; None reads them (``per ccdtemp get-prm``).

    Raises:
        ReplyError: an answer lacks its field.
        UnavailableError: the link failed.

    Example:
        >>> read_temperature(cam).line()
        'body 0x200 (25.0 C, inferred), sensor 0x200 level 0 (warn 0xC5, lock 0xB0), state SAFE'

    Camera:
        The body from ``read_power`` (camera e2e run 2, 2026-12-15); ``per ccdtemp`` lab 2026-12-12; ``sdk api A27`` camera 2026-12-07
        (CAMERA_TEMP_SAFE). The thresholds' degrees are inferred (the camera-temperature notes
        on exp/camera-temp).
    """
    if thresholds is None:
        prm = _hex_fields(camprim.per_ccdtemp_get_prm(cam.link))
        try:
            thresholds = (prm["th lock"], prm["th warn"], prm["th attn1"])
        except KeyError as missing:
            raise camprim.ReplyError(
                f"no {missing} in the sensor's thresholds"
            ) from None
    # the battery task's own channel-13 read, x4 to the 10-bit scale of pwr tmp (whose shell read races the task)
    body = {"tmp": read_power(cam).ch13 * 4}
    sensor = _hex_fields(camprim.per_ccdtemp_all_st(cam.link))
    found = re.search(r"CAMERA_TEMP_(\w+)", camprim.sdk_api(cam.link, "A27"))
    try:
        return Temperature(
            body["tmp"],
            sensor["temp"],
            sensor["state"],
            found.group(1) if found else "UNKNOWN",
            *thresholds,
        )
    except KeyError as missing:
        raise camprim.ReplyError(f"no {missing} in the temperature answers") from None


def heap_counts(text: str) -> dict[str, int]:
    """The numbers of ``sc heapshow``'s three bitmaps (``bitmap_counts``).

    Raises:
        ReplyError: a bitmap line holds more than hex words: the firmware's own console output (e2e run 2: "ACC:I2C",
            the accelerometer's check) was printed into the answer, so the line's words are not all there.
    """
    pools: dict[str, list[int]] = {}
    for line in text.splitlines():
        found = re.match(r"\s*(small|middle|large)_bm\[\d+\]\s*:\s*(.*)", line)
        if found:
            words = found.group(2).split()
            if not all(re.fullmatch(r"0x[0-9A-Fa-f]{8}", w) for w in words):
                raise camprim.ReplyError(
                    f"other output inside a heap bitmap line: {line!r}"
                )
            pools.setdefault(found.group(1), []).extend(int(w, 16) for w in words)
    return bitmap_counts(pools)


def bitmap_counts(pools: dict[str, list[int]]) -> dict[str, int]:
    """For each pool of 32-bit bitmap words: its bits, its set bits and its longest run of clear bits. Whether a set
    bit marks a used or a free block is unknown (U); the counts show a trend either way.
    """
    counts = {}
    for name, words in pools.items():
        bits = "".join(f"{w:032b}"[::-1] for w in words)
        counts[f"{name}_bits"] = len(bits)
        counts[f"{name}_set"] = bits.count("1")
        counts[f"{name}_longest_clear"] = max(
            (len(run) for run in bits.split("1")), default=0
        )
    return counts


#: The heap's three bitmaps in RAM (uncached view of 0x604F3660), as ``sc heapshow`` prints them (stock 1.6, its
#: printer 0x7E5078C4): small 100 words at +0, large 2 words at +0x198, middle 16 words at +0x1A4 (V: disassembly).
HEAP_BITMAPS = 0xA04F3660
HEAP_POOLS = (("small", 0, 100), ("large", 0x198, 2), ("middle", 0x1A4, 16))


def read_heap(cam: Cam) -> dict[str, int]:
    """Read the system heap's bitmaps as numbers (``bitmap_counts``) with one peek.

    ``sc heapshow`` gives the same words, but it holds the link for 0.21-0.46 s (Mac run 024, 2026-12-15), which
    stalled the webcam stream at every sample; the peek is one short exchange.

    Raises:
        UnavailableError: the link failed.

    Example:
        >>> read_heap(cam)["middle_set"]
        216

    Camera:
        The addresses from the firmware (``HEAP_BITMAPS``); the first ``MovieRecorder.heap`` of a session compares
        them with ``sc heapshow``.
    """
    data = camprim.peek(cam.link, HEAP_BITMAPS, 0x1E4)
    return bitmap_counts(
        {
            name: list(struct.unpack_from(f"<{n}I", data, at))
            for name, at, n in HEAP_POOLS
        }
    )


#: The error of a firmware that lacks live or objsync.
NO_TETHERING = "this camera's firmware has no tethering: install the EPM2Mod firmware that has the webcam"


def wait_connected(cam: Cam) -> None:
    """Wait until the camera leaves its "One Moment" screen, where it ignores live. After ``CONNECT_WAIT`` s open a new
    USB session once, because the camera leaves that screen only when a session opens.

    Call it before live: a new session ends ours.

    Raises:
        StartError: the camera still shows "One Moment".
        UnavailableError: the link failed.

    Example:
        >>> wait_connected(cam)

    Camera:
        A camera stayed in 0x6003 with a session open, and live 1 did nothing (the spare laptop, 2027-01-01). A replug
        ended it. Its cause is not known, and the new session is not tested on a camera in that state.
    """
    start = cam.clock()
    renewed = False
    while camprim.gui_state(cam.link) == ONE_MOMENT:
        if cam.clock() - start >= CONNECT_WAIT:
            if renewed:
                raise StartError(f"the camera still shows One Moment: {camlink.REPLUG}")
            cam.say("the camera still shows One Moment: opening a new USB session")
            cam.link.new_session()
            renewed, start = True, cam.clock()
        cam.wait(POLL)


def start_shooting(cam: Cam) -> None:
    """Open our session and switch the camera to shooting with the cable in (live 1).

    Args:
        cam: The recipe context.

    Returns once the GUI shows live view (``LIVE_VIEW_STATES``), so a photo sent next is taken.

    Raises:
        StartError: the camera did not answer 0x2001 (a firmware before usb-tools-5, or no PC object), or it still
            shows "One Moment" (``wait_connected``).
        NotInLiveView: no live view within ``LIVE_WAIT`` s.
        UnavailableError: the link failed.

    Example:
        >>> start_shooting(cam)

    Camera:
        live 1 over MTP, usb-tools-5 and later: the camera shows live view (GUI 0x5300) and its shutter button
        takes photos (camera 2026-12-12; camera log 2026-12-12-usb-tools-6 on feat/usb-live-view). Before live view
        the GUI sat in 0x0002 for about 1 s (camera 2026-12-14).
    """
    wait_connected(cam)
    answer = camprim.live(cam.link, 1)
    if answer == NOT_SUPPORTED:
        raise StartError(NO_TETHERING)
    if answer != OK:
        raise StartError(
            f"live answered 0x{answer:04X}, so the camera does not shoot for this computer: flash {BUILD}"
        )
    start = cam.clock()
    state = wait_gui(cam, LIVE_VIEW_STATES, LIVE_WAIT)
    if state not in LIVE_VIEW_STATES:
        raise NotInLiveView(
            f"live 1: no live view after {LIVE_WAIT:g} s",
            {"GUI state": state},
            "close the menu or the playback screen on the camera, then plug the camera in again",
        )
    cam.say(f"live 1: live view (GUI 0x{state:04X}) after {cam.clock() - start:.2f} s")


def sync_objects(cam: Cam, timeout: float = CARD_WAIT) -> int:
    """Ask the camera to add the card's new files to its object list (objsync), once the card is idle.

    Args:
        cam: The recipe context; live must hold our session.
        timeout: The longest wait for an idle card, in seconds.

    Returns:
        objsync's answer: 0x2001 done, 0x2019 not now (ask again later), 0x2002 the list is too long, 0x2005 a
        firmware without objsync.

    Raises:
        CardBusy: the camera still wrote to the card after ``timeout`` s; objsync was not sent.
        UnavailableError: the link failed.

    Example:
        >>> hex(sync_objects(cam))
        '0x2001'

    Camera:
        objsync sent while a photo was saved froze the camera until a battery pull (camera log
        2026-12-12-usb-tools-6); sent after an idle card it listed 2 of 2 new photos (POC tether run 3,
        2026-12-13).
    """
    if not wait_card_idle(cam, timeout):
        raise CardBusy(
            "objsync: not sent, the camera still writes to the card",
            {"media writing": int(camprim.media_writing(cam.link))},
            "wait until the camera has saved the photo; the next poll asks again",
        )
    return camprim.objsync(cam.link)


def picture_quality(cam: Cam) -> str:
    """Return which files the camera saves for a photo: ``both`` (JPEG and RAW), ``raw`` or ``jpeg``.

    Args:
        cam: The recipe context; over MTP, live must hold our session.

    Returns:
        ``both`` when RAW with the JPEG (22) is 1, ``raw`` when the image quality (10) is 4, else ``jpeg``.

    Raises:
        PermissionError: the allow-list refused a line; nothing was sent.
        ReplyError: an answer holds no value.
        UnavailableError: the link failed.

    Example:
        >>> picture_quality(cam)
        'both'

    Camera:
        The camera read 22 = 1 with 10 = 1 and wrote LN+RAW (guide-shots run 1, 2026-12-11); 10 = 4 is RAW (lab).
        Other image-quality values are taken as JPEG (inferred).
    """
    if camprim.get_setting(cam.link, RAW_WITH_JPEG, stored=False) == 1:
        return "both"
    return (
        "raw" if camprim.get_setting(cam.link, QUALITY, stored=False) == 4 else "jpeg"
    )


#: USB Mode (setting 82): its value and the USB product id the camera connects with, per class (camera
#: 2026-12-13: 82 = 4 connected as 0x012F; 0 as 0x012E).
USB_MODE = 82
USB_CLASSES = {"storage": (0, 0x012E), "mtp": (4, 0x012F)}
#: The longest wait for the camera to come back after ``file reboot`` (s): it came back after 6 s and 8 s (camera
#: runs 1 and 2, 2026-12-14, experiments/2026-12-14-usb-reboot).
SWITCH_WAIT = 20.0
#: How often the switch tries to open the new connection (s).
SWITCH_POLL = 0.5


class SwitchFailed(StartError):
    """The USB class switch stopped; the message says at which step and what to do."""


def _reboot(
    cam: Cam,
    mode: str,
    opener: Callable[[str], Transport | None],
    timeout: float,
    what: str = "usb-switch",
) -> Transport | None:
    """Restart the camera with ``file reboot`` after ``prm psave 8`` and open it again in ``mode``.

    Raises:
        SwitchFailed: the camera did not restart, or did not come back within ``timeout`` s.
    """
    try:
        camprim.file_reboot(cam.link)
    except UnavailableError:
        pass  # expected: the camera leaves USB as it restarts
    else:
        raise SwitchFailed(
            f"the camera answered file reboot and did not restart: unplug the cable and plug it in again, and "
            f"it connects as {mode}"
        )
    with contextlib.suppress(UnavailableError, OSError):
        cam.link.close()
    cam.say(f"{what}: restarting")
    start = cam.clock()
    while True:
        cam.wait(SWITCH_POLL)
        try:
            link = opener(mode)
            break
        except UnavailableError as error:
            if cam.clock() - start >= timeout:
                raise SwitchFailed(
                    f"the camera did not come back as {mode} within {timeout:.0f} s ({error}): if its screen "
                    f"is dark, unplug the cable and plug it in again; it connects as {mode}"
                ) from None
    cam.say(f"{what}: back as {mode} after {cam.clock() - start:.1f} s")
    return link


def restart_camera(
    cam: Cam,
    mode: str,
    opener: Callable[[str], Transport | None],
    timeout: float = SWITCH_WAIT,
) -> Transport | None:
    """Restart the camera with the cable left in and the USB mode kept (``prm psave 8``, ``file reboot``), and open
    our session again over MTP. ``cam.link`` is closed.

    It resets what the firmware keeps until power-off, such as a battery level word latched at 1 while the voltage
    reads full (camera 2026-12-15: ``pwr level`` 1 -> 0x64, vbat8 0xD6 before and after).

    Args:
        cam: The recipe context on the open link in ``mode``; over MTP, live must hold our session.
        mode: The link's USB mode: ``storage`` or ``mtp``.
        opener: Opens a link in a mode (``camlink.connect``).
        timeout: The longest wait for the camera to come back, in seconds.

    Returns:
        The new link; None when ``opener`` gave None.

    Raises:
        CardBusy: over MTP the camera kept writing to the card; nothing was sent.
        SwitchFailed: the save did not answer status=0000, or the camera did not restart or come back in time.
        UnavailableError: the link failed before the restart.
    """
    if mode == "mtp" and not wait_card_idle(cam):
        raise CardBusy(
            "the camera is still writing to the card",
            {"media writing": 1},
            "wait until the photo is saved, then run again",
        )
    answer = camprim.prm_psave_mode(cam.link)
    if "status=0000" not in answer:
        raise SwitchFailed(
            f"prm psave 8 answered {answer.strip()!r}: the camera was not restarted"
        )
    cam.say("restart: settings saved (prm psave 8)")
    link = _reboot(cam, mode, opener, timeout, "restart")
    if link is not None and mode == "mtp":
        open_session(Cam(link, cam.say, cam.wait, cam.clock))
    return link


def usb_switch(
    cam: Cam,
    now: str,
    mode: str,
    opener: Callable[[str], Transport | None],
    timeout: float = SWITCH_WAIT,
) -> Transport | None:
    """Switch the camera's USB class with the cable left in: write USB Mode, save it, restart, reconnect.

    Args:
        cam: The recipe context, on the open link in class ``now``; over MTP, live must hold our session.
        now: The class of ``cam.link``: ``storage`` or ``mtp``.
        mode: The class to switch to: ``storage`` or ``mtp``.
        opener: Opens a link in a class (``camlink.connect``), or raises UnavailableError while the camera is not
            there; None means the camera is there but this computer has no shell in that class.
        timeout: The longest wait for the camera to come back, in seconds.

    Returns:
        The new link, in class ``mode``, with setting 82 read back on it; None when ``opener`` gave None (the
        class is confirmed by the USB product id alone). ``cam.link`` is closed. When ``now`` is ``mode`` it is
        ``cam.link`` and nothing is sent.

    Raises:
        SettingNotSet: setting 82 did not read back the new value before the restart.
        CardBusy: over MTP the camera kept writing to the card; nothing was written.
        SwitchFailed: the save did not answer status=0000, the camera did not restart, did not come back in time,
            or came back with another USB Mode.
        UnavailableError: the link failed before the restart.

    Example:
        >>> link = usb_switch(cam, "storage", "mtp", opener)

    Camera:
        Camera run 2, 2026-12-14 (webcam-5, Storage to MTP): 82 = 4 in both stores, ``prm psave 8`` answered
        status=0000, ``file reboot`` ended the transfer with Errno 5, and the camera came back as 0x012F after
        6 s. Run 1, without the save: back as Storage with 82 = 0. Run 3: 10 alternations, ending in MTP; MTP
        to Storage back after 2.2-2.3 s, Storage to MTP read over MTP after 5.0-6.6 s; only setting 82 changed.
    """
    value, _ = USB_CLASSES[mode]
    if now == mode:
        cam.say(f"usb-switch: already {mode}")
        return cam.link
    if now == "mtp" and not wait_card_idle(cam):
        raise CardBusy(
            "the camera is still writing to the card",
            {"media writing": 1},
            "wait until the photo is saved, then run again",
        )
    write_setting(cam, USB_MODE, value)
    cam.say(f"usb-switch: USB Mode {value} written and read back in both stores")
    answer = camprim.prm_psave_mode(cam.link)
    if "status=0000" not in answer:
        raise SwitchFailed(
            f"prm psave 8 answered {answer.strip()!r}, so the camera would restart in {now}: USB Mode {value} "
            f"takes effect at the next plug-in"
        )
    cam.say("usb-switch: settings saved (prm psave 8)")
    link = _reboot(cam, mode, opener, timeout)
    if link is None:
        cam.say(
            "usb-switch: USB Mode not read back: this computer has no shell in USB mode Storage without root"
        )
        return None
    fresh = Cam(link, cam.say, cam.wait, cam.clock)
    if mode == "mtp":
        open_session(fresh)
    got = camprim.get_setting(link, USB_MODE, stored=True)
    if got != value:
        link.close()
        raise SwitchFailed(
            f"the camera came back as {mode} but USB Mode reads {got}, not {value}: run again"
        )
    cam.say(f"usb-switch: USB Mode reads {got} on the new connection")
    return link


# ---- the menu path to RAW Data Edit


#: The menu sub-app's GUI state, on every screen of the menu path to RAW Data Edit (V lab, webcam-5, 2026-12-14).
MENU_STATE = 0x5701
#: The menu's tab and row bytes (cached 0x602BE48C and 0x602BE490, the card runner's CUR_TAB and CUR_ROW), read
#: through the uncached view that peek takes.
MENU_TAB, MENU_ROW = 0xA02BE48C, 0xA02BE490
#: The row byte while the cursor is on the menu's tab column.
TAB_COLUMN = 255
#: The Playback Menu's tab (0 Shooting Menu 1, 1 Shooting Menu 2, 2 Playback Menu) and its row Edit (0 slideshow,
#: 1 rotate, 2 Edit): V lab, webcam-5, 2026-12-14 (screens and the cursor bytes after each key).
PLAYBACK_TAB, EDIT_ROW = 2, 2
#: The most arrow presses to reach a tab or a row.
MOST_MOVES = 8
#: How long a key is held, and the longest wait for the menu's screen after a menu key (s).
KEY_HOLD, MENU_WAIT = 0.1, 10.0
#: The longest wait for the cursor to move after an arrow (s).
STEP_WAIT = 2.0


class WalkError(CameraStateError):
    """A screen, a tab or a row of a menu path was not as expected: no further key was pressed."""


def wait_gui(cam: Cam, want: Container[int], timeout: float) -> int:
    """Wait until the GUI state is in ``want``, for ``timeout`` s at most; return the last state read, so the caller
    compares it with ``want``.

    Raises:
        UnavailableError: the link failed.
    """
    start = cam.clock()
    while (state := camprim.gui_state(cam.link)) not in want:
        if cam.clock() - start >= timeout:
            break
        cam.wait(POLL)
    return state


def press_key(
    link: Transport, key: Key, wait: Callable[[float], None], hold: float = KEY_HOLD
) -> None:
    """Press ``key``, hold it for ``hold`` s with ``wait``, and release it. It does not wait for what the key does.

    Raises:
        PermissionError: the allow-list refused the line; nothing was sent.
        UnavailableError: the link failed or the camera did not answer.
    """
    levels: tuple[Literal[0], Literal[1]] = (0, 1)
    for level in levels:
        if level:
            wait(hold)
        if key == Key.PLAYBACK:  # its own entry of the allow-list
            camprim.ui_key_playback(link, level)
        else:
            camprim.ui_key(link, key, level)


def menu_key(cam: Cam, key: Key, pause: float, what: str) -> None:
    """Press ``key`` as a hand does, wait ``pause`` s, then wait for the menu's screen (``MENU_STATE``).

    Raises:
        WalkError: the menu's screen did not come within ``MENU_WAIT`` s.
    """
    press_key(cam.link, key, cam.wait)
    cam.wait(pause)
    state = wait_gui(cam, (MENU_STATE,), MENU_WAIT)
    if state != MENU_STATE:
        raise WalkError(
            f"{what}: no menu screen", {"GUI state": state}, "leave with a half press"
        )
    cam.say(f"{what} → GUI state 0x{state:04X}")


def menu_cursor(cam: Cam) -> tuple[int, int]:
    """Return the menu's tab and row (the card runner's cursor bytes)."""
    return (
        camprim.peek(cam.link, MENU_TAB, 1)[0],
        camprim.peek(cam.link, MENU_ROW, 1)[0],
    )


def menu_step(cam: Cam, key: Key, what: str) -> tuple[int, int]:
    """Press an arrow with ``menu_key`` and wait until the menu's cursor moves (``STEP_WAIT`` s at most: at the end of a list it
    stays); return the cursor. Without this wait, a camera that acts late got one press too many.
    """
    before = menu_cursor(cam)
    menu_key(cam, key, 0.6, what)
    start = cam.clock()
    while (now := menu_cursor(cam)) == before and cam.clock() - start < STEP_WAIT:
        cam.wait(POLL)
    return now


def to_raw_data_edit(cam: Cam) -> None:
    """From live view, go by the manual's menu path (MENU, SETUP, Playback Menu, Edit, Sel. Image) to RAW Data Edit's
    list of the card's last picture. The arrows go by the cursor bytes, so the menu's remembered places do not matter.

    With the cable in, OK in playback opens the USB screen 0x6005 (LUT check dry walk 2 and e2e run 2, 2026-12-14);
    every screen of the menu path is the menu's 0x5701 (V lab, webcam-5).

    Raises:
        WalkError: a screen, a tab or a row was not as expected.
    """
    menu_key(cam, Key.MENU, 0.6, "MENU: the top menu")
    menu_key(cam, Key.RIGHT, 0.6, "RIGHT: SETUP")
    menu_key(cam, Key.OK, 1.0, "OK: the full menu")
    tab, row = menu_cursor(cam)
    if row != TAB_COLUMN:
        tab, row = menu_step(cam, Key.LEFT, "LEFT: the tab column")
    for _ in range(MOST_MOVES):
        if (tab, row) == (PLAYBACK_TAB, TAB_COLUMN):
            break
        tab, row = menu_step(cam, Key.DOWN, f"DOWN: tab {tab} to the next")
    if (tab, row) != (PLAYBACK_TAB, TAB_COLUMN):
        raise WalkError(
            "the Playback Menu's tab not reached",
            {"tab": tab, "row": row},
            "leave with a half press",
        )
    tab, row = menu_step(cam, Key.RIGHT, "RIGHT: the Playback Menu's rows")
    for _ in range(MOST_MOVES):
        if row == EDIT_ROW:
            break
        key = Key.DOWN if row < EDIT_ROW else Key.UP
        tab, row = menu_step(cam, key, f"{key.name}: row {row} to Edit")
    if (tab, row) != (PLAYBACK_TAB, EDIT_ROW):
        raise WalkError(
            "Edit not reached", {"tab": tab, "row": row}, "leave with a half press"
        )
    menu_key(cam, Key.OK, 1.0, "OK: Edit (Sel. Image, Image Overlay)")
    menu_key(cam, Key.OK, 1.5, "OK: Sel. Image (the card's last picture)")
    menu_key(cam, Key.OK, 1.5, "OK: the RAW menu (RAW Data Edit, JPEG Edit)")
    menu_key(cam, Key.OK, 1.5, "OK: RAW Data Edit's list")


def to_menu_place(cam: Cam, tab: int, row: int) -> None:
    """From live view, put the full menu's remembered place on ``tab`` and ``row`` (``TAB_COLUMN`` for the tab
    itself), then leave by a half press, so the menu next opens there.

    The full menu opens where its cursor was when it was last left, by MENU or by a half press (emulator, webcam-7).
    A walk moves that place, and the camera's owner then finds the menu somewhere else; the scripts' key paths, which
    start from Shooting Menu 1's tab, went wrong after one (e2e run 2 rerun, 2026-12-15; the same in the emulator).

    Raises:
        WalkError: a screen, a tab or a row was not as expected.
    """
    menu_key(cam, Key.MENU, 0.6, "MENU: the top menu")
    menu_key(cam, Key.RIGHT, 0.6, "RIGHT: SETUP")
    menu_key(cam, Key.OK, 1.0, "OK: the full menu")
    now, at = menu_cursor(cam)
    if at != TAB_COLUMN:
        now, at = menu_step(cam, Key.LEFT, "LEFT: the tab column")
    for _ in range(MOST_MOVES):
        if now == tab:
            break
        key = Key.UP if now > tab else Key.DOWN
        now, at = menu_step(cam, key, f"{key.name}: tab {now} to {tab}")
    if row != TAB_COLUMN and (now, at) == (tab, TAB_COLUMN):
        now, at = menu_step(cam, Key.RIGHT, f"RIGHT: tab {tab}'s rows")
        for _ in range(MOST_MOVES):
            if at == row:
                break
            key = Key.DOWN if at < row else Key.UP
            now, at = menu_step(cam, key, f"{key.name}: row {at} to {row}")
    if (now, at) != (tab, row):
        raise WalkError(
            "the menu's place not reached",
            {"tab": now, "row": at, "wanted tab": tab, "wanted row": row},
            "leave with a half press",
        )
    press_key(cam.link, Key.SHUTTER_HALF, cam.wait)
    state = wait_gui(cam, LIVE_VIEW_STATES, MENU_WAIT)
    if state not in LIVE_VIEW_STATES:
        raise WalkError(
            "the half press did not leave the menu", {"GUI state": state}, "MENU"
        )
    cam.say(
        f"menu place tab {tab} row {row}; half press: live view, GUI state 0x{state:04X}"
    )


def to_menu_home(cam: Cam) -> None:
    """Put the menu's remembered place on Shooting Menu 1's tab, where the scripts' key paths start
    (``to_menu_place``)."""
    to_menu_place(cam, 0, TAB_COLUMN)


#: The menu paths a camera script may take by name (camscript's ``walk`` line).
WALKS: dict[str, Callable[[Cam], None]] = {"raw-data-edit": to_raw_data_edit}


# ---- the firmware write over USB


class FirmupLink(Protocol):
    """What ``flash`` needs of a link (``camlink.PtpTransport``): peek and the firmware update operations."""

    def peek(self, address: int, length: int) -> bytes:
        """Return camera RAM."""

    def firmup(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        lit: camlink.ScreenLit | None = None,
    ) -> tuple[int, list[int]]:
        """Send one firmware update operation; return the answer code and its parameters."""


class FlashFailed(StartError):
    """The firmware write stopped before the write operation was sent; the camera still runs its firmware."""


#: The answer of an operation the camera's USB mode does not register.
NOT_SUPPORTED = 0x2005
#: SendFirmDataInfo's magic word and the image type of a body firmware (E, M, L and F sections).
FIRMUP_MAGIC, FIRMUP_BODY = 0x80000001, 0xB001
#: The bytes of one SendObjectSplit.
FIRMUP_CHUNK = 0xF800
#: The update variables (0xA06E02D4 to 0xA06E0304): upload complete at +0x18, check passed at +0x1A, state at +0x2C.
FIRMUP_VARS = 0xA06E02D4
#: The longest wait for the camera's check of the image (s).
CHECK_WAIT = 180.0
#: The GUI states of the PC sub-app's screens, the only ones an upload starts from. Every good MTP flash (tasks 051 to
#: 054) started at 0x6005, the USB screen; the one that went wrong (056, 2026-12-21) started at 0x5100, live view left
#: by a webcam session, and the upload buffer 0xA08F3200-0xA3243240 overlaps the GPU areas live view uses.
PC_SCREENS = camlink.PC_SCREENS


def require_pc_screen(link: FirmupLink, say: Callable[[str], None]) -> int:
    """Read the GUI state and return it when it is a PC screen (``PC_SCREENS``); say it either way.

    Raises:
        FlashFailed: another screen, live view after a webcam session for one. Nothing was uploaded.
        UnavailableError: the link failed.
    """
    state: int = struct.unpack("<H", link.peek(camprim.GUI_STATE, 2))[0]
    say(f"flash: GUI state 0x{state:04X}")
    if state not in PC_SCREENS:
        raise FlashFailed(
            f"the camera shows GUI state 0x{state:04X}, not its USB screen (0x6003 to 0x6005): nothing was uploaded. "
            "End any webcam session. If the camera still shows live view, "
            + camlink.REPLUG
        )
    return state


def firmup_registered(link: FirmupLink) -> bool:
    """Return whether the camera's USB mode has the firmware update operations: GetFirmwareUpdateMode answers OK.

    Stock firmware registers them in USB mode Storage only; a build that adds them to MTP answers OK there too.

    Raises:
        FlashFailed: any other answer.
    """
    code, _ = link.firmup(camlink.FIRMUP_MODE, [])
    if code not in (OK, NOT_SUPPORTED):
        raise FlashFailed(f"GetFirmwareUpdateMode answered 0x{code:04X}")
    return code == OK


def firmup_vars(link: FirmupLink) -> dict[str, int]:
    """Return the update variables: ``complete`` (upload complete), ``passed`` (check passed) and ``state``."""
    raw = link.peek(FIRMUP_VARS, 0x30)
    return {
        "complete": struct.unpack_from("<H", raw, 0x18)[0],
        "passed": struct.unpack_from("<H", raw, 0x1A)[0],
        "state": struct.unpack_from("<I", raw, 0x2C)[0],
    }


def flash(cam: Cam, link: FirmupLink, image: bytes, lit: camlink.ScreenLit) -> None:
    """Write ``image`` into the camera's flash over USB: upload it, let the camera check it, then send the write once.

    The write operation goes only after the camera's own check of this upload passed in this session, and only with
    ``lit``, the proof that the screen is lit (``camflash.screen_lit``). It is the same recipe in USB mode
    MTP (a build that registers the operations there) and Storage; only the link differs.

    Raises:
        FlashFailed: the camera refused a step, showed no PC screen (``require_pc_screen``), the upload was not
            complete, or the check did not pass within ``CHECK_WAIT`` s. Nothing was written to the flash.
        UnavailableError: the link failed before the write operation.

    Camera:
        Branch exp/usb-flash-check, the notes of the usb-flash-check experiment of 2026-12-14, section 4: camera run 2 on
        2026-12-14 answered 0x2001 to the write and left USB 1.0 s later, on its update screen, with no card and no
        button held. The check passed flag (0xA06E02EE) is read by peek, because 0x9122 stayed busy in the lab.
    """
    if not firmup_registered(link):
        raise FlashFailed(
            "this USB mode has no firmware update operations: switch the camera to USB mode Storage"
        )
    require_pc_screen(
        link, cam.say
    )  # again: the screen can change while the owner answers
    info = struct.pack("<IHHI", FIRMUP_MAGIC, FIRMUP_BODY, 0, len(image))
    code, _ = link.firmup(camlink.FIRMUP_INFO, [FIRMUP_MAGIC], info)
    if code != OK:
        raise FlashFailed(f"SendFirmDataInfo answered 0x{code:04X}")
    for offset in range(0, len(image), FIRMUP_CHUNK):
        part = image[offset : offset + FIRMUP_CHUNK]
        code, _ = link.firmup(camlink.FIRMUP_SPLIT, [offset, len(part)], part)
        if code != OK:
            raise FlashFailed(
                f"SendObjectSplit at {offset} answered 0x{code:04X}: nothing was written"
            )
    if firmup_vars(link)["complete"] != 1:
        raise FlashFailed(
            "the camera did not take the whole image: nothing was written"
        )
    cam.say(f"flash: {len(image)} bytes uploaded")
    code, _ = link.firmup(camlink.FIRMUP_CHECK, [])
    if code != OK:
        raise FlashFailed(f"FirmwareCheck answered 0x{code:04X}: nothing was written")
    start = cam.clock()
    while True:
        state = firmup_vars(link)
        if state["passed"] == 1:
            break
        if state["state"] not in (0, 1) or cam.clock() - start >= CHECK_WAIT:
            raise FlashFailed(
                f"the camera's check of the image did not pass (state {state['state']}): nothing was written"
            )
        cam.wait(1.0)
    cam.say("flash: the camera's check passed; writing")
    try:
        code, _ = link.firmup(camlink.FIRMUP_WRITE, [], lit=lit)
    except UnavailableError:
        # the camera leaves USB about 1 s after it takes the write (camera run 2, 2026-12-14)
        cam.say("flash: the camera left USB to write its flash")
        return
    if code != OK:
        raise FlashFailed(f"UpdateInitiate answered 0x{code:04X}: nothing was written")
    cam.say("flash: the camera took the write and shows its update screen")
