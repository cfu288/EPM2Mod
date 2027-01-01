"""The camera's Python API: each thing a person does with the camera over USB is one method of ``Camera``.

Start here. The commands of ``epm2mod camera`` and the local app's server call these methods and only read arguments
and print results, so a method and its command have the same name.

A method opens what it needs: our session for a setting, live view for a key, a photo or a movie. The way through the
menus is ``cammenu.Menu``'s. The tests on the camera use this class too.

For something that ``Camera`` does not do yet, call ``camrecipes`` or ``camprim`` with ``camera.cam`` or
``camera.link``. Add a method once a second caller needs it.

Example:
    >>> with Camera.connect(RepoPaths(Path("/path/to/epm2-tools"))) as camera:
    ...     print(camera.get(6).current)
    ...     camera.press("INFO")
    ...     print([file.name for file in camera.photo()])
"""

from __future__ import annotations

import contextlib
import itertools
import math
import re
import struct
import threading
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any

from . import (
    camcard,
    camconnect,
    camdevelop,
    camflash,
    camlink,
    cammovie,
    camphoto,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    camscreen,
    camshell,
    camshot,
    scriptlab,
)
from .builds import with_label
from .cammenu import (
    DIALS,
    LIVE_VIEW,
    MODE_SCREEN,
    PICKER,
    ROWS,
    SELECTED,
    Menu,
    NoRow,
    texts_by_id,
)
from .camlink import NOT_SUPPORTED, StartError, Transport
from .catalogue import Locator
from .errors import Epm2ModError, FileError, NotFoundError, UnavailableError, UsageError
from .eventlog import Dictionary, load_dictionary
from .looks import lookfile
from .paths import RepoPaths

if TYPE_CHECKING:
    from PIL.Image import Image

    from . import camrecord, camtether, camwebcam

#: The names of ``Camera.press``: ``camprim.Key``'s, and the emulator's for three of them.
KEYS = {
    **{key.name: key for key in camprim.Key},
    "CUSTOM2": camprim.Key.FN,
    "CUSTOM1": camprim.Key.MOVIE,
    "PLAY": camprim.Key.PLAYBACK,
}
#: How long ``press`` holds a key; the least time after it, two reads apart, and the most until the camera is still (s).
HOLD, QUICK, STILL = 0.12, 0.3, 10.0
#: The longest that ``press`` waits for the first change of the screen (s). A key can change nothing there, as Fn does.
CHANGE = 2.0
#: Before a press of Fn, the card is free for this long; the longest wait for that (s). The flags of ``card_flags`` rise only
#: after the shutter, so one free moment is not enough.
FREE_FOR, CARD_FREE = 1.0, 30.0
#: The longest that ``new_files`` waits for another file (s).
SAVED = camrun.SHOT_WAIT
#: The files of one shot, by what ``camrecipes.picture_quality`` says of the camera's image quality.
FILES_OF = {"both": ("JPG", "ORF"), "raw": ("ORF",), "jpeg": ("JPG",)}
#: MOV_TASK's states (cammovie.MOV_STATE) in which a movie is not whole on the card yet: 5 starts, 6 records, 10 and 11
#: close the file. In 10 the card is idle and the refresh answers "done", without the movie (camera 2026-12-26, 5 of 8).
MOVIE_OPEN = (5, 6, 10, 11)
#: How long ``record`` leaves the link free after each read (s).
FREE_LINK = 0.001
#: The function of the movie button (setting 48), and its first value that is a Myset.
MOVIE_FUNCTION, MYSET1 = 48, 2263
#: The menu's data model (lab-serve.mjs MODEL) and the uncached view that peek reads.
MODEL, UNCACHED = 0x602B5EB8, 0x40000000
#: The data blocks a menu page can show, the one opened last first.
PAGES = (PICKER, 57, 36, 15)
#: The tag of the settings in use, which Reset/Myset copies into a Myset.
WORK = 0x8B64
#: 1 while a computer copies or deletes a file, and a short time after (stock 1.6, 0x7E974A85).
USB_FILE = 0x602B1FA8
#: The firmware's media object: word 0x78 of it leads to its state, whose word 0x20 is 1 while a photo is written
#: (stock 1.6, 0x7E97A35E).
MEDIA = 0x602B1FF0
#: The lens driver's data (lens Myset notes, 2026-12-26): 1 while they are complete, the id and the name
#: after it (bytes 0 to 5 and 6 to 37, 0x7E526A4E prints them), and the two focal lengths. The serial number starts after
#: these, at 0x604F67E0: nothing here reads it.
LENS_READY, LENS_ID, LENS_FOCAL = 0x604F651E, 0x604F67B0, 0x604F67DC
#: The makers by the id's first byte, as ExifTool's Olympus LensType has them.
LENS_MAKERS = {0: "Olympus", 1: "Sigma", 2: "Panasonic", 3: "Leica", 5: "Tamron"}
#: A row of ``file ls -l``: the first cluster, the size and the name.
LISTED = re.compile(r"^0x[0-9A-Fa-f]{2}\s+(\d+)\s+(\d+)\s.*\s(\S+)\s*$", re.M)
#: The bytes of one sector of the card.
SECTOR = 512
#: USB Mode (setting 82): 4 MTP and 0 Storage connect with no selection screen at the next plug-in; 255 asks.
USB_MODES = {"mtp": 4, "storage": 0, "auto": 255}


#: The menu texts of the loaded language (a table of addresses), and the text of each ART entry's name by its Picture
#: Mode. A film simulation that Load Looks puts in an entry replaces that text.
TEXT_TABLE = 0x7FF3D000
ART_TEXTS = dict(
    zip(
        (*range(100, 110), 119, 120),
        (67, 68, 66, 65, 64, 69, 61, 60, 63, 62, 1452, 1717),
    )
)
#: The data block of the ART list, which has the text of the entry under the cursor; the list's places (ART BKT is 13).
ART_LIST, ART_PLACES = 49, 13
#: Where the firmware keeps the look pack that it loaded last, byte for byte (build card-looks-10), and its name
#: on the card.
LOOK_STORE, LOOK_PACK = 0x603F8000, "EPM2LOOK.BIN"
#: The camera's date and time as a PTP property, and stock's operation that sets one (camera 2026-12-22).
DATE_TIME, SET_PROPERTY = 0x5011, 0x1016
#: The longest that ``focus`` waits for the camera's autofocus (s).
FOCUS_WAIT = 4.0
#: How often ``logging`` reads the Debug Log during a wait (s). A ring holds 512 records.
LOG_EVERY = 1.0
#: The settings that ``expose`` writes, and the steps of each in one stop.
SHUTTER, ISO, BIAS, STOP = 4, 6, 2, 256


@dataclass(frozen=True)
class State:
    """What ``Camera.state`` read. Over USB mode Storage only ``usb`` is known: the others are None or empty."""

    usb: str
    label: str | None = None
    builds: tuple[str, ...] = ()
    gui: int | None = None
    battery: int | None = None
    power_source: int | None = None


@dataclass(frozen=True)
class Setting:
    """A setting's values: the current one, and the stored one, which a mode change brings back (None: it has none)."""

    info: int
    name: str
    current: int
    stored: int | None


@dataclass(frozen=True)
class File:
    """A photo or a movie on the card: its number in the camera's list, its name, its size in bytes, and its folder, such as
    ``109OLYMP``.

    The camera numbers its files from 0001 again, so two folders can have a file of one name. ``folder`` is empty when the
    camera does not name it.
    """

    handle: int
    name: str
    size: int
    folder: str = ""

    @property
    def path(self) -> str:
        """The folder and the name, such as ``109OLYMP/PC300001.ORF``: only one file on the card has it."""
        return f"{self.folder}/{self.name}" if self.folder else self.name


@dataclass(frozen=True)
class Health:
    """What ``Camera.health`` read. ``picture`` says whether live view has a picture and is not black, and is None on
    another screen. ``temperature`` is None when the camera's answer could not be read.
    """

    lit: bool
    picture: bool | None
    battery: camrecipes.Power
    memory: dict[str, int]
    temperature: camrecipes.Temperature | None


@dataclass(frozen=True)
class Lens:
    """The lens that ``Camera.lens`` found. ``model`` is the lens's own four bytes, which two copies of a lens share: maker,
    an unknown byte, model, variant. ``focal`` is its shortest and longest focal length in mm.
    """

    maker: str
    model: bytes
    name: str
    focal: tuple[int, int]


@dataclass(frozen=True)
class Focus:
    """What ``Camera.focus`` found: whether the focus locked, and the ISO, the aperture (2.8 for f/2.8), and the shutter
    time in seconds that the camera chose. ``aperture`` is None without a lens that tells it.
    """

    locked: bool
    iso: int
    aperture: float | None
    shutter: float


class LogRecords(list[dict[str, Any]]):
    """The Debug Log records that ``Camera.logging`` gives, in the order they were written."""

    #: how many records the camera overwrote before they were read
    lost = 0


