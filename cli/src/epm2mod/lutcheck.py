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

import contextlib
import hashlib
import io
import json
import subprocess
import time
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from . import camlink, camprim, camrecipes, lutfit, testraw
from .errors import UnavailableError
from .looks import lookfile, lookpack

#: The JPEGs one development writes: Natural, then ART 1 to 12.
JPEGS = 13
#: The settings that RAW Data Edit → Current develops with (it uses the current settings, manual p. 65), set for the
#: run and written back after it:
#:
#: - as the model data's reading had them: White Balance Auto (9 = 0: the reading's JPEG has EXIF WhiteBalance Auto;
#:   9 = 1 developed at 3000 K Tungsten, dE 19 off the reading, lut-check run 4, camera 2026-12-14), Image quality LF
#:   (10 = 2: the reading's JPEG has CompressionFactor 4, LN gives 8; the develop takes the set size, and Medium gave
#:   2560 × 1920 JPEGs, lut-check run 3, camera 2026-12-13), Gradation Normal (159 and 681 = 0, 105 and 314 = 0: the
#:   reading's JPEG has Gradation "Normal; User-Selected"; Auto gave "Auto-Override" and shadows 20 codes brighter,
#:   dE 4.34 off the reading, lut-check run 9, camera 2026-12-14), Noise Filter Off (143 = -2: the reading's JPEG
#:   has NoiseFilter Off), exposure compensation ±0 (2), Highlight and Shadow 0 (384, 385; that these change the
#:   develop is inferred). The ids and values of 10, 105, 143, 159, 314 and 681 are from a lab menu diff, and each
#:   gave its EXIF in a lab develop (webcam-5, 2026-12-14, experiments/2026-12-01-lut-camera-test/results/README.md);
#: - as the release test's ART BKT step set them (the regression-shipped release test, camera 2026-12-10):
#:   Natural (111 = 2, 363 = 0), ART BKT Off (406 = 0) with its 12 rows On (414 to 424, 469), RAW Data Edit's
#:   cursor on its first row (527 = 0).
DEVELOP: dict[int, int] = {
    9: 0,
    10: 2,
    159: 0,
    681: 0,
    105: 0,
    314: 0,
    143: -2,
    2: 0,
    384: 0,
    385: 0,
    111: 2,
    363: 0,
    406: 0,
    **{i: 1 for i in range(414, 425)},
    469: 1,
    527: 0,
}
#: Load Looks (Custom Menu J): 0 loads the card's EPM2LOOK.BIN at the next GUI state, and the camera then writes 1.
LOAD_LOOKS = 449
#: USB Mode (setting 82).
USB_MODE = camrecipes.USB_MODE
#: The longest wait for the look pack to load after MENU, MENU (the release test waited 8 s, camera 2026-12-10).
LOAD_WAIT = 15.0
#: The menu's GUI state, on every screen of the menu path to RAW Data Edit (V lab, webcam-5, 2026-12-14; V camera for
#: the top menu, dry walk 1).
MENU_STATE = 0x5701
#: The USB screen: the PC sub-app's MTP state, where the camera is when our session does not shoot (usb-tools spec).
PC_STATE = 0x6005
#: Live view's GUI states, without the menu's 0x57xx (``camrecipes.LIVE_VIEW_STATES`` holds them all).
LIVE_STATES = range(0x5000, 0x5700)
#: The longest wait for one screen change (s), and for the half press to leave the menu before the other way is tried.
STATE_WAIT, LEAVE_WAIT = 10.0, 3.0
#: The longest wait for the 13 JPEGs of one development: about 2.5 s each (lut-check run 3, camera 2026-12-13).
DEVELOP_WAIT = 180.0
#: The ART BKT run's state bytes ACT, PH, K (data/specs/raw-edit-art-bkt-3.json, ``_symbols``, the spec of webcam-5
#: and webcam-7) in peek's uncached view (+0x40000000). In the emulator (webcam-7, both views) they read 1, 2, 0 at
#: Yes / No after the OK on ART BKT, ACT 1 with K counting the saves during the run, and ACT 0 after it stops. Runs 5
#: and 9 read 0 at 0xBEBB2CC8: the address of the older spec raw-edit-art-bkt.json, not built. RAW Data Edit's saves
#: leave the media-writing flag 0 (lut-check run 4, camera 2026-12-14: 0 rises in 180 s while 13 JPEGs saved).
RUN_STATE = 0xBEBB2CF4
#: The time between a key's press and its release (s).
KEY_HOLD = 0.1
#: How long the card may take to mount once the camera is back.
MOUNT_WAIT = 60.0
#: The most mean ΔE2000 between this run's Natural JPEG and the reading of the model data.
NATURAL_LIMIT = 1.0
#: The EXIF of the JPEG the model data's reading was made from (experiments/2026-11-09-film-portra, A_natural.JPG): the
#: Exif IFD's WhiteBalance 0 (Auto), LightSource 0 (unknown) and ExposureBiasValue 0, by tag.
READING_EXIF = {
    "WhiteBalance": (0xA403, 0),
    "LightSource": (0x9208, 0),
    "ExposureBiasValue": (0x9204, 0.0),
}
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


