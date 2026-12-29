"""The camera's Python API: each thing a person does with the camera over USB is one method of ``Camera``.

Start here. The commands of ``epm2mod camera`` and the local app's server call these methods and only read arguments
and print results, so a method and its command have the same name.

For something that ``Camera`` does not do yet, call ``camrecipes`` or ``camprim`` with ``camera.cam`` or
``camera.link``. Add a method once a second caller needs it.

Example:
    >>> with Camera.connect(RepoPaths(Path("/path/to/epm2-tools"))) as camera:
    ...     print(camera.get(6).current)
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from . import (
    camcard,
    camconnect,
    camflash,
    camlink,
    cammovie,
    camprim,
    camrecipes,
    camrestore,
    camrun,
    scriptlab,
)
from .builds import with_label
from .camlink import NOT_SUPPORTED, StartError, Transport
from .catalogue import Locator
from .errors import Epm2ModError, NotFoundError, UnavailableError
from .eventlog import load_dictionary
from .paths import RepoPaths

#: USB Mode (setting 82): 4 MTP and 0 Storage connect with no selection screen at the next plug-in; 255 asks.
USB_MODES = {"mtp": 4, "storage": 0, "auto": 255}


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


class Camera:
    """An open camera. ``connect`` opens it; ``state`` and ``usb_switch`` open it themselves, because they also work
    when this computer cannot open a link."""

    def __init__(
        self, link: Transport, mode: str = "mtp", say: Callable[[str], None] = print
    ) -> None:
        """Use the open ``link`` in USB mode ``mode``; ``say`` gets the progress lines."""
        self.cam, self.mode = camrecipes.Cam(link, say=say), mode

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
    ) -> Iterator[Camera]:
        """Open the camera for a ``with`` block and close it when the block ends, on an error too.

        The arguments are those of ``camconnect.open_link``.

        Raises:
            UnavailableError: no camera in that mode, or no shell there on this computer.
        """
        mode, link = camconnect.open_link(data, mode, restart)
        camera = cls(link, mode, say)
        try:
            yield camera
        finally:
            # a link that is already gone (a pulled cable) raises on close: the camera ended the session
            with contextlib.suppress(UnavailableError, OSError):
                camera.link.close()

    @classmethod
    def state(cls, checkout: RepoPaths) -> State:
        """Return the USB mode from the bus, and over MTP the label, the GUI state and the battery, read by peek.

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
    def usb_switch(
        cls, data: Locator, mode: str, say: Callable[[str], None] = print
    ) -> int | None:
        """Write USB Mode, save it, restart the camera and reconnect in ``mode`` (``storage`` or ``mtp``).

        On macOS USB mode Storage has no shell without root, so the switch from Storage to MTP is the owner's plug-in
        with MTP chosen on the camera's USB screen: this says so, waits for it and reads USB Mode back.

        Returns:
            USB Mode as the camera read it back; None when only the USB bus confirms the mode.

        Raises:
            UnavailableError: no camera, or it did not save, restart or come back.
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
        """Return the firmware's build label ('' for none) and whether it has tethering. Changes nothing.

        Raises:
            UnavailableError: the link failed.
            PermissionError: the read is outside the ranges that may be read.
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
        """Return the Debug Log records in the camera's memory from the cursor ``since`` on, the next cursor and how
        many records are lost. Reads memory only: connect with ``restart=False`` to leave another client's session alone.

        ``build`` names the event dictionary; default: the build with the camera's label.

        Raises:
            NotFoundError: no such build, or no build has the camera's label.
            UnavailableError: the link failed.
        """
        if build is None:
            label = cammovie.firmware_label(self.link.peek)
            found = with_label(checkout, label) if label else []
            if not found:
                raise NotFoundError(
                    f"no build has the camera's label {label or '(none)'}: give --build"
                )
            build = found[0]
        words = load_dictionary(scriptlab.build_events(checkout, checkout.build(build)))
        return camrun.read_log(self.link, words, since)

    def battery(self) -> camrecipes.Battery:
        """Return the battery's level in % and its raw voltages."""
        self._open_session()
        return camrecipes.read_battery(self.cam)

    def get(self, info: int) -> Setting:
        """Return the setting with the id ``info``.

        Raises:
            Epm2ModError: the allow-list has no such id; nothing was read.
            UnavailableError: the link failed.
        """
        self._open_session()
        return self._read(info)

    def set(
        self, values: Mapping[int, int], dry_run: bool = False
    ) -> list[tuple[Setting, Setting]]:
        """Write each setting id's value as a menu change does, read it back, and return each setting before and after.

        Every id and value is checked before the first write. The camera saves the values when it switches off or
        restarts. ``dry_run``: read and check only.

        Raises:
            Epm2ModError: the allow-list refuses an id or a value; nothing was written.
            SettingNotSet: a value did not read back. ``say`` got the old values of what was written.
            UnavailableError: the link failed; ``say`` got them too.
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

    def can_set(self, setting: Setting) -> bool:
        """Return whether ``set`` can write these values on a later connection."""
        listed = self.link.guard.allow.values.get(setting.info, frozenset())
        return setting.current == setting.stored and setting.current in listed

    def restart(self) -> None:
        """Save the settings, restart the camera with the cable left in, and wait until it is back in the same USB mode.

        Raises:
            CameraStateError: USB Mode would not bring the camera back by itself, or the camera kept writing to the
                card (``CardBusy``); it was not restarted.
            UnavailableError: the camera did not save, restart or come back in time.
        """
        self._open_session()
        value = camprim.get_setting(self.link, camrecipes.USB_MODE, stored=True)
        if value != USB_MODES[self.mode]:
            raise camrecipes.CameraStateError(
                f"the camera would not come back in USB mode {self.mode} by itself",
                {"USB Mode": value},
                f"run 'epm2mod camera usb-mode {self.mode}', then restart again",
            )
        link = camrecipes.restart_camera(self.cam, self.mode, self._opener())
        if link is not None:
            self.cam.link = link

    def usb_mode(self, mode: str | None = None) -> tuple[str, int]:
        """Return the name (``USB_MODES``) and value of USB Mode, after writing ``mode`` when it is given. The camera
        uses it at the next plug-in.

        Raises:
            SettingNotSet: the value did not read back.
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
        """Return the camera's settings, counters, lens data and battery, with all that ``restore`` needs."""
        return camrestore.take(self.link, self.mode)

    def restore_plan(
        self, saved: Mapping[str, Any]
    ) -> list[tuple[camrestore.Change, str | None]]:
        """Return each value that ``restore`` would write, with the reason when it would leave it. Writes nothing.

        Raises:
            Epm2ModError: the snapshot is not of this camera with these settings.
        """
        now = camrestore.read(self.link, self.mode)
        camrestore.check_same(saved, now)
        held = camrestore.blocked(saved, now)
        changes = camrestore.changes(saved, now, self.link.guard.allow.names)
        return [(change, held.get(change.info or 0)) for change in changes]

    def restore(
        self, saved: Mapping[str, Any], states: Mapping[int, str]
    ) -> camrestore.Result:
        """Put the camera back to the snapshot ``saved``, save it in the camera and compare.

        ``states`` are the settings that the camera changes by itself (``camrestore.state_ids``).

        Raises:
            Epm2ModError: the snapshot is not of this camera with these settings; nothing was written.
            UnavailableError: the link failed or the camera did not save. Run the restore again.
        """
        return camrestore.restore(self.cam, saved, self.mode, states, self._opener())

    def write_card(self, files: Iterable[tuple[str, bytes]]) -> None:
        """Write each (card path, data) to the card in the camera, in USB mode MTP.

        Raises:
            UnavailableError: a build without card writes over USB, or a write failed.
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

    def _open_session(self) -> None:
        """Open our session without shooting: over MTP the shell answers only then."""
        if self.mode == "mtp":
            camrecipes.open_session(self.cam)

    def _opener(self) -> Callable[[str], camlink.PtpTransport | None]:
        """Return what opens the camera again after a restart, with the same allow-list."""
        allow = self.link.guard.allow
        return lambda usb: camlink.connect(allow, usb)
