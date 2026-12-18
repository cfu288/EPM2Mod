"""``epm2mod camera flash``: write a build's firmware into the camera over USB, and prove it with the label after.

The steps, each of which stops the flash before anything is written:

1. The image is Olympus's firmware or a camera-tested build (``flashgate.known``), or it passes the start-up checks
   here, on this exact image (``startup_checks``): hookcheck, boot-test, update-path-test, and for a build that
   changes menus the menu comparison.
2. The root entry writes known images only, so a candidate goes over USB mode MTP or, where this process has the
   Storage shell itself, over Storage.
3. Over USB mode MTP, the camera runs a known build with the USB operations, and its battery holds (``check_camera``).
4. The camera log gets a "before" row.

Then the write itself (``camrecipes.flash``, one recipe): in USB mode MTP when the running build has the firmware
update operations there; otherwise in USB mode Storage, which on macOS without root is the root entry's
(``flashgate.ENTRY``), fed the image on stdin. The camera leaves USB, the owner presses ON/OFF twice, and the command
waits for the camera, brings it back to MTP and reads the label: it must be the build's. The camera log gets an
"after" row with the result.
"""

from __future__ import annotations

import contextlib
import datetime
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from . import camconnect, camlink, cammovie, camrecipes, flashgate
from .builds import BuildDescription, all_descriptions
from .camlink import PtpTransport
from .camrecipes import Cam, FlashFailed
from .errors import (
    CheckError,
    Epm2ModError,
    NotFoundError,
    UnavailableError,
    UsageError,
)
from .hashing import sha256_bytes
from .paths import RepoPaths
from .pipeline import image_path
from .stock import EPM2_V16, read_stock

#: The battery level a write needs on battery power (%), as the stock card update asks for a full battery.
MIN_LEVEL = 80
#: The power source word on battery (camera 2026-12-07); a dummy battery on mains reads it too.
ON_BATTERY = 0x200
#: The longest wait for the camera after the write: the write, then the owner's two presses (s).
BACK_WAIT = 1800.0
#: The longest wait for a USB mode after a switch (s).
SWITCH_WAIT = 60.0
#: The spec whose operations a build needs for this command: peek, live and shell over MTP (usb-tools).
USB_TOOLS = "usb-tools"
#: The owner's step after the write.
PRESSES = (
    "when the camera's screen shows that the update ended, press ON/OFF (the camera switches off), "
    "then press ON/OFF again"
)


@dataclass(frozen=True)
class Image:
    """A firmware image to write: its name, bytes, sha256 and the label the camera shows when it runs it."""

    name: str
    data: bytes
    label: str | None
    description: BuildDescription | None = None

    @property
    def sha(self) -> str:
        """The image's sha256."""
        return sha256_bytes(self.data)


@dataclass
class Host:
    """What the flash does outside the camera link; tests replace each part."""

    #: Opens a link in a USB mode, or returns None where this computer has no shell in it (Storage on macOS).
    open_link: Callable[[str], PtpTransport | None]
    #: The product ids of the Olympus devices on the bus.
    products: Callable[[], list[int]]
    #: Runs the root entry with arguments and stdin; returns its exit status.
    root: Callable[[list[str], bytes], int]
    #: Unmounts the card's disk after the switch to USB mode Storage.
    eject: Callable[[], None]
    #: Whether this process opens USB mode Storage itself (Linux, or root).
    storage_shell: bool
    #: The camera log folder.
    log: Path
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    #: The start-up checks of an image that is not known (``startup_checks``).
    checks: Callable[[RepoPaths, Image, Callable[[str], None]], None] = field(
        default=lambda data, image, say: startup_checks(data, image, say)
    )
    #: Whether the root entry is installed (macOS without root needs it for Storage).
    root_ready: Callable[[], bool] = lambda: flashgate.ENTRY.exists()
    today: Callable[[], datetime.date] = field(
        default=lambda: datetime.datetime.now(datetime.timezone.utc).date()
    )


