"""A fake E-PM2 for the webcam tests: the movie encoder's RAM as the camera holds it while it records.

Every behaviour here has a camera record (the POC notes on feat/camera-api, section 10 and the camera log of
usb-tools-5 on feat/usb-live-view): the 60 video samples in the framework heap, frame numbers from 1 for each
recording, a delimiter at the start of each frame, a ring buffer the encoder wraps around. As on the camera (task 036,
2026-12-16), the next frame starts one byte after a frame ends and that byte keeps what was there, a frame's last
byte is not 0, the samples' byte counts are mostly not final yet, and a sample's address can lag its number. Frame
sizes and the ring size are smaller than the camera's so the tests stay fast; the reader does not depend on them.
"""

from __future__ import annotations

import math
import random
import struct
import zlib
from collections.abc import Callable, Sequence
from typing import Any

import json

from fakecam import device_info
from support import ROOT

from epm2mod import cammovie as W
from epm2mod import camempty, camrecipes, camshell
from epm2mod.camrecipes import Temperature
from epm2mod.camwebcam import AUD
from epm2mod.errors import UnavailableError

#: Where the fake keeps its samples (cached view, as the heap holds it) and its ring (uncached view).
SAMPLES_CACHED = 0x602E0000
RING, RING_SIZE, FRAME = 0xA4000000, 0x8000, 0x300


