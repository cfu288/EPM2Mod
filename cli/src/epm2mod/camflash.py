"""``epm2mod camera flash``: write a build's firmware into the camera over USB, and prove it with the label after.

The steps, each of which stops the flash before anything is written:

1. The image is Olympus's firmware or a camera-tested build (``known``), or it passes the start-up checks here, on
   this exact image (``startup_checks``): hookcheck, boot-test, update-path-test, and for a build that changes menus
   the menu comparison.
2. Over USB mode MTP, the camera runs a known build with the USB operations, and its battery holds (``check_camera``).
   It shows its USB screen (GUI state 0x6003 to 0x6005, ``camrecipes.require_pc_screen``), checked again just before
   the upload: an upload from live view after a webcam session went wrong on 2026-12-21.
3. The camera log gets a "before" row.

Then one of three routes, all without admin rights. When the running build answers GetFirmwareUpdateMode in USB mode
MTP, the write goes over MTP (``camrecipes.flash``) behind the screen gate (``screen_lit``): the command holds the
screen lock (``flashlock``), so the menu bar app and the webcam server send no backlight off; it sets Backlit LCD to
Hold (``hold_backlit``), switches the backlight on, and the owner confirms that the screen is lit. The owner presses ON/OFF twice when the update screen shows its end. Otherwise the card
route: when the running build writes card files over MTP (``camcard``), the camera writes the update file to its own
card; for an older build the command switches the camera to USB mode Storage over MTP and copies the update file to
the card as the card update does. Then the owner starts the update on the camera (``card_steps``) and plugs the camera
in again in MTP.
Last the command reads the label over MTP: it must be the build's. The camera log gets an "after" row.
"""

from __future__ import annotations

import contextlib
import datetime
import shlex
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from . import (
    camcard,
    camconnect,
    camera_steps,
    camlink,
    cammovie,
    camprim,
    camrecipes,
    cardio,
    flashlock,
)
from .builds import BuildDescription, all_descriptions
from .camlink import PtpTransport
from .camrecipes import Cam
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
from .stock import EPM2_V16, STOCK_FIRMWARE, read_stock

#: The battery level a write needs on battery power (%), as the stock card update asks for a full battery.
MIN_LEVEL = 80
#: The power source word on battery (camera 2026-12-07); a dummy battery on mains reads it too.
ON_BATTERY = 0x200
#: The longest wait for the camera after the write: the write, then the owner's two presses (s). The presses can
#: come hours later (camera 2026-12-23: the owner came back after more than 30 min), so the wait is a day.
BACK_WAIT = 86400.0
#: The longest wait for a USB mode after a switch (s).
SWITCH_WAIT = 60.0
#: The longest wait for the screen lock: a backlight send that holds it ends within its 10 s socket timeout.
LOCK_WAIT = 30.0
#: Backlit LCD (setting 161, seconds; 255 Hold). The stock timer switched the screen off 8 s after the flash lit it,
#: as the screen lock stops only a host's off (camera task 061, 2026-12-22); with Hold it stayed lit 15 min.
BACKLIT_LCD, HOLD = 161, 255
#: The owner's question before the write over MTP.
SCREEN_QUESTION = "Look at the camera: is its screen lit, so you can see the update and its end screen? Type y if it is"
#: The spec whose operations a build needs for this command: peek, live and shell over MTP (usb-tools).
USB_TOOLS = "usb-tools"
#: The plug-in in USB mode MTP (the camera's USB screen; with USB Mode at Storage there is none).
MTP_REPLUG = (
    "switch the camera off, plug the cable in, switch the camera on and choose MTP on its USB screen. If it "
    "connects as Storage with no USB screen, set MENU → SETUP → gears tab → U → USB Mode → Auto first"
)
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
    #: Mounts the camera's card after the switch to USB mode Storage; returns its top folder.
    card: Callable[[], Path]
    #: Ejects the card's disk, so the camera has its card again.
    eject: Callable[[Path], None]
    #: The camera log folder.
    log: Path
    say: Callable[[str], None] = print
    wait: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    #: The start-up checks of an image that is not known (``startup_checks``).
    checks: Callable[[RepoPaths, Image, Callable[[str], None]], None] = field(
        default=lambda data, image, say: startup_checks(data, image, say)
    )
    today: Callable[[], datetime.date] = field(
        default=lambda: datetime.datetime.now(datetime.timezone.utc).date()
    )
    #: The screen lock that the flash over MTP holds (``flashlock``).
    screen_lock: Path = field(default_factory=flashlock.lock_path)
    #: Asks the owner a yes or no question and waits for the answer: True only for yes (``ask_owner``).
    confirm: Callable[[str], bool] = field(default=lambda question: ask_owner(question))