def exif_off_reading(jpeg: bytes) -> str:
    """Return the EXIF develop settings of a JPEG that differ from the model data's reading ("" if none), as
    "NAME VALUE (the reading's VALUE)" joined by commas."""
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as image:
        exif = image.getexif().get_ifd(0x8769)
    return ", ".join(
        f"{name} {exif.get(tag)} (the reading's {want})"
        for name, (tag, want) in READING_EXIF.items()
        if exif.get(tag) != want
    )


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
    off = exif_off_reading(jpegs[0])
    if off:
        raise CheckError(
            f"the Natural JPEG was developed with {off}: set those as for the model's reading, then run the "
            "check again"
        )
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


#: The test RAW's name on the card: the last picture of the card's last picture folder, so playback opens on it.
CHECK_RAW = "LUTC9999.ORF"
LOOK_PACK = "EPM2LOOK.BIN"
#: USB Mode (setting 82) as (stored, current).
UsbMode = tuple[int, int]
#: Opens a camera link in a USB class (``camlink.connect``): None when this computer has no shell in that class.
Connect = Callable[[str], camlink.Transport | None]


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
            # without NAME, lsblk -J lists partitions flat, not as the disk's children
            ["lsblk", "-J", "--tree", "-o", "NAME,PATH,FSTYPE,VENDOR,MODEL"],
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


def storage_to_mtp(cam: camrecipes.Cam, connect: Connect) -> UsbMode:
    """Over a Storage link: read USB Mode, then switch the camera to MTP with the cable left in.

    Returns:
        USB Mode as it was, to write back at the end.

    Raises:
        SwitchFailed: as ``camrecipes.usb_switch``.
        UnavailableError: the link failed.
    """
    link = cam.link
    usb = (
        camprim.get_setting(link, USB_MODE, stored=True),
        camprim.get_setting(link, USB_MODE, stored=False),
    )
    cam.say(f"USB Mode read {usb[0]} (stored), {usb[1]} (current)")
    new = camrecipes.usb_switch(cam, "storage", "mtp", connect)
    if new is not None:
        new.close()
    return usb


def storage_finish(cam: camrecipes.Cam, usb: UsbMode, reload: bool) -> None:
    """Over a Storage link: write USB Mode back and, with ``reload``, have the camera load the card's look pack at its
    next screen (Load Looks 0 in both stores; the camera writes 1 when it has loaded).

    Raises:
        PermissionError: the allow-list refused a value; nothing more was sent.
        UnavailableError: the link failed.
    """
    link = cam.link
    for stored, value in ((True, usb[0]), (False, usb[1])):
        # this run read the values from this camera before the switch, which is what the allow-list's rule asks
        name = "app Get_CameraUserInfo" if stored else "app Get_CameraInfo"
        link.guard.learn(f"{name} {USB_MODE}", f"value:{value}")
        camprim.set_setting(link, USB_MODE, value, stored=stored)
    cam.say(f"USB Mode written back to {usb[0]} (stored), {usb[1]} (current)")
    if reload:
        camprim.set_setting(link, LOAD_LOOKS, 0, stored=True)
        camprim.set_setting(link, LOAD_LOOKS, 0, stored=False)
        cam.say(
            "Load Looks 0: the camera loads the card's look pack at its next screen"
        )


class Storage(Protocol):
    """The check's steps over the camera's shell in USB mode Storage."""

    def to_mtp(self) -> UsbMode:
        """Run ``storage_to_mtp``; return USB Mode as it was."""

    def finish(self, usb: UsbMode, reload: bool) -> None:
        """Run ``storage_finish``."""


class DirectStorage:
    """The Storage steps through this process's own link (Linux: no root)."""

    def __init__(
        self,
        connect: Connect,
        cam_of: Callable[[camlink.Transport], camrecipes.Cam] = camrecipes.Cam,
    ) -> None:
        """Use ``connect`` to open links and ``cam_of`` for the recipe context."""
        self.connect, self.cam_of = connect, cam_of

    def _link(self) -> camlink.Transport:
        """Open the Storage link.

        Raises:
            CheckError: this computer has no shell in USB mode Storage.
        """
        link = self.connect("storage")
        if link is None:
            raise CheckError(
                "no shell in USB mode Storage on this computer: on macOS run the check with the cable helper"
            )
        return link

    def to_mtp(self) -> UsbMode:
        """Open the link and run ``storage_to_mtp`` (which closes it)."""
        link = self._link()
        try:
            return storage_to_mtp(self.cam_of(link), self.connect)
        except BaseException:
            with contextlib.suppress(UnavailableError, OSError):
                link.close()
            raise

    def finish(self, usb: UsbMode, reload: bool) -> None:
        """Open a link and run ``storage_finish``."""
        link = self._link()
        try:
            storage_finish(self.cam_of(link), usb, reload)
        finally:
            link.close()


