"""A made-up E-PM2 over MTP for the camera-layer tests: a ``camlink.Transport`` that follows the camera records.

Each behaviour cites its record; behaviour no record shows is not modelled.

- The MTP object list holds the files of the session's start; a file written later shows only after objsync or a
  reconnect (camera log 2026-12-12-usb-tools-5, D1). It never holds a file of the card's root (``ROOT_FILE``): e2e
  camera run 2 (2026-12-14) wrote the screen grabs there, objsync listed none of them, and EPM2LOOK.BIN was never
  listed; ``file ls -l`` lists them. Each root file lies in whole clusters of 256 sectors (128 KiB, the camera's
  card in run 056), which ``file rawread -c`` and ``file rawread`` read (camera run 060, 2026-12-22).
- 0x948B cardwrite (webcam-9 and later) opens, fills, closes and removes a card file (camcard; the answers as
  test_camcard's CardCamera).
- A photo: after the full press is released, the save takes ``writing_reads`` link calls, while the media-writing
  flag reads 1; then the JPEG and the ORF are on the card and the free bytes drop (camera mflag1 2026-12-12; the
  call count is made up). Before the save, a long exposure shows GUI 0x5101 for ``capture_reads`` link calls (run 061b,
  2026-12-23: 0x5101 during a 60" shot; the call count is made up, 0 by default).
- A closed link answers nothing (the Mac's MTP helper stops with it).
- objsync while the flag reads 1 freezes the camera: every later call raises (camera log 2026-12-12-usb-tools-6).
  objsync adds each new file under the next handle and queues an ObjectAdded event (MTP-OBJECTS.md, V lab).
- The GUI state is 0x5300 while shooting for the computer (camera MTP runs 2026-12-12); webcam-6 read 0x5100 there
  (camera 2026-12-14), which the cable runner's tests set. MENU opens the mode screen (0x5701) and closes it.
- Settings answer ``value:N`` to their Get and Set lines (camera-1 2026-12-07); ``stuck`` ids keep their value.
  ``app tool getmodeinfo`` lists them as ``@D<id>,<current>,<stored>,<bank>,<bank>,0`` (camera-shell.md).
- ``prm psave 8`` saves the stored values to flash; ``file reboot`` restarts without the power-off save: the link
  drops, the stored values come back from flash and the USB class follows setting 82 (camera runs 1 and 2 of
  2026-12-14, experiments/2026-12-14-usb-reboot).
- The firmware update operations answer in USB mode Storage, and in MTP only on a build that registers them
  (``firmup_mtp``); elsewhere 0x2005 (experiments/2026-11-08-feature-map, section 08). The upload sets the complete
  flag when its chunks add up to the size, the check sets the passed flag for an image ``check_passes`` accepts,
  and the write takes the upload and leaves USB (exp/usb-flash-check NOTES.md, sections 1 and 4). ``power_cycle``
  is the owner's two ON/OFF presses after it: the camera starts on the written firmware.

``log`` is the transcript: one tuple per call, for the tests' order rules.
"""

from __future__ import annotations

import json
import re
import struct
import threading
from collections.abc import Callable, Sequence
from typing import Any
from pathlib import Path

import settingsblock
from epm2mod import camcard, camlink, camprim, camrecipes, camrestore, camscreen, camshell
from epm2mod.cammovie import LABEL
from epm2mod.errors import UnavailableError

STORAGE = 0x10001
ALLOW = camshell.AllowList.load(
    json.loads(
        (Path(__file__).resolve().parents[2] / "data" / "cam" / "allow.json").read_text(
            "utf-8"
        )
    )
)


#: Where the fake keeps the Mysets' values (lab 2026-12-25).
MYSETS_AT = 0x604049A0
#: The card's root files of the fake: the ones the MTP list leaves out.
ROOT_FILE = re.compile(r"EPM2\w*\.BIN")
#: The card's cluster in sectors, and the first sector of cluster 2 (the camera's card in runs 056 and 060).
CLUSTER, HEAP = 256, 65536
#: Its partition's first sector, the place of its file table in there, and the cluster of its root folder (exFAT, as cards
#: with clusters of 128 KiB have it).
PART, TABLE, ROOT_FOLDER = 8192, 2048, 5