def ask_owner(question: str, tty: str = "/dev/tty") -> bool:
    """Ask ``question`` on the terminal ``tty`` and wait with no time limit; return True only for y or yes. With no
    terminal, return False.

    The terminal, not stdin, answers: over ``--mac`` stdin is the image file. ssh -t gives the camera's side a
    terminal and carries each key typed on the sending side's terminal to it, so an operator who drives the command
    in a pseudo-terminal types y there after the question shows. Input typed before the question is dropped
    (``termios.tcflush``), so only an answer to this question counts. A terminal is not seekable, so it is opened
    once to read and once to write (``r+`` raises io.UnsupportedOperation).
    """
    try:
        with open(tty) as answer, open(tty, "w") as out:
            with contextlib.suppress(ImportError, OSError):
                import termios

                termios.tcflush(answer.fileno(), termios.TCIFLUSH)
            out.write(f"{question} [y/N] ")
            out.flush()
            return answer.readline().strip().lower() in ("y", "yes")
    except OSError:
        return False


@contextlib.contextmanager
def screen_lit(link: PtpTransport, host: Host) -> Iterator[camlink.ScreenLit]:
    """Hold the screen lock, switch the backlight on and get the owner's yes; yield the proof the write needs.

    The lock stays held until the block ends, so no backlight off goes while the camera updates
    (``flashlock``). This is the only place that makes a ``camlink.ScreenLit``, and a unit test fails otherwise.

    Raises:
        CheckError: another program held the lock, the camera did not switch the backlight on, or the owner did
            not answer yes; nothing was written.
        UnavailableError: the link failed.
    """
    with flashlock.hold(host.screen_lock, LOCK_WAIT, host.wait, host.clock):
        answer = camprim.backlight(link, 1)
        if "API_SUCCESS" not in answer:
            raise CheckError(
                f"the camera did not switch its backlight on ({answer.strip()!r}): nothing was written"
            )
        host.say("flash: the screen lock is held and the backlight is on")
        if not host.confirm(SCREEN_QUESTION):
            raise CheckError(
                "the owner did not confirm that the camera's screen is lit: nothing was written"
            )
        yield camlink.ScreenLit()


def hold_backlit(cam: Cam) -> tuple[int, int]:
    """Set Backlit LCD to Hold, stored and current, and return its (stored, current) values from before.

    Raises:
        SettingNotSet: a value read back differs; the values from before are written back.
        UnavailableError: the link failed.
    """
    saved = (
        camprim.get_setting(cam.link, BACKLIT_LCD, stored=True),
        camprim.get_setting(cam.link, BACKLIT_LCD, stored=False),
    )
    try:
        camrecipes.write_setting(cam, BACKLIT_LCD, HOLD)
    except BaseException:
        restore_backlit(cam, saved)  # the write may have gone half
        raise
    cam.say(
        f"flash: Backlit LCD (setting {BACKLIT_LCD}) set to Hold; it was {saved[0]} (stored), {saved[1]} (current)"
    )
    return saved


def restore_backlit(cam: Cam, saved: tuple[int, int]) -> None:
    """Write Backlit LCD back to ``saved``; on a failure, say the command that does it."""
    if not camrecipes.write_back(cam, BACKLIT_LCD, saved).ok:
        cam.say(restore_hint(saved))


