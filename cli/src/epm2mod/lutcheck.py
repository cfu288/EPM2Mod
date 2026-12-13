"""``epm2mod lut camera-check``: develop the test RAW on the camera with fitted LUTs, and score camera against model.

With the camera on the cable in USB mode Storage, ``run`` copies the test RAW, a card script and a look pack of up to
12 fits to the mounted card and starts the script over the camera's shell. The script loads the pack and develops the
RAW with RAW Data Edit → ART BKT (13 JPEGs: Natural, then ART 1 to 12). ``run`` reads the JPEGs from the card and
leaves the card and the settings as they were. ``score`` reads
each JPEG patch by patch (``testraw``) and compares, per colour group of the website (``lutfit.GROUPS``):

- camera against model: the camera's colours against the fitter's prediction for the same patches. A group over its
  limit (the 95th percentile that the model's accuracy file measured, manifest key ``lut_accuracy``) fails the
  check and is named.
- camera against LUT: the camera's colours against the LUT applied to this run's Natural JPEG (shown, not limited).

The Natural JPEG must match the reading the model data was made from (mean ΔE2000 at most ``NATURAL_LIMIT``), else
the white balance or the exposure differs and the check stops. Needs numpy and Pillow (the ``looks`` extra).
"""

from __future__ import annotations

import hashlib
import re
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from . import camlink, camprim, camrecipes, camscript, camshell, lutfit, testraw
from .errors import UnavailableError
from .looks import lookfile, lookpack

#: The JPEGs one development writes: Natural, then ART 1 to 12.
JPEGS = 13
#: White Balance Sunny (setting 9 = 1: the runner-2 Myset test read it back after a Myset with WB Sunny), the white
#: balance of the model data's reading (5300 K).
WB, SUNNY = camprim.InfoId(9), 1
#: The settings that the card script and the check change; the check writes each back at the end.
CHANGED = tuple(
    camprim.InfoId(i)
    for i in (9, 43, 82, 111, 363, 406, *range(414, 425), 469, 527, 447, 448, 449)
)
#: How long the card may take to mount once the camera is back.
MOUNT_WAIT = 60.0
#: How long each half of the power cycle may take: the cable pulled, then the run done and the camera back.
CYCLE_WAIT = 600.0
#: The hand steps of the power cycle that the card runner's armed run needs (camera 2026-12-08).
POWER_CYCLE = (
    "Pull the cable: the camera switches off. Press ON/OFF and keep your hands off the camera. "
    "When it has focused three times in a row, or after 5 minutes, press ON/OFF to switch it off. "
    "Plug the cable back in and press nothing."
)
#: The hand step that brings the card back without a run: macOS drops the camera's disk once its card is unmounted,
#: until the cable is plugged in again (camera 2026-12-13).
REPLUG = "Replug the camera: pull the cable and plug it back in."
#: The most mean ΔE2000 between this run's Natural JPEG and the reading of the model data.
NATURAL_LIMIT = 1.0
#: The modules whose camera behaviour a pass shows (the evidence lines of the camera log's README).
CHECKED_MODULES = ("camlink", "camrecipes", "lutcheck", "lutfit", "testraw")

Fit = Mapping[str, Any]
#: The fitted test LUTs (manifest key ``lut_check_fits``), in ART order 1 to 12: each fit file's stem is its LUT's.
TEST_FITS = (
    "dimmed-white",
    "pink-highlights",
    "bright-desaturating",
    "velvia-like",
    "identity",
    "dimmed-white_F-Log2C",
    "teal-orange",
    "cross-process",
    "split-tone",
    "vivid",
    "faded-matte",
    "hue-rotate-20",
)


class CheckError(UnavailableError):
    """The camera check cannot go on: the card, the camera's answer or the Natural JPEG is not as it must be."""


@dataclass(frozen=True)
class Slot:
    """One fitted LUT in the look pack.

    Attributes:
        art: its ART entry, 1 to 12.
        name: its name on the camera.
        fit: the fit (``lutfit.fit_lut`` or a fit file's arrays).
        cube: the LUT as the fit read it (``lutfit.read_lut``), for camera against LUT.
    """

    art: int
    name: str
    fit: Fit
    cube: Any


@dataclass(frozen=True)
class Region:
    """One colour group of one slot.

    Attributes:
        id: the group's id (``lutfit.GROUPS``).
        label: its name on the website.
        n: how many test patches it holds.
        camera_model: the mean ΔE2000 of the camera against the model.
        limit: the most that ``camera_model`` may be.
        camera_lut: the mean ΔE2000 of the camera against the LUT.
        over: True if ``camera_model`` is over ``limit``.
    """

    id: str
    label: str
    n: int
    camera_model: float
    limit: float
    camera_lut: float
    over: bool