def resolve(data: RepoPaths, build: str | None, no_stabilizer: bool) -> Image:
    """Return the image of the build ``build`` (its no-stabilizer variant with ``no_stabilizer``) that ``build make``
    wrote, or Olympus's firmware for None.

    Raises:
        NotFoundError: no such build, or its image is not made yet.
        CheckError: the build has no label, so the flash could not be proved.
    """
    if build is None:
        return Image(EPM2_V16.file_name, read_stock(data, EPM2_V16), None)
    description = data.build(build)
    if no_stabilizer:
        description = description.with_no_stabilizer()
    if description.label is None:
        raise CheckError(
            f"the build {build} has no label, so the camera could not show that the flash took"
        )
    path = image_path(data, description.name)
    if not path.is_file():
        raise NotFoundError(
            f"{path} is not made yet: epm2mod build make {build}"
            + (" --disable-ibis" if no_stabilizer else "")
        )
    return Image(description.name, path.read_bytes(), description.label, description)


#: Where ``startup_checks`` keeps the sha256 of each image that passed, so an identical image is not checked again.
PASSED = Path("build") / "emu" / "out" / "flash-checks"


def startup_checks(data: RepoPaths, image: Image, say: Callable[[str], None]) -> None:
    """Run the start-up checks on ``image``, the file that ``build make`` wrote, and refuse it on any failure.

    The checks: the image is what its specs make now; the free-space and load-order check; hookcheck on the build's
    specs in order; boot-test with the description's declared differences and update-path-test in the emulator; and,
    for a build that changes menus (``menu_differs``), the menu comparison. A pass is kept under ``PASSED`` by its
    sha256, so the same image is not checked twice.

    Raises:
        CheckError: a check failed or could not run (no emulator: ``epm2mod repo init``); nothing was sent.
    """
    from .pipeline import build_image, check_free_space, check_in_emulator, load_specs

    description = image.description
    if description is None:
        raise CheckError(
            f"{image.name} is not a build: only a build's image can be checked"
        )
    passed = data.root / PASSED / image.sha
    if passed.is_file():
        say(
            f"flash: the start-up checks passed on this image before ({passed.read_text().strip()})"
        )
        return
    try:
        stock = read_stock(data, description.stock_firmware)
        _, digest = build_image(description, load_specs(data, description), stock)
        if digest != image.sha:
            raise CheckError(
                f"{image.name} is not what its specs make now: make it again with epm2mod build make"
            )
        lines = [check_free_space(data, description)]
        hookcheck = subprocess.run(
            [
                sys.executable,
                str(data.location("hookcheck_tool")),
                *description.specs,
            ],
            cwd=data.root,
            capture_output=True,
            text=True,
        )
        if hookcheck.returncode:
            raise CheckError(
                f"hookcheck failed: {(hookcheck.stdout + hookcheck.stderr).strip()}"
            )
        lines.append(
            f"hookcheck: {hookcheck.stdout.strip().splitlines()[-1:] or 'pass'}"
        )
        lines += check_in_emulator(
            data, image_path(data, image.name), description.boot_differs
        )
        if description.menu_differs is not None:
            base = image.name.removesuffix("-no-stabilizer")
            menus = subprocess.run(
                [str(data.location("menu_check_tool")), "flash", base],
                cwd=data.root,
                capture_output=True,
                text=True,
            )
            if menus.returncode:
                raise CheckError(
                    f"the menu comparison failed: {menus.stdout[-2000:]}{menus.stderr[-2000:]}"
                )
            lines.append("menu comparison: pass")
    except Epm2ModError as error:
        if isinstance(error, CheckError):
            raise
        raise CheckError(f"a start-up check failed or could not run: {error}") from None
    for line in lines:
        say(f"flash: {line}")
    passed.parent.mkdir(parents=True, exist_ok=True)
    passed.write_text(
        f"{image.name} {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC\n"
    )


def check_camera(
    data: RepoPaths, link: PtpTransport, say: Callable[[str], None]
) -> str:
    """Return the running label after the checks before a write, read over USB mode MTP by peek.

    Raises:
        CheckError: the camera runs a firmware with no known label, a build without the USB operations, or is on
            battery below ``MIN_LEVEL`` %.
    """
    label = cammovie.firmware_label(link.peek)
    running = [d for d in all_descriptions(data) if label and d.label == label]
    if not running:
        raise CheckError(f"the camera runs no known build (label {label})")
    if not any(USB_TOOLS in spec for d in running for spec in d.specs):
        names = ", ".join(d.name for d in running)
        raise CheckError(
            f"the camera runs {names}, which has no USB operations: update it from the card"
        )
    power = camrecipes.read_power(Cam(link))
    if power.source == ON_BATTERY and power.level < MIN_LEVEL:
        raise CheckError(
            f"the battery is at {power.level} %: a write needs {MIN_LEVEL} % or mains power"
        )
    say(f"flash: the camera runs label {label}, battery {power.level} %")
    return str(label)