class FakeRam:
    """Camera RAM with an encoder at 30 fps: ``advance`` moves time on and encodes the frames that fall due."""

    def __init__(self) -> None:
        """A camera that does not record yet."""
        self.mem: dict[int, bytearray] = {
            W.HEAP: bytearray(4 * 449),
            SAMPLES_CACHED + 0x40000000: bytearray(W.VIDEO_SAMPLES * W.SAMPLE_SIZE),
            RING: bytearray(RING_SIZE),
            W.FRAME_LIST: bytearray(8 + 16 * W.FRAME_LIST_ENTRIES),
        }
        struct.pack_into(
            "<7I",
            self.mem[W.HEAP],
            4,
            1,
            1,
            0,
            0,
            0,
            SAMPLES_CACHED,
            SAMPLES_CACHED + W.VIDEO_SAMPLES * W.SAMPLE_SIZE,
        )
        samples = self.mem[SAMPLES_CACHED + 0x40000000]
        for k in range(W.VIDEO_SAMPLES):
            struct.pack_into("<I", samples, k * W.SAMPLE_SIZE, W.SAMPLE_CLASS)
            struct.pack_into("<I", samples, k * W.SAMPLE_SIZE + 0x70, W.SAMPLE_SECOND)
            struct.pack_into("<I", samples, k * W.SAMPLE_SIZE + 0x5C, W.VIDEO_CAPACITY)
        self.recording = False
        self.number = 0  # frames encoded in this recording
        self.total = 0  # frames encoded since the start
        self.at = 0  # where the next frame goes in the ring
        self.last = 0  # the size of the last frame
        self.due = 0.0  # time of the next frame
        self.unplugged = False
        self.peeks = 0
        #: Each frame's bytes by number, as written (``written``), for tests that compare the reader's cuts.
        self.written: dict[int, bytes] = {}
        #: Frame numbers whose sample shows the address of the frame 60 before for this many seconds (the camera's
        #: cache write-back, 1 frame in 108 in task 036).
        self.lag: dict[int, float] = {}
        #: Frames whose sample shows the frame 60 before, number and address, for this long (s; camera 047b: one
        #: slot read 543 while the others read 547-606).
        self.lag_slot: dict[int, float] = {}
        self.fixes: list[tuple[float, int, int]] = []  # (time, sample offset, address) to write back
        #: Write each frame's final byte count into its sample when the frame ends (the camera shows it rarely).
        self.counts = False
        #: Keep the firmware's frame list (gen/frame-list/mkspec.py): an entry as each frame ends.
        self.frame_list = False
        #: End each frame with the byte that was there before (not 0): the copy of the ring then cuts a frame before
        #: a wrap 1 byte short (soak 045 and 046 on the camera).
        self.same_last = False

    def record(self, now: float) -> None:
        """Start a recording at ``now``: its frames are numbered from 1."""
        self.recording, self.number, self.due = True, 0, now

    def advance(self, now: float) -> None:
        """Encode every frame due by ``now``."""
        samples = self.mem[SAMPLES_CACHED + 0x40000000]
        for fix in [f for f in self.fixes if f[0] <= now]:
            struct.pack_into("<I", samples, fix[1], fix[2])
            self.fixes.remove(fix)
        while self.recording and self.due <= now:
            self.number += 1
            self.total += 1
            size = FRAME - self.total % 7  # sizes differ a little, as the camera's do
            if self.at + size + 1 > RING_SIZE:
                self.at = 0
            rng = random.Random(self.total)
            # a slice header: an IDR slice every 15 frames, as the camera's encoder writes them
            slice_ = b"\x00\x00\x01" + (b"\x65" if self.number % 15 == 1 else b"\x41")
            body = AUD + struct.pack("<I", self.number | 0x01010101) + slice_
            body += rng.randbytes(size - len(body) - 1).replace(b"\x00", b"\x01")
            old = self.mem[RING][self.at + size - 1]
            body += bytes([old if self.same_last and old else rng.randrange(1, 256)])  # the stop bit's byte
            self.mem[RING][self.at : self.at + size] = body
            self.written[self.number] = body
            k = (self.number - 1) % W.VIDEO_SAMPLES
            at = k * W.SAMPLE_SIZE + 0x50
            address = RING - 0x40000000 + self.at
            number = self.number % 65536
            if self.number in self.lag:
                self.fixes.append((self.due + self.lag[self.number], at + 4, address))
                address = struct.unpack_from("<I", samples, at + 4)[0]
            if self.number in self.lag_slot:  # the whole slot still shows the frame 60 before (camera 047b)
                self.fixes.append((self.due + self.lag_slot[self.number], at, number))
                self.fixes.append((self.due + self.lag_slot[self.number], at + 4, address))
                number, address = struct.unpack_from("<II", samples, at)
            struct.pack_into("<II", samples, at, number, address)
            if self.counts and self.number > 1:
                struct.pack_into("<II", samples, ((k - 1) % W.VIDEO_SAMPLES) * W.SAMPLE_SIZE + 0x64, self.last, 1)
            struct.pack_into("<II", samples, at + 0x14, 0, 0)  # this frame's count: not final
            if self.frame_list:
                listed = self.mem[W.FRAME_LIST]
                count = struct.unpack_from("<I", listed, 4)[0]
                entry = 8 + 16 * (count % W.FRAME_LIST_ENTRIES)
                struct.pack_into(
                    "<IIII", listed, entry, RING - 0x40000000 + self.at, size, 3003 * self.number,
                    self.number % 65536,
                )
                struct.pack_into("<II", listed, 0, W.FRAME_LIST_MAGIC, count + 1)
            self.last = size
            self.at += size + 1
            self.due += 1001 / 30000

    def peek(self, address: int, length: int) -> bytes:
        """Read RAM like peek 0x9484; zeros outside the regions; fails while unplugged."""
        if self.unplugged:
            raise UnavailableError("the camera left USB")
        self.peeks += 1
        for base, data in self.mem.items():
            if base <= address < base + len(data):
                out = bytes(data[address - base : address - base + length])
                return out.ljust(length, b"\x00")
        return bytes(length)


class Clock:
    """A fake clock that ``wait`` moves on, encoding frames as it goes."""

    def __init__(self, ram: FakeRam) -> None:
        """Start at 0 s."""
        self.now, self.ram = 0.0, ram

    def __call__(self) -> float:
        """The time."""
        return self.now

    def wait(self, seconds: float) -> None:
        """Move time on by ``seconds`` and let the encoder run."""
        import time

        time.sleep(0.002)  # lets the decode thread serve what was queued
        self.now += seconds
        self.ram.advance(self.now)