@dataclass(frozen=True)
class SlotResult:
    """The result of one slot: its regions, and the labels of those over their limit."""

    art: int
    name: str
    regions: tuple[Region, ...]
    failed: tuple[str, ...]


@dataclass(frozen=True)
class CheckResult:
    """The result of a camera check.

    Attributes:
        natural: the mean ΔE2000 of this run's Natural JPEG against the model data's reading.
        slots: each slot's result.
        passed: True if no region of any slot is over its limit.
    """

    natural: float
    slots: tuple[SlotResult, ...]
    passed: bool

    def to_json(self) -> dict[str, Any]:
        """Return the result as a ``--json`` document's values."""
        return asdict(self)


def stages(fit: Fit) -> dict[str, Any]:
    """Return the colour stages of a fit, from ``lutfit.fit_lut`` or a fit file."""
    if "cb" in fit:
        return {k: fit[k] for k in ("G", "gain", "S", "H", "P", "cb", "cr")}
    cb, cr = np.asarray(fit["Cb"]), np.asarray(fit["Cr"])
    return {
        "G": np.asarray(fit["G"], float),
        "gain": int(fit["gain"]),
        "S": [float(v) for v in fit["S"]],
        "H": [float(v) for v in fit["H"]],
        "P": [float(v) for v in np.asarray(fit["P"]).ravel()],
        "cb": {
            "x": cb[0].tolist(),
            "y": cb[1].tolist(),
            "s": np.asarray(fit["Cb_slope17"]).tolist(),
        },
        "cr": {
            "x": cr[0].tolist(),
            "y": cr[1].tolist(),
            "s": np.asarray(fit["Cr_slope17"]).tolist(),
        },
    }


def predict(fit: Fit, model: dict[str, Any], tables: dict[str, list[int]]) -> Any:
    """Return the model's 8-bit RGB of each patch of the model data for a fit."""
    m = lutfit.load_model(model, tables)
    st = stages(fit)
    u = np.array(model["patches"]["u"], float).reshape(-1, 3)
    pre = lutfit.render_pre(
        m,
        st["G"],
        st["gain"] * m["satPerGain"],
        st["S"],
        st["H"],
        st["P"],
        u[:, 0],
        u[:, 1],
        u[:, 2],
    )
    r, g, b = lutfit.chroma_stored(pre[0], pre[1], pre[2], st["cb"], st["cr"])
    return np.clip(np.stack([r, g, b], 1), 0, 255)


def _lab(rgb: Any) -> Any:
    """Return CIELAB of 8-bit RGB rows (NaN rows stay NaN)."""
    return np.stack(lutfit.srgb_to_lab(rgb[:, 0], rgb[:, 1], rgb[:, 2]), 1)


def _de(a: Any, b: Any) -> Any:
    """Return ΔE2000 between Lab rows."""
    return lutfit.de2000(a[:, 0], a[:, 1], a[:, 2], b[:, 0], b[:, 1], b[:, 2])


def _limits(accuracy: dict[str, Any]) -> dict[str, float]:
    """Return each group's limit: the 95th percentile of camera against model that the accuracy file measured."""
    held = float(accuracy["heldout"]["p95"])
    return {
        g: float((accuracy["groups"].get(g) or {}).get("p95", held))
        for g, _, _ in lutfit.GROUPS
    }