def ptp_string(text: str) -> bytes:
    """A PTP string: a count of UTF-16 units with the final 0, then the units."""
    units = (text + "\0").encode("utf-16-le")
    return bytes([len(units) // 2]) + units


def device_info(serial: str) -> bytes:
    """An E-PM2's DeviceInfo dataset with this serial (the layout of the firmware's 0x7F0934AB)."""
    arrays = b"".join(
        struct.pack(f"<I{n}H", n, *range(n)) for n in (3, 2, 0, 1, 4)
    )  # their lengths differ, so a wrong step shows
    head = struct.pack("<HIH", 100, 6, 100) + ptp_string("microsoft.com: 1.0;")
    texts = ("OLYMPUS", "E-PM2", "1.00", serial)
    return head + bytes(2) + arrays + b"".join(ptp_string(t) for t in texts)


def object_info(
    name: str, size: int, folder: bool = False, parent: int = 0
) -> bytes:
    """An ObjectInfo dataset with the fields the layers read."""
    fmt = 0x3001 if folder else 0x3801
    head = struct.pack("<IHHI", STORAGE, fmt, 0, size) + bytes(26)
    return head + struct.pack("<IHII", parent, 0, 0, 0) + ptp_string(name)


class Frozen(UnavailableError):
    """The made-up camera froze (objsync during a save)."""


class FakeCamera:
    """The made-up camera and its card; ``link()`` gives a new connection, as a replug does."""

    def __init__(
        self, files: dict[str, bytes] | None = None, writing_reads: int = 3
    ) -> None:
        """Start with ``files`` on the card; a photo's flag reads 1 ``writing_reads`` times."""
        self.card: dict[str, bytes] = dict(files or {})
        self.writing_reads = writing_reads
        self.capture_reads = self.capturing = 0
        self.gui = 0x5300
        self.under_menu = 0  # the screen MENU (or a half press in playback) goes back to
        self.start_reads = 0  # GUI reads of 0x0002 after live 1, as the camera before live view
        self.starting = 0
        self.session_helps = True  # a new USB session ends "One Moment" (0x6003)
        self.menu_reads = 0  # GUI reads that still show the menu after MENU closed it (camera run 086, 2026-12-26)
        self.closing = 0
        self.free = 1 << 30
        self.number = 100
        #: The shutter count, and its part that only a normal power-off saves: a restart loses it.
        self.count = self.unsaved = 0
        self.frozen = False
        self.pending: list[str] = []  # files of a photo being saved
        self.writing_left = 0
        self.connected: FakeLink | None = None
        self.short_reads: set[str] = set()  # files whose GetPartialObject stops early
        self.folders: set[str] = set()  # card entries that are folders (association objects, 0x3001)
        #: (stored, current) per info id; the camera's own menu values
        self.settings: dict[int, list[int]] = {10: [4, 4], 22: [0, 0], 447: [0, 0]}
        self.stuck: set[int] = set()
        #: the flash bank copies (columns 3 and 4 of getmodeinfo) where they differ from the stored value
        self.banks: dict[int, tuple[int, int]] = {}
        self.sensor = 0x200  # the image sensor's raw temperature (lower is hotter)
        #: the stored values in flash, which a restart reads
        self.flash = {k: v[0] for k, v in self.settings.items()}
        self.usb = "storage"
        self.psave_answer = "MS. [prm]: status=0000"
        self.restarts = True
        #: the firmware's battery level word and vbat8; a restart sets the level to 100 again (camera 2026-12-15)
        self.battery_level, self.vbat8 = 0x64, 0xB7
        #: how many connection attempts fail after a restart, as the camera starts again
        self.down = 0
        #: RAM that peek reads, by start address (the Debug Log's rings: camrun.RINGS); other RAM reads 0
        self.memory: dict[int, bytes] = {}
        self.dial = 1  # the mode dial's stored state (1 P), and the clock
        self.clock = "2026/12/25 12:00:00"
        self.mysets = [0] * camrestore.MYSET_VALUES
        self.links = [0] * 11  # Mysets by Lens: 4 links of 2 words, 2 words of its state, the signature
        self.links_in_flash = [0] * 11
        #: what peek gives of the settings store in place of the settings of now (``settings_store``)
        self.old_store: dict[int, bytes] = {}
        #: the menu (0x5701): 0 the top menu (its entry: 0 the shooting modes, 1 SETUP), 1 the full menu, 2 to 5 Edit,
        #: Sel. Image, the RAW menu and RAW Data Edit's list (V lab, webcam-5, 2026-12-14); the full menu's
        #: remembered tab and row (camrecipes.MENU_TAB and MENU_ROW; row 255 the tab column)
        self.menu_depth, self.menu_entry, self.tab, self.row = 0, 0, 0, 3
        self.magnify = False  # Magnify's frame is on the picture
        #: the firmware update: whether MTP has the operations, whether the camera's check passes an image, the
        #: upload (size and bytes), the flags, and the image the write put in the flash (None before)
        self.firmup_mtp = False
        self.check_passes: Callable[[bytes], object] = bytes  # any image that is not empty
        self.upload_size, self.upload = 0, bytearray()
        self.complete = self.passed = 0
        self.check_state = 0
        self.written: bytes | None = None
        #: the label the written firmware shows after ``power_cycle``
        self.next_label = b""
        #: the backlight (1 on; ``sdk api A11``), its answer, and what it was when the write came (None before)
        self.backlight = 1
        self.backlight_answer = "CameraCommon::ctrlLcdBacklight, 0\nAPI_SUCCESS"
        self.lit_at_write: int | None = None
        #: called when a program reads whether the backlight is on (``camscreen.read_light``)
        self.looked: Callable[[], object] = lambda: None
        #: the shutter button is down; what a press of it saves
        self.shutter = False
        #: the files of a shot; empty: as the settings of the image quality say
        self.quality: tuple[str, ...] = ("JPG", "ORF")
        self.serial = "ABC000001"  # the body's serial (GetDeviceInfo)
        #: the answer to the wake request 0x948C: 0x2005 on a firmware before webcam-10
        self.wake_answer = camlink.OK
        #: the clusters of a root file that does not lie in one piece
        self.chains: dict[str, list[int]] = {}
        #: the shutter button is halfway down; whether the lens finds something to focus on then
        self.half, self.focuses = False, True

    def root_layout(self) -> dict[str, int]:
        """{root file: first cluster}: each file 100 clusters after the one before."""
        return {name: clusters[0] for name, clusters in self.clusters().items()}

    def clusters(self) -> dict[str, list[int]]:
        """{root file: its clusters}, in one piece without ``chains``."""
        found = {}
        for n, name in enumerate(sorted(k for k in self.card if ROOT_FILE.fullmatch(k))):
            count = max(1, -(-len(self.card[name]) // (CLUSTER * 512)))
            found[name] = self.chains.get(name) or list(range(10 + 100 * n, 10 + 100 * n + count))
        return found

    def sector(self, lba: int) -> bytes:
        """One sector of the card: the partition table, the volume's first sector, its file table, or a root file."""
        data = bytearray(512)
        if lba == 0:
            data[0x1C6:0x1CA] = PART.to_bytes(4, "little")
        elif lba == PART:
            data[3:11] = b"EXFAT   "
            struct.pack_into("<5I", data, 80, TABLE, 4096, HEAP - PART, 1000, ROOT_FOLDER)
            data[108:110] = bytes([9, 8])
        elif PART + TABLE <= lba < HEAP:  # a file in one piece has no entries here
            first = (lba - PART - TABLE) * 128
            for chain in ([ROOT_FOLDER], *self.chains.values()):
                for here, after in zip(chain, [*chain[1:], 0xFFFFFFFF]):
                    if first <= here < first + 128:
                        struct.pack_into("<I", data, 4 * (here - first), after)
        elif lba == HEAP + (ROOT_FOLDER - 2) * CLUSTER:
            for n, (name, chain) in enumerate(self.clusters().items()):
                struct.pack_into("<B", data, 96 * n, 0x85)
                flags = 1 if name in self.chains else 3
                struct.pack_into("<BB18xIQ", data, 96 * n + 32, 0xC0, flags, chain[0], len(self.card[name]))
                struct.pack_into("<B", data, 96 * n + 64, 0xC1)
        else:
            cluster, at = divmod(lba - HEAP, CLUSTER)
            for name, chain in self.clusters().items():
                if cluster + 2 in chain:
                    start = (chain.index(cluster + 2) * CLUSTER + at) * 512
                    data[:] = self.card[name][start : start + 512].ljust(512, b"\x00")
        return bytes(data)

    def menu_key(self, code: int) -> None:
        """A key released in live view or the menu: MENU opens the top menu and closes it (camera 2026-12-14,
        camrun); there OK picks a shooting mode, or, after RIGHT to SETUP, opens the full menu. In the full menu the
        arrows move the tab and row bytes, and OK on the Playback Menu's Edit goes on to RAW Data Edit's list. A half
        press leaves the menu."""
        menu = self.gui == 0x5701
        if self.gui == 0x5100 and code == 4617:
            self.magnify = self.settings.get(48, [0])[0] == 2267
        elif self.gui == 0x5100 and code == 4 and not self.magnify:
            self.gui, self.under_menu = 0x5705, self.gui  # the Live Control (emulator, 2026-12-26)
        elif self.gui == 0x5705 and code == 256:
            self.gui = self.under_menu
        if code in (137, 256):
            self.magnify = False
        if code == 137:
            if not menu:
                self.gui, self.under_menu, self.menu_depth, self.menu_entry = 0x5701, self.gui, 0, 0
                if self.settings.get(449) == [1, 0] and "EPM2LOOK.BIN" in self.card:  # Load Looks at the next screen
                    self.memory[0xA03F8000] = self.card["EPM2LOOK.BIN"]
                    self.settings[449] = [1, 1]
            elif self.menu_depth:
                self.menu_depth = 0
            else:
                self.gui, self.under_menu, self.closing = self.under_menu, 0, self.menu_reads
        elif menu and code == 256:
            self.gui, self.under_menu, self.menu_depth = self.under_menu, 0, 0
        elif menu and self.menu_depth == 0:
            if code in (7, 8):
                self.menu_entry = int(code == 8)
            elif code == 4 and self.menu_entry:
                self.menu_depth = 1
            elif code == 4:
                self.gui, self.under_menu = self.under_menu, 0
        elif menu and self.menu_depth == 1:
            if code == 7:
                self.row = 255
            elif code == 8 and self.row == 255:
                self.row = 0
            elif code in (5, 6) and self.row == 255:
                self.tab = (self.tab + (1 if code == 6 else -1)) % 3
            elif code in (5, 6):
                self.row = max(0, min(4, self.row + (1 if code == 6 else -1)))
            elif code == 4 and (self.tab, self.row) == (2, 2):
                self.menu_depth = 2
        elif menu and code == 4:
            self.menu_depth += 1

    def link(self) -> FakeLink:
        """A new connection: OpenSession builds the list from the card."""
        self.connected = FakeLink(self)
        return self.connected

    def restart(self) -> None:
        """A restart with the cable in: no power-off save; the class of the stored USB Mode."""
        self.unplug()
        self.count, self.unsaved = self.count - self.unsaved, 0
        for info, value in self.flash.items():
            self.settings[info] = [value, value]
        self.usb = "mtp" if self.flash.get(82) == 4 else "storage"
        self.down = max(self.down, 3)
        self.battery_level = 0x64
        self.gui = 0x6005  # the USB screen, as a camera on the cable shows it

    def open(self, mode: str) -> FakeLink:
        """A connection in USB class ``mode``, as ``camlink.connect`` makes one.

        Raises:
            UnavailableError: the camera is starting, or is in the other class.
        """
        if self.down:
            self.down -= 1
            raise UnavailableError("no camera 07b4:012f")
        if mode != self.usb:
            raise UnavailableError(f"no camera in USB mode {mode}")
        return self.link()

    def power_cycle(self) -> None:
        """The owner's two ON/OFF presses after a write: the camera starts on the written firmware, in the USB class
        of the stored USB Mode."""
        self.memory[LABEL] = self.next_label
        self.usb = "mtp" if self.flash.get(82) == 4 else "storage"
        self.complete = self.passed = 0

    def unplug(self) -> None:
        """Pull the cable: the open link fails from now on."""
        if self.connected is not None:
            self.connected.gone = True
        self.connected = None

    def shoot(self) -> list[str]:
        """A press of the camera's own shutter button: the save starts."""
        self.number += 1
        self.count += 1
        self.unsaved += 1
        kinds = self.quality
        if not kinds:  # by the settings: RAW with the JPEG, and the image quality
            both, raw = self.settings[22][0] == 1, self.settings[10][0] == 4
            kinds = ("JPG", "ORF") if both else ("ORF",) if raw else ("JPG",)
        names = [f"P101{self.number:04d}.{kind}" for kind in kinds]
        self.pending += names
        self.capturing = self.capture_reads
        self.writing_left = self.writing_reads
        return names

    def step(self) -> None:
        """One link call's time: the exposure, then the save goes on, and ends after its calls."""
        if self.capturing:
            self.capturing -= 1
            return
        if not self.writing_left:
            return
        self.writing_left -= 1
        if self.writing_left:
            return
        for name in self.pending:
            data = (name.encode() * 4000)[: 3000 + 7 * len(self.card)]
            self.card[name] = data
            self.free -= len(data)
        self.pending = []


def kept(camera: FakeCamera, info: int) -> tuple[int, int, int]:
    """The stored value and the two bank copies; the firmware answers 0 for the ids that have none (0x7E67FC52)."""
    if info > camrestore.LAST_STORED:
        return 0, 0, 0
    stored = camera.settings[info][0]
    return stored, *camera.banks.get(info, (stored, stored))


def settings_store(camera: FakeCamera) -> dict[int, bytes]:
    """The camera's memory with its settings, by address: the firmware's tables of the ids, the index of the tags, and the
    store, where each setting of the made-up camera has a tag of its own (settingsblock.py)."""
    index, store = bytearray(8 * 4096), bytearray(0x10800)
    at = MYSETS_AT + 4 * camrestore.MYSET_VALUES

    def put(tag: int, values: Sequence[int], address: int) -> int:
        """Store the values of a tag; the address after them."""
        struct.pack_into("<HHI", index, 8 * (tag >> 4), tag, len(values), address)
        raw = struct.pack(f"<{len(values)}I", *(v & 0xFFFFFFFF for v in values))
        store[address - camrestore.LINKS_AT : address - camrestore.LINKS_AT + len(raw)] = raw
        return address + len(raw)

    ids = range(camrestore.LAST_STORED + 1)
    rows = {i: kept(camera, i) for i in ids if i in camera.settings}
    put(camrestore.MYSETS, camera.mysets, MYSETS_AT)
    at = put(0x8B54, [rows.get(i, (0,))[0] for i in ids], at)
    at = put(0x8B64, [rows.get(i, (0, 0, 0))[bank] for bank in (1, 2) for i in ids], at)
    at = put(0x9954, [camera.dial], at)
    for i, (_, current) in camera.settings.items():
        at = put(0x1004 + 16 * i, [current], at)
    struct.pack_into("<11I", store, 0, *camera.links)
    struct.pack_into("<HHI", index, 8 * (camrestore.LINKS_TAG[0] >> 4), *camrestore.LINKS_TAG)
    tables = {
        address: b"".join(struct.pack("<HH", (0x1004 + 16 * i) * (i in camera.settings), 0) for i in range(first, first + count))
        for first, address, count in settingsblock.IDS
    }
    return {camrestore.TAGS - 0x40000000: bytes(index), camrestore.LINKS_AT: bytes(store), **tables}


class FakeLink:
    """One connection to ``FakeCamera``: a ``camlink.Transport``."""

    def __init__(self, camera: FakeCamera) -> None:
        """Open the session: the object list holds the card as it is now."""
        self.camera, self.gone, self.closed = camera, False, False
        self.guard = camshell.Guard(ALLOW, may_grab=True)  # an MTP link
        self.handles: dict[int, str] = {}
        self.queued = b""
        self.log: list[tuple[object, ...]] = []
        self.lived: list[int] = []
        self.lock = threading.Lock()  # one whole exchange at a time, as camlink.PtpTransport
        self.wrap: Any = self  # the PTP layer under the link: the fake answers its requests itself
        self.writing: str | None = None  # the card file a cardwrite open began, and its bytes so far
        self.written = b""
        for name in sorted(camera.card):
            if not ROOT_FILE.fullmatch(name):
                self.handles[len(self.handles) + 1] = name

    def _alive(self) -> None:
        """Raise when the cable is out or the camera froze; else let the save go on."""
        if self.gone or self.closed or self.camera.frozen:
            raise UnavailableError(
                "the MTP helper stopped: is the camera still connected?"
            )
        self.camera.step()

    def peek(self, address: int, length: int) -> bytes:
        """The two words the layers read."""
        self._alive()
        if not camlink.peek_allowed(address, length):
            raise PermissionError(hex(address))
        if address == camrecipes.POWER_WORDS:  # the battery task's words: level, source battery, channel 13
            power = struct.pack("<HHHHHHHH", 0x0101, self.camera.battery_level, 0x200, 1, 0, 0, 0x78, 0)
            return power[:length].ljust(length, b"\x00")
        if address == camprim.MEDIA_WRITING:
            value = int(self.camera.writing_left > 0 and not self.camera.capturing)
            self.log.append(("flag", value))
            return struct.pack("<I", value)
        if address == camrecipes.FIRMUP_VARS:  # complete at +0x18, passed at +0x1A, state at +0x2C
            camera = self.camera
            raw = bytearray(0x30)
            struct.pack_into("<HH", raw, 0x18, camera.complete, camera.passed)
            struct.pack_into("<I", raw, 0x2C, camera.check_state)
            return bytes(raw[:length])
        if address in (camrecipes.MENU_TAB, camrecipes.MENU_ROW):
            return bytes([self.camera.tab if address == camrecipes.MENU_TAB else self.camera.row])
        if address == camscreen.POWER_TABLE:
            self.camera.looked()
            return bytes([self.camera.backlight] * length)
        if address == camprim.GUI_STATE:
            gui = 0x0002 if self.camera.starting else 0x5101 if self.camera.capturing else self.camera.gui
            if self.camera.closing and gui == 0x5100:
                gui = 0x5701
            self.camera.starting = max(0, self.camera.starting - 1)
            self.camera.closing = max(0, self.camera.closing - 1)
            self.log.append(("gui", gui))
            return struct.pack("<H", gui)
        at = address - settingsblock.UNCACHED
        if 0x603A0E38 <= at < 0x60415000 or 0x7E7C95B4 <= at < 0x7E7CA134:
            for start, data in (self.camera.old_store or settings_store(self.camera)).items():
                if start <= at and at + length <= start + len(data):
                    return data[at - start :][:length]
        for start, data in self.camera.memory.items():
            if start <= address and address + length <= start + len(data):
                return data[address - start : address - start + length]
        return bytes(length)

    def live(self, parameter: int) -> int:
        """Accept every listed parameter."""
        self._alive()
        self.log.append(("live", parameter))
        self.lived.append(parameter)
        if parameter & 3 == 1:  # live 3 leaves the screen as it is
            self.camera.starting = self.camera.start_reads
            # live 1 gave the session back from the USB screen (camera 2026-12-14) and left playback for still live
            # view (the Mac, 018 and 028 on 2026-12-15: 0x3000 to 0x5100)
            if self.camera.gui in (0x6005, 0x3000):
                self.camera.gui = self.camera.under_menu or 0x5100
        return camlink.OK

    def shell(self, line: str) -> str:
        """The shutter keys: the full release takes a photo."""
        self._alive()
        self.log.append(("shell", line))
        if line == "ui key skey 257 1" and self.camera.shutter:
            self.camera.shoot()
        if line.startswith("ui key skey 257 "):
            self.camera.shutter = line[-1] == "0"
        if line.startswith("ui key skey 256 "):
            self.camera.half = line[-1] == "0"
        if line == "sdk api M09 1":  # the camera's answer with a 17 mm lens (2026-12-28), cut to the lines that are read
            on = self.camera.half and self.camera.focuses
            return (
                f"Shooting::getCondition, 0\nAPI_SUCCESS\nisFocus\t   , {int(on)}\nindicator   , {int(on)}\n"
                f"INDICATOR_{'ON' if on else 'OFF'}\nIso         , 800\nFnumber     , 28\nshutterSpeed, 1536\n"
            )
        # playback (0x3000): the playback key's down line opens it (e2e run 2, 018: 0x3000 before the release line),
        # with the print screen over it, as the cable is in: another playback press, INFO and a half press do nothing
        # there (lut camera-check run 2; the Mac, 018 and 028, 2026-12-15: 127 s of half presses, 0x3000), and LEFT
        # (Cancel) opens the screen that only a restart leaves (074, 2026-12-26)
        if line == "ui key skey 135 0" and self.camera.gui != 0x3000:
            self.camera.gui, self.camera.under_menu = 0x3000, self.camera.gui
        elif line == "ui key skey 7 1" and self.camera.gui == 0x3000:
            self.camera.gui = 0x600B
        elif line == "ui key skey 4 1" and self.camera.gui == 0x3000:  # OK there (e2e run 2, release-3)
            self.camera.gui = 0x6005
        if line.startswith("ui key skey ") and line.endswith(" 1"):
            self.camera.menu_key(int(line.split()[3]))
        temperatures = {  # the camera's temperatures, cool, at the lab's thresholds (lab 2026-12-12)
            "pwr tmp": "tmp : 000001E0",
            "per ccdtemp get-prm": "state   : 00000000\ntemp    : 00000200\nth lock : 000000B0\nth warn : 000000C5\nth attn1: 000000DE",
            "per ccdtemp all-st": f"state     : 00000000\ntemp      : {self.camera.sensor:08X}\nexec_flag : 00000000",
            "sdk api A27": "CameraCommon::getTemperatureState, 1\nCAMERA_TEMP_SAFE",
            # the battery, the heap and the counters, in the camera's answer forms (camera 2026-12-13, lab 2026-12-14,
            # docs/reference/camera-shell.md); the shutter count is the photos taken
            "pwr level": f"Level : {self.camera.battery_level:08X}\n",
            "pwr vbat": f"vbat16 : {self.camera.vbat8 * 4 + 3:08X}\nvbat8  : {self.camera.vbat8:08X}\n",
            "sc heapshow": "small_bm[00]  : 0xffffffc6 0x00000000\nlarge_bm[00]  : 0x0000000f\nmiddle_bm[00] : 0x00000001 0x80000000\n",
            "sdk api l06": f"API_SUCCESS\nMaintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_RELEASE   0x{self.camera.count:08X}\n"
            "API_SUCCESS\nMaintenance::getMaintenanceData 0x00000000 API_MAINTENANCE_STROBE    0x00000000\nAPI_SUCCESS",
        }
        if line in temperatures:
            return temperatures[line]
        if line in ("sdk api A11 0", "sdk api A11 1"):
            if "API_SUCCESS" in self.camera.backlight_answer:
                self.camera.backlight = int(line[-1])
            return self.camera.backlight_answer
        if line == "prm psave 8":
            self.camera.flash = {k: v[0] for k, v in self.camera.settings.items()}
            return self.camera.psave_answer
        if line == "file reboot" and self.camera.restarts:
            self.camera.restart()
            raise UnavailableError("the USB transfer failed ([Errno 5] Input/Output Error)")
        dump = re.fullmatch(r"file memdump (\S+) [0-9a-f]{8} (\d+)", line)
        if dump:  # the file goes to the card (camera-shell.md: status 0x0000 and the length asked for)
            self.camera.card[dump[1]] = bytes(int(dump[2]))
            return "status = 0x0000"
        layout = self.camera.root_layout()
        if line == "file ls -l":  # the root's files (allow.json's example form; a folder's size is the cluster's)
            rows = "".join(
                f"0x20 {layout[k]:8d} {len(self.camera.card[k]):8d} 2026/12/ 7  7:40:46  {k}\n"
                for k in sorted(layout)
            )
            return (
                "attr cluster  size     YYYY/MM/DD HH:MM:SS  name\n"
                f"0x10        9 {CLUSTER * 512:8d} 2026/11/12  5:59:48  DCIM/\n{rows}status = 0x0000"
            )
        sector = re.fullmatch(r"file rawread -c (\d+) (\d+)", line)
        if sector:  # the LBA of the cluster's sector (allow.json's example form; the bytes are not read here)
            return f"LBA: {HEAP + (int(sector[1]) - 2) * CLUSTER + int(sector[2])}\nstatus = 0x0000\n"
        sector = re.fullmatch(r"file rawread (\d+)", line)
        if sector:  # 32 rows of 16 bytes (allow.json's example form), of the root file that holds the sector
            data = self.camera.sector(int(sector[1]))
            rows = "".join(
                f"{n:04x} | {data[n:n + 8].hex(' ')}  {data[n + 8:n + 16].hex(' ')}  ........\n"
                for n in range(0, 512, 16)
            )
            return f"status = 0x0000\n{rows}"
        if line == "app tool getmodeinfo":  # @D<id>,<current>,<stored>,<bank copies>,0 (docs/reference/camera-shell.md)
            rows = "".join(
                f"@D{i},{v[1]},{','.join(map(str, kept(self.camera, i)))},0\n"
                for i, v in sorted(self.camera.settings.items())
            )
            return f"@S\n{rows}@E\n"
        if line == "prm getval 9954":
            return f"Cnt:1(dec), Addr:604131B0(hex)\n-- [0] = {self.camera.dial:08X}(hex)\n"
        if line == "sdk api E01":
            return f"DateCtrl::getCurrentDateTime, 0\n{self.camera.clock}\nAPI_SUCCESS"
        if line == camrestore.SAVE_LINKS:
            self.camera.links_in_flash = list(self.camera.links)
            return self.camera.psave_answer
        put = re.fullmatch(r"prm setval ([0-9a-f]{4})?(85d4|9954|e014) ([0-9a-f]+)", line)
        if put and put[2] == "9954":
            self.camera.dial = int(put[3], 16)
        elif put and put[2] == "e014":
            self.camera.links[int(put[1], 16) - 0x33D4] = int(put[3], 16)
        elif put:
            self.camera.mysets[int(put[1], 16)] = int(put[3], 16)
        words = line.split()
        if words[:2] == ["mcon", "Set_CameraBankInfo"]:
            info, bank, value = map(int, words[2:])
            stored = self.camera.settings[info][0]
            banks = list(self.camera.banks.get(info, (stored, stored)))
            banks[bank] = value
            self.camera.banks[info] = (banks[0], banks[1])
        if words[:1] == ["app"] and words[1].startswith(("Get_Camera", "Set_Camera")):
            column = 0 if "User" in words[1] else 1
            values = self.camera.settings[int(words[2])]
            if words[1].startswith("Set") and int(words[2]) not in self.camera.stuck:
                values[column] = int(words[3])
            return f"value:{values[column]}"
        return ""

    def request(
        self, code: int, params: Sequence[int], send: bytes | None = None
    ) -> tuple[int, list[int], bytes]:
        """0x948B cardwrite, as camcard sends it: open a path, data, close, remove (``C:\\NAME``)."""
        self._alive()
        assert self.lock.locked(), "a request without the link's lock: another thread's read takes its answer"
        if (code, [*params]) == (0x1016, [0x5011]) and send:  # the date and time as a PTP string (camera 2026-12-22)
            when = send[1 : 1 + 2 * send[0]].decode("utf-16-le").rstrip("\0")
            self.log.append(("clock", when))
            self.camera.clock = f"{when[:4]}/{when[4:6]}/{when[6:8]} {when[9:11]}:{when[11:13]}:{when[13:]}"
            return camlink.OK, [], b""
        if code != camcard.CARD_WRITE or len(params) != 1 or send is None:
            raise PermissionError(hex(code))
        mode = params[0]
        self.log.append(("cardwrite", mode))
        if mode in (camcard.OPEN, camcard.REMOVE):
            name = send.decode("ascii").removeprefix("C:\\").replace("\\", "/")
            if not camcard.PATHS.fullmatch(name):
                return camcard.BAD_PARAMETER, [], b""
            name = name.removeprefix("DCIM/")  # as the entries of the picture folders
            self.camera.free += len(self.camera.card.get(name, b""))
            self.camera.card.pop(name, None)  # an open replaces the file; a remove of no file answers OK (lab)
            if mode == camcard.OPEN:
                self.writing, self.written = name, b""
            return camcard.OK, [0], b""
        if not send:  # the Mac helper sends no data phase for empty data: the camera waits for one (camera 2026-12-23)
            raise UnavailableError("the camera did not answer within 15 s")
        if self.writing is None or mode not in (camcard.DATA, camcard.CLOSE):
            return camcard.BAD_PARAMETER, [], b""
        if mode == camcard.DATA:
            self.written += send
            return camcard.OK, [len(self.written)], b""
        self.camera.card[self.writing], self.writing = self.written, None
        self.camera.free -= len(self.written)
        return camcard.OK, [len(self.written)], b""

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """The read ops of ``camlink.READ_OPS``."""
        self._alive()
        if code == camprim.DELETE_OBJECT and len(params) == 1:  # DeleteObject: the file goes from the card
            self.log.append(("delete", params[0]))
            if self.camera.gui >> 12 == 3 or self.camera.gui >> 8 == 0x57:
                return camlink.BUSY, b""
            name = self.handles.pop(params[0], "")
            gone = self.camera.card.pop(name, None)
            self.camera.free += len(gone or b"")
            return (camlink.OK, b"") if gone is not None else (0x2009, b"")
        if code == camprim.SCREEN_WAKE and not params:
            self.log.append(("wake",))
            return self.camera.wake_answer, b""
        if code not in camlink.READ_OPS or len(params) != camlink.READ_OPS[code]:
            raise PermissionError(hex(code))
        self.log.append(("read", code, *params))
        if code == 0x1001:
            return camlink.OK, device_info(self.camera.serial)
        if code == camlink.OBJSYNC:
            if self.camera.writing_left:
                self.camera.frozen = True
                raise Frozen("objsync during a save: the camera froze")
            listed = set(self.handles.values())
            for name in sorted(self.camera.card):
                # a file with no bytes waits for a new connection (usb.s; camera 2026-12-25)
                waits = not self.camera.card[name] and name not in self.camera.folders
                if name not in listed and not waits and not ROOT_FILE.fullmatch(name):
                    handle = max(self.handles, default=0) + 1
                    self.handles[handle] = name
                    self.queued += struct.pack(
                        "<IHHII", 16, 4, camprim.OBJECT_ADDED, 0xFFFFFFFF, handle
                    )
            return camlink.OK, b""
        if code == 0x1004:
            return camlink.OK, struct.pack("<II", 1, STORAGE)
        if code == 0x1005:
            return camlink.OK, struct.pack(
                "<HHHQQ", 4, 2, 0, 32 << 30, self.camera.free
            ) + bytes(8)
        if code == 0x1007:
            handles = sorted(self.handles)
            return camlink.OK, struct.pack(
                f"<{len(handles) + 1}I", len(handles), *handles
            )
        name = self.handles.get(params[0], "")
        if name not in self.camera.card:
            return 0x2009, b""
        data = self.camera.card[name]
        if code == 0x1008:
            # a card entry "109OLYMP/P1.JPG" is in the folder "109OLYMP", an entry of its own
            folder, _, last = name.rpartition("/")
            last = last if folder in self.camera.folders else name
            parent = {n: h for h, n in self.handles.items()}.get(folder, 0)
            return camlink.OK, object_info(
                last, len(data), name in self.camera.folders, parent
            )
        offset, most = params[1], params[2]
        if name in self.camera.short_reads and offset:
            return camlink.OK, b""
        return camlink.OK, data[offset : offset + min(most, 1024)]

    def firmup(
        self,
        code: int,
        params: Sequence[int],
        send: bytes | None = None,
        lit: camlink.ScreenLit | None = None,
    ) -> tuple[int, list[int]]:
        """The firmware update operations, in USB mode Storage or with ``firmup_mtp``; the write only with ``lit``,
        as ``camlink.PtpTransport.firmup``."""
        self._alive()
        camera = self.camera
        if code not in camlink.FIRMUP_OPS:
            raise PermissionError(hex(code))
        if code == camlink.FIRMUP_WRITE and not isinstance(lit, camlink.ScreenLit):
            raise PermissionError("the write without the lit screen")
        self.log.append(("firmup", code))
        if camera.usb != "storage" and not camera.firmup_mtp:
            return 0x2005, []
        if code == camlink.FIRMUP_MODE:
            return camlink.OK, [1]
        if code == camlink.FIRMUP_INFO:
            assert send is not None
            camera.upload_size = struct.unpack_from("<I", send, 8)[0]
            camera.upload, camera.complete, camera.passed = bytearray(), 0, 0
            return camlink.OK, []
        if code == camlink.FIRMUP_SPLIT:
            assert send is not None and params[0] == len(camera.upload)
            camera.upload += send
            camera.complete = int(len(camera.upload) == camera.upload_size)
            return camlink.OK, []
        if code == camlink.FIRMUP_CHECK:
            if not camera.complete:
                return 0x2019, []
            ok = bool(camera.check_passes(bytes(camera.upload)))
            camera.passed, camera.check_state = int(ok), 0 if ok else 2
            return camlink.OK, []
        if code == camlink.FIRMUP_WRITE:
            camera.lit_at_write = camera.backlight
            camera.written = bytes(camera.upload)
            camera.usb = "none"
            camera.unplug()
            return camlink.OK, []
        return camlink.OK, [1]

    def events(self) -> bytes:
        """The queued ObjectAdded events."""
        self._alive()
        out, self.queued = self.queued, b""
        return out

    def new_session(self) -> None:
        """A new session takes the camera off "One Moment", unless the test says that it does not help."""
        self._alive()
        self.log.append(("new session",))
        if self.camera.gui == 0x6003 and self.camera.session_helps:
            self.camera.gui = 0x6005

    def close(self) -> None:
        """End the session, as camlink.PtpTransport does."""
        if self.lived and not self.closed:
            self.log.append(("end",))
        self.closed = True
