"""The feature checks' camera (featurelab.Lab) on a real E-PM2 over the cable: the same menus, keys and reads.

``CameraLab`` is ``epm2mod.camera.Camera`` with the requests of ``Lab``, so a camera case uses the helpers of the emulator
cases (``menu``, ``mode``, ``key``, ``holds``). No step waits a guessed time: ``Camera.press`` waits until the screen or
the menu's data change, and then until they stay the same for two reads. A check waits for a key's other effects
(``until``, ``eventually``). ``featurelab.LabLink`` puts the same code on the firmware in the emulator, where the cases are
rehearsed.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from featurelab import Lab, LabStopped

from epm2mod import cammovie, camprim, camrecipes, camrestore
from epm2mod.camera import MOVIE_FUNCTION, QUICK, Camera
from epm2mod.camlink import Transport


class CameraLab(Camera, Lab):
    """A camera on ``link``, in live view with our session open."""

    def __init__(
        self,
        link: Transport,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Use the open link; ``wait`` and ``clock`` are the camera's time (the emulator's in a rehearsal)."""
        cam = camrecipes.Cam(link, lambda _: None, wait, clock)
        super().__init__(cam, shooting=True)
        self.measured: list[str] = []
        self.replaced_all = False  #: this case may change any setting: see ``mode``

    def __exit__(self, *_: object) -> None:
        """The link is its owner's."""

    def log_link(self) -> Transport:
        """The camera's own link."""
        return self.link

    def wait(self, seconds: float) -> None:
        """Let the camera run."""
        self.cam.wait(seconds)

    def ask(self, op: str, **args: Any) -> Any:
        """The requests of lab-serve.mjs that a camera can answer and that ``Lab`` has no method for."""
        if op == "gui":
            return self.gui()
        if op == "peek":
            return list(self.peek(args["at"], args["n"]))
        if op == "get":  # one read: ``Camera.get`` reads the stored value too
            return camprim.get_setting(self.link, args["id"], stored=False)
        if op == "put":
            return self.put(args["values"])
        if op == "tag":
            at, size = self._where(args["tag"])
            return int.from_bytes(self.peek(at, size), "little")
        if op == "lens":
            return None  # the camera has a real one
        if op == "run":
            return self.wait(args["ms"] / 1000)
        raise LabStopped(f"{op}: only the emulator can do this")

    def put(self, values: Mapping[int, int]) -> None:
        """Write settings, current and stored, with no reading back. ``Camera.set`` reads each and takes seconds; the
        case's restore writes the old values back."""
        for info, value in values.items():
            if info in camrestore.FLAGS:
                self._granted([f"app Set_CameraInfo {info} {value}"])
                continue
            for column in (False, True)[: 1 + (info <= camrestore.LAST_STORED)]:
                camprim.set_setting(self.link, info, value, column)
        if MOVIE_FUNCTION in values and self.gui() in cammovie.RECORD_STATES:
            # The camera asks which button records when live view opens. Without this, a press on Myset1 also starts
            # a movie (camera task 104, probes B and G). After the menu it asks by itself (probe H).
            camprim.live(self.link, 1)
            self.wait(cammovie.REARM)

    def mode(self, name: str) -> None:
        """As ``Camera.mode``. iAUTO, ART, SCN and movie mode bring settings of their own, as a Myset does."""
        self.replaced_all |= name not in ("P", "A", "S", "M")
        super().mode(name)

    def save_myset(self, n: int, values: Mapping[int, int]) -> None:
        """As ``Camera.save_myset``. The case's restore writes the old values back."""
        self.replaced_all = True
        super().save_myset(n, values)

    def table(self) -> dict[int, list[int]]:
        """Every setting, as ``Lab.table``."""
        answer = camprim.app_tool_getmodeinfo(self.link)
        rows = [x[2:].split(",") for x in answer.split() if x.startswith("@D")]
        return {int(r[0]): [int(v) for v in r[1:5]] for r in rows}

    def key(self, names: str, after: int = 400) -> None:
        """Press and release each key, wait for ``after`` ms, and then until the camera shows the same screen twice."""
        for name in names.split():
            self._key(name, lambda _: self.wait(max(QUICK, after / 1000)))

    def restart(self, *_: Any, **__: Any) -> None:
        """No camera case switches the camera off."""
        raise LabStopped("restart: only the emulator can do this")