def score(
    jpegs: Sequence[bytes],
    slots: Sequence[Slot],
    layout: testraw.Layout,
    model: dict[str, Any],
    tables: dict[str, list[int]],
    accuracy: dict[str, Any],
) -> CheckResult:
    """Score the JPEGs of one development (Natural, then ART 1 to 12) against the model and the LUTs.

    Raises:
        CheckError: when the Natural JPEG differs from the model data's reading by more than ``NATURAL_LIMIT``.
        testraw.NotTestRaw: when a JPEG is not the test RAW's.
    """
    kind = model["patches"]["kind"]
    natural = testraw.read(jpegs[0], layout)[layout.model]
    reference = np.array(model["patches"]["jpg"], float).reshape(-1, 3)
    shift = _de(_lab(natural), _lab(reference))
    natural_de = float(np.nanmean(shift))
    if not natural_de <= NATURAL_LIMIT:
        raise CheckError(
            f"the Natural JPEG differs from the model's reading by {natural_de:.2f} (most {NATURAL_LIMIT}): set "
            "the white balance and the exposure as for the reading, then run the check again"
        )
    limits = _limits(accuracy)
    results = []
    for slot in slots:
        camera = testraw.read(jpegs[slot.art], layout)[layout.model]
        cam_lab = _lab(camera)
        target = lutfit.target_lab(slot.cube, np.nan_to_num(natural, nan=0.0))
        unread = ~np.isfinite(natural).all(
            1
        )  # a patch without its Natural colour has no LUT target
        to_model = _de(cam_lab, _lab(predict(slot.fit, model, tables)))
        to_lut = _de(cam_lab, target)
        to_model[unread] = to_lut[unread] = np.nan
        by_model = lutfit.score(target, kind, to_model)
        by_lut = {
            g["id"]: g["mean"] for g in lutfit.score(target, kind, to_lut)["groups"]
        }
        regions = tuple(
            Region(
                g["id"],
                g["label"],
                g["n"],
                g["mean"],
                limits[g["id"]],
                by_lut.get(g["id"], float("nan")),
                g["mean"] > limits[g["id"]],
            )
            for g in by_model["groups"]
        )
        results.append(
            SlotResult(
                slot.art, slot.name, regions, tuple(r.label for r in regions if r.over)
            )
        )
    return CheckResult(natural_de, tuple(results), not any(r.failed for r in results))


def test_slots(luts: Path, fits: Path) -> list[Slot]:
    """Return the slots of the fitted test LUTs: the fit files in ``fits``, their LUTs in ``luts``."""
    slots = []
    for art, stem in enumerate(TEST_FITS, 1):
        with np.load(fits / f"{stem}.npz") as data:
            fit = {k: data[k] for k in data.files}
        cube = lutfit.read_lut(f"{stem}.cube", (luts / f"{stem}.cube").read_text())[0]
        name = stem.replace("-", " ").replace("_", " ")[:16]
        slots.append(Slot(art, name, fit, cube))
    return slots


def pack(slots: Sequence[Slot]) -> bytes:
    """Return the look pack of the slots, each in its ART entry."""
    looks = []
    for slot in slots:
        arrays = {k: np.asarray(v) for k, v in _saved(slot.fit).items()}
        looks.append(
            lookpack.look_of_fit(
                arrays, lookfile.MENU_ENTRIES[slot.art - 1], slot.name, slot.name
            )
        )
    return lookfile.pack(looks)


def _saved(fit: Fit) -> dict[str, Any]:
    """Return a fit as a fit file holds it."""
    if "Cb" in fit:
        return dict(fit)
    cb, cr = fit["cb"], fit["cr"]
    return {
        "G": fit["G"],
        "gain": fit["gain"],
        "S": np.array(fit["S"]),
        "H": np.array(fit["H"]),
        "A": np.array(fit["A"]).reshape(3, 3),
        "P": np.array(fit["P"]).reshape(3, 3),
        "Cb": np.array([cb["x"], cb["y"], cb["s"][:16]]),
        "Cb_slope17": np.array(cb["s"]),
        "Cr": np.array([cr["x"], cr["y"], cr["s"][:16]]),
        "Cr_slope17": np.array(cr["s"]),
    }


def card_script(source: str, build: str, seed: int, form: camscript.Format) -> bytes:
    """Return the card script (EPM2CMD.BIN) of the check for a build: the source with its build, compiled and stamped."""
    text = source.replace("\nbuild    BUILD\n", f"\nbuild    {build}\n")
    data, _ = camscript.compile_test(camscript.parse(text, form), seed, form)
    return data


#: The test RAW's name on the card: the last picture of the card's last picture folder, so playback opens on it.
CHECK_RAW = "LUTC9999.ORF"
LOOK_PACK, CARD_SCRIPT = "EPM2LOOK.BIN", "EPM2CMD.BIN"


class Card(Protocol):
    """The camera's card as a folder of this computer while the camera is in USB mode Storage."""

    def mount(self) -> Path:
        """Mount the card and return its top folder."""

    def unmount(self) -> None:
        """Unmount the card, so the camera's shell can open."""

    def present(self) -> bool:
        """Return whether the camera's disk is connected to this computer (mounted or not)."""