def log_row(host: Host, image: Image, build: str, result: str) -> None:
    """Add a row to the camera log file of today and this image (the date, the image's name and ``-usb``)."""
    day = host.today().isoformat()
    path = (host.log / f"{day}-{image.name}-usb").with_suffix(".md")
    if not path.exists():
        path.write_text(
            f"# {day}: {image.name}, written over USB with epm2mod camera flash\n\n"
            "| Date (UTC) | Build | sha256 | Result |\n|---|---|---|---|\n"
        )
    with path.open("a") as out:
        out.write(f"| {day} | {build} | `{image.sha}` | {result} |\n")


def flash_on(
    data: RepoPaths, image: Image, target: str, say: Callable[[str], None]
) -> int:
    """Check ``image`` here (``startup_checks``, unless it is known), then send only the image over ssh to ``target``
    (``USER@HOST:DIR``, a checkout on the computer the camera is on) and run the camera's side of the flash there.

    Returns:
        The exit status of the camera's side.

    Raises:
        UsageError: ``target`` is not ``USER@HOST:DIR``.
        CheckError: a start-up check failed; nothing was sent.
    """
    host, _, folder = target.partition(":")
    if not host or not folder:
        raise UsageError(f"--mac {target}: give USER@HOST:DIR")
    why = flashgate.known(data).get(image.sha)
    if why is None:
        startup_checks(data, image, say)
    say(
        f"flash: {image.name} sha256 {image.sha}: {why or 'start-up checks passed'}; sending it to {host}"
    )
    remote = (
        f"cd {shlex.quote(folder)} && uv run --no-sync epm2mod camera flash {shlex.quote(image.name)} "
        f"--image-on-stdin {shlex.quote(image.label or 'none')}"
    )
    return subprocess.run(["ssh", host, remote], input=image.data).returncode


def flash(data: RepoPaths, image: Image, host: Host, checked: bool = False) -> None:
    """Write ``image`` into the camera and prove it by its label; the steps are in this module's text. ``checked``:
    the computer that sent the image ran the start-up checks (``flash_on``).

    Raises:
        CheckError: a start-up check failed, or a check of the camera refused (exit status 5).
        FlashFailed: the camera refused a step before the write, or the root entry failed (exit status 6).
        UnavailableError: the camera did not come back, or runs another label after the write (exit status 6).
    """
    why = flashgate.known(data).get(image.sha)
    if why is None and not checked:
        host.checks(data, image, host.say)
    host.say(
        f"flash: {image.name} sha256 {image.sha}: {why or 'start-up checks passed'}"
    )
    link = host.open_link("mtp")
    assert link is not None  # MTP opens without root everywhere
    try:
        before = check_camera(data, link, host.say)
        cam = Cam(link, host.say, host.wait, host.clock)
        over_mtp = camrecipes.firmup_registered(link)
        if not over_mtp and not host.storage_shell and why is None:
            raise CheckError(
                "the running build has no update operations in USB mode MTP, and the root entry writes only "
                "Olympus's firmware and camera-tested builds: flash this candidate from a build that has them"
            )
        if not over_mtp and not host.storage_shell and not host.root_ready():
            # without the root entry the camera would stay in Storage with no way back but a replug
            raise UnavailableError(
                f"the running build has no update operations in USB mode MTP, and there is no root entry at "
                f"{flashgate.ENTRY} for Storage: install it as the root entry guide of the developer documents says"
            )
        log_row(
            host,
            image,
            f"{image.name}, over USB from label {before}",
            "Candidate, not flashed.",
        )
        if over_mtp:
            host.say(
                "flash: the running build has the update operations in USB mode MTP"
            )
            camrecipes.flash(cam, link, image.data)
        else:
            camrecipes.open_session(cam)
            new = camrecipes.usb_switch(cam, "mtp", "storage", host.open_link)
            _write_in_storage(new, image, host)
    finally:
        # after the write or the switch the link is gone: the camera left USB
        with contextlib.suppress(UnavailableError, OSError):
            link.close()
    camconnect.wait_usb("none", 30, host.products, host.wait, host.clock)
    host.say(f"flash: written; {PRESSES}")
    mode = camconnect.wait_usb("any", BACK_WAIT, host.products, host.wait, host.clock)
    if mode == "storage":
        _storage_to_mtp(host)
    after = _label(host)
    if after != image.label:
        log_row(host, image, image.name, f"Not proved: the camera reads label {after}")
        raise UnavailableError(
            f"the camera came back with label {after}, not {image.label}: the flash did not take"
        )
    log_row(
        host, image, image.name, f"Flashed over USB; the camera reads label {after}"
    )
    host.say(f"flash: done; the camera runs {image.name} (label {after})")