def restore_hint(saved: tuple[int, int]) -> str:
    """The step that puts Backlit LCD back to ``saved`` by hand, once the camera is in USB mode MTP again."""
    stored, current = saved
    menu = "Hold" if stored == HOLD else f"{stored} s"
    return (
        f"flash: Backlit LCD may still be Hold, not {menu}. To put it back, with the camera in USB mode MTP: "
        f"printf 'send app Set_CameraUserInfo {BACKLIT_LCD} {stored}\\nsend app Set_CameraInfo {BACKLIT_LCD} "
        f"{current}\\n' > backlit.txt && epm2mod camera run backlit.txt (or on the camera: Custom Menu D, Backlit LCD, "
        f"{menu})"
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
    data: RepoPaths,
    image: Image,
    target: str,
    say: Callable[[str], None],
    confirm_only: bool = False,
) -> int:
    """Check ``image`` here (``startup_checks``, unless it is known), then send only the image over ssh to ``target``
    (``USER@HOST:DIR``, a checkout on the computer the camera is on) and run the camera's side of the flash there.
    ``confirm_only``: the camera's side only asks the screen question (``--confirm-only``), a test of the terminals.

    Returns:
        The exit status of the camera's side.

    Raises:
        UsageError: ``target`` is not ``USER@HOST:DIR``.
        CheckError: a start-up check failed; nothing was sent.
    """
    host, _, folder = target.partition(":")
    if not host or not folder:
        raise UsageError(f"--mac {target}: give USER@HOST:DIR")
    why = known(data).get(image.sha)
    if why is None:
        startup_checks(data, image, say)
    say(
        f"flash: {image.name} sha256 {image.sha}: {why or 'start-up checks passed'}; sending it to {host}"
    )
    # the image goes to a file there first: the camera's side asks the owner on its terminal (``ask_owner``), so
    # that ssh needs a terminal (-t), and the y typed on this side's terminal reaches it
    sent = subprocess.run(
        ["ssh", host, 'f=$(mktemp) && cat > "$f" && echo "$f"'],
        input=image.data,
        capture_output=True,
    )
    if sent.returncode:
        return sent.returncode
    file = shlex.quote(sent.stdout.decode().strip())
    remote = (
        f"cd {shlex.quote(folder)} && uv run --no-sync epm2mod camera flash {shlex.quote(image.name)} "
        f"--image-on-stdin {shlex.quote(image.label or 'none')}{' --confirm-only' if confirm_only else ''} < {file}; "
        f"s=$?; rm -f {file}; exit $s"
    )
    return subprocess.run(["ssh", "-t", host, remote]).returncode


def flash(data: RepoPaths, image: Image, host: Host, checked: bool = False) -> None:
    """Write ``image`` into the camera and prove it by its label; the steps are in this module's text. ``checked``:
    the computer that sent the image ran the start-up checks (``flash_on``).

    Raises:
        CheckError: a start-up check failed, or a check of the camera refused (exit status 5).
        FlashFailed: the camera refused a step before the write, or does not show its USB screen (exit status 6).
        UnavailableError: the camera did not come back, or runs another label after the write (exit status 6).
    """
    why = known(data).get(image.sha)
    if why is None and not checked:
        host.checks(data, image, host.say)
    host.say(
        f"flash: {image.name} sha256 {image.sha}: {why or 'start-up checks passed'}"
    )
    link = host.open_link("mtp")
    assert link is not None  # MTP opens without root everywhere
    # the screen lock, once taken, is held until the camera is back after its update
    with contextlib.ExitStack() as gate:
        _flash_link(data, image, host, link, gate)


