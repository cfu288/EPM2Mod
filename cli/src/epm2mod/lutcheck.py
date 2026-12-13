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
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from . import camlink, camprim, camrecipes, camscript, lutfit, testraw
from .errors import UnavailableError
from .looks import lookfile, lookpack

#: The JPEGs one development writes: Natural, then ART 1 to 12.
JPEGS = 13
#: White Balance Sunny (setting 9 = 1: the runner-2 Myset test read it back after a Myset with WB Sunny), the white
#: balance of the model data's reading (5300 K).
WB, SUNNY = camprim.InfoId(9), 1
#: The settings that the card script and the check change; the check writes each back at the end.
CHANGED = tuple(
    camprim.InfoId(i) for i in (9, 111, 363, 406, *range(414, 425), 469, 527, 447)
)
#: How long the card script takes to load the look pack and develop 13 JPEGs (about 2.5 s each, camera 2026-12-08).
DEVELOP_WAIT = 75.0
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


def run(
    card: Card,
    connect: Callable[[], camlink.Transport],
    look_pack: bytes,
    script: bytes,
    raw: bytes,
    cam_of: Callable[[camlink.Transport], camrecipes.Cam] = camrecipes.Cam,
) -> list[bytes]:
    """Develop the test RAW on the camera with the look pack's film simulations, hands-free, and return the 13 JPEGs.

    The camera is in USB mode Storage. With the card mounted, ``run`` copies the test RAW as the last picture of the
    card's last picture folder, the card script and the look pack. With the card unmounted, it opens the camera's
    shell (``connect``), sets White Balance Sunny, and starts the card script, which loads the look pack and develops
    the RAW with RAW Data Edit → ART BKT. With the card mounted again, it reads the 13 new JPEGs, deletes them and
    every file it copied, and puts back the look pack that was there. Last, over the shell, it writes back each
    setting of ``CHANGED`` and asks the camera to load the look pack again (Load Looks 0, at its next screen).

    Raises:
        CheckError: when the card has no picture folder, the card script does not start, or the JPEGs do not all come.
        PermissionError: when the allow-list refuses a line (nothing is sent).
        UnavailableError: when the link fails or the camera does not answer.
    """
    top = card.mount()
    folder = picture_folder(top)
    old_pack = (top / LOOK_PACK).read_bytes() if (top / LOOK_PACK).exists() else None
    before = pictures(top)
    copied = [folder / CHECK_RAW, top / CARD_SCRIPT, top / LOOK_PACK]
    for path, data in zip(copied, (raw, script, look_pack)):
        path.write_bytes(data)
    card.unmount()
    jpegs: list[bytes] = []
    saved: dict[camprim.InfoId, tuple[int, int]] = {}
    try:
        link = connect()
        try:
            cam = cam_of(link)
            saved = {
                i: (
                    camprim.get_camera_info(link, i),
                    camprim.get_camera_user_info(link, i),
                )
                for i in CHANGED
            }
            camrecipes.set_setting(cam, WB, SUNNY)
            if not camrecipes.start_card_script(cam):
                raise CheckError(
                    f"the card script did not start in {camrecipes.RUNNER_START_WAIT:.0f} s"
                )
            cam.wait(DEVELOP_WAIT)
            camrecipes.wait_card_idle(cam)
        finally:
            link.close()
    finally:
        top = card.mount()
        new = sorted(pictures(top) - before)
        jpegs = [p.read_bytes() for p in new[:JPEGS]]
        for path in [*new, *copied]:
            path.unlink(missing_ok=True)
        if old_pack is not None:
            (top / LOOK_PACK).write_bytes(old_pack)
        card.unmount()
        if saved:
            _restore(connect, cam_of, saved, reload=old_pack is not None)
    if len(jpegs) < JPEGS:
        raise CheckError(f"{len(jpegs)} of {JPEGS} JPEGs came in {DEVELOP_WAIT:.0f} s")
    return jpegs


def _restore(
    connect: Callable[[], camlink.Transport],
    cam_of: Callable[[camlink.Transport], camrecipes.Cam],
    saved: Mapping[camprim.InfoId, tuple[int, int]],
    reload: bool,
) -> None:
    """Write back the settings in a new connection, and ask the camera to load the card's look pack again."""
    link = connect()
    try:
        cam = cam_of(link)
        table = {i: (c, s, 0, 0, 0) for i, (c, s) in saved.items()}
        guard = getattr(link, "guard", None)
        if guard is not None:
            camrecipes.restore_settings(cam, table, saved, guard)
        if reload:
            camprim.set_camera_info(link, camrecipes.LOAD_LOOKS, 0)
    finally:
        link.close()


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