def card_flags(camera: Menu) -> dict[str, int]:
    """What uses the card -> the address of the flag that is 1 meanwhile. With one of them 1, stock starts none of the button
    functions Myset1 to Myset4, one-touch WB, flash/drive and Live Guide, and the press is lost (its check 0x7ECD1D04;
    emulator; Myset1 on the camera, probe 087)."""

    def word(at: int) -> int:
        """One 32-bit word."""
        return int.from_bytes(camera.peek(at, 4), "little")

    flags = {"a file command over USB": USB_FILE}
    if (media := word(MEDIA)) and (state := word(media + 0x78)):
        flags["a photo"] = state + 0x20
    return flags


#: the GUI states of the camera as it opens live view: no screen yet, and the first one of live view
OPENING = (0x0002, 0x5000)


class Camera(Menu):
    """An open camera. ``connect`` opens it; ``state``, ``usb_switch`` and ``webcam`` open it themselves."""

    def __init__(
        self, cam: camrecipes.Cam, usb: str = "mtp", shooting: bool = False
    ) -> None:
        """Use the open link of ``cam``, in USB mode ``usb``. ``connect`` opens one.

        ``shooting``: this session holds live view already, so no method opens it.
        """
        self.cam, self.usb, self.shooting = cam, usb, shooting
        self.texts = texts_by_id()
        #: the settings that the camera changes by itself, for ``restored`` (``camrestore.state_ids``)
        self.states: Mapping[int, str] = {}
        #: this session wrote a picture to the card, which playback lists only after a restart
        self.unlisted = False
        #: the block of the menu page that showed last
        self.shown = 15

    @property
    def link(self) -> Transport:
        """The open link: a new one after ``restart``, and after a ``restore`` that restarted the camera."""
        return self.cam.link

    @classmethod
    @contextlib.contextmanager
    def connect(
        cls,
        data: Locator,
        mode: str = "mtp",
        restart: bool = True,
        say: Callable[[str], None] = print,
        wait: float = 0,
    ) -> Iterator[Camera]:
        """Open the camera for a ``with`` block and close it when the block ends, on an error too.

        With ``wait``, try again every 0.5 s for that many seconds until the camera opens, such as while somebody plugs it
        in. The other arguments are those of ``camconnect.open_link``.

        Raises:
            UnavailableError: no camera in that mode, or no shell for it on this computer.
        """

        def opener(wanted: str) -> camlink.PtpTransport:
            """One try, which also says in which mode the camera is."""
            nonlocal mode
            mode, link = camconnect.open_link(data, wanted, restart)
            return link

        link = camconnect.open_when_ready(opener, mode, wait)
        camera = cls(camrecipes.Cam(link, say=say), mode)
        if isinstance(data, RepoPaths):
            camera.states = camrestore.state_ids(data.cam_restore)
        try:
            yield camera
        finally:
            # a link that is already gone (a pulled cable) raises on close: the camera ended the session
            with contextlib.suppress(UnavailableError, OSError):
                camera.link.close()

    @classmethod
    def state(cls, checkout: RepoPaths) -> State:
        """Return the USB mode from the bus, and over MTP the firmware label, builds, GUI state, and battery.

        Connects over MTP with ``restart=False`` and reads by peek.

        Raises:
            UnavailableError: no camera on USB, or the link failed.
        """
        usb = camconnect.usb_mode()
        if usb == "none":
            raise UnavailableError("no camera on USB: plug it in and switch it on")
        if usb != "mtp":
            return State(usb)
        with cls.connect(checkout, restart=False) as camera:
            label = cammovie.firmware_label(camera.link.peek)
            gui = camprim.gui_state(camera.link)
            power = camrecipes.read_power(camera.cam)
        builds = tuple(with_label(checkout, label)) if label else ()
        return State(usb, label, builds, gui, power.level, power.source)

    @classmethod
    def flash(
        cls,
        data: RepoPaths,
        image: camflash.Image,
        on_off: Callable[[], None],
        checked: bool = False,
        say: Callable[[str], None] = print,
    ) -> None:
        """Write the firmware ``image`` into the camera over USB, and prove it by the camera's label after the restart.

        Before the write, it checks the image, the running build, the battery, that the USB screen shows, and that the
        screen's backlight is on. It adds lines to the camera log. ``camflash.resolve`` makes the image of a
        build. ``checked`` says that another computer ran the start-up checks on this image.

        The camera needs two presses of ON/OFF after the write, once its screen shows the end of the update.
        ``on_off`` is called when the camera left USB to write: press the button there, or tell a person to. Then wait
        up to a day (``camflash.BACK_WAIT``) for the camera. A build without the update operations is updated from its
        card, and ``say`` names the steps for the person instead of ``on_off``.

        Raises:
            CheckError: a check of the image or the camera failed, or the backlight is not on; nothing was written.
            FlashFailed: the camera refused a step before the write, or does not show its USB screen.
            UnavailableError: no camera, it did not come back, or it runs another label after the write.
        """
        camflash.flash(data, image, camflash.host(data, on_off, say), checked)

    @classmethod
    def usb_switch(
        cls, data: Locator, mode: str, say: Callable[[str], None] = print
    ) -> int | None:
        """Write USB Mode, save it, restart the camera, and reconnect in ``mode`` (``storage`` or ``mtp``).

        On macOS, Storage mode has no shell without root. Switching from ``storage`` to ``mtp`` prompts the owner to
        replug with MTP chosen on the camera, waits for it, and reads USB Mode back.

        Returns:
            USB Mode value read back from the camera, or None when only the USB bus confirms the mode.

        Raises:
            UnavailableError: no camera found, or it did not save, restart, or come back.
        """
        allow = camconnect.allow_list(data)
        if not camlink.storage_shell() and camconnect.usb_mode() == "storage":
            if mode == "storage":
                return None
            say(f"usb-switch: {camflash.MTP_REPLUG}")
            camconnect.wait_usb("mtp", camflash.BACK_WAIT)
            back = camconnect.open_when_ready(
                lambda usb: camlink.connect(allow, usb), "mtp", camflash.SWITCH_WAIT
            )
            try:
                camrecipes.open_session(camrecipes.Cam(back, say=say))
                return camprim.get_setting(back, camrecipes.USB_MODE, stored=True)
            finally:
                back.close()
        now, link = camlink.connect_any(allow)
        cam = camrecipes.Cam(link, say=say)
        try:
            if now == "mtp":
                camrecipes.open_session(cam)
            new = camrecipes.usb_switch(
                cam, now, mode, lambda usb: camlink.connect(allow, usb)
            )
        except BaseException:
            with contextlib.suppress(UnavailableError, OSError):
                link.close()
            raise
        if new is None:
            return None
        new.close()
        return camrecipes.USB_CLASSES[mode][0]

    def firmware(self) -> tuple[str, bool]:
        """Return the firmware build label (``''`` if none) and whether it supports tethering.

        Changes nothing on the camera. Returns ``('', False)`` if the camera does not support peek.

        Raises:
            UnavailableError: the link failed.
            PermissionError: the read is outside the allowed address ranges.
        """
        try:
            label = cammovie.firmware_label(
                lambda address, length: camprim.peek(self.link, address, length)
            )
            # nolimit stores nothing with no session of ours; a firmware without it answers 0x2005
            return label or "", camprim.nolimit(self.link) != NOT_SUPPORTED
        except StartError:
            # no peek operation: Olympus's firmware or an older EPM2Mod
            return "", False

    def log(
        self,
        checkout: RepoPaths,
        since: tuple[int, int] = (0, 0),
        build: str | None = None,
    ) -> tuple[list[dict[str, Any]], tuple[int, int], int]:
        """Return the Debug Log records from ``since``, the next cursor, and the lost record count.

        Reads camera memory only; connect with ``restart=False`` to leave another client's session alone. ``build``
        names the event dictionary and defaults to the build matching the camera's label.

        Raises:
            NotFoundError: no such build, or no build matches the camera's label.
            UnavailableError: the link failed.
        """
        words = self._events(checkout, build)
        return camrun.read_log(self.link, words, since)

    @contextlib.contextmanager
    def logging(
        self, checkout: RepoPaths, build: str | None = None
    ) -> Iterator[LogRecords]:
        """Collect the Debug Log records that the camera writes during the ``with`` block.

        The setting Debug Log must be On. The log is read at each wait of this class, at most once a second, and again when
        the block ends, also after an error. Wait with ``until`` in the block, because the camera keeps only its last 512
        records of each processor. ``lost`` of the list says how many were overwritten. Do not restart the camera in the
        block. ``build`` is as for ``log``.

        Raises:
            NotFoundError: no such build, or no build matches the camera's label.
            UnavailableError: the link failed.
        """
        rings = camrun.Rings(self.link, self._events(checkout, build))
        records, wait, last = LogRecords(), self.cam.wait, self.cam.clock()

        def read() -> None:
            """Add what is new."""
            records.extend(rings.poll())
            records.lost = rings.lost

        def wait_and_read(seconds: float) -> None:
            """Wait, and read the log when it is time to."""
            nonlocal last
            wait(seconds)
            if self.cam.clock() - last >= LOG_EVERY:
                read()
                last = self.cam.clock()

        self.cam.wait = wait_and_read
        try:
            yield records
        finally:
            self.cam.wait = wait
            read()

    def clock(self, set: datetime | None = None) -> datetime | None:
        """Return the camera's date and time, or None when its clock is not set. Write ``set`` first if given.

        Writing needs USB mode MTP. A camera whose battery was out for a long time has no date and time, and Time Lapse
        Settings is then gray.

        Raises:
            UnavailableError: the camera did not take the time, or the link failed.
        """
        self._open_session()
        if set is not None:
            text = f"{set:%Y%m%dT%H%M%S}\0"
            link: Any = self.link
            with link.lock:
                answer, _, _ = link.wrap.request(
                    SET_PROPERTY,
                    [DATE_TIME],
                    send=bytes([len(text)]) + text.encode("utf-16-le"),
                )
            if answer != camlink.OK:
                raise UnavailableError(
                    f"the camera did not take the time (answer 0x{answer:04X})"
                )
        now = camshell.parse_clock(camprim.sdk_api(self.link, "E01"))
        return datetime.strptime(now, "%Y/%m/%d %H:%M:%S") if now else None

    def battery(self) -> camrecipes.Battery:
        """Return the battery level in percent and its raw voltages.

        Raises:
            UnavailableError: the link failed.
        """
        self._open_session()
        return camrecipes.read_battery(self.cam)

    def health(self) -> Health:
        """Return whether the backlight is on, whether live view has a picture, the battery, the memory pools, and the
        temperatures.

        Opens our session if this one has none. The battery is read from memory, because ``battery``'s shell command can
        leave the camera's battery level at 1. Compare the memory pools before and after a task to find a leak.

        Raises:
            UnavailableError: the link failed.
        """
        self._open_session()
        _, lit = camscreen.read_light(self.link)
        temperature = None
        with contextlib.suppress(camprim.ReplyError):
            temperature = camrecipes.read_temperature(self.cam)
        memory = camrecipes.read_heap(self.cam)
        live = self.gui() >> 8 in LIVE_VIEW
        picture = camshot.has_picture(self.peek) if live else None
        return Health(
            bool(lit), picture, camrecipes.read_power(self.cam), memory, temperature
        )

    def lens(self) -> Lens | None:
        """Return the maker, model, name, and focal range of the attached lens, or None when no lens is attached.

        Reads camera memory only and never the lens's serial number. A lens with no electric contacts counts as none.
        A lens that was just attached counts as none until the camera has all of its data.

        Raises:
            UnavailableError: the link failed.
        """

        def ready() -> bool:
            """The camera has the data of a lens."""
            return self.peek(LENS_READY, 2) == b"\x01\x00"

        # the driver clears the word before the data, so data read between two 1s are of one lens
        if not ready():
            return None
        found, focal = self.peek(LENS_ID, 38), self.peek(LENS_FOCAL, 4)
        if not ready():
            return None
        name = found[6:].split(b"\0")[0].decode("ascii", "replace").strip()
        short, long = struct.unpack("<2H", focal)
        maker = LENS_MAKERS.get(found[0], f"unknown ({found[0]})")
        return Lens(maker, found[:4], name, (short, long))

    def get(self, info: int) -> Setting:
        """Return the setting with id ``info``.

        Raises:
            Epm2ModError: the allow-list has no such id; nothing was read.
            UnavailableError: the link failed.
        """
        self._open_session()
        return self._read(info)

    def set(
        self, values: Mapping[int, int], dry_run: bool = False
    ) -> list[tuple[Setting, Setting]]:
        """Write each setting in ``values``, read it back, and return each before-and-after pair.

        Checks every id and value before the first write. The camera saves these values when it switches off or
        restarts. Set ``dry_run`` to True to read and check without writing.

        Raises:
            Epm2ModError: the allow-list refuses an id or value, or an id has no stored value; nothing was written.
            SettingNotSet: a value did not read back; ``say`` received the old values of what was written.
            UnavailableError: the link failed; ``say`` received the old values of what was written.
        """
        self._open_session()
        done = []
        for info, value in values.items():
            old = self._read(info)
            if old.stored is None:
                raise Epm2ModError(
                    f"refused, nothing written: {old.name} has no stored value"
                )
            for store in ("User", ""):
                self._check(
                    f"app Set_Camera{store}Info {info} {value}", self._listed(info)
                )
            done.append((old, Setting(info, old.name, value, value)))
        if dry_run:
            return done
        for n, (_, new) in enumerate(done, 1):
            try:
                camrecipes.write_setting(self.cam, new.info, new.current)
            except BaseException:
                for old, _ in done[:n]:
                    self.cam.say(
                        f"set: {old.name} was {old.current} (stored {old.stored})"
                    )
                raise
        return done

    def expose(
        self,
        shutter: float | None = None,
        iso: int | None = None,
        bias: float | None = None,
    ) -> None:
        """Set the shutter time in seconds, the ISO, and the exposure compensation in EV; leave out what stays.

        ``iso`` 0 is Auto. The camera uses ``shutter`` in S and M, and ``bias`` in all modes but M. Each value must be one that
        the allow-list has, so shutter times are whole stops from 1/4 s to 1/4000 s and ``bias`` is -0.7, -0.3, 0, 0.3, 0.7
        or 1. Every value is checked before the first write and read back after it.

        Raises:
            UsageError: a value is not one of these; nothing was written.
            SettingNotSet: a value did not read back.
            UnavailableError: the link failed.
        """
        wanted: dict[int, float] = {}
        if shutter is not None:
            wanted[SHUTTER] = -STOP * math.log2(shutter) if shutter > 0 else math.inf
        if iso is not None:
            # setting 6 is 0 for Auto and 6 stops for ISO 200
            stops = math.log2(iso / 200) if iso > 0 else math.inf
            wanted[ISO] = STOP * (6 + stops) if iso else 0
        if bias is not None:
            wanted[BIAS] = STOP * bias
        values = {}
        for info, want in wanted.items():
            listed = self.link.guard.allow.values.get(info, frozenset())
            near = min(listed, key=lambda value: abs(value - want), default=None)
            # the names of the values are rounded: 1/60 s is 1/64 s, and 0.3 EV is 1/3 EV
            if near is None or abs(near - want) > STOP / 8:
                name = {SHUTTER: "shutter time", ISO: "ISO", BIAS: "compensation"}
                given = {SHUTTER: shutter, ISO: iso, BIAS: bias}
                raise UsageError(
                    f"the {name[info]} {given[info]} is not one that this program sets"
                )
            values[info] = near
        self.set(values)

    def can_set(self, setting: Setting) -> bool:
        """Return whether ``set`` can write ``setting`` on a later connection.

        True when the current value matches the stored value and is in the allow-list.
        """
        listed = self.link.guard.allow.values.get(setting.info, frozenset())
        return setting.current == setting.stored and setting.current in listed

    def restart(self) -> None:
        """Save the settings, restart the camera with the cable in, and wait until it returns in the same USB mode.

        ``link`` is then the new connection.

        Raises:
            CameraStateError: USB Mode would not bring the camera back by itself, or the card stayed busy (``CardBusy``);
                the camera was not restarted.
            UnavailableError: the camera did not save, restart, or come back in time.
        """
        self._open_session()
        value = camprim.get_setting(self.link, camrecipes.USB_MODE, stored=True)
        if value != USB_MODES[self.usb]:
            raise camrecipes.CameraStateError(
                f"the camera would not come back in USB mode {self.usb} by itself",
                {"USB Mode": value},
                f"run 'epm2mod camera usb-mode {self.usb}', then restart again",
            )
        self.shooting = False
        link = camrecipes.restart_camera(self.cam, self.usb, self._opener())
        if link is not None:
            self.cam.link = link
        self.unlisted = False

    def usb_mode(self, mode: str | None = None) -> tuple[str, int]:
        """Return the ``USB_MODES`` name and value of USB Mode, writing ``mode`` first if given.

        The camera uses the written mode at the next plug-in.

        Raises:
            SettingNotSet: the written value did not read back.
            UnavailableError: the link failed.
        """
        self._open_session()
        if mode is not None:
            camrecipes.write_setting(self.cam, camrecipes.USB_MODE, USB_MODES[mode])
            return mode, USB_MODES[mode]
        value = camprim.get_setting(self.link, camrecipes.USB_MODE, stored=True)
        names = {v: k for k, v in USB_MODES.items()}
        return names.get(value, "unknown"), value

    def snapshot(self) -> dict[str, Any]:
        """Return a snapshot of the camera's settings, counters, lens data, and battery.

        Includes everything ``restore`` needs.

        Raises:
            UnavailableError: the link failed.
        """
        return camrestore.take(self.link, self.usb)

    def restore_plan(
        self, saved: Mapping[str, Any]
    ) -> list[tuple[camrestore.Change, str | None]]:
        """Return each change ``restore`` would write and the reason when it would skip one.

        Writes nothing to the camera.

        Raises:
            Epm2ModError: the snapshot does not match this camera or its settings.
            UnavailableError: the link failed.
        """
        now = camrestore.read(self.link, self.usb)
        camrestore.check_same(saved, now)
        held = camrestore.blocked(saved, now)
        changes = camrestore.changes(saved, now, self.link.guard.allow.names)
        return [(change, held.get(change.info or 0)) for change in changes]

    def restore(
        self, saved: Mapping[str, Any], states: Mapping[int, str]
    ) -> camrestore.Result:
        """Restore the camera to the snapshot ``saved``, save the settings, and return what went back.

        ``states`` maps settings that the camera changes by itself (``camrestore.state_ids``).

        Raises:
            Epm2ModError: the snapshot does not match this camera or its settings; nothing was written.
            UnavailableError: the link failed or the camera did not save; run ``restore`` again.
        """
        link = self.link
        try:
            return camrestore.restore(self.cam, saved, self.usb, states, self._opener())
        finally:
            self.shooting &= self.link is link  # else the camera restarted

    @contextlib.contextmanager
    def restored(self) -> Iterator[list[str]]:
        """Put the camera back when the ``with`` block ends, also after an error.

        Reads the settings, the Mysets, the shooting mode, and the names of the files on the card before the block.
        After the block, ``restore`` writes back what changed, which can restart the camera. The list that ``with``
        returns is empty until then. It then has a line for each value that did not go back, each new file, and each
        missing file. No file is removed. Needs USB mode MTP.

        The values are only in this program's memory. If the block can lose the camera, save ``snapshot`` to a file
        first, and put the camera back with ``epm2mod camera restore``.

        Raises:
            CameraStateError: the camera records a movie or cannot refresh its list of files.
            UnavailableError: the link failed or the camera did not save, so the camera may still have changed values.
        """

        def card() -> set[str]:
            """The paths of all files."""
            self.sync()
            return {file.path for file in self.files()} | set(self.root_files())

        self._open_session()
        left: list[str] = []
        saved, had = camrestore.read(self.link, self.usb), card()
        try:
            yield left
        finally:
            left += self.restore(saved, self.states).left
            self._open_session()
            has = card()
            left += [f"new on the card: {name}" for name in sorted(has - had)]
            left += [f"gone from the card: {name}" for name in sorted(had - has)]

    def write_card(self, files: Iterable[tuple[str, bytes]]) -> None:
        """Write each (card path, bytes) pair in ``files`` to the camera's card over MTP.

        Raises:
            UnavailableError: the firmware does not support card writes over USB, or a write failed.
        """
        link: Any = self.link  # its lock and wrap are the PTP link's own
        if not camcard.can_write(link.peek):
            raise UnavailableError(
                "the camera's firmware cannot write card files over USB: write to the card in a card reader instead"
            )
        for name, data in files:
            self.cam.say(f"over USB: {name} ({len(data)} bytes)")
            with link.lock:
                camcard.write_file(link.wrap, name, data)
            self.unlisted |= name.upper().startswith("DCIM/")

    def files(self, known: Iterable[File] = ()) -> list[File]:
        """Return the photos and movies in the camera's list.

        The list updates only at ``sync``, ``photo``, and ``movie``. It omits files in the card's root
        (``root_files``).
        Pass ``known`` from an earlier call over the same link to skip re-reading those files.

        Raises:
            UnavailableError: the link failed.
        """
        before = {file.handle: file for file in known}
        handles = camprim.object_handles(self.link)
        new = self._named(handles - before.keys(), handles)
        old = [before[h] for h in handles if h in before]
        return sorted(old + new, key=lambda file: file.handle)

    def _named(self, handles: Iterable[int], listed: Collection[int]) -> list[File]:
        """The files among ``handles``, with their folders, which are read once each when the camera has ``listed`` them."""
        infos = {h: camprim.object_info(self.link, h) for h in sorted(handles)}
        files = {h: info for h, info in infos.items() if not info.folder}
        for parent in {i.parent for i in files.values()}.intersection(listed):
            infos[parent] = camprim.object_info(self.link, parent)
        names = {h: info.name for h, info in infos.items() if info.folder}
        return [
            File(h, i.name, i.size, names.get(i.parent, "")) for h, i in files.items()
        ]

    def sync(self) -> None:
        """Update the camera's list of files to match the card.

        Wait up to 15 s for an open movie to close and up to 15 s for the card to be idle. Then ask the camera up to 10
        times, 1 s apart, to refresh the list.
        An old list says nothing about which files are new.

        Raises:
            CameraStateError: the camera still records or closes a movie, or did not refresh the list in 10 tries.
            CardBusy: the camera kept writing to the card.
            UnavailableError: the link failed.
        """
        for _ in range(30):
            data = camprim.peek(self.link, cammovie.MOV_STATE, 4)
            if (state := int.from_bytes(data, "little")) not in MOVIE_OPEN:
                break
            self.cam.wait(0.5)
        else:
            raise camrecipes.CameraStateError(
                "the camera is still recording or closing a movie",
                {"movie state": state},
                "try again when it is on the card",
            )
        for _ in range(10):  # 0x2019, "not now", for some seconds after a movie
            answer = camrecipes.sync_objects(self.cam)
            if answer == camlink.OK:
                return
            self.cam.wait(1.0)
        raise camrecipes.CameraStateError(
            "cannot refresh the camera's list of files",
            {"answer": answer},
            "try again",
        )

    def root_files(self, whole: bool = False) -> list[str]:
        """Return the names of the files in the card's root, such as ``EPM2LOOK.BIN``.

        Pass ``whole=True`` to read the list twice and verify it is complete, because a cut list makes a file look
        absent.

        Raises:
            UnavailableError: the link failed, or the list is incomplete when ``whole`` is true.
        """
        if whole:
            listed = self._root_list(2)
        else:
            camprim.shell(self.link, "file cd /")
            listed = camprim.file_ls_l(self.link)
        return [name for _, _, name in LISTED.findall(listed) if "/" not in name]

    def read_file(self, file: File | str) -> bytes:
        """Return the bytes of a file on the card.

        Pass a ``File`` from ``files`` or the name of a file in the card's root.

        Raises:
            NotFoundError: the card's root has no such file.
            UnavailableError: the link failed, or the response was incomplete.
        """
        if isinstance(file, File):
            return camprim.read_object(self.link, file.handle, file.size)
        return self._read_root(file)

    def remove_file(self, file: File | str) -> None:
        """Delete a file from the card permanently.

        Pass a ``File`` from ``files`` or the name of a root file that ``write_card`` can write. This cannot be undone.

        Raises:
            CardWriteError: the camera rejects that file name.
            UnavailableError: the file is still on the card, or the link failed.
        """
        if isinstance(file, File):
            answer = camprim.delete_object(self.link, file.handle)
            if answer != camlink.OK:
                raise UnavailableError(
                    f"{file.name}: it is still on the card (answer 0x{answer:04X})"
                )
            return
        link: Any = self.link
        with link.lock:
            if not camcard.remove(link.wrap, file):
                raise UnavailableError(f"{file}: it is still on the card")

    def take_off(self, files: Iterable[File], folder: Path) -> list[Path]:
        """Copy ``files`` into ``folder``, delete each from the card, and return the paths of the copies.

        Pass each ``File`` from ``files``. A file is deleted only after its copy was read back and is equal in size and
        content to what the camera sent. On any difference it stays on the card, and so do the files after it. A file that
        ``folder`` already has is never replaced.

        Raises:
            FileError: ``folder`` already has a file of that name, or the copy is not whole.
            NotFoundError: the camera's list has another file under that number.
            UnavailableError: the camera did not delete it, or the link failed.
        """
        copies = []
        for file in files:
            stays = f"{file.name}: it is still on the card"
            info = camprim.object_info(self.link, file.handle)
            if (info.name, info.size) != (file.name, file.size):
                raise NotFoundError(f"{stays}: the camera's list has changed")
            data = self.read_file(file)
            if len(data) != file.size:
                raise FileError(
                    f"{stays}: only {len(data)} of {file.size} bytes were read"
                )
            # the name comes from the card: it must not lead out of the folder
            path = folder / PurePath(file.name.replace("\\", "/")).name
            folder.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("xb") as output:
                    output.write(data)
            except FileExistsError:
                raise FileError(f"{stays}: {path} exists") from None
            if path.read_bytes() != data:
                raise FileError(f"{stays}: its copy differs")
            self.remove_file(file)
            copies.append(path)
        return copies

    def photo_info(self, file: File) -> camphoto.Photo:
        """Return what a photo on the card records: film simulation, ISO, shutter time, exposure compensation, lens, time.

        Reads the first 64 KB of the file. It never reads the lens's serial number.

        Raises:
            FileError: ``file`` is not a JPEG or a RAW of the camera.
            UnavailableError: the link failed.
        """
        size = min(file.size, camphoto.HEAD)
        return camphoto.read(camprim.read_object(self.link, file.handle, size))

    def free_bytes(self) -> int:
        """Return the free space on the card in bytes.

        Raises:
            UnavailableError: the link failed.
        """
        return camprim.free_bytes(self.link)

    def _read_root(self, name: str) -> bytes:
        """Read a file of the card's root by the camera's shell (camera run 060, 2026-12-22): the MTP list never holds
        one. ``file ls -l`` gives the file's first cluster and size, and a folder's row the cluster size; ``file
        rawread -c CLUSTER 0`` the cluster's first sector (its ``LBA:``); ``file rawread`` each sector.
        """
        rows = LISTED.findall(self._root_list(1))
        files = {name.upper(): (int(first), int(size)) for first, size, name in rows}
        if name.upper() not in files:
            raise NotFoundError(f"{name} is not on the card")
        first, size = files[name.upper()]
        if not size:
            return b""
        # a card without a folder does not tell its cluster size here, and the file table then does
        cluster = next((int(size) for _, size, name in rows if name.endswith("/")), 0)
        found = re.search(r"LBA:\s*(\d+)", camprim.file_rawread_c(self.link, first, 0))
        if not found:
            raise UnavailableError(f"{name}: the camera gave no LBA for its start")
        start, each, clusters = int(found[1]), cluster // SECTOR, [first]
        if size > cluster:
            each, clusters = self._clusters(name, first, start)
            if len(clusters) != -(-size // (each * SECTOR)):
                raise UnavailableError(
                    f"{name}: {size} bytes do not lie in {len(clusters)} clusters"
                )
        sectors = [
            start + (n - first) * each + sector
            for n in clusters
            for sector in range(each)
        ]
        data = b"".join(
            self._sector(name, sector) for sector in sectors[: -(-size // SECTOR)]
        )
        return data[:size]

    def _root_list(self, alike: int) -> str:
        """Return ``file ls -l`` of the card's root, whole and ``alike`` times in a row the same; four reads at most."""
        camprim.shell(self.link, "file cd /")
        listed: list[str] = []
        for _ in range(4):
            listed.append(camprim.file_ls_l(self.link).rstrip())
            last = listed[-alike:]
            if len(last) == alike and len({*last}) == 1:
                if last[0].endswith("status = 0x0000"):
                    return last[0]
        raise UnavailableError(
            f"the camera's list of the card's root is not whole: {listed[-1][-60:]!r}"
        )

    def _sector(self, name: str, sector: int) -> bytes:
        """Read one sector of the card, which belongs to the file ``name``."""
        # a lost row of the answer would shift all that follows, and the emulator's card fails a read now and then
        for _ in range(3):
            answer = camprim.file_rawread(self.link, sector)
            lines = re.findall(
                r"^[0-9a-fA-F]{4} \| ((?:[0-9a-fA-F]{2} +){15}[0-9a-fA-F]{2})",
                answer,
                re.M,
            )
            if len(lines) == 32 and "status = 0x0000" in answer:
                return bytes.fromhex(" ".join(lines))
        raise UnavailableError(
            f"{name}: sector {sector}: {len(lines)} of 32 rows read: {answer[:80]}"
        )

    def _clusters(self, name: str, first: int, start: int) -> tuple[int, list[int]]:
        """Return the sectors of a cluster, and the clusters of a file of the root in their order, from the card's file
        table (FAT16, FAT32 or exFAT). ``start`` is the first sector of cluster ``first``.
        """
        boot, part = self._sector(name, 0), 0
        if not {boot[3:8], boot[54:57], boot[82:85]} & {b"EXFAT", b"FAT"}:
            part = int.from_bytes(boot[0x1C6:0x1CA], "little")  # a partition table
            boot = self._sector(name, part)
        size, end, root = 4, 0x0FFFFFF8, 0
        if boot[3:8] == b"EXFAT":
            table, _, heap, _, root = struct.unpack_from("<5I", boot, 80)
            each = 1 << boot[109]
        else:
            each, table, tables, roots = struct.unpack_from("<BHBH", boot, 13)
            length = struct.unpack_from("<I", boot, 36)[0]
            if boot[82:85] != b"FAT":
                size, end, length = 2, 0xFFF8, struct.unpack_from("<H", boot, 22)[0]
            heap = table + tables * length + -(-32 * roots // SECTOR)
        # a file table that is not where this has it gives another place for the file
        if start != part + heap + (first - 2) * each:
            raise UnavailableError(
                f"{name}: it spans clusters, and the card's file table cannot be read"
            )
        read: dict[int, bytes] = {}

        def chain(here: int) -> Iterator[int]:
            """The clusters from ``here`` on, by the table."""
            seen = set()
            while 2 <= here & 0x0FFFFFFF < end and here not in seen:
                seen.add(here)
                yield here
                sector, at = divmod(here * size, SECTOR)
                if sector not in read:
                    read[sector] = self._sector(name, part + table + sector)
                here = int.from_bytes(read[sector][at : at + size], "little")

        for n in chain(root) if root else ():
            for sector in range(each):
                rows = self._sector(name, part + heap + (n - 2) * each + sector)
                for at in range(0, SECTOR, 32):
                    if rows[at] == 0:
                        raise UnavailableError(f"{name}: not in the card's root")
                    flags, begin, bytes_ = struct.unpack_from("<xB18xIQ", rows, at)
                    # exFAT: a file in one piece has no entries in the table
                    if rows[at] == 0xC0 and begin == first:
                        if flags & 2:
                            count = -(-bytes_ // (each * SECTOR))
                            return each, list(range(first, first + count))
                        return each, list(chain(first))
        return each, list(chain(first))

    def focus(self) -> Focus:
        """Press the shutter button halfway, and return whether the focus locked and the exposure that the camera chose.

        Wait until the focus locks, for 4 s (``FOCUS_WAIT``) at most. Then release the button, also after an error. No photo
        is taken. In manual focus, nothing locks.

        Raises:
            NotInLiveView: the camera shows a menu or playback screen; no key was sent.
            ReplyError: the camera's answer has no exposure.
            UnavailableError: the link failed.
        """
        self._shoot()
        if (state := self.gui()) >> 8 not in LIVE_VIEW:
            raise camrecipes.NotInLiveView(
                "no focus: the camera does not show live view",
                {"GUI state": state},
                "close the menu or the playback screen on the camera, then try again",
            )

        def condition() -> str:
            """What the camera says of the focus and the exposure."""
            return camprim.sdk_api(self.link, "M09 1")

        try:
            camprim.ui_key(self.link, camprim.Key.SHUTTER_HALF, 0)
            locked = self.until(lambda: "INDICATOR_ON" in condition(), FOCUS_WAIT)
            answer = condition()
        finally:
            camprim.ui_key(self.link, camprim.Key.SHUTTER_HALF, 1)
        found = dict(re.findall(r"^(\w+)\s*, (-?\d+)\s*$", answer, re.M))
        try:
            iso, tenths, speed = (
                int(found[name]) for name in ("Iso", "Fnumber", "shutterSpeed")
            )
        except KeyError as missing:
            raise camprim.ReplyError(f"no {missing} in the camera's answer") from None
        return Focus(locked, iso, tenths / 10 or None, 2 ** (-speed / STOP))

    def photo(self, count: int = 1) -> list[File]:
        """Take a photo with one shutter press and return the saved files.

        The files are a JPEG, a RAW, or both, as the camera's image quality is set. Wait until all of them are on
        the card, for 150 s (``SAVED``) at most without another one.
        Set ``count`` to the number of shots one press takes, such as in a bracket.

        Returns:
            The new files, or an empty list when autofocus found nothing to focus on.

        Raises:
            NotInLiveView: the camera shows neither live view nor a menu, such as in playback; no key was sent.
            UnavailableError: the link failed.
        """
        self._shoot()

        def press() -> int:
            """The press; how many files to wait for."""
            kinds = FILES_OF[camrecipes.picture_quality(self.cam)]
            camrecipes.take_photo(self.cam)
            return count * len(kinds)

        return self.new_files(press)

    def new_files(
        self, act: Callable[[], int], meanwhile: Callable[[], object] = lambda: None
    ) -> list[File]:
        """Run ``act`` and return the new files added to the camera's list.

        Wait until ``act``'s expected file count appears, or up to 150 s (``SAVED``) without a new file or recording.
        Run ``meanwhile`` before each poll.

        Raises:
            CardBusy: the camera kept writing to the card.
            UnavailableError: the link failed.
        """
        before = camprim.object_handles(self.link)
        count = act()
        new: set[int] = set()
        start = self.cam.clock()
        while self.cam.clock() - start < SAVED:
            meanwhile()
            self.cam.wait(camrun.POLL)
            if camrun.recording(self.link):
                start = self.cam.clock()
                continue
            if camrecipes.sync_objects(self.cam) != camlink.OK:
                continue
            listed = camprim.object_handles(self.link)
            found = listed - before
            if found != new:
                new, start = found, self.cam.clock()
            if len(new) >= count:
                break
        return self._named(new, listed) if new else []

    def develop(
        self, raw: File, values: Mapping[int, int], row: str = camdevelop.ROWS[0]
    ) -> list[File]:
        """Develop ``raw`` in the camera with a row of RAW Data Edit, and return the new JPEG as a list of one file.

        ``raw`` must be the last picture on the card, because the menu opens that one. The camera restarts first if
        ``write_card`` wrote a picture, because its playback does not list that picture before. ``row`` is ``Current``,
        ``Custom1``, ``Custom2``, or ``ART BKT``, which returns one JPEG as the camera is set and one for each film
        simulation that is on. ``values`` are written before the development and put back after it, also after an error.
        The menu's cursor goes back too, but the camera remembers ``row``.
        Wait until every JPEG is on the card, 180 s at most for ART BKT and 150 s (``SAVED``) for another row.

        Raises:
            CameraStateError: the camera had to restart first and cannot (see ``restart``).
            DevelopError: ``raw`` is not a RAW file or not the last picture, a screen was not as expected, a JPEG
                or an old value is missing after it, or the camera developed another picture (its JPEGs stay on the
                card).
            FileError: ``raw`` holds no photo data of the camera; nothing was developed.
            NotInLiveView: the camera shows another screen; no key was sent.
            PermissionError: the allow-list refuses a value; nothing was developed.
            UnavailableError: the link failed.
        """
        if not raw.name.upper().endswith(".ORF"):
            raise camdevelop.DevelopError(f"{raw.name} is not a RAW file")
        if self.unlisted:
            self.restart()
        self._shoot()
        files = self.files()
        # a restart gives the files other handles
        mine = [
            f
            for f in files
            if f.name == raw.name and raw.folder in ("", f.folder or raw.folder)
        ]
        if not mine:
            raise camdevelop.DevelopError(f"{raw.name} is not on the card")
        last = max(files, key=lambda f: f.handle)
        # by the running number; the same one is the JPEG that the camera saved with the RAW
        if (last.folder, last.name[4:8]) > (mine[-1].folder, raw.name[4:8]):
            raise camdevelop.DevelopError(
                f"{raw.name} is not the last picture on the card, {last.name} is"
            )
        taken = self.photo_info(mine[-1]).taken
        place = camrecipes.menu_cursor(self.cam)
        count = 0

        def keys() -> int:
            """The development; how many files to wait for."""
            nonlocal count
            count = camdevelop.develop(self.cam, row)
            return count

        try:
            with camrecipes.settings_for(self.cam, values) as restored:
                try:
                    made = self.new_files(keys)
                except BaseException:
                    camdevelop.back_out(self.cam, "develop: leave the menu")
                    raise
                if row != camdevelop.ART_BKT:  # which left the menu already
                    camdevelop.leave_menu(self.cam, "develop: leave the menu")
        finally:
            camdevelop.put_back_menu(self.cam, place, "develop")
        self.cam.say(f"develop: {len(made)} new JPEGs on the card")
        left = [f"setting {r.info} was {r.saved}" for r in restored if not r.ok]
        if left or len(made) < count:
            raise camdevelop.DevelopError(
                "; ".join([f"{len(made)} of {count} JPEGs are new on the card", *left])
            )
        # a JPEG that the camera develops keeps the time of its RAW
        if other := [f.name for f in made if self.photo_info(f).taken != taken]:
            raise camdevelop.DevelopError(
                f"the camera developed another picture, not {raw.name}: {', '.join(other)}. "
                "Restart the camera, then develop again"
            )
        return made

    def movie(self, seconds: float) -> list[File]:
        """Record a movie for ``seconds`` and return its file.

        Press the movie button (its function must be REC, setting 48 at 44) to start and stop recording.
        Wait up to 10 s for live view, then 30 s for the movie file and 30 s for the card to go idle.

        Raises:
            CameraStateError: the camera still records an earlier movie, or did not refresh its list of files.
            CardNotReady: no card is inserted, or the card is full or locked.
            StartError: the camera did not start recording.
            UnavailableError: the link failed.
        """
        self._shoot()
        self.sync()
        before = self.files()
        recorder = cammovie.MovieRecorder(self.link, self.cam)
        recorder._wait_state(cammovie.RECORD_STATES, cammovie.LIVE_WAIT)
        # the camera asks which button records when live view opens: the button may have its function since then
        recorder._rearm()
        recorder._press_start("start a movie")
        self.cam.wait(seconds)
        recorder._press("stop the movie")

        def new() -> list[File]:
            """The movies that came since."""
            self.sync()
            files = [f for f in self.files(before) if f not in before]
            return [f for f in files if f.name.upper().endswith(".MOV")]

        self.until(lambda: bool(new()), 30)
        camrecipes.wait_card_idle(self.cam, 30.0)
        return new()

    def screenshot(self) -> Image:
        """Return what the camera's screen shows, as a Pillow image of 720 x 480 pixels.

        Reads camera memory only, about 1.8 MB. It needs no live view, writes no file to the card, and waits for
        nothing. Live view goes on during the read, so a picture that moves can be torn.

        Raises:
            UnavailableError: a movie or a webcam session is running, numpy or Pillow is missing, or the link failed.
        """
        return camshot.image(
            camshot.compose(
                *self._shows("no screenshot", lambda: camshot.read(self.peek))
            )
        )

    @contextlib.contextmanager
    def record(self, path: Path) -> Iterator[camrecord.Recording]:
        """Record what the camera's screen shows into the MP4 file ``path`` while a ``with`` block runs.

        Press keys in the block. Reads camera memory only, as ``screenshot`` does, and writes nothing to the card. The
        block's end waits until the video is encoded. A ``restart``, a ``movie`` or a pulled cable ends the recording.

        Example:
            >>> camera.live_view()
            >>> with camera.record(Path("menu.mp4")) as video:
            ...     camera.press("MENU DOWN")
            ...     video.wait(2)

        Raises:
            UnavailableError: a movie or a webcam session is running, PyAV or numpy is missing, or the link failed. The
                file has what came before a failure.
            FileError: the file cannot be written.
        """
        from . import camrecord

        def peek(at: int, n: int) -> bytes:
            """Read, then leave the link free for a moment: without it, a key press waits for its turn with no limit."""
            data = self.peek(at, n)
            time.sleep(FREE_LINK)
            return data

        live = camshot.newest_page(peek)
        with camrecord.recording(
            lambda: self._shows("no recording", lambda: camshot.read(peek, live)), path
        ) as video:
            yield video

    def _shows(
        self, refusal: str, read: Callable[[], tuple[bytes, bytes, bytes]]
    ) -> tuple[bytes, bytes, bytes]:
        """Return what ``read`` (``camshot.read``) gives, unless a movie or a webcam session is running."""
        if self.word(cammovie.MOV_STATE) in MOVIE_OPEN:
            raise UnavailableError(
                f"{refusal}: the camera records a movie or streams as a webcam"
            )
        return read()

    def shutter_count(self) -> int:
        """Return the total number of shots the camera has taken.

        Raises:
            ReplyError: the camera reply has no shutter count.
            UnavailableError: the link failed.
        """
        answer = camprim.sdk_api(self.link, "l06")
        count = camshell.parse_counters(answer).get("RELEASE")
        if count is None:
            raise camprim.ReplyError(f"no shutter count: {answer[:120]}")
        return count

    def live_view(self) -> None:
        """Switch the camera to live view.

        Open a session with live view if this one has none, which takes 10 s at most. Then press MENU until live view
        appears.

        Raises:
            NotInLiveView: another screen is still shown.
            UnavailableError: the link failed.
        """
        self._shoot()
        super().live_view()

    def press(self, names: str, opens: Iterable[int] = ()) -> None:
        """Press and release each key in the space-separated ``names``, such as ``"MENU RIGHT OK"``.

        The names are those of ``camprim.Key``. ``opens`` is for the emulator, and a camera does not need it.
        The first call opens live view for this computer.
        After each key, wait until the screen changes, for 2 s (``CHANGE``) at most, because some keys change nothing
        there. Then wait until two reads in a row show the same screen, for 10 s (``STILL``) at most.
        Before FN, or MOVIE with a Myset assigned, wait up to 30 s (``CARD_FREE``) for the card to be free.

        Raises:
            NotInLiveView: live view did not open; no key was sent.
            KeyError: a key name is unknown.
            CardBusy: the card stayed busy for 30 s (``CARD_FREE``); the key was not pressed.
            UnavailableError: the link failed.
        """
        self._shoot()
        for name in names.split():
            self._key(name, self._changed)

    def until(self, done: Callable[[], bool], timeout: float = 8.0) -> bool:
        """Wait until ``done`` returns true, asked every 0.3 s (``QUICK``), for ``timeout`` seconds at most.

        Returns:
            True if ``done`` returned true within ``timeout`` seconds (default 8.0 s), False otherwise.
        """
        start = self.cam.clock()
        while not done():
            if self.cam.clock() - start >= timeout:
                return False
            self.cam.wait(QUICK)
        return True

    def save_myset(self, n: int, values: Mapping[int, int]) -> None:
        """Save Myset ``n`` using current settings with ``values`` overlaid, replacing what it held.

        Only changed values are written to both banks, verified by readback, and the saved flags are set last.

        Raises:
            UnavailableError: a value did not read back, or the link failed.
        """
        size = 2 * (camrestore.LAST_STORED + 1)

        def read(at: int) -> list[int]:
            """One block of values."""
            return list(struct.unpack(f"<{size}I", self.peek(at, 4 * size)))

        want = read(self._where(WORK)[0])
        start = self._where(camrestore.MYSETS)[0]
        for info, value in {**values, 57: 0}.items():
            want[info] = value & 0xFFFFFFFF
        for bank in (n, n + 4):
            if bank > 4:
                want[109] = 0
            have = read(start + 4 * size * bank)
            lines = [
                f"prm setval {size * bank + i:04x}{camrestore.MYSETS:04x} {new:x}"
                for i, (old, new) in enumerate(zip(have, want))
                if old != new
            ]
            self._granted(lines)
            if read(start + 4 * size * bank) != want:
                raise UnavailableError(f"Myset{n} was not written")
        for flag in (999 + n, 1003 + n):
            self._granted([f"app Set_CameraInfo {flag} 1"])

    def read_myset(self, n: int) -> dict[int, int]:
        """Return the settings that Myset ``n`` (1 to 4) holds, by id. The Myset is not loaded.

        A Myset that was never saved holds values that mean nothing: ``get(999 + n)`` is 1 for a saved one.

        Raises:
            UnavailableError: the settings store is not where this firmware has it, or the link failed.
        """
        values = camrestore.unpack(camrestore.read_mysets(self.link))
        size = camrestore.LAST_STORED + 1
        mine = values[2 * size * n : 2 * size * n + size]
        return {info: v - (v >> 31 << 32) for info, v in enumerate(mine)}

    def looks(self) -> list[str]:
        """Return the names of the 12 entries of the ART menu, ART1 to ART12: a film simulation, or Olympus's own filter.

        Reads camera memory only.

        Raises:
            UnavailableError: the link failed.
        """
        table, names = self.word(TEXT_TABLE), []
        for text_id in ART_TEXTS.values():
            text = self.peek(self.word(table + 4 * text_id), 80)
            # what follows the name's end may be no text at all, so decode only the name
            units = [text[i : i + 2] for i in range(0, len(text), 2)]
            name = itertools.takewhile(lambda unit: unit != b"\0\0", units)
            names.append(b"".join(name).decode("utf-16-le").strip())
        return names

    def load_looks(self, pack: bytes) -> bytes:
        """Replace the film simulations in the camera with those of a look pack, and return the pack that they came from.

        ``pack`` is the bytes of an ``EPM2LOOK.BIN``. Keep the returned bytes: ``load_looks`` with them puts the film
        simulations back as they were, and a camera with Olympus's own filters gives a pack that brings those back.
        The pack goes to the card, the camera loads it from there, and the card gets its own ``EPM2LOOK.BIN`` back, also after
        an error. Needs USB mode MTP. Wait for the camera to load it, 15 s at most for each of 3 tries.

        Raises:
            LookFileError: ``pack`` is not a look pack; nothing was written.
            DevelopError: the camera did not load the pack in 3 tries.
            NotInLiveView: the camera shows another screen; nothing was loaded.
            UnavailableError: the firmware does not support card writes over USB, a write failed, or the link failed.
        """
        lookfile.unpack(pack)
        self._shoot()
        before = self._look_pack()
        on_card = LOOK_PACK in self.root_files(whole=True)
        had = self.read_file(LOOK_PACK) if on_card else None
        try:
            if had != pack:
                self.write_card([(LOOK_PACK, pack)])
            # when the camera cannot read the card, it keeps the old pack and says nothing (emulator: a read fails now
            # and then)
            for _ in range(3):
                camdevelop.load_card_looks(self.cam, "load looks")
                if self._look_pack() == pack:
                    break
            else:
                raise camdevelop.DevelopError(
                    "the camera did not load the look pack from its card in 3 tries"
                )
        finally:
            if had is None:
                self.remove_file(LOOK_PACK)
            elif had != pack:
                self.write_card([(LOOK_PACK, had)])
        return before

    def film(self, name: str) -> None:
        """Select ART mode and its entry ``name``, one of ``looks``, through the mode screen; return to live view.

        Raises:
            NoRow: the ART menu has no such entry; no key was pressed when ``looks`` has none.
            NotInLiveView: live view does not show after 8 presses of MENU.
            UnavailableError: the link failed.
        """
        names = self.looks()
        if name not in names:
            raise NoRow(f"no {name!r} in the ART menu: it has {', '.join(names)}")
        want = names.index(name) + 1
        if self.dial() == DIALS["ART"]:
            self.mode("P")  # from ART itself, OK opens no list
        self.place("ART")
        self.press("OK")
        for _ in range(ART_PLACES):
            here = self.block(ART_LIST)[0]
            if here == want:
                break
            down = (want - here) % ART_PLACES
            self.press("DOWN" if 2 * down <= ART_PLACES else "UP")
        else:
            raise NoRow(f"the ART menu does not reach {name}")
        self.press("OK")
        self.live_view()

    def dial(self) -> int:
        """Return the mode dial's state.

        ``cammenu.DIALS`` has the shooting modes, and 53 to 56 are Myset1 to Myset4.

        Raises:
            ReplyError: the answer has no state.
            UnavailableError: the link failed.
        """
        answer = camprim.prm_getval_dial(self.link)
        state = camshell.parse_dial(answer)
        if state is None:
            raise camprim.ReplyError(f"no mode dial state: {answer[:120]}")
        return state

    @contextlib.contextmanager
    def released(
        self, opener: Callable[[str], Transport | None] | None = None
    ) -> Iterator[None]:
        """Release the camera to another program for a ``with`` block.

        Close ``link`` before the block. After the block, even on an error, ``opener`` (default: ``camlink.connect``)
        opens the camera in a USB mode, ``link`` becomes the new link, and live view starts.

        Raises:
            NotInLiveView: the camera did not return to live view.
            UnavailableError: the camera did not come back.
        """
        opener = opener or self._opener()
        with contextlib.suppress(Exception):  # the link may be gone already
            self.link.close()
        try:
            yield
        finally:
            link = opener(self.usb)
            assert link is not None  # MTP has a link on each system
            self.cam.link = link
            camrecipes.start_shooting(self.cam)
            self.shooting = True

    @classmethod
    def webcam(
        cls,
        data: Locator,
        decoder: camwebcam.Jpegs,
        report: camwebcam.Report,
        stop: threading.Event,
        port: int,
        seconds: float = 0.0,
        segment: float = 0.0,
        folder: Path | None = None,
        shots: int = 0,
        save: Path | None = None,
        say: Callable[[str], None] = print,
    ) -> camtether.Report | None:
        """Stream live view on ``http://127.0.0.1:PORT/`` until ``stop`` is set or ``seconds`` elapse.

        A ``seconds`` value of 0 means no time limit. With ``folder``, new photos are copied there and the computer
        takes ``shots`` photos itself. On exit, wait up to 10 s for the photo transfer thread to finish. ``report``
        records stream activity and is saved to ``save`` on exit, even if the stream fails. ``segment`` is passed to
        ``camwebcam.run``.

        Returns:
            ``camtether.Report`` for the photos, or None without ``folder`` or if that part failed (reported via
            ``say``).

        Raises:
            UsageError: ``shots`` is set without ``folder``.
            StartError: the camera or the stream did not start.
        """
        from . import camtether, camwebcam, macptp

        latest = camwebcam.Latest()
        server = camwebcam.serve(latest, report, port)
        say(
            f"webcam: OBS Media Source http://127.0.0.1:{port}/stream.mjpg, "
            f"Browser source http://127.0.0.1:{port}/"
        )

        def open_link() -> Transport:
            """The camera over MTP; its USB product id goes into the report."""
            _, link = camconnect.open_link(data)
            report.product = link.product
            return link

        if shots and not folder:
            raise UsageError("--shoot needs --tether DIR")
        report.requested_photos = shots
        session = camwebcam.Session() if folder else None
        done: list[camtether.Report] = []
        if folder:

            def unused() -> Transport:
                """A tether run on a stream uses the stream's link."""
                raise AssertionError("a tether run on the stream opens no link")

            tether = camtether.Tether(unused, folder, say=say, stream=session)
            tether.shots_asked = shots

            def ride() -> None:
                """The tether run, until its shots landed or the stream ends."""
                try:
                    done.append(tether.run(first_wait=None))
                except Exception as error:  # the stream goes on; the report says why
                    say(f"tether: {error}")

            riding = threading.Thread(target=ride, daemon=True)
            riding.start()
        try:
            camwebcam.run(
                lambda: cammovie.open_recorder(open_link, say, journal=macptp.JOURNAL),
                decoder,
                latest,
                report,
                stop,
                seconds=seconds,
                say=say,
                segment=segment,
                session=session,
            )
        finally:
            server.shutdown()
            if folder:
                tether.stop()
                riding.join(10)
            if save:
                report.save(save)
        return done[0] if done else None

    def gui(self) -> int:
        """Return the GUI state identifying the active screen.

        Values matching ``0x51xx`` indicate live view.

        Raises:
            UnavailableError: the link failed.
        """
        return camprim.gui_state(self.link)

    def peek(self, at: int, n: int) -> bytes:
        """Return ``n`` bytes of camera memory starting at address ``at``.

        Addresses below ``0x80000000`` are read through the uncached view. Odd addresses are read from the preceding
        even address and sliced.

        Raises:
            UnavailableError: the link failed.
            PermissionError: the address is outside the ranges that may be read; nothing was sent.
        """
        odd = at & 1  # an odd start is read from the even one before it
        at += UNCACHED if at < 0x80000000 else 0
        return camprim.peek(self.link, at - odd, n + odd)[odd:]

    def word(self, at: int) -> int:
        """Return one 32-bit little-endian integer from camera memory at address ``at``.

        Raises:
            UnavailableError: the link failed.
        """
        return int.from_bytes(self.peek(at, 4), "little")

    def block(self, n: int) -> list[int]:
        """Return the bytes of menu data block ``n`` as a list of integers, or an empty list if none exists.

        Blocks with a zero address or a size outside 1 to 4096 bytes return an empty list.

        Raises:
            UnavailableError: the link failed.
        """
        table = self.word(self.word(MODEL) + 8)
        entry = self.peek(table + 16 * n + 8, 8)
        at, size = (int.from_bytes(entry[i : i + 4], "little") for i in (0, 4))
        return list(self.peek(at, size)) if at and 0 < size <= 4096 else []

    def page(self) -> tuple[int, list[int]]:
        """Return the block number and the bytes of the menu page that shows.

        Raises:
            UnavailableError: the link failed.
        """
        return self.shown, self.block(self.shown)

    def select(self, text: str) -> None:
        """Move the cursor to the menu row or picker value matching the English ``text``.

        A page whose data match its previous state gives no sign that it opened, so the page listing ``text`` is
        chosen. Waits up to 3 s for a row on that page to be marked selected before moving the cursor.

        Raises:
            NoRow: no matching row exists, or it is grayed out.
            UnavailableError: the link failed.
        """
        ids = self.ids(text)
        for page in PAGES:
            b = self.block(page)
            if page == PICKER:
                listed = {b[2] | b[3] << 8} if len(b) > 3 else set()
            else:
                first, size, most, _, at, _ = ROWS[page]
                listed = {
                    b[i + at] | b[i + at + 1] << 8
                    for i in range(
                        first, min(first + most * size, len(b) - at - 1), size
                    )
                }
            if ids & listed:
                self.shown = page
                break
        # a page can list its rows before it marks one: without this, DOWN went to an empty page (camera task 105)
        self.until(lambda: any(state == SELECTED for _, state, _ in self.rows()), 3.0)
        super().select(text)

    def card_free(self) -> None:
        """Wait up to 30 s until the last photo is saved and no computer uses the card.

        Polls every 0.3 s until ``camrun.recording`` is false and all ``card_flags`` are 0 continuously for 1 s.

        Raises:
            CardBusy: the card is still in use after 30 s.
        """
        start = since = self.cam.clock()
        while self.cam.clock() - since < FREE_FOR:
            self.cam.wait(QUICK)
            using = {why: at for why, at in card_flags(self).items() if self.word(at)}
            if not using and camrun.recording(self.link):
                using = {"a shot": camprim.GUI_STATE}
            if using:
                since = self.cam.clock()
                if since - start >= CARD_FREE:
                    raise camrecipes.CardBusy(
                        f"Fn not pressed: {' and '.join(using)} used the card for {CARD_FREE:.0f} s",
                        using,
                        "press it when the card is free",
                    )

    def _screen(self) -> tuple[Any, ...]:
        """What tells one screen from another: the GUI state, the menu's data, the mode screen's place."""
        gui = self.gui()
        if gui != camrecipes.MENU_STATE:
            return (gui,)
        # only the first byte of the mode screen: another one changes before the cursor moves (emulator, 2026-12-29)
        place = tuple(self.block(MODE_SCREEN)[:1])
        return (gui, *(tuple(self.block(n)) for n in PAGES), place)

    def _changed(self, before: tuple[Any, ...]) -> None:
        """Wait until the screen is another one than ``before``: two reads alike can also mean that the camera has not
        acted on the key yet (camera task 105)."""
        self.cam.wait(QUICK)
        self.until(lambda: self._screen() != before, CHANGE)

    def _key(self, name: str, acted: Callable[[tuple[Any, ...]], None]) -> None:
        """Press and release a key, wait with ``acted``, which gets the screen from before, and then until the camera shows
        the same screen twice (``STILL`` s at most). Fn, and the movie button with a Myset on it, wait for the card first
        (``card_free``)."""
        key = KEYS[name]
        if key == camprim.Key.FN or (
            key == camprim.Key.MOVIE
            and camprim.get_setting(self.link, MOVIE_FUNCTION, stored=False) >= MYSET1
        ):
            self.card_free()
        before = self._screen()
        camrecipes.press_key(self.link, key, self.cam.wait, HOLD)
        acted(before)
        start, last = self.cam.clock(), self._screen()
        while self.cam.clock() - start < STILL:
            self.cam.wait(QUICK)
            now = self._screen()
            if now == last:
                break
            last = now
        if len(before) == len(last) > 1:
            self.shown = next(
                (p for i, p in enumerate(PAGES, 1) if before[i] != last[i]),
                self.shown,
            )

    def _shoot(self) -> None:
        """Open our session with live view, unless it holds it already, and wait until live view is open."""
        if not self.shooting:
            camrecipes.start_shooting(self.cam)
            self.shooting = True
        # just after it connects the camera can leave live view once more and open it again (camera 2026-12-30)
        self.until(lambda: self.gui() not in OPENING, camrecipes.LIVE_WAIT)

    def _granted(self, lines: list[str]) -> None:
        """Send lines that only save a Myset, past the allow-list."""
        self.link.guard.granted = frozenset(lines)
        try:
            for line in lines:
                camprim.shell(self.link, line)
        finally:
            self.link.guard.granted = frozenset()

    def _where(self, tag: int) -> tuple[int, int]:
        """Return the address of the values of a tag of the settings store, and the size of one."""
        entry = self.peek(camrestore.TAGS + 8 * (tag >> 4), 8)
        if int.from_bytes(entry[:2], "little") != tag:
            raise UnavailableError(
                f"the firmware's settings store has no tag {tag:04X}"
            )
        return int.from_bytes(entry[4:], "little"), (
            4 if tag & 4 else 2 if tag & 2 else 1
        )

    def _read(self, info: int) -> Setting:
        """Read a setting on the open session."""
        self._check(f"app Get_CameraInfo {info}")
        stored = info <= camrestore.LAST_STORED
        return Setting(
            info,
            camrestore.setting_name(info, self.link.guard.allow.names),
            camprim.get_setting(self.link, info, stored=False),
            camprim.get_setting(self.link, info, stored=True) if stored else None,
        )

    def _check(self, line: str, hint: str = "") -> None:
        """Raise Epm2ModError when the allow-list refuses ``line``."""
        why = self.link.guard.check(line)
        if why:
            raise Epm2ModError(f"refused, nothing written: {line!r}: {why}{hint}")

    def _listed(self, info: int) -> str:
        """Say which values of a setting the allow-list holds."""
        listed = sorted(self.link.guard.allow.values.get(info, ()))
        return f" (values it takes: {', '.join(map(str, listed))})" if listed else ""

    def _events(self, checkout: RepoPaths, build: str | None) -> Dictionary:
        """Return the event dictionary of ``build``, or of the build with the camera's label."""
        if build is None:
            label = cammovie.firmware_label(self.link.peek)
            found = with_label(checkout, label) if label else []
            if not found:
                raise NotFoundError(
                    f"no build has the camera's label {label or '(none)'}: give --build"
                )
            build = found[0]
        return load_dictionary(scriptlab.build_events(checkout, checkout.build(build)))

    def _look_pack(self) -> bytes:
        """Return the look pack that the camera holds: one without film simulations when it holds none."""
        head = self.peek(LOOK_STORE, 12)
        if head[:4] != lookfile.MAGIC:
            return lookfile.pack([])
        return self.peek(LOOK_STORE, int.from_bytes(head[8:12], "little"))

    def _open_session(self) -> None:
        """Open our session without shooting: over MTP the shell answers only then."""
        if self.usb == "mtp" and not self.shooting:
            camrecipes.open_session(self.cam)

    def _opener(self) -> Callable[[str], camlink.PtpTransport | None]:
        """Return what opens the camera again after a restart, with the same allow-list."""
        allow = self.link.guard.allow
        return lambda usb: camlink.connect(allow, usb)