def _flash_link(
    data: RepoPaths,
    image: Image,
    host: Host,
    link: PtpTransport,
    gate: contextlib.ExitStack,
) -> None:
    """The steps of ``flash`` from the open MTP link on; ``gate`` holds the screen lock until it closes."""
    try:
        before = check_camera(data, link, host.say)
        cam = Cam(link, host.say, host.wait, host.clock)
        camrecipes.require_pc_screen(link, host.say)
        over_mtp = camrecipes.firmup_registered(link)
        card_over_mtp = not over_mtp and camcard.can_write(link.peek)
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
            # Hold first: the stock timer would switch the screen off while the owner looks
            saved = hold_backlit(cam)
            try:
                lit = gate.enter_context(screen_lit(link, host))
                camrecipes.flash(cam, link, image.data, lit)
            except BaseException:
                restore_backlit(cam, saved)  # nothing written: the link still answers
                raise
        elif card_over_mtp:
            host.say(
                "flash: the card route over USB mode MTP: the camera writes the update file to its card"
            )
            with link.lock:
                camcard.write_file(link.wrap, cardio.FIRMWARE, image.data)
        else:
            host.say(
                "flash: the running build has no update operations in USB mode MTP: the card route"
            )
            camrecipes.open_session(cam)
            new = camrecipes.usb_switch(cam, "mtp", "storage", host.open_link)
            if new is not None:
                new.close()
    finally:
        # after the write or the switch the link is gone: the camera left USB
        with contextlib.suppress(UnavailableError, OSError):
            link.close()
    if over_mtp:
        try:
            camconnect.wait_usb("none", 30, host.products, host.wait, host.clock)
            host.say(f"flash: written; {PRESSES}")
            camconnect.wait_usb("any", BACK_WAIT, host.products, host.wait, host.clock)
            back = camconnect.open_when_ready(
                host.open_link, "mtp", BACK_WAIT, host.wait, host.clock
            )
        except BaseException:
            host.say(restore_hint(saved))
            raise
        try:
            restore_backlit(Cam(back, host.say, host.wait, host.clock), saved)
        finally:
            back.close()
    elif card_over_mtp:
        for number, step in enumerate(card_steps(image), 1):
            host.say(f"flash: owner step {number}: {step}")
        camconnect.wait_usb(
            "none", BACK_WAIT, host.products, host.wait, host.clock
        )  # the owner unplugs first
    else:
        _card_route(image, host)
    camconnect.wait_usb("mtp", BACK_WAIT, host.products, host.wait, host.clock)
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


def card_steps(image: Image) -> list[str]:
    """Return the owner's steps of the card route, after the update file is on the card in the camera: the card
    update, then the plug-in in USB mode MTP."""
    steps = {
        step.id: step.text
        for step in camera_steps.flash_steps(
            films=False, firmware=camera_steps.firmware_reads(image.label), art_shows=""
        )
    }
    return [
        "Unplug the USB cable. Leave the card in the camera.",
        steps["flash"],
        steps["wait"],
        steps["restart"],
        f"Then switch the camera off and plug it in again in USB mode MTP: {MTP_REPLUG}",
    ]


def _card_route(image: Image, host: Host) -> None:
    """Copy the update file to the card of the camera in USB mode Storage, eject the card's disk, and tell the owner to
    start the card update.

    Raises:
        CardError: the card did not mount, or has no room.
        CheckError: the card gives back other bytes than were written.
    """
    top = host.card()
    cardio.write(cardio.plan(top, {cardio.FIRMWARE: cardio.Content.of(image.data)}))
    host.say(f"flash: {cardio.FIRMWARE} written to the card and read back")
    host.eject(top)
    for number, step in enumerate(card_steps(image), 1):
        host.say(f"flash: owner step {number}: {step}")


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


def mount_card() -> Path:
    """Mount the camera's card once the system shows its disk after the switch to USB mode Storage, as the user; return
    its top folder.

    Raises:
        CheckError: the disk did not show within 30 s, or did not mount.
    """
    from . import lutcheck

    card = (
        lutcheck.DiskutilCard() if sys.platform == "darwin" else lutcheck.UdisksCard()
    )
    start = time.monotonic()
    while not card.present():
        if time.monotonic() - start > 30:
            raise CheckError(
                "the camera's card did not show on this computer in USB mode Storage"
            )
        time.sleep(0.5)
    return card.mount()


def known(data: RepoPaths) -> dict[str, str]:
    """Return the sha256 values that need no start-up checks: Olympus's firmware and the camera-tested builds of
    ``data`` (a description's ``sha256``, or its no-stabilizer variant's), each with what it is.
    """
    found = {stock.sha256: stock.file_name for stock in STOCK_FIRMWARE.values()}
    for description in all_descriptions(data):
        if description.sha256:
            found[description.sha256] = f"{description.name} (camera-tested)"
        variant = description.no_stabilizer
        if variant is not None and variant.sha256:
            found[variant.sha256] = f"{description.name}-no-stabilizer (camera-tested)"
    return found