class UdisksCard:
    """The camera's card on Linux, mounted with udisksctl (no root): the FAT partition of the camera's disk."""

    def __init__(self, device: str | None = None) -> None:
        """Use ``device`` (for example /dev/sdb1), or find the camera's disk with lsblk."""
        self.device = device

    def _find(self) -> str:
        """Return the camera's card partition: the FAT partition of a disk whose vendor or model is OLYMPUS."""
        done = subprocess.run(
            ["lsblk", "-J", "-o", "PATH,FSTYPE,VENDOR,MODEL"],
            capture_output=True,
            text=True,
            check=True,
        )
        for disk in json.loads(done.stdout).get("blockdevices") or []:
            if (
                "OLYMPUS"
                not in f"{disk.get('vendor') or ''} {disk.get('model') or ''}".upper()
            ):
                continue
            for part in disk.get("children") or [disk]:
                if (part.get("fstype") or "").lower() in ("vfat", "exfat"):
                    return str(part["path"])
        raise CheckError(
            "no card of an OLYMPUS camera: connect the camera in USB mode Storage"
        )

    def mount(self) -> Path:
        """Mount the card with udisksctl and return its top folder (an already mounted card is used as it is)."""
        self.device = self.device or self._find()
        done = subprocess.run(
            ["udisksctl", "mount", "--no-user-interaction", "-b", self.device],
            capture_output=True,
            text=True,
        )
        where = subprocess.run(
            ["findmnt", "-n", "-o", "TARGET", "--source", self.device],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if not where:
            raise CheckError(
                f"{self.device} did not mount: {(done.stderr or done.stdout).strip()}"
            )
        return Path(where.splitlines()[0])

    def unmount(self) -> None:
        """Unmount the card with udisksctl."""
        if self.device is not None:
            subprocess.run(
                ["udisksctl", "unmount", "--no-user-interaction", "-b", self.device],
                capture_output=True,
            )

    def present(self) -> bool:
        """Return whether the camera's disk is connected; find its partition again (it may get a new name)."""
        try:
            self.device = self._find()
        except CheckError:
            return False
        return True


class DiskutilCard:
    """The camera's card on macOS: the mounted volume that holds DCIM and whose disk is the camera's (diskutil's media
    name holds OLYMPUS); never found by the volume's name."""

    def __init__(
        self,
        info: Callable[[str], dict[str, Any]] | None = None,
        volumes: Path = Path("/Volumes"),
    ) -> None:
        """Use ``info`` for diskutil info (a volume or device to its plist) and the folder of mounted volumes."""
        self.info, self.volumes = info or _diskutil_info, volumes
        self.device: str | None = None

    def _find(self) -> str:
        """Return the device node of the camera's card volume."""
        for volume in sorted(self.volumes.iterdir()):
            if not (volume / "DCIM").is_dir():
                continue
            data = self.info(str(volume))
            # The partition has no media name; its whole disk does ('E-PM2', 'OLYMPUS E-PM2 Media', camera 2026-12-13).
            whole = (
                self.info(str(data["ParentWholeDisk"]))
                if data.get("ParentWholeDisk")
                else data
            )
            media = f"{whole.get('MediaName', '')} {whole.get('IORegistryEntryName', '')}".upper()
            if "OLYMPUS" in media:
                return str(data["DeviceNode"])
        raise CheckError(
            "no camera disk: replug the camera, in USB mode Storage (macOS drops the disk once its card is unmounted)"
        )

    def mount(self) -> Path:
        """Mount the card (find it first) and return its volume."""
        self.device = self.device or self._find()
        subprocess.run(["diskutil", "mount", self.device], capture_output=True)
        point = self.info(self.device).get("MountPoint")
        if not point:
            raise CheckError(f"{self.device} did not mount")
        return Path(str(point))

    def unmount(self) -> None:
        """Unmount the card."""
        if self.device is not None:
            subprocess.run(["diskutil", "unmount", self.device], capture_output=True)

    def present(self) -> bool:
        """Return whether the camera's card volume is mounted (macOS mounts it at each plug-in); find it again."""
        try:
            self.device = self._find()
        except CheckError:
            return False
        return True


def _diskutil_info(target: str) -> dict[str, Any]:
    """Return ``diskutil info -plist`` of a volume or device."""
    import plistlib

    done = subprocess.run(["diskutil", "info", "-plist", target], capture_output=True)
    data: dict[str, Any] = plistlib.loads(done.stdout) if done.returncode == 0 else {}
    return data


def picture_folder(top: Path) -> Path:
    """Return the card's last picture folder (the highest name in DCIM).

    Raises:
        CheckError: when the card has none.
    """
    folders = (
        sorted(p for p in (top / "DCIM").iterdir() if p.is_dir())
        if (top / "DCIM").is_dir()
        else []
    )
    if not folders:
        raise CheckError(
            "the card has no picture folder in DCIM: take one photo with the camera first"
        )
    return folders[-1]


def pictures(top: Path) -> set[Path]:
    """Return every JPEG of the card's picture folders."""
    return {p for p in (top / "DCIM").glob("*/*") if p.suffix.upper() == ".JPG"}


Saved = dict[camprim.InfoId, tuple[int, int]]


class StartFailed(CheckError):
    """The shell's start step failed after it saved the settings: ``saved`` holds them, to write back."""

    def __init__(self, message: str, saved: Saved) -> None:
        """Keep the message and the saved settings."""
        super().__init__(message)
        self.saved = saved


def save_settings(link: camlink.Transport) -> Saved:
    """Return the (current, stored) value of each setting of ``CHANGED``."""
    return {
        i: (camprim.get_camera_info(link, i), camprim.get_camera_user_info(link, i))
        for i in CHANGED
    }


def shell_arm(link: camlink.Transport, cam: camrecipes.Cam, saved: Saved) -> None:
    """Over the camera's shell: set White Balance Sunny and arm the card script for the camera's next start.

    Raises:
        StartFailed: when a line fails (with ``saved``).
    """
    try:
        camrecipes.set_setting(cam, WB, SUNNY)
        camrecipes.arm_card_script(cam)
    except (CheckError, PermissionError, UnavailableError) as error:
        raise StartFailed(str(error), saved) from None


def shell_restore(
    link: camlink.Transport, cam: camrecipes.Cam, saved: Saved, reload: bool
) -> None:
    """Over the camera's shell, in a new connection: write back the saved settings, and with ``reload`` ask the camera
    to load the card's look pack again (Load Looks 0, at its next screen)."""
    table = {i: (c, s, 0, 0, 0) for i, (c, s) in saved.items()}
    guard = getattr(link, "guard", None)
    if guard is not None:
        camrecipes.restore_settings(cam, table, saved, guard)
    if reload:
        camprim.set_camera_info(link, camrecipes.LOAD_LOOKS, 0)


def saved_words(saved: Saved) -> list[str]:
    """Return the saved settings as words ID=CURRENT:STORED (the request server passes only such words)."""
    return [f"{i}={c}:{s}" for i, (c, s) in saved.items()]


def saved_of(words: Sequence[str]) -> Saved:
    """Return the saved settings of ``saved_words``."""
    out: Saved = {}
    for word in words:
        info, values = word.split("=")
        current, stored = values.split(":")
        out[camprim.InfoId(int(info))] = (int(current), int(stored))
    return out


class Shell(Protocol):
    """How the check reaches the camera's shell in USB mode Storage."""

    def arm(self) -> Saved:
        """Save the settings and run ``shell_arm``; return the saved settings.

        Raises:
            StartFailed: as ``shell_arm``.
        """

    def restore(self, saved: Saved, reload: bool) -> None:
        """Run ``shell_restore``."""


class DirectShell:
    """The shell through this process's own Storage link (Linux: no root)."""

    def __init__(
        self,
        connect: Callable[[], camlink.Transport],
        cam_of: Callable[[camlink.Transport], camrecipes.Cam] = camrecipes.Cam,
    ) -> None:
        """Use ``connect`` to open the link and ``cam_of`` for the recipe context."""
        self.connect, self.cam_of = connect, cam_of

    def arm(self) -> Saved:
        """Open the link, save the settings and run ``shell_arm``.

        Raises:
            StartFailed: as ``shell_arm``.
        """
        link = self.connect()
        try:
            saved = save_settings(link)
            shell_arm(link, self.cam_of(link), saved)
            return saved
        finally:
            link.close()

    def restore(self, saved: Saved, reload: bool) -> None:
        """Open a new link and run ``shell_restore``."""
        link = self.connect()
        try:
            shell_restore(link, self.cam_of(link), saved, reload)
        finally:
            link.close()


class RequestShell:
    """The shell through the owner's root request server on macOS (the cable helper, which runs a tracked program of
    the checkout as root): each step is a request file in ``inbox``, answered in ``outbox`` with a log ending in
    "exit N"."""

    def __init__(
        self,
        inbox: Path,
        outbox: Path,
        program: str,
        folder: str,
        wait: Callable[[float], None],
        timeout: float = 600.0,
    ) -> None:
        """Use the request server's folders, the program (a path in the checkout), and the checkout's folder name."""
        self.inbox, self.outbox, self.program, self.folder = (
            inbox,
            outbox,
            program,
            folder,
        )
        self.wait, self.timeout = wait, timeout

    def _request(self, name: str, words: Sequence[str]) -> str:
        """Drop one request and return its log.

        Raises:
            CheckError: when the request does not end with "exit 0" within ``timeout``.
        """
        log = self.outbox / f"{name}.log"
        log.unlink(missing_ok=True)
        (self.inbox / f"{name}.dir").write_text(self.folder + "\n")
        (self.inbox / f"{name}.probe").write_text(
            " ".join([self.program, *words]) + "\n"
        )
        waited = 0.0
        while waited < self.timeout:
            text = log.read_text(errors="replace") if log.exists() else ""
            if "\nexit " in "\n" + text:
                if not text.rstrip().endswith("exit 0"):
                    raise CheckError(
                        f"the request {name} failed: {text.strip().splitlines()[-2:]}"
                    )
                return text
            self.wait(1.0)
            waited += 1.0
        raise CheckError(
            f"the request server did not answer {name} in {self.timeout:.0f} s: is the cable helper running?"
        )

    def arm(self) -> Saved:
        """Request the program's arm step; return the settings it saved.

        Raises:
            StartFailed: when the step fails after it saved the settings.
            CheckError: when it fails before.
        """
        try:
            text = self._request("lut-check-arm", ["arm"])
        except CheckError as error:
            saved = self._saved(
                (self.outbox / "lut-check-arm.log").read_text(errors="replace")
            )
            if saved:
                raise StartFailed(str(error), saved) from None
            raise
        return self._saved(text)

    @staticmethod
    def _saved(text: str) -> Saved:
        """The settings of the program's "saved" line, or none."""
        line = next(
            (ln for ln in text.splitlines() if ln.startswith("saved ")), "saved"
        )
        return saved_of(line.split()[1:])

    def restore(self, saved: Saved, reload: bool) -> None:
        """Request the program's restore step."""
        self._request(
            "lut-check-restore",
            ["restore", *(["--reload"] if reload else []), *saved_words(saved)],
        )


def mount_waiting(
    card: Card, wait: Callable[[float], None], timeout: float = MOUNT_WAIT
) -> Path | None:
    """Mount the card, trying again every 2 s for ``timeout``; return its top folder, or None if it does not come."""
    waited = 0.0
    while True:
        try:
            return card.mount()
        except CheckError:
            if waited >= timeout:
                return None
            wait(2.0)
            waited += 2.0


def usb_products() -> set[int]:
    """Return the USB product ids of the Olympus devices on USB (no root): ioreg on macOS, sysfs on Linux.

    Raises:
        CheckError: when the USB devices cannot be listed.
    """
    import sys

    if sys.platform == "darwin":
        done = subprocess.run(
            ["ioreg", "-p", "IOUSB", "-l", "-w0"], capture_output=True, text=True
        )
        if done.returncode != 0:
            raise CheckError(
                f"ioreg did not list the USB devices: {done.stderr.strip()}"
            )
        return usb_products_of_ioreg(done.stdout)
    found = set()
    for device in Path("/sys/bus/usb/devices").glob("*"):
        try:
            vendor = int((device / "idVendor").read_text(), 16)
            product = int((device / "idProduct").read_text(), 16)
        except (OSError, ValueError):
            continue
        if vendor == camshell.VID:
            found.add(product)
    return found


def usb_products_of_ioreg(text: str) -> set[int]:
    """Return the Olympus product ids in ``ioreg -p IOUSB -l`` output (one block per device, each from "+-o")."""
    found = set()
    for block in text.split("+-o ")[1:]:
        ids = dict(re.findall(r'"(idVendor|idProduct)" = (\d+)', block))
        if int(ids.get("idVendor", -1)) == camshell.VID and "idProduct" in ids:
            found.add(int(ids["idProduct"]))
    return found


def prompt_power_cycle(
    card: Card,
    usb: Callable[[], set[int]],
    say: Callable[[str], None],
    wait: Callable[[float], None],
    timeout: float = CYCLE_WAIT,
) -> None:
    """Have the person switch the camera off and on, so that the armed card script runs, and return once the camera's
    card is back on this computer. A rig with cable power and an ON/OFF finger replaces this step.

    The step waits for three events in order, so a state that was already true before the prompt never counts: the
    camera leaves USB (no Olympus device), it comes back in USB mode Storage, then its card volume appears. The card is
    unmounted first, so that a stale mount cannot count.

    Raises:
        CheckError: when an event does not come within ``timeout``.
    """
    card.unmount()
    say(POWER_CYCLE)
    for done, what in (
        (lambda: not usb(), "the camera did not leave USB (the cable was not pulled)"),
        (
            lambda: camlink.STORAGE_PRODUCT in usb(),
            "the camera did not come back on USB in mode Storage",
        ),
        (card.present, "the camera's card did not appear"),
    ):
        if not wait_until(done, wait, timeout):
            raise CheckError(f"{what} in {timeout:.0f} s")


def wait_until(
    done: Callable[[], bool], wait: Callable[[float], None], timeout: float
) -> bool:
    """Wait until ``done()``; return False after ``timeout``."""
    waited = 0.0
    while not done():
        if waited >= timeout:
            return False
        wait(2.0)
        waited += 2.0
    return True


def wait_present(
    card: Card, wait: Callable[[float], None], timeout: float, want: bool = True
) -> bool:
    """Wait until the camera's disk is connected (``want``) or gone; return False after ``timeout``."""
    return wait_until(lambda: card.present() == want, wait, timeout)


def run(
    card: Card,
    shell: Shell,
    look_pack: bytes,
    script: bytes,
    raw: bytes,
    backup: Path,
    power_cycle: Callable[[Card], None],
    wait: Callable[[float], None],
    say: Callable[[str], None] = print,
) -> list[bytes]:
    """Develop the test RAW on the camera with the look pack's film simulations, and return the 13 JPEGs.

    The camera is in USB mode Storage. With the card mounted, ``run`` copies the card's EPM2LOOK.BIN and EPM2CMD.BIN to
    ``backup``, then copies the test RAW as the last picture of the card's last picture folder, the card script and
    the look pack. With the card unmounted, the shell sets White Balance Sunny and arms the card script. In
    ``power_cycle`` the camera is switched off and on: at its start the card script loads the look pack and develops
    the RAW with RAW Data Edit → ART BKT. With the card mounted again, ``run`` reads the 13 new JPEGs, deletes them and
    every file it copied, and puts back the files from ``backup``. Last, the shell writes back each setting of
    ``CHANGED`` and asks the camera to load the look pack again. The settings are written back also when the card
    does not come back.

    Raises:
        CheckError: when the card has no picture folder, the arm or the power cycle fails, the card does not come back
            (with the files left on it and the backup), or the JPEGs do not all come.
        PermissionError: when the allow-list refuses a line (nothing is sent).
        UnavailableError: when the link fails or the camera does not answer.
    """
    top = card.mount()
    folder = picture_folder(top)
    backup.mkdir(parents=True, exist_ok=True)
    kept = [name for name in (LOOK_PACK, CARD_SCRIPT) if (top / name).exists()]
    for name in kept:
        (backup / name).write_bytes((top / name).read_bytes())
    say(f"the card's {', '.join(kept) or 'no file'} kept in {backup}")
    before = {p.relative_to(top) for p in pictures(top)}
    copied = [
        p.relative_to(top)
        for p in (folder / CHECK_RAW, top / CARD_SCRIPT, top / LOOK_PACK)
    ]
    for path, data in zip(copied, (raw, script, look_pack)):
        (top / path).write_bytes(data)
    card.unmount()
    saved: Saved = {}
    failed: CheckError | None = None
    try:
        saved = shell.arm()
    except StartFailed as error:
        saved, failed = error.saved, error
    except CheckError as error:
        failed = error
    if failed is None:
        try:
            power_cycle(card)
        except CheckError as error:
            failed = error
    else:
        if saved:
            shell.restore(saved, reload=False)
            saved = {}
        if not card.present():
            say(REPLUG)
            wait_present(card, wait, CYCLE_WAIT)
    # A disk that is gone cannot mount: do not wait for it.
    back = mount_waiting(card, wait) if card.present() else None
    if back is None:
        if saved:
            try:
                shell.restore(saved, reload=False)
            except (CheckError, UnavailableError) as error:
                failed = CheckError(
                    f"{failed}; the settings were not restored: {error}"
                )
        raise CheckError(
            f"the card did not come back in {MOUNT_WAIT:.0f} s: on it are left "
            f"{', '.join(p.as_posix() for p in copied)} and any new JPEG; the card's own files are in {backup}"
            + (f"; {failed}" if failed else "")
        )
    top = back
    new = sorted(p for p in pictures(top) if p.relative_to(top) not in before)
    jpegs = [p.read_bytes() for p in new[:JPEGS]]
    for path in [*new, *(top / p for p in copied)]:
        path.unlink(missing_ok=True)
    for name in kept:
        (top / name).write_bytes((backup / name).read_bytes())
    card.unmount()
    if saved:
        shell.restore(saved, reload=LOOK_PACK in kept)
    if failed is not None:
        raise CheckError(str(failed))
    if len(jpegs) < JPEGS:
        raise CheckError(f"{len(jpegs)} of {JPEGS} JPEGs are on the card")
    return jpegs


def evidence(files: Sequence[tuple[str, Path]], passed: bool, note: str) -> list[str]:
    """Return the camera-log lines of a check: per file (its path in the project, and where it is), its sha256, PASS
    or FAIL, and the note."""
    verdict = "PASS" if passed else "FAIL"
    return [
        f"Tested: {name} {hashlib.sha256(path.read_bytes()).hexdigest()} {verdict} {note}"
        for name, path in files
    ]


def checked_files() -> list[Path]:
    """Return where the ``CHECKED_MODULES`` are."""
    import importlib
    import inspect

    return [
        Path(inspect.getsourcefile(importlib.import_module(f"epm2mod.{m}")) or m)
        for m in CHECKED_MODULES
    ]


def load_accuracy(path: Path) -> dict[str, Any]:
    """Return the model's accuracy file (manifest key ``lut_accuracy``)."""
    data: dict[str, Any] = json.loads(path.read_text())
    return data


# ---- the loop: the model refitted from the camera's JPEGs ----

#: The model's scalars that ``refit_model`` adjusts: the exposure scale, the saturation per gain step, the chroma clamp.
REFIT_KEYS = ("K", "satPerGain", "clamp")


def save_jpegs(jpegs: Sequence[bytes], folder: Path) -> list[Path]:
    """Write the JPEGs of one development to ``folder`` as 00.JPG (Natural) to 12.JPG (ART 12); return their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / f"{k:02d}.JPG" for k in range(len(jpegs))]
    for path, data in zip(paths, jpegs):
        path.write_bytes(data)
    return paths


def load_jpegs(folder: Path) -> list[bytes]:
    """Return the JPEGs that ``save_jpegs`` wrote, Natural first."""
    return [p.read_bytes() for p in sorted(folder.glob("[0-9][0-9].JPG"))]


def camera_error(
    jpegs: Sequence[bytes],
    slots: Sequence[Slot],
    layout: testraw.Layout,
    model: dict[str, Any],
    tables: dict[str, list[int]],
) -> dict[str, float]:
    """Return the mean ΔE2000 of the camera against the model per colour group, over the slots' patches."""
    kind = model["patches"]["kind"]
    natural = np.nan_to_num(testraw.read(jpegs[0], layout)[layout.model], nan=0.0)
    sums: dict[str, float] = {}
    counts: dict[str, int] = {}
    for slot in slots:
        camera = _lab(testraw.read(jpegs[slot.art], layout)[layout.model])
        target = lutfit.target_lab(slot.cube, natural)
        de = _de(camera, _lab(predict(slot.fit, model, tables)))
        for g in lutfit.score(target, kind, de)["groups"]:
            sums[g["id"]] = sums.get(g["id"], 0.0) + g["mean"] * g["n"]
            counts[g["id"]] = counts.get(g["id"], 0) + g["n"]
    return {g: sums[g] / counts[g] for g in sums}


def refit_model(
    jpegs: Sequence[bytes],
    slots: Sequence[Slot],
    layout: testraw.Layout,
    model: dict[str, Any],
    tables: dict[str, list[int]],
    rounds: int = 12,
) -> dict[str, Any]:
    """Return the model data refitted to one camera development: Natural's patch colours from its Natural JPEG, and
    ``REFIT_KEYS`` by a fixed coordinate search (each scalar times 1 ± a step that halves each round) that lowers
    the mean ΔE2000 of the camera against the model over every slot's patches."""
    natural = testraw.read(jpegs[0], layout)[layout.model]
    old = np.array(model["patches"]["jpg"], float).reshape(-1, 3)
    jpg = np.where(np.isfinite(natural), natural, old)
    out: dict[str, Any] = json.loads(json.dumps(model))
    out["patches"]["jpg"] = jpg.ravel().tolist()

    def cost(m: dict[str, Any]) -> float:
        """Return the mean ΔE2000 of the camera against ``m`` over every slot."""
        total, count = 0.0, 0
        for slot in slots:
            camera = _lab(testraw.read(jpegs[slot.art], layout)[layout.model])
            de = _de(camera, _lab(predict(slot.fit, m, tables)))
            de = de[np.isfinite(de)]
            total, count = total + float(de.sum()), count + len(de)
        return total / max(count, 1)

    best, step = cost(out), 0.1
    for _ in range(rounds):
        for key in REFIT_KEYS:
            for factor in (1 + step, 1 - step):
                trial = {**out, key: out[key] * factor}
                c = cost(trial)
                if c < best:
                    out, best = trial, c
        step /= 2
    out["source"] = (
        f"{model.get('source', '')}; refitted to a camera development by lut refit-model"
    )
    return out