class FakeRecorder:
    """A ``camwebcam.Recorder`` over ``FakeRam``: records what was asked, in order."""

    #: True: a firmware without nolimit (usb-tools-7 and before).
    refuse_lift = False

    def __init__(self, ram: FakeRam, clock: Clock, calls: list[str]) -> None:
        """Use ``ram`` and ``clock``; append each call to ``calls``."""
        self.ram, self.clock, self.calls = ram, clock, calls
        #: R1d 2026-12-13: GUI 0x5300 and MOV_TASK ready 0.77 s after the end press; recording 0.47 s after a start
        #: press.
        self.ready_after, self.start_latency, self.ended_at = 0.77, 0.47, 0.0
        self.limit = 47850
        #: The muxer's video table capacity (53,947 on the camera); a test shrinks it to see a wrap.
        self.table = 53947
        #: The image sensor's raw readings, one a minute (lower is hotter); 0x200 is cool.
        self.sensor = [0x200]
        #: The link a tether run uses (``camwebcam.Session``), and what the shutter does.
        self.link: Any = None
        self.shutter: Callable[[], object] = lambda: None
        #: The camera's photo save: card idle and live view this long after the shutter levels (s; T3 2026-12-13).
        self.save_time = 1.94

    def peek(self, address: int, length: int) -> bytes:
        """The fake's RAM."""
        return self.ram.peek(address, length)

    def start(self) -> None:
        """Live 0x101, then the movie key."""
        self.calls.append("start")
        self.ram.record(self.clock())

    def end_recording(self) -> None:
        """The end press: the encoder stops."""
        self.calls.append("end")
        self.ram.recording = False
        self.ended_at = self.clock()

    def photo(self) -> bool:
        """The shutter in the recording, which ends it; the four shutter levels 0.25 s apart, then the card idle
        and live view after ``save_time`` (camera run T3, 2026-12-13)."""
        self.calls.append("photo")
        self.shutter()
        self.clock.wait(0.25)
        self.ram.recording = False
        self.clock.wait(0.5 + self.save_time)
        self.ended_at = self.clock() - self.ready_after  # live view is back
        return True

    def frames_left(self) -> int:
        """The camera's frame limit (47,850, or 7,158,278 once lifted) minus this recording's frames."""
        return self.limit - self.ram.number

    def muxer(self) -> str:
        """The muxer line: the video count is the recording's frames, wrapped at ``table`` (webcam-5's gates)."""
        video = self.ram.number % self.table
        return (
            f"video {video}/{self.table} samples, 5/3597 chunks, audio 51/45000 samples, 4/3750 chunks, "
            "writes skipped 0"
        )

    def temperature(self) -> Temperature:
        """The camera's temperatures: ``sensor`` (a list consumed one reading a call, the last kept) at this body's
        lab thresholds."""
        value = self.sensor[0] if len(self.sensor) == 1 else self.sensor.pop(0)
        level = (
            3 if value <= 0xB0 else 2 if value <= 0xC5 else 1 if value <= 0xDE else 0
        )
        state = {3: "LOCK", 2: "WARNING"}.get(level, "SAFE")
        return Temperature(0x1E0, value, level, state, 0xB0, 0xC5, 0xDE)

    def heap(self) -> dict[str, int]:
        """The heap's numbers, as the lab's sc heapshow gives them for webcam-5."""
        return {"small_bits": 3200, "small_set": 1332, "small_longest_clear": 1740,
                "large_bits": 64, "large_set": 15, "large_longest_clear": 24,
                "middle_bits": 512, "middle_set": 216, "middle_longest_clear": 22}

    def battery(self) -> str:
        """A full battery, as ``MovieRecorder.battery`` gives it from the battery task's words."""
        return "level 100 %, source 0x200"

    def lift_limit(self) -> bool:
        """nolimit: taken unless ``refuse_lift``."""
        self.calls.append("lift")
        if self.refuse_lift:
            return False
        self.limit = 7158278
        return True

    def nolimit(self) -> int:
        """nolimit with no session: 0x2019, or 0x2005 for a firmware without it (``refuse_lift``)."""
        return 0x2005 if self.refuse_lift else 0x2019

    def ready(self) -> bool:
        """Ready for a start press 0.77 s after the end press, as the camera was (R1d 2026-12-13)."""
        return (
            not self.ram.recording and self.clock() - self.ended_at >= self.ready_after
        )

    def start_recording(self) -> None:
        """The start press: the encoder starts after ``start_latency``."""
        self.calls.append("start again")
        self.ram.record(self.clock() + self.start_latency)

    def running(self) -> bool:
        """The camera records."""
        return self.ram.recording

    def trace(self) -> str:
        """Recording or not."""
        return f"recording {self.ram.recording}"

    def resume(self) -> None:
        """Start again after the camera ended the recording."""
        self.calls.append("resume")
        self.ram.record(self.clock())

    def finish(self) -> tuple[int, int]:
        """Stop and end the session: 7 writes skipped, the switch word 0 after."""
        self.calls.append("finish")
        self.ram.recording = False
        return 7, 0

    def free_bytes(self) -> int:
        """The card's free bytes: the same before and after, as with card writes off."""
        return 1 << 30

    def close(self) -> None:
        """Give the link back."""
        self.calls.append("close")