def _write_in_storage(link: camlink.Transport | None, image: Image, host: Host) -> None:
    """Write in USB mode Storage: here when this process has the shell there, else through the root entry."""
    if link is not None:
        try:
            camrecipes.flash(
                Cam(link, host.say, host.wait, host.clock),
                cast(camrecipes.FirmupLink, link),
                image.data,
            )
        finally:
            link.close()
        return
    host.eject()
    status = host.root(["flash"], image.data)
    if status:
        raise FlashFailed(
            f"the root entry stopped with exit status {status}: its message is above"
        )


def _storage_to_mtp(host: Host) -> None:
    """Bring the camera back from USB mode Storage to MTP after the write."""
    if host.storage_shell:
        link = host.open_link("storage")
        assert link is not None
        new = camrecipes.usb_switch(
            Cam(link, host.say, host.wait, host.clock), "storage", "mtp", host.open_link
        )
        if new is not None:
            new.close()
        return
    status = host.root(["usb-switch", "mtp"], b"")
    if status:
        raise UnavailableError(
            f"the root entry did not switch the camera to MTP (exit status {status})"
        )
    camconnect.wait_usb("mtp", SWITCH_WAIT, host.products, host.wait, host.clock)


def _label(host: Host) -> str | None:
    """Read the running label over USB mode MTP; None for Olympus's firmware, which has no peek."""
    link = camconnect.open_when_ready(
        host.open_link, "mtp", SWITCH_WAIT, host.wait, host.clock
    )
    try:
        return cammovie.firmware_label(link.peek)
    except camlink.StartError:
        return None
    finally:
        link.close()


def run_root(argv: list[str], stdin: bytes) -> int:
    """Run the root entry with ``sudo -n`` (no password prompt: the sudoers lines allow exactly these commands)."""
    if not flashgate.ENTRY.exists():
        raise UnavailableError(
            f"no root entry at {flashgate.ENTRY}: install it as the root entry guide of the developer documents says"
        )
    return subprocess.run(
        ["/usr/bin/sudo", "-n", str(flashgate.ENTRY), *argv], input=stdin
    ).returncode


def run_root_output(argv: list[str]) -> tuple[int, str]:
    """Run the root entry as ``run_root`` does, with no stdin; return its exit status and its stdout (its stderr goes
    to this process's)."""
    if not flashgate.ENTRY.exists():
        raise UnavailableError(
            f"no root entry at {flashgate.ENTRY}: install it as the root entry guide of the developer documents says"
        )
    done = subprocess.run(
        ["/usr/bin/sudo", "-n", str(flashgate.ENTRY), *argv],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
    )
    return done.returncode, done.stdout


def eject_card() -> None:
    """Unmount the camera's card disk once the system shows it after the switch to Storage (a mounted disk makes
    OpenSession answer 0xA000); nothing when it does not show within 20 s."""
    from . import lutcheck

    card = (
        lutcheck.DiskutilCard() if sys.platform == "darwin" else lutcheck.UdisksCard()
    )
    start = time.monotonic()
    while not card.present():
        if time.monotonic() - start > 20:
            return
        time.sleep(0.5)
    card.unmount()