class RequestStorage:
    """The Storage steps through the owner's root request server on macOS (the cable helper, which runs a tracked
    program of the checkout as root): each step is a request file in ``inbox``, answered in ``outbox`` with a log
    ending in "exit N"."""

    def __init__(
        self,
        inbox: Path,
        outbox: Path,
        program: str,
        folder: str,
        wait: Callable[[float], None],
        timeout: float = 120.0,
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

    def to_mtp(self) -> UsbMode:
        """Request the program's to-mtp step; return USB Mode as its "usb" line gives it.

        Raises:
            CheckError: when the step fails or prints no "usb" line.
        """
        text = self._request("lut-check-to-mtp", ["to-mtp"])
        line = next((ln for ln in text.splitlines() if ln.startswith("usb ")), "")
        if not line:
            raise CheckError(
                f"the request lut-check-to-mtp printed no usb line: {text.strip()[-200:]}"
            )
        return usb_of(line.split()[1])

    def finish(self, usb: UsbMode, reload: bool) -> None:
        """Request the program's finish step."""
        self._request(
            "lut-check-finish",
            ["finish", *(["--reload"] if reload else []), usb_word(usb)],
        )


def usb_word(usb: UsbMode) -> str:
    """Return USB Mode as one word STORED:CURRENT (the request server passes only such words)."""
    return f"{usb[0]}:{usb[1]}"


def usb_of(word: str) -> UsbMode:
    """Return USB Mode of ``usb_word``."""
    stored, current = word.split(":")
    return int(stored), int(current)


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


def press(cam: camrecipes.Cam, key: camprim.Key, pause: float = 0.0) -> int:
    """Press and release a key as a hand does, wait ``pause`` s, and return the GUI state, which is logged."""
    for level in (0, 1):
        if level:
            cam.wait(KEY_HOLD)
        camprim.ui_key(cam.link, key, level)
    if pause:
        cam.wait(pause)
    state = camprim.gui_state(cam.link)
    cam.say(f"{key.name} → GUI state 0x{state:04X}")
    return state


def wait_state(
    cam: camrecipes.Cam, want: Container[int], what: str, timeout: float = STATE_WAIT
) -> int:
    """Wait until the GUI state is in ``want``; return it.

    Raises:
        CheckError: the state is not in ``want`` after ``timeout`` (the message holds the state read).
    """
    start = cam.clock()
    while True:
        state = camprim.gui_state(cam.link)
        if state in want:
            return state
        if cam.clock() - start >= timeout:
            raise CheckError(
                f"{what}: the camera shows GUI state 0x{state:04X} after {timeout:.0f} s"
            )
        cam.wait(camrecipes.POLL)


def wait_saves(cam: camrecipes.Cam, timeout: float) -> int:
    """Wait until the ART BKT run stops (``RUN_STATE``'s ACT reads 0), logging each finished save; return how many
    saves finished (K). The card is idle at the return when it came. ``to_art_bkt`` saw ACT 1.

    Raises:
        CheckError: the run is still on after ``timeout`` s.
    """
    start, act, seen, saves = cam.clock(), 1, 0, 0
    while act and cam.clock() - start < timeout:
        cam.wait(camrecipes.POLL)
        act, _, saves = camprim.peek(cam.link, RUN_STATE, 4)[:3]
        if saves != seen:
            seen = saves
            cam.say(f"develop: save {saves} done at {cam.clock() - start:.1f} s")
    if act:
        raise CheckError(
            f"develop: the ART BKT run is still on after {timeout:.0f} s ({saves} saves)"
        )
    camrecipes.wait_card_idle(cam)
    return int(saves)


def new_jpegs(cam: camrecipes.Cam, before: set[int]) -> list[tuple[str, bytes]]:
    """Return the JPEGs the camera's object list holds that ``before`` did not, by name (the camera numbers them in
    the order it saves them), after an objsync.

    Raises:
        CheckError: objsync did not answer done.
        CardBusy: the card was not idle.
    """
    for _ in range(10):
        answer = camrecipes.sync_objects(cam)
        if answer != camlink.BUSY:
            break
        cam.wait(1.0)
    if answer != camlink.OK:
        raise CheckError(
            f"objsync answered 0x{answer:04X}: the new JPEGs are not listed"
        )
    cam.wait(0.5)  # the events come on the interrupt endpoint after the answer
    cam.say(
        f"develop: objsync done; {len(camprim.added_handles(cam.link))} ObjectAdded events heard"
    )
    found = []
    for handle in camprim.object_handles(cam.link) - before:
        info = camprim.object_info(cam.link, handle)
        if not info.folder and info.name.upper().endswith(".JPG"):
            found.append((info.name, handle, info.size))
    out = []
    for name, handle, size in sorted(found):
        data = camprim.read_object(cam.link, handle, size)
        if len(data) != size:
            raise CheckError(f"{name}: read {len(data)} of {size} bytes over MTP")
        out.append((name, data))
        cam.say(f"develop: read {name} ({size} bytes)")
    return out


def reopen(cam: camrecipes.Cam, what: str) -> int:
    """From the USB screen (``PC_STATE``, our session's shooting ended): start the cable-in shooting session again
    (live 0x101) and wait for live view; return its state.

    Raises:
        CheckError: live did not answer done, or no live view came.
    """
    answer = camprim.live(cam.link, 1 | camlink.WRITES_OFF)
    if answer != camlink.OK:
        raise CheckError(
            f"{what}: live 0x101 answered 0x{answer:04X} on the USB screen"
        )
    state = wait_state(cam, LIVE_STATES, f"{what}: live 0x101 again")
    cam.say(
        f"{what}: the USB screen came; live 0x101 again gave live view 0x{state:04X}"
    )
    return state


def leave_to_live(
    cam: camrecipes.Cam,
    what: str,
    other: Callable[[camrecipes.Cam], object],
    other_name: str,
) -> int:
    """Go back to shooting with a half press of the shutter button, as the camera's manual and the release tests'
    hand steps do from playback and from the menu; if neither live view nor the USB screen comes in ``LEAVE_WAIT`` s,
    try ``other``. When the USB screen comes, start the shooting session again (``reopen``). Return the live view
    state. Each try is logged.

    Camera: the half press left the menu (dry walk 1, 2026-12-14) and playback right after the playback key (run 3);
    after three INFO presses and an OK in playback the camera showed the USB screen 0x6005 (dry walk 1), the PC
    sub-app's MTP state (usb-tools spec), from which live 1 starts shooting again (the camera operator, 2026-12-14).
    A second playback press left the camera in playback (run 2), and a second MENU in the menu (run 3).

    Raises:
        CheckError: the camera did not come back to live view.
    """
    out = {*LIVE_STATES, PC_STATE}
    press(cam, camprim.Key.SHUTTER_HALF)
    try:
        state = wait_state(cam, out, f"{what} (half press)", LEAVE_WAIT)
        cam.say(f"{what}: the half press gave 0x{state:04X}")
    except CheckError as error:
        cam.say(f"{error}; trying {other_name}")
        other(cam)
        state = wait_state(cam, out, f"{what} (half press, then {other_name})")
        cam.say(f"{what}: {other_name} gave 0x{state:04X}")
    return reopen(cam, what) if state == PC_STATE else state


def leave_menu(cam: camrecipes.Cam, what: str) -> int:
    """Leave the menu for shooting (``leave_to_live``; else MENU, as the release test's card script did)."""
    return leave_to_live(cam, what, lambda c: press(c, camprim.Key.MENU), "MENU")


#: The menu's tab and row bytes (cached 0x602BE48C and 0x602BE490, the card runner's CUR_TAB and CUR_ROW), read
#: through the uncached view that peek takes.
MENU_TAB, MENU_ROW = 0xA02BE48C, 0xA02BE490
#: RAW Data Edit's cursor (setting 527: 0 the first row; remembered by the camera).
RAW_CURSOR = 527
#: The half press of the shutter button, as a step's key.


@dataclass(frozen=True)
class Step:
    """One key of the navigation, as the card script that developed the test RAW on the camera presses it
    (data/cam/lut-camera-check.src of feat/lut-camera-check, camera 2026-12-13; regression-shipped steps LOOK and ABK,
    camera 2026-12-10): the key, how long it is held, the script's wait after it, and the GUI states it must give
    (None: any)."""

    name: str
    key: camprim.Key
    hold: float
    pause: float
    want: Container[int] | None


_K = camprim.Key
#: Into the menu: with Load Looks 0 the new GUI state loads the card's pack (the script: key MENU MENU, wait 8).
OPEN_MENU = (Step("MENU: the menu", _K.MENU, KEY_HOLD, 0.6, {MENU_STATE}),)
#: The menu's tab of the Playback Menu (0 Shooting Menu 1, 1 Shooting Menu 2, 2 Playback Menu) and its row Edit
#: (0 slideshow, 1 rotate, 2 Edit), and RAW Data Edit's row ART BKT (Current, Custom1, Custom2, ART BKT, No): V lab,
#: webcam-5, 2026-12-14 (screens and the cursor bytes after each key).
PLAYBACK_TAB, EDIT_ROW, ART_BKT_ROW = 2, 2, 3
#: The cursor byte's row on the menu's tab column.
TAB_COLUMN = 255
#: The most arrow presses to reach a tab or a row.
MOST_MOVES = 8


def key_step(name: str, key: camprim.Key, pause: float) -> Step:
    """A key of the menu path: every screen of it is the menu sub-app's (0x5701, V lab)."""
    return Step(name, key, KEY_HOLD, pause, {MENU_STATE})


def menu_cursor(cam: camrecipes.Cam) -> tuple[int, int]:
    """Return the menu's tab and row (the card runner's cursor bytes)."""
    link = cam.link
    return camprim.peek(link, MENU_TAB, 1)[0], camprim.peek(link, MENU_ROW, 1)[0]


def to_art_bkt(cam: camrecipes.Cam, what: str) -> None:
    """From live view, by the menu path of the manual (Playback Menu → Edit → Sel. Image → RAW Data Edit → ART BKT),
    to ART BKT's Yes / No: OK in playback with the cable in went to the USB screen (dry walk 2, 2026-12-14), the menu
    path stays in the menu sub-app (0x5701) on every screen (V lab, webcam-5). The arrows go by the cursor bytes and
    RAW Data Edit's cursor (setting 527), so the menu's remembered places do not matter.

    Raises:
        CheckError: a screen, a tab or a row was not as expected.
    """
    k = camprim.Key
    navigate(
        cam, (Step("MENU: the top menu", k.MENU, KEY_HOLD, 0.6, {MENU_STATE}),), what
    )
    navigate(
        cam,
        (
            key_step("RIGHT: SETUP", k.RIGHT, 0.6),
            key_step("OK: the full menu", k.OK, 1.0),
        ),
        what,
    )
    tab, row = menu_cursor(cam)
    if row != TAB_COLUMN:
        navigate(cam, (key_step("LEFT: the tab column", k.LEFT, 0.6),), what)
        tab, row = menu_cursor(cam)
        if row != TAB_COLUMN:
            raise CheckError(
                f"{what}: the menu's cursor is on row {row}, not on the tab column"
            )
    for _ in range(MOST_MOVES):
        if tab == PLAYBACK_TAB:
            break
        navigate(cam, (key_step(f"DOWN: tab {tab} to the next", k.DOWN, 0.6),), what)
        tab, row = menu_cursor(cam)
    if tab != PLAYBACK_TAB:
        raise CheckError(
            f"{what}: the menu's tab is {tab}, not the Playback Menu ({PLAYBACK_TAB})"
        )
    navigate(cam, (key_step("RIGHT: the Playback Menu's rows", k.RIGHT, 0.6),), what)
    tab, row = menu_cursor(cam)
    for _ in range(MOST_MOVES):
        if row == EDIT_ROW:
            break
        key = k.DOWN if row < EDIT_ROW else k.UP
        navigate(cam, (key_step(f"{key.name}: row {row} to Edit", key, 0.6),), what)
        tab, row = menu_cursor(cam)
    if (tab, row) != (PLAYBACK_TAB, EDIT_ROW):
        raise CheckError(
            f"{what}: the menu's cursor is on tab {tab} row {row}, not on Edit"
        )
    navigate(
        cam,
        (
            key_step("OK: Edit (Sel. Image, Image Overlay)", k.OK, 1.0),
            key_step(
                "OK: Sel. Image (the card's last picture, the test RAW)", k.OK, 1.5
            ),
            key_step("OK: the RAW menu (RAW Data Edit, JPEG Edit)", k.OK, 1.5),
            key_step("OK: RAW Data Edit's list", k.OK, 1.5),
        ),
        what,
    )
    cursor = camprim.get_setting(cam.link, RAW_CURSOR, stored=False)
    if not 0 <= cursor <= 4:
        raise CheckError(f"{what}: RAW Data Edit's cursor reads {cursor}")
    key = k.DOWN if cursor < ART_BKT_ROW else k.UP
    for n in range(abs(ART_BKT_ROW - cursor)):
        navigate(
            cam,
            (key_step(f"{key.name} {n + 1}: from row {cursor} to ART BKT", key, 0.6),),
            what,
        )
    navigate(cam, (key_step("OK: ART BKT (Yes / No)", k.OK, 1.5),), what)
    act, _, saves = camprim.peek(cam.link, RUN_STATE, 4)[:3]
    cam.say(f"{what}: the ART BKT run reads ACT {act}, K {saves}")
    if (
        act != 1
    ):  # only the OK on the ART BKT row starts a run; the list wraps, so a wrong start row lands elsewhere
        raise CheckError(
            f"{what}: the OK did not start an ART BKT run (ACT {act} at 0x{RUN_STATE:08X}): RAW Data Edit's cursor "
            "was not on ART BKT, so Yes was not pressed"
        )


#: Yes: the development starts.
YES = (Step("OK: Yes", _K.OK, KEY_HOLD, 0.0, {MENU_STATE}),)
#: Reset / No after the development: No (the script's step END: key DOWN OK, wait 2).
NO_RESET = (
    Step("DOWN: No", _K.DOWN, KEY_HOLD, 0.6, {MENU_STATE}),
    Step("OK: No (do not reset)", _K.OK, KEY_HOLD, 2.0, {MENU_STATE}),
)


def screen(cam: camrecipes.Cam) -> str:
    """Return the GUI state, the menu's tab and row, and RAW Data Edit's cursor, as one logged word list."""
    link = cam.link
    state = camprim.gui_state(link)
    tab, row = camprim.peek(link, MENU_TAB, 1)[0], camprim.peek(link, MENU_ROW, 1)[0]
    cursor = camprim.get_setting(link, RAW_CURSOR, stored=False)
    return f"GUI 0x{state:04X} menu tab {tab} row {row} RAW cursor {cursor}"


def navigate(
    cam: camrecipes.Cam, steps: Sequence[Step], what: str, log: bool = True
) -> None:
    """Press each step's key, wait its pause, wait for its GUI states, and log the screen after it (unless not
    ``log``: the reads would take the time the first card write needs to be seen).

    Raises:
        CheckError: a step did not give its GUI state (nothing more is pressed).
    """
    for step in steps:
        for level in (0, 1):
            if level:
                cam.wait(step.hold)
            camprim.ui_key(cam.link, step.key, level)
        if log:
            watch(cam, step.pause, f"{what}: {step.name}")
        elif step.pause:
            cam.wait(step.pause)
        if step.want is not None:
            try:
                wait_state(cam, step.want, f"{what}: {step.name}")
            except CheckError:
                cam.say(
                    f"{what}: {step.name} → {screen(cam)} (not the expected screen)"
                )
                raise
        if log:
            cam.say(f"{what}: {step.name} → {screen(cam)}")


def watch(cam: camrecipes.Cam, seconds: float, what: str) -> None:
    """Wait ``seconds``, reading the GUI state every ``camrecipes.POLL`` s, and log each change with its time."""
    start, last = cam.clock(), camprim.gui_state(cam.link)
    while cam.clock() - start < seconds:
        cam.wait(camrecipes.POLL)
        state = camprim.gui_state(cam.link)
        if state != last:
            cam.say(
                f"{what}: GUI 0x{last:04X} → 0x{state:04X} at {cam.clock() - start:.2f} s"
            )
            last = state


def start_session(cam: camrecipes.Cam) -> set[int]:
    """Open our session, list the camera's objects, start the cable-in shooting session (live 0x101) and wait for live
    view; return the object handles.

    Raises:
        StartError: the camera does not shoot for this computer.
        CheckError: no live view.
    """
    camrecipes.open_session(cam)
    before = camprim.object_handles(cam.link)
    answer = camprim.live(cam.link, 1 | camlink.WRITES_OFF)
    if answer != camlink.OK:
        raise camlink.StartError(
            f"live 0x101 answered 0x{answer:04X}, so the keys do not reach the camera's screen: flash {camlink.BUILD}"
        )
    wait_state(cam, LIVE_STATES, "live view")
    cam.say(f"session: live view, {screen(cam)}")
    return before


def walk(cam: camrecipes.Cam) -> list[bytes]:
    """The dry walk: every screen the development passes, with no development and no setting written. Open and leave
    the menu, then go by the menu path to ART BKT's Yes / No and leave the menu; log the screen after every key.

    Raises:
        CheckError: a screen was not as expected (the walk then leaves the menu if it can).
    """
    start_session(cam)
    navigate(cam, OPEN_MENU, "walk")
    leave_menu(cam, "walk: leave the menu")
    cam.say(f"walk: back in live view, {screen(cam)}")
    try:
        to_art_bkt(cam, "walk")
    except BaseException:
        back_out(cam, "walk: leave the menu without Yes")
        raise
    leave_menu(cam, "walk: leave the menu without Yes")
    cam.say(f"walk: back in live view, {screen(cam)}")
    return []


def back_out(cam: camrecipes.Cam, what: str) -> None:
    """After a failed step: try to go back to live view, and log, not raise, when that fails too, so that the step's
    own error is the one reported."""
    try:
        leave_menu(cam, what)
        cam.say(f"{what}: back in live view, {screen(cam)}")
    except (CheckError, UnavailableError, PermissionError) as error:
        cam.say(f"{what}: {error}")


def develop(cam: camrecipes.Cam) -> list[bytes]:
    """In the cable-in shooting session over MTP: load the card's look pack and develop the test RAW with RAW Data Edit
    → ART BKT with the card script's keys (``Step``), then read the new JPEGs. Every setting of ``DEVELOP`` is set for
    the run and written back after it.

    Raises:
        CheckError: a screen, the look pack's load or the development is not as expected, or the JPEGs do not all
            come.
        StartError: the camera does not shoot for this computer.
        UnavailableError: the link failed.
    """
    link = cam.link
    before = start_session(cam)
    with camrecipes.settings_for(cam, DEVELOP) as restored:
        cam.say(f"develop: {len(DEVELOP)} settings set for the run")
        camprim.set_setting(link, LOAD_LOOKS, 0, stored=False)
        navigate(cam, OPEN_MENU, "develop")
        leave_menu(cam, "develop: leave the menu")
        start = cam.clock()
        while camprim.get_setting(link, LOAD_LOOKS, stored=False) != 1:
            if cam.clock() - start >= LOAD_WAIT:
                raise CheckError(
                    f"Load Looks still reads 0 after {LOAD_WAIT:.0f} s: the look pack did not load"
                )
            cam.wait(0.5)
        cam.say(f"develop: look pack loaded, {screen(cam)}")
        try:
            to_art_bkt(cam, "develop")
            navigate(cam, YES, "develop", log=False)
            saves = wait_saves(cam, DEVELOP_WAIT)
            cam.say(f"develop: the run stopped after {saves} saves, {screen(cam)}")
            if (
                saves != JPEGS
            ):  # the stock shows Reset / No only after the last frame (raw-edit-art-bkt STOP)
                raise CheckError(
                    f"develop: the ART BKT run stopped after {saves} of {JPEGS} saves: No is not pressed on an "
                    "unknown screen"
                )
            navigate(cam, NO_RESET, "develop")
        except BaseException:
            back_out(cam, "develop: leave the menu")
            raise
        leave_menu(cam, "develop: leave the menu")
        cam.say(f"develop: back in live view, {screen(cam)}")
        jpegs = new_jpegs(cam, before)
        cam.say(f"develop: {len(jpegs)} new JPEGs on the card")
    failed = [r for r in restored if not r.ok]
    if failed:
        raise CheckError(
            "settings not written back: "
            + ", ".join(f"{r.info} (was {r.saved[0]}:{r.saved[1]})" for r in failed)
        )
    if len(jpegs) < JPEGS:
        raise CheckError(
            f"{len(jpegs)} of {JPEGS} JPEGs are new on the card ({saves} saves)"
        )
    return [data for _, data in jpegs[:JPEGS]]


def connect_waiting(
    connect: Connect,
    mode: str,
    wait: Callable[[float], None],
    clock: Callable[[], float],
    timeout: float,
) -> camlink.Transport:
    """Open a link in ``mode``, trying again every second for ``timeout``.

    Raises:
        CheckError: no link opened in time, or this computer has no shell in that class.
    """
    start = clock()
    while True:
        try:
            link = connect(mode)
        except UnavailableError as error:
            if clock() - start >= timeout:
                raise CheckError(
                    f"no {mode} link in {timeout:.0f} s: {error}"
                ) from None
            wait(1.0)
            continue
        if link is None:
            raise CheckError(f"no shell in USB mode {mode} on this computer")
        return link


def wait_present(
    card: Card,
    wait: Callable[[float], None],
    clock: Callable[[], float],
    timeout: float,
) -> bool:
    """Wait until the camera's disk is connected; return False after ``timeout``."""
    start = clock()
    while not card.present():
        if clock() - start >= timeout:
            return False
        wait(1.0)
    return True


def to_storage(cam: camrecipes.Cam, connect: Connect) -> None:
    """Over the MTP link: switch the camera to Storage with the cable left in (``cam.link`` is closed)."""
    new = camrecipes.usb_switch(cam, "mtp", "storage", connect)
    if new is not None:
        new.close()


#: The errors after which ``run`` still puts the card and the settings back.
STEP_ERRORS = (UnavailableError, PermissionError, KeyboardInterrupt)


def run(
    card: Card,
    storage: Storage,
    connect: Connect,
    look_pack: bytes | None,
    raw: bytes,
    backup: Path,
    say: Callable[[str], None] = print,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    session: Callable[[camrecipes.Cam], list[bytes]] = develop,
) -> list[bytes]:
    """Develop the test RAW on the camera with the look pack's film simulations, with no hands, and return the 13
    JPEGs.

    The camera is in USB mode Storage. ``run`` copies the card's EPM2LOOK.BIN to ``backup``, then the test RAW as the
    last picture of the card's last picture folder and the look pack. It switches the camera to MTP with the cable in
    (``camrecipes.usb_switch``), develops there (``develop``), and switches back to Storage. With the card mounted
    again it deletes the new JPEGs and the files it copied, and puts back the files from ``backup``. Last, the Storage
    shell writes USB Mode back and asks the camera to load the owner's look pack again. The card and the settings are
    put back also when a step fails or Ctrl-C stops the run. With ``session`` ``walk`` and no look pack it is the dry
    walk: only the test RAW is copied, and it returns no JPEG.

    Raises:
        CheckError: the camera is not in Storage, or a step failed (the message names it; when the card did not come
            back, it names the files left on it).
        KeyboardInterrupt: Ctrl-C, after the clean-up.
    """
    if not card.present():
        raise CheckError(
            "the camera's card is not on this computer: connect the camera in USB mode Storage "
            "(epm2mod camera usb-switch storage), then run the check again"
        )
    top = card.mount()
    folder = picture_folder(top)
    backup.mkdir(parents=True, exist_ok=True)
    kept = [name for name in (LOOK_PACK,) if (top / name).exists()]
    for name in kept:
        (backup / name).write_bytes((top / name).read_bytes())
    say(f"the card's {', '.join(kept) or 'no look pack'} kept in {backup}")
    before = {p.relative_to(top) for p in pictures(top)}
    folders = {p.name for p in (top / "DCIM").iterdir() if p.is_dir()}
    files = [(folder / CHECK_RAW, raw)]
    if look_pack is not None:
        files.append((top / LOOK_PACK, look_pack))
    copied = [path.relative_to(top) for path, _ in files]
    for path, data in files:
        path.write_bytes(data)
    card.unmount()
    jpegs: list[bytes] = []
    failed: BaseException | None = None
    usb: UsbMode | None = None
    try:
        usb = storage.to_mtp()
        cam = camrecipes.Cam(
            connect_waiting(connect, "mtp", wait, clock, camrecipes.SWITCH_WAIT),
            say,
            wait,
            clock,
        )
        try:
            jpegs = session(cam)
        except STEP_ERRORS as error:
            failed = error
            say(f"stopped: {error or 'Ctrl-C'}; putting the card and the settings back")
        to_storage(cam, connect)
    except STEP_ERRORS as error:
        failed = CheckError(f"{failed}; then {error}") if failed else error
        say(f"stopped: {error or 'Ctrl-C'}; putting the card and the settings back")
    present = wait_present(card, wait, clock, camrecipes.SWITCH_WAIT)
    back = mount_waiting(card, wait) if present else None
    if back is None:
        raise CheckError(
            f"the card did not come back: on it are left {', '.join(p.as_posix() for p in copied)} and any new "
            f"JPEG; the card's own files are in {backup}"
            + (f"; {failed}" if failed else "")
        )
    new = sorted(p for p in pictures(back) if p.relative_to(back) not in before)
    for path in [*new, *(back / p for p in copied)]:
        path.unlink(missing_ok=True)
    for extra in (back / "DCIM").iterdir():
        # the develop after LUTC9999 opens a new picture folder (101OLYMP in the lab, webcam-5): remove it when empty
        if extra.is_dir() and extra.name not in folders and not any(extra.iterdir()):
            extra.rmdir()
    for name in kept:
        (back / name).write_bytes((backup / name).read_bytes())
    card.unmount()
    say(
        f"card put back: {len(new)} new JPEGs and the copied files deleted"
        + (f", {', '.join(kept)} restored" if kept else "")
    )
    if usb is not None:
        storage.finish(usb, reload=bool(kept) and look_pack is not None)
    if isinstance(failed, KeyboardInterrupt):
        raise failed
    if failed is not None:
        raise CheckError(str(failed))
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
    """Return the JPEGs in ``folder`` by name, Natural first: those that ``save_jpegs`` wrote, or the camera's own 13
    (P..0001.JPG to P..0013.JPG, copied from the card), whose names sort in the order they were saved.
    """
    # shortcut: the camera's file numbers wrap after 9999, so a develop across the wrap sorts wrong; rename then
    return [
        p.read_bytes()
        for p in sorted(folder.iterdir())
        if p.suffix.lower() in (".jpg", ".jpeg")
    ]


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