class StubDecoder:
    """Stands in for ``camwebcam.Decoder``: each access unit is one 1920 x 1080 'JPEG' (its own bytes)."""

    def jpegs(self, unit: bytes) -> list[tuple[bytes, int, int]]:
        """One frame out per unit."""
        return [(unit, 1920, 1080)]

    def skip(self) -> None:
        """Nothing to start again."""


class FakeLink:
    """A ``camlink.Transport`` over ``FakeRam`` for the movie recipes: the GUI, card and switch words, the movie key.

    Records: live 0x101 starts shooting for the computer (GUI 0x5300) with the switch on, 0x200 clears it (camera-log
    usb-tools-5); the movie key in 0x5100 or 0x5300 starts or stops a recording, in 0x5302 it returns to 0x5300
    without recording (results-13 run 1); each recorded frame while the switch is on is one skipped write (I: the
    count per frame). ``log`` is the transcript.
    """

    GUI, WRITING, OVERRIDE, MEDIA, SWITCH = (
        0xBE4FD096,
        0xA02B0D08,
        0xA02B1FA4,
        0xA02B1FA0,
        0xBF0EB7FC,
    )

    def __init__(self, ram: FakeRam, clock: Clock) -> None:
        """A camera on its USB screen (GUI 0x6005), card ready, battery 100 %."""
        self.ram, self.clock = ram, clock
        self.gui, self.media, self.switch, self.battery = 0x6005, 0xF000, 0, 100
        #: vbat8: low (0x90) unless a test sets a charged one.
        self.vbat8 = 0x90
        self.mov_state, self.mov_function = 2, 0x7E6C48D0  # MOV_TASK ready
        self.log: list[tuple[str, str]] = []
        self.ignore_presses = 0  # movie presses the camera ignores (just after a stop)
        #: Seconds from a start press to the encoder's first frame (I: the camera's is not measured alone).
        self.start_latency = 0.0
        #: True: live 1 leaves the shot screen 0x5302 as it is (camera run 062, after a killed session; I: why).
        self.live_keeps_shot_screen = False
        allow = json.loads((ROOT / "data" / "cam" / "allow.json").read_text())
        self.guard = camshell.Guard(camshell.AllowList.load(allow))
        # Debug Log Off, monitor brightness 0, Rec View 0.5 s, the mode in use and the P/A/S/M mode P, ◉ Function REC,
        # the movie quality 1920 x 1080 MOV
        self.settings = {447: 0, 31: 0, 19: 5, 24: 3, 43: 3, 48: 44, 45: 6, 405: 3}
        #: The body's serial (GetDeviceInfo); "" answers an empty string.
        self.serial = "ABC000001"
        #: Presses of the movie button while it had another function than REC.
        self.other_function = 0
        #: Whether the movie button records, and when the camera asks again: as live view opens (0x7ECD4979), and 1 s
        #: after a live in live view (I: from 0.2 to 2.5 s, camera 2026-12-26). Each time the button's function decides.
        self.armed, self.asks_at = True, math.inf
        self.backlight = 1
        self.label = "2027.02.04"  # webcam-2's build label
        #: True: a firmware without nolimit (before usb-tools-9), whatever its label.
        self.old_firmware = False
        #: A photo's save: the card reads busy this long after the full press (s; camera run T3, 2026-12-13: 2.96 s
        #: from the end key's release to card idle and live view, less 0.27 s to live view, less 0.75 s of shutter
        #: levels, gives 1.94 s after the last level, 2.44 s after the full press).
        self.save_time, self.saved_at = 2.44, 0.0
        #: The card: handle -> (name, size). Two empty movies of earlier sessions and one real movie.
        self.card = {
            1: ("PC120001.MOV", 0),
            2: ("PC120002.MOV", 21282424),
            3: ("PC120003.MOV", 0),
        }
        #: Files a recording made that the MTP list does not hold; with the card writes off each is 0 bytes, and objsync
        #: leaves those out (usb.s; camera 2026-12-25) until ``replug``.
        self.unlisted: list[tuple[str, int]] = []
        self.scanned = b""

    def peek(self, address: int, length: int) -> bytes:
        """The words above, the build label, else the encoder's RAM."""
        if address == camempty.NODES:
            return self.scanned[:length].ljust(length, b"\x00")
        if address == W.LABEL:
            return self.label.encode("utf-16-le")[:length].ljust(length, b"\x00")
        if address == camrecipes.POWER_WORDS:  # the battery task's words: level, source battery, channel 13
            power = struct.pack("<HHHHHHHH", 0x0101, self.battery, 0x200, 1, 0, 0, 0x7F, 0)
            return power[:length].ljust(length, b"\x00")
        words = {
            self.GUI: self.gui,
            self.WRITING: int(self.clock() < self.saved_at),
            self.OVERRIDE: 0xFFFF,
            self.MEDIA: self.media,
            self.SWITCH: self.switch + self.ram.total if self.switch else 0,
            0xA05B03D0: self.mov_state,
            0xA05B03CC: self.mov_function,
        }
        if address in words:
            return struct.pack("<I", words[address])[:length].ljust(length, b"\x00")
        return self.ram.peek(address, length)

    def live(self, parameter: int) -> int:
        """0x9487 live. Live view coming up turns the backlight on, as the camera did after an off sent before it
        (owner, 2026-12-18); so does a recording's start (I)."""
        self.log.append(("live", hex(parameter)))
        if parameter & 0xFF in (1, 2):
            if not (self.live_keeps_shot_screen and self.gui == 0x5302):
                self.asks_at = self.clock() + (1 if self.gui >> 12 == 5 else 0)
                self.gui = 0x5300
            self.switch = 1 if parameter & 0x100 else 0
            self.backlight = 1
        elif parameter == 0x200:
            self.switch = 0
        return 0x2001

    def shell(self, line: str) -> str:
        """``pwr level`` and the keys."""
        self._ask()
        self.log.append(("shell", line))
        if line.startswith("sdk api A11 "):
            self.backlight = int(line.split()[-1])
            return "CameraCommon::ctrlLcdBacklight, 0\nAPI_SUCCESS\n"
        if line == "pwr level":
            return f"Level : {self.battery:08X}"
        temperatures = {  # the lab's answers, cool (lab 2026-12-12)
            "per ccdtemp get-prm": "th lock : 000000B0\nth warn : 000000C5\nth attn1: 000000DE",
            "per ccdtemp all-st": "state     : 00000000\ntemp      : 00000200",
            "sdk api A27": "CameraCommon::getTemperatureState, 1\nCAMERA_TEMP_SAFE",
        }
        if line in temperatures:
            return temperatures[line]
        if line == "sc heapshow":  # the bitmaps as the RAM holds them, in the camera's answer form (lab 2026-12-14)
            data = self.peek(camrecipes.HEAP_BITMAPS, 0x1E4)
            return "".join(
                f"{name}_bm[{row:02d}] : "
                + " ".join(f"0x{w:08x}" for w in struct.unpack_from(f"<{min(4, n - 4 * row)}I", data, at + 16 * row))
                + "\n"
                for name, at, n in camrecipes.HEAP_POOLS
                for row in range((n + 3) // 4)
            )
        if line == "pwr vbat":
            return f"vbat16 : {self.vbat8 * 4:08X}\nvbat8  : {self.vbat8:08X}\n"
        words = line.split()
        if words[:2] == ["app", "Set_CameraUserInfo"] or words[:2] == [
            "app",
            "Set_CameraInfo",
        ]:
            self.settings[int(words[2])] = int(words[3])
        if words[0] == "app" and words[1].startswith(("Get_Camera", "Set_Camera")):
            return f"value:{self.settings.get(int(words[2]), 0)}"
        if line == "ui key skey 257 0" and self.gui in (0x5100, 0x5300):
            # the photo ends a recording; the card is busy while the camera saves it
            self.ram.recording = False
            self.saved_at = self.clock() + self.save_time
        if line == "ui key skey 4617 0":
            if self.settings[48] != 44 and not self.armed:  # another function answers the press; nothing records (camera 2026-12-25)
                self.other_function += 1
            elif self.ignore_presses:
                self.ignore_presses -= 1
            elif self.gui == 0x5302:
                self.gui = 0x5300
            elif self.gui in (0x5100, 0x5300) and self.armed:
                if self.ram.recording:
                    self.ram.recording = False
                elif self.settings[405] == 3:  # Motion JPEG makes no H.264 samples (V code)
                    self.ram.record(self.clock() + self.start_latency)
                    self.backlight = 1
                    self.unlisted.append((f"PC13{len(self.card) + len(self.unlisted) + 1:04d}.MOV", 0))
        return ""

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        """GetStorageIDs and GetStorageInfo (1 GiB free)."""
        self.log.append(("read", hex(code)))
        if code == 0x1001:
            return 0x2001, device_info(self.serial)
        if code == 0x1004:
            return 0x2001, struct.pack("<II", 1, 0x10001)
        if code == 0x1005:
            return 0x2001, bytes(14) + struct.pack("<Q", 1 << 30)
        if code == 0x1007:
            return 0x2001, struct.pack(
                f"<I{len(self.card)}I", len(self.card), *self.card
            )
        if code == 0x1008:
            name, size = self.card[params[0]]
            units = (name + "\0").encode("utf-16-le")
            head = struct.pack("<IHHI", 0x10001, 0x300D, 0, size) + bytes(40)
            return 0x2001, head + bytes([len(units) // 2]) + units
        if code == 0x9489:  # objsync: scans the card, then the new files with data get handles
            self.scanned = b"".join(
                struct.pack("<20xI11sxIII", size, name.replace(".", "").encode(), 0x5000 + zlib.crc32(name.encode()) % 99, 7, 0)
                for name, size in [*self.card.values(), *self.unlisted]
            ) + struct.pack("<I", camempty.END)
            self._list([f for f in self.unlisted if f[1]])
            return 0x2001, b""
        if code == 0x100B:
            self.log.append(("delete", self.card.pop(params[0])[0]))
            return 0x2001, b""
        if code == 0x948A:  # nolimit with no session of ours: nothing stored; a firmware without it: 0x2005
            return (0x2005 if self.old_firmware else 0x2019), b""
        return 0x2005, b""

    def _ask(self) -> None:
        """The camera asks which button records, once its time has come."""
        if self.clock() >= self.asks_at:
            self.armed, self.asks_at = self.settings[48] == 44, math.inf

    def _list(self, files: list[tuple[str, int]]) -> None:
        """Give each of the unlisted ``files`` a handle."""
        for file in files:
            self.unlisted.remove(file)
            self.card[max(self.card, default=0) + 1] = file

    def replug(self) -> None:
        """The cable out and in: a new connection, whose list holds every file, and the camera on its USB screen."""
        self.ram.recording = False
        self.gui, self.switch = 0x6005, 0
        self._list(list(self.unlisted))

    def files(self) -> list[str]:
        """The names on the card, listed or not."""
        return sorted(name for name, _ in [*self.card.values(), *self.unlisted])

    def events(self) -> bytes:
        """No events."""
        return b""

    def new_session(self) -> None:
        """A new session takes the camera off "One Moment"."""
        self.log.append(("new session", ""))
        if self.gui == 0x6003:
            self.gui = 0x6005

    def close(self) -> None:
        """Nothing to give back."""
        self.log.append(("close", ""))
